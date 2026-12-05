#!/usr/bin/env bash
# minor-finding-cutoff.sh
# Decides the "Hallazgo único menor" condition of codex-autofix-loop: whether the
# finished Codex review of one commit brought exactly one finding, with a P2 or P3
# badge. The loop runs it instead of rebuilding the decision by hand on every turn,
# because a wrong answer merges a pull request without another review.
#
# It only reads GitHub (`gh api`): the pull request reviews, the inline comments and
# the general comments (where Codex keeps its `codex-review-state:v1` summary).
#
# Usage:
#   minor-finding-cutoff.sh --repo OWNER/REPO --pr NUMBER [--sha COMMIT] [--bot LOGIN]
#
# Without --sha (the loop has no lastReviewedSha yet, for example when Codex's
# automatic initial review already finished before the loop started) it uses the
# commit of the last completed Codex review in the summary state.
#
# Exit codes (one line on stdout in every case):
#   0  APPLIES <comment-id> <P2|P3> <commit>   the review is the last round
#   1  NOT_APPLIES <reason>                    follow the normal flow
#   2  invalid usage
#   3  UNKNOWN <reason>                        cannot be decided; follow the normal flow

set -euo pipefail

readonly EXIT_APPLIES=0
readonly EXIT_NOT_APPLIES=1
readonly EXIT_USAGE=2
readonly EXIT_UNKNOWN=3
readonly DEFAULT_BOT_LOGIN='chatgpt-codex-connector[bot]'
readonly REPOSITORY_PATTERN='^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$'
readonly PULL_REQUEST_PATTERN='^[1-9][0-9]*$'
readonly COMMIT_PATTERN='^[0-9a-f]{7,40}$'
readonly BOT_LOGIN_PATTERN='^[A-Za-z0-9][A-Za-z0-9_.-]*(\[bot\])?$'

repository=""
pull_request=""
commit=""
bot_login="$DEFAULT_BOT_LOGIN"

print_usage() {
  sed -n '2,23p' "$0" | sed 's/^# \{0,1\}//'
}

fail_usage() {
  echo "minor-finding-cutoff: $1" >&2
  print_usage >&2
  exit "$EXIT_USAGE"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo) repository="${2:-}"; shift 2 || shift ;;
    --pr) pull_request="${2:-}"; shift 2 || shift ;;
    --sha) commit="${2:-}"; shift 2 || shift ;;
    --bot) bot_login="${2:-}"; shift 2 || shift ;;
    -h|--help) print_usage; exit 0 ;;
    *) fail_usage "unknown argument: $1" ;;
  esac
done

[[ "$repository" =~ $REPOSITORY_PATTERN ]] || fail_usage "--repo must be OWNER/REPO"
[[ "$pull_request" =~ $PULL_REQUEST_PATTERN ]] || fail_usage "--pr must be a positive number"
[[ -z "$commit" || "$commit" =~ $COMMIT_PATTERN ]] || fail_usage "--sha must be 7 to 40 lowercase hex characters"
[[ "$bot_login" =~ $BOT_LOGIN_PATTERN ]] || fail_usage "--bot must be a GitHub login"

# The payloads go through files: a busy pull request does not fit in an argument list.
work_dir=$(mktemp -d)
trap 'rm -rf "$work_dir"' EXIT

# Saves every page of one endpoint as a single JSON array, or prints UNKNOWN and exits.
fetch_all() {
  local endpoint="$1" name="$2"
  if ! gh api "repos/$repository/$endpoint" --paginate > "$work_dir/$name.pages" 2>/dev/null \
    || ! jq -s 'add // []' "$work_dir/$name.pages" > "$work_dir/$name.json" 2>/dev/null; then
    echo "UNKNOWN no se pudo leer $endpoint del PR #$pull_request"
    exit "$EXIT_UNKNOWN"
  fi
}

fetch_all "pulls/$pull_request/reviews" reviews
fetch_all "pulls/$pull_request/comments" inline
fetch_all "issues/$pull_request/comments" general

decision=$(jq -nr \
  --arg bot "$bot_login" \
  --arg commit "$commit" \
  --slurpfile reviews_file "$work_dir/reviews.json" \
  --slurpfile inline_file "$work_dir/inline.json" \
  --slurpfile general_file "$work_dir/general.json" '
  def same_commit($left; $right): ($left | startswith($right)) or ($right | startswith($left));
  def has_badge: (.body // "") | test("!\\[P[0-3] Badge\\]");
  def reviewed_commit: [(.body // "") | capture("Reviewed commit:\\*\\* `(?<sha>[0-9a-f]{7,40})`")] | first | .sha?;
  $reviews_file[0] as $reviews | $inline_file[0] as $inline | $general_file[0] as $general
  | ([$general[] | select(.user.login == $bot) | (.body // "")
      | capture("codex-review-state:v1 (?<state>[{].*[}]) -->")? | .state | fromjson?] | last) as $state
  | (if $commit != "" then $commit
     elif ($state.code_review.status // "") == "completed" then ($state.code_review.commit_sha // "")
     else "" end) as $target
  | if $target == "" then "UNKNOWN sin commit revisado: no hay --sha ni una review terminada de Codex"
    elif $state != null and (same_commit($state.code_review.commit_sha // ""; $target) | not) then
      "UNKNOWN el estado de Codex es de otro commit (\($state.code_review.commit_sha // "null"))"
    elif $state != null and $state.code_review.status != "completed" then
      "UNKNOWN la review de Codex no terminó (\($state.code_review.status // "null"))"
    elif $state != null and $state.security_review.has_any_findings == true then
      "NOT_APPLIES la security review trajo hallazgos"
    else
      ([$reviews[] | select(.user.login == $bot) | select(reviewed_commit != null)
         | select(same_commit($target; reviewed_commit))] | last) as $review
      | if $review == null then "UNKNOWN no hay review de Codex con Reviewed commit de \($target[0:10])"
        else
          [$inline[] | select(.user.login == $bot and .pull_request_review_id == $review.id and .in_reply_to_id == null)] as $findings
          | [$general[] | select(.user.login == $bot and has_badge and ((.created_at // "") >= ($review.submitted_at // "")))] as $general_findings
          | if ($review | has_badge) then "NOT_APPLIES el body de la review trae hallazgos"
            elif ($general_findings | length) > 0 then "NOT_APPLIES hay hallazgos en comentarios generales (\($general_findings[0].id))"
            elif ($findings | length) != 1 then "NOT_APPLIES la review trajo \($findings | length) hallazgos"
            else
              $findings[0] as $finding
              | ([($finding.body // "") | capture("!\\[(?<level>P[0-3]) Badge\\]")] | first | .level?) as $level
              | if $level == null then "NOT_APPLIES el hallazgo \($finding.id) no tiene badge de severidad"
                elif $level == "P2" or $level == "P3" then "APPLIES \($finding.id) \($level) \($target)"
                else "NOT_APPLIES el único hallazgo es \($level)" end
            end
        end
    end')

echo "$decision"
case "$decision" in
  APPLIES*) exit "$EXIT_APPLIES" ;;
  NOT_APPLIES*) exit "$EXIT_NOT_APPLIES" ;;
  *) exit "$EXIT_UNKNOWN" ;;
esac
