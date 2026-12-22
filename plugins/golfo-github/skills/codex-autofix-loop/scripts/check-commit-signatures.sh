#!/usr/bin/env bash
# check-commit-signatures.sh
# Tells whether unsigned commits will block the merge of a pull request: its base
# branch requires signed commits (ruleset or classic branch protection) and GitHub
# does not verify some commit of the pull request. GitHub checks the commits of the
# head branch for every merge method, squash included, so the answer does not depend
# on {{MERGE_FLAG}}. codex-autofix-loop runs it at launch, because otherwise the
# problem only shows up when the merge is refused, after the reviews and the CI.
#
# It only reads GitHub (`gh api`); it never signs, rewrites or pushes anything.
#
# Usage:
#   check-commit-signatures.sh --repo OWNER/REPO --pr NUMBER
#
# Exit codes (one line on stdout, except for invalid usage):
#   0  OK <reason>                       signatures do not block the merge
#   1  UNSIGNED <sha>:<reason> ...       these commits block it (GitHub's verification reason)
#   2  invalid usage
#   3  UNKNOWN <reason>                  cannot be decided; never read it as OK

set -uo pipefail

readonly EXIT_OK=0
readonly EXIT_UNSIGNED=1
readonly EXIT_USAGE=2
readonly EXIT_UNKNOWN=3
readonly REPOSITORY_PATTERN='^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$'
readonly PULL_REQUEST_PATTERN='^[1-9][0-9]*$'
readonly SCRIPT_DIRECTORY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

repository=""
pull_request=""

print_usage() {
  sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'
}

fail_usage() {
  echo "check-commit-signatures: $1" >&2
  print_usage >&2
  exit "$EXIT_USAGE"
}

finish() {
  echo "$2"
  exit "$1"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo) repository="${2:-}"; shift 2 || shift ;;
    --pr) pull_request="${2:-}"; shift 2 || shift ;;
    -h|--help) print_usage; exit "$EXIT_OK" ;;
    *) fail_usage "unknown argument: $1" ;;
  esac
done

[[ "$repository" =~ $REPOSITORY_PATTERN ]] || fail_usage "--repo must be OWNER/REPO"
[[ "$pull_request" =~ $PULL_REQUEST_PATTERN ]] || fail_usage "--pr must be a pull request number"

error_file="$(mktemp)"
trap 'rm -f "$error_file"' EXIT

# One line with the last error, short enough for the notification of the loop.
last_error() {
  tr '\n' ' ' < "$error_file" | cut -c1-200
}

pull_request_data="$(gh api "repos/${repository}/pulls/${pull_request}" --jq '"\(.commits) \(.base.ref)"' 2>"$error_file")" ||
  finish "$EXIT_UNKNOWN" "UNKNOWN no se pudo leer el PR #${pull_request} de ${repository}: $(last_error)"
commit_count="${pull_request_data%% *}"
base_branch="${pull_request_data#* }"

commits="$(gh api --paginate "repos/${repository}/pulls/${pull_request}/commits?per_page=100" \
  --jq '.[] | "\(.sha[0:7]) \(.commit.verification.verified) \(.commit.verification.reason)"' 2>"$error_file")" ||
  finish "$EXIT_UNKNOWN" "UNKNOWN no se pudieron leer los commits del PR #${pull_request} de ${repository}: $(last_error)"

listed_count="$(printf '%s\n' "$commits" | awk 'NF { count++ } END { print count + 0 }')"
unsigned="$(printf '%s\n' "$commits" | awk 'NF && $2 != "true" { printf "%s%s:%s", (count++ ? " " : ""), $1, $3 }')"

# The API lists at most 250 commits of a pull request: a partial list cannot prove that all are signed.
if [[ -z "$unsigned" && "$listed_count" == "$commit_count" ]]; then
  finish "$EXIT_OK" "OK los ${listed_count} commits están firmados"
fi

ruleset_requires="$(bash "$SCRIPT_DIRECTORY/branch-rules.sh" --repo "$repository" --base "$base_branch" \
  --jq 'any(.[]; .type == "required_signatures")' 2>"$error_file")" ||
  finish "$EXIT_UNKNOWN" "UNKNOWN no se pudieron leer las reglas de ${base_branch}: $(last_error)"

# Classic branch protection. Reading it needs admin access; without it GitHub answers a plain
# 404 «Not Found», and only the public summary of the branch can rule the protection out.
classic_requires() {
  local encoded_branch answer
  encoded_branch="$(jq -rn --arg branch "$base_branch" '$branch | @uri')"
  if answer="$(gh api "repos/${repository}/branches/${encoded_branch}/protection/required_signatures" --jq .enabled 2>"$error_file")"; then
    echo "$answer"
  elif grep -qE 'Branch not protected|Upgrade to GitHub Pro' "$error_file"; then
    echo false
  elif [[ "$(gh api "repos/${repository}/branches/${encoded_branch}" --jq .protection.enabled 2>/dev/null)" == "false" ]]; then
    echo false
  else
    echo unknown
  fi
}

requires_signatures="$ruleset_requires"
if [[ "$requires_signatures" != "true" ]]; then
  requires_signatures="$(classic_requires)"
fi

case "$requires_signatures" in
  false) finish "$EXIT_OK" "OK ${base_branch} no exige commits firmados" ;;
  true) ;;
  *) finish "$EXIT_UNKNOWN" "UNKNOWN no se pudo saber si ${base_branch} exige firmas; sin verificar: ${unsigned:-ninguno en la lista parcial}" ;;
esac

if [[ -n "$unsigned" ]]; then
  finish "$EXIT_UNSIGNED" "UNSIGNED ${unsigned}"
fi
finish "$EXIT_UNKNOWN" "UNKNOWN GitHub listó ${listed_count} de ${commit_count} commits y ${base_branch} exige firmas"
