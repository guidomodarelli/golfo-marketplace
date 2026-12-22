#!/usr/bin/env bash
# compare-resigned-head.sh
# Tells whether the current head of a pull request is an earlier head with its commits
# only signed again: same merge base and, commit by commit, same tree, author and
# message. In that case the diff is the one already reviewed, so codex-autofix-loop
# keeps the earlier review instead of asking for another one. CI still has to pass on
# the new commits: this script says nothing about checks.
#
# It only reads GitHub (`gh api`), where the replaced commits stay available by SHA.
#
# Usage:
#   compare-resigned-head.sh --repo OWNER/REPO --pr NUMBER --old SHA
#
# --old is the full SHA of the head before the commits were signed again.
#
# Exit codes (one line on stdout, except for invalid usage):
#   0  EQUIVALENT <old>:<new> ...   one pair of full SHAs per commit, oldest first
#   1  DIFFERENT <reason>           the head needs its own review
#   2  invalid usage
#   3  UNKNOWN <reason>             cannot be decided; treat it as DIFFERENT

set -uo pipefail

readonly EXIT_EQUIVALENT=0
readonly EXIT_DIFFERENT=1
readonly EXIT_USAGE=2
readonly EXIT_UNKNOWN=3
readonly REPOSITORY_PATTERN='^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$'
readonly PULL_REQUEST_PATTERN='^[1-9][0-9]*$'
readonly COMMIT_PATTERN='^[0-9a-f]{40}$'
# One JSON line per page. The committer is left out on purpose: signing again changes it.
readonly RANGE_FILTER='{base: .merge_base_commit.sha, total: .total_commits, commits: [.commits[] | {
  sha, parents: (.parents | length), content: [.commit.tree.sha, .commit.author, .commit.message]}]} | tojson'
readonly COMPARISON_FILTER='
  def range: {base: .[0].base, total: .[0].total, commits: (map(.commits) | add)};
  ($old | range) as $old | ($new | range) as $new
  | if ([$old, $new] | any(.base == null or .total == null or (.commits | length) != .total))
      then "UNKNOWN GitHub no devolvió la lista completa de commits"
    elif $old.base != $new.base then "DIFFERENT cambió la base de la rama"
    elif $new.total == 0 then "DIFFERENT no hay commits para comparar"
    elif $old.total != $new.total then "DIFFERENT la cantidad de commits pasó de \($old.total) a \($new.total)"
    elif ([$old, $new] | any(.commits | any(.parents != 1))) then "DIFFERENT hay merge commits"
    else [range(0; $new.total) | select($old.commits[.].content != $new.commits[.].content)] as $changed
      | if ($changed | length) > 0
          then "DIFFERENT el commit \($new.commits[$changed[0]].sha[0:7]) no conserva el contenido, el autor o el mensaje"
          else "EQUIVALENT " + ([range(0; $new.total) | "\($old.commits[.].sha):\($new.commits[.].sha)"] | join(" "))
        end
    end'

repository=""
pull_request=""
old_head=""

print_usage() {
  sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'
}

fail_usage() {
  echo "compare-resigned-head: $1" >&2
  print_usage >&2
  exit "$EXIT_USAGE"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo) repository="${2:-}"; shift 2 || shift ;;
    --pr) pull_request="${2:-}"; shift 2 || shift ;;
    --old) old_head="${2:-}"; shift 2 || shift ;;
    -h|--help) print_usage; exit 0 ;;
    *) fail_usage "unknown argument: $1" ;;
  esac
done

[[ "$repository" =~ $REPOSITORY_PATTERN ]] || fail_usage "--repo must be OWNER/REPO"
[[ "$pull_request" =~ $PULL_REQUEST_PATTERN ]] || fail_usage "--pr must be a pull request number"
[[ "$old_head" =~ $COMMIT_PATTERN ]] || fail_usage "--old must be a full commit SHA"

error_file="$(mktemp)"
trap 'rm -f "$error_file"' EXIT

unknown() {
  echo "UNKNOWN $1: $(tr '\n' ' ' < "$error_file" | cut -c1-200)"
  exit "$EXIT_UNKNOWN"
}

read_range() {
  gh api --paginate "repos/${repository}/compare/${base_sha}...$1?per_page=100" --jq "$RANGE_FILTER" 2>"$error_file"
}

pull_request_data="$(gh api "repos/${repository}/pulls/${pull_request}" --jq '"\(.base.sha) \(.head.sha)"' 2>"$error_file")" ||
  unknown "no se pudo leer el PR #${pull_request} de ${repository}"
base_sha="${pull_request_data%% *}"
new_head="${pull_request_data#* }"

old_range="$(read_range "$old_head")" || unknown "no se pudieron leer los commits de ${old_head}"
new_range="$(read_range "$new_head")" || unknown "no se pudieron leer los commits de ${new_head}"

decision="$(jq -nr --slurpfile old <(printf '%s' "$old_range") --slurpfile new <(printf '%s' "$new_range") \
  "$COMPARISON_FILTER" 2>"$error_file")" || unknown "no se pudieron comparar los commits"

echo "$decision"
case "$decision" in
  EQUIVALENT*) exit "$EXIT_EQUIVALENT" ;;
  DIFFERENT*) exit "$EXIT_DIFFERENT" ;;
  *) exit "$EXIT_UNKNOWN" ;;
esac
