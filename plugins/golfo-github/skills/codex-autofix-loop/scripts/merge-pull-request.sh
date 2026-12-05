#!/usr/bin/env bash
# merge-pull-request.sh
# Merges a pull request the way codex-autofix-loop and stacked-pr need it. It tries
# `gh pr merge` first. When GitHub refuses because the pull request is part of a
# stack ("must be merged using the asynchronous merge REST API"), neither
# `gh pr merge` nor `PUT pulls/N/merge` work: it calls `PUT pulls/N/merge-async`
# with the head that passed CI and waits until the pull request reads MERGED.
#
# After a stack merge GitHub retargets the next layer to the base branch and rebases
# the upper layers itself, so their remote branches change SHA: fetch before
# touching them. The merged branch is not deleted in that case, because the next
# layer may still use it as its base until GitHub retargets it.
#
# Usage:
#   merge-pull-request.sh --repo OWNER/REPO --pr NUMBER --method merge|squash|rebase
#                         [--match-head-commit SHA] [--delete-branch]
#
# `--merge`, `--squash` and `--rebase` are accepted as `--method`, the same flags as
# `gh pr merge`, so the loop passes its {{MERGE_FLAG}} unchanged.
#
# Environment (for tests): MERGE_PULL_REQUEST_POLL_ATTEMPTS (default 10) and
# MERGE_PULL_REQUEST_POLL_SECONDS (default 3) bound the wait after merge-async.
#
# Exit codes (one line on stdout in every case):
#   0  MERGED gh|stack <commit>   merged, by `gh pr merge` or by merge-async
#   1  FAILED <reason>            not merged (checks, conflict, protection, permissions)
#   2  invalid usage

set -euo pipefail

readonly EXIT_MERGED=0
readonly EXIT_FAILED=1
readonly EXIT_USAGE=2
readonly REPOSITORY_PATTERN='^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$'
readonly PULL_REQUEST_PATTERN='^[1-9][0-9]*$'
readonly COMMIT_PATTERN='^[0-9a-f]{7,40}$'
readonly METHOD_PATTERN='^(merge|squash|rebase)$'
readonly STACK_REFUSAL_PATTERN='part of a stack|asynchronous merge'

repository=""
pull_request=""
method=""
head_commit=""
delete_branch=false
poll_attempts="${MERGE_PULL_REQUEST_POLL_ATTEMPTS:-10}"
poll_seconds="${MERGE_PULL_REQUEST_POLL_SECONDS:-3}"

print_usage() {
  sed -n '2,26p' "$0" | sed 's/^# \{0,1\}//'
}

fail_usage() {
  echo "merge-pull-request: $1" >&2
  print_usage >&2
  exit "$EXIT_USAGE"
}

fail() {
  echo "FAILED $1"
  exit "$EXIT_FAILED"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo) [[ $# -ge 2 ]] || fail_usage "--repo needs a value"; repository="$2"; shift 2 ;;
    --pr) [[ $# -ge 2 ]] || fail_usage "--pr needs a value"; pull_request="$2"; shift 2 ;;
    --method) [[ $# -ge 2 ]] || fail_usage "--method needs a value"; method="$2"; shift 2 ;;
    --merge|--squash|--rebase) method="${1#--}"; shift ;;
    --match-head-commit) [[ $# -ge 2 ]] || fail_usage "--match-head-commit needs a value"; head_commit="$2"; shift 2 ;;
    --delete-branch) delete_branch=true; shift ;;
    -h|--help) print_usage; exit 0 ;;
    *) fail_usage "unknown option: $1" ;;
  esac
done

[[ "$repository" =~ $REPOSITORY_PATTERN ]] || fail_usage "--repo must be OWNER/REPO"
[[ "$pull_request" =~ $PULL_REQUEST_PATTERN ]] || fail_usage "--pr must be a pull request number"
[[ "$method" =~ $METHOD_PATTERN ]] || fail_usage "--method must be merge, squash or rebase"
[[ -z "$head_commit" || "$head_commit" =~ $COMMIT_PATTERN ]] || fail_usage "--match-head-commit must be a commit SHA"
[[ "$poll_attempts" =~ ^[1-9][0-9]*$ ]] || fail_usage "MERGE_PULL_REQUEST_POLL_ATTEMPTS must be a positive integer"
[[ "$poll_seconds" =~ ^[0-9]+$ ]] || fail_usage "MERGE_PULL_REQUEST_POLL_SECONDS must be a non-negative integer"

# First line of a gh error, without newlines, so the reason fits on the output line.
first_line() {
  printf '%s\n' "$1" | sed '/^[[:space:]]*$/d' | head -n 1
}

merge_arguments=(pr merge "$pull_request" --repo "$repository" "--$method")
[[ "$delete_branch" == true ]] && merge_arguments+=(--delete-branch)
[[ -n "$head_commit" ]] && merge_arguments+=(--match-head-commit "$head_commit")

if merge_output="$(gh "${merge_arguments[@]}" 2>&1)"; then
  merged_commit="$(gh pr view "$pull_request" --repo "$repository" --json mergeCommit -q '.mergeCommit.oid // ""' 2>/dev/null || true)"
  echo "MERGED gh ${merged_commit:-unknown}"
  exit "$EXIT_MERGED"
fi

if ! grep -qiE "$STACK_REFUSAL_PATTERN" <<<"$merge_output"; then
  fail "gh pr merge: $(first_line "$merge_output")"
fi

if [[ -z "$head_commit" ]]; then
  head_commit="$(gh pr view "$pull_request" --repo "$repository" --json headRefOid -q .headRefOid 2>/dev/null)" \
    || fail "could not read the head of pull request #$pull_request"
fi

if ! async_output="$(gh api -X PUT "repos/$repository/pulls/$pull_request/merge-async" \
  -f merge_method="$method" -f merge_action=direct_merge -f sha="$head_commit" 2>&1)"; then
  fail "merge-async: $(first_line "$async_output")"
fi

state=""
for ((attempt = 1; attempt <= poll_attempts; attempt++)); do
  state="$(gh pr view "$pull_request" --repo "$repository" --json state -q .state 2>/dev/null || true)"
  if [[ "$state" == "MERGED" ]]; then
    merged_commit="$(gh pr view "$pull_request" --repo "$repository" --json mergeCommit -q '.mergeCommit.oid // ""' 2>/dev/null || true)"
    echo "MERGED stack ${merged_commit:-unknown}"
    exit "$EXIT_MERGED"
  fi
  [[ "$attempt" -lt "$poll_attempts" ]] && sleep "$poll_seconds"
done

fail "merge-async accepted, but pull request #$pull_request still reads ${state:-unknown}"
