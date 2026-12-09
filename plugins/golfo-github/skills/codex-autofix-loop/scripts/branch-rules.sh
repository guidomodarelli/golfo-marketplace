#!/usr/bin/env bash
# branch-rules.sh
# Queries the rulesets that apply to a base branch (`gh api repos/<owner>/<repo>/rules/branches/<base>`)
# and classifies the answer, so the merge gates of codex-autofix-loop do not depend on each
# agent interpreting the same exception on its own: a private repository without GitHub Pro
# answers HTTP 403 «Upgrade to GitHub Pro…», which means "no rulesets", while any other
# failure (401/403 of permissions, 404, network) must never be read as "no rules".
#
# Usage:
#   branch-rules.sh --repo OWNER/REPO --base BRANCH [--jq FILTER]
#
# --jq applies FILTER (a jq program, output as with `jq`) to the rules array inside the helper,
# so no caller needs a `| jq` pipe that would swallow the helper's exit code in a shell
# without `pipefail`. The filter also runs on the `[]` of the upgrade-required 403.
#
# Output and exit codes:
#   0  success: the rules JSON array (or the filtered output) on stdout; the upgrade-required 403 prints `[]`
#   1  any other API error or a failing filter: an actionable message on stderr, nothing on stdout
#   2  invalid usage

set -uo pipefail

readonly EXIT_OK=0
readonly EXIT_API_ERROR=1
readonly EXIT_USAGE=2
readonly REPOSITORY_PATTERN='^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$'
readonly UPGRADE_REQUIRED_PATTERN='HTTP 403.*Upgrade to GitHub Pro|Upgrade to GitHub Pro.*HTTP 403'

repository=""
base_branch=""
jq_filter=""

print_usage() {
  sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
}

fail_usage() {
  echo "branch-rules: $1" >&2
  print_usage >&2
  exit "$EXIT_USAGE"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo) repository="${2:-}"; shift 2 || shift ;;
    --base) base_branch="${2:-}"; shift 2 || shift ;;
    --jq) jq_filter="${2:-}"; shift 2 || shift ;;
    -h|--help) print_usage; exit "$EXIT_OK" ;;
    *) fail_usage "unknown argument: $1" ;;
  esac
done

[[ "$repository" =~ $REPOSITORY_PATTERN ]] || fail_usage "--repo must be OWNER/REPO"
[[ -n "$base_branch" ]] || fail_usage "--base is required"

error_file="$(mktemp)"
trap 'rm -f "$error_file"' EXIT

# Prints the rules array, filtered when --jq was given; a failing filter is an error, never an empty answer.
emit_rules() {
  local rules="$1" filtered
  if [[ -z "$jq_filter" ]]; then
    printf '%s\n' "$rules"
    return "$EXIT_OK"
  fi
  if ! filtered="$(printf '%s' "$rules" | jq "$jq_filter" 2>"$error_file")"; then
    echo "branch-rules: the --jq filter failed on the rules of ${base_branch} in ${repository}: $(head -c 300 "$error_file")" >&2
    return "$EXIT_API_ERROR"
  fi
  printf '%s\n' "$filtered"
}

if rules_json="$(gh api "repos/${repository}/rules/branches/${base_branch}" 2>"$error_file")"; then
  emit_rules "$rules_json"
  exit $?
fi

# gh prints the message and the HTTP status on stderr; the JSON body goes to stdout.
api_error="$(cat "$error_file"; printf '%s' "$rules_json")"
if [[ "$api_error" =~ $UPGRADE_REQUIRED_PATTERN ]]; then
  emit_rules '[]'
  exit $?
fi

echo "branch-rules: gh api rules/branches/${base_branch} failed for ${repository}; do not assume there are no rules (check authentication, permissions, branch name and network): ${api_error:0:300}" >&2
exit "$EXIT_API_ERROR"
