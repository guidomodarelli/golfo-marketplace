#!/usr/bin/env bash
# sync-child-after-stack-merge.sh
# After merging a stack layer (merge-pull-request.sh of codex-autofix-loop), GitHub
# may retarget the next layer and rebase it itself, so its remote branch changes SHA
# while the local branch still points to the old history. This script fetches, aligns
# the local child branch with the remote one when that is safe, and says whether the
# child still needs the manual rebase --onto and which SHA the next push must lease.
#
# It never pushes and never rebases. Before moving a local branch whose history
# GitHub rewrote, it creates a backup ref under refs/heads/backup/stacked-pr/
# (references/backups.md). It refuses to move it when the local branch has commits
# the remote does not have (equivalent patches count as present).
#
# Usage:
#   sync-child-after-stack-merge.sh --child-branch BRANCH --integration-branch BRANCH
#                                   --old-parent-tip SHA [--remote NAME] [--run-id ID]
#
# Output (one line on stdout):
#   <sync> rebase=<needed|not-needed> lease=<remote child SHA> [backup=<ref>]
#   sync: UP_TO_DATE, FAST_FORWARDED, SYNCED (rewritten by GitHub, aligned with a
#   backup) or REMOTE_ONLY (no local branch). rebase=needed means the remote child
#   still carries the parent's commits that are not in the integration branch (the
#   parent was squashed): run the manual rebase --onto and push leasing that SHA.
#
# Exit codes:
#   0  synced (see the line)
#   1  FAILED <reason>   nothing was moved (fetch failed, local-only commits, dirty tree…)
#   2  invalid usage

set -euo pipefail

readonly EXIT_SYNCED=0
readonly EXIT_FAILED=1
readonly EXIT_USAGE=2
readonly COMMIT_PATTERN='^[0-9a-f]{7,40}$'
readonly RUN_ID_PATTERN='^[A-Za-z0-9._-]+$'
readonly ZERO_OID='0000000000000000000000000000000000000000'

child_branch=""
integration_branch=""
old_parent_tip=""
remote="origin"
run_id=""

print_usage() {
  sed -n '2,28p' "$0" | sed 's/^# \{0,1\}//'
}

fail_usage() {
  echo "sync-child-after-stack-merge: $1" >&2
  print_usage >&2
  exit "$EXIT_USAGE"
}

fail() {
  echo "FAILED $1"
  exit "$EXIT_FAILED"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --child-branch) [[ $# -ge 2 ]] || fail_usage "--child-branch needs a value"; child_branch="$2"; shift 2 ;;
    --integration-branch) [[ $# -ge 2 ]] || fail_usage "--integration-branch needs a value"; integration_branch="$2"; shift 2 ;;
    --old-parent-tip) [[ $# -ge 2 ]] || fail_usage "--old-parent-tip needs a value"; old_parent_tip="$2"; shift 2 ;;
    --remote) [[ $# -ge 2 ]] || fail_usage "--remote needs a value"; remote="$2"; shift 2 ;;
    --run-id) [[ $# -ge 2 ]] || fail_usage "--run-id needs a value"; run_id="$2"; shift 2 ;;
    -h|--help) print_usage; exit 0 ;;
    *) fail_usage "unknown option: $1" ;;
  esac
done

for branch in "$child_branch" "$integration_branch"; do
  [[ -n "$branch" ]] && git check-ref-format --branch "$branch" >/dev/null 2>&1 \
    || fail_usage "--child-branch and --integration-branch must be valid branch names"
done
[[ "$old_parent_tip" =~ $COMMIT_PATTERN ]] || fail_usage "--old-parent-tip must be a commit SHA"
git check-ref-format "refs/remotes/$remote/x" >/dev/null 2>&1 || fail_usage "--remote must be a remote name"
[[ -z "$run_id" ]] && run_id="$(date +%Y%m%d%H%M%S)"
[[ "$run_id" =~ $RUN_ID_PATTERN ]] || fail_usage "--run-id may only have letters, digits, dots, dashes and underscores"

git rev-parse --git-dir >/dev/null 2>&1 || fail "not inside a git repository"
# Explicit refspecs: a --single-branch clone (or any custom fetch mapping) would not
# update both remote-tracking refs from plain branch names.
git fetch --quiet "$remote" \
  "+refs/heads/$integration_branch:refs/remotes/$remote/$integration_branch" \
  "+refs/heads/$child_branch:refs/remotes/$remote/$child_branch" 2>/dev/null \
  || fail "git fetch $remote $integration_branch $child_branch failed"
remote_child="$(git rev-parse --verify --quiet "refs/remotes/$remote/$child_branch^{commit}")" \
  || fail "$remote/$child_branch does not exist"
remote_integration="$(git rev-parse --verify --quiet "refs/remotes/$remote/$integration_branch^{commit}")" \
  || fail "$remote/$integration_branch does not exist"
old_parent_tip="$(git rev-parse --verify --quiet "$old_parent_tip^{commit}")" \
  || fail "the old parent tip is not a known commit (fetch it first)"

# The child still carries the parent's commits when the old parent tip is in its
# history but not in the integration branch (a squash merge left them out).
rebase=not-needed
if git merge-base --is-ancestor "$old_parent_tip" "$remote_child" \
  && ! git merge-base --is-ancestor "$old_parent_tip" "$remote_integration"; then
  rebase=needed
fi

report() {
  local sync="$1" backup="${2:-}"
  echo "$sync rebase=$rebase lease=$remote_child${backup:+ backup=$backup}"
  exit "$EXIT_SYNCED"
}

local_ref="refs/heads/$child_branch"
local_child="$(git rev-parse --verify --quiet "$local_ref^{commit}" || true)"
[[ -z "$local_child" ]] && report REMOTE_ONLY
[[ "$local_child" == "$remote_child" ]] && report UP_TO_DATE

# Worktree that has the child checked out, if any (the current one or another).
current_branch="$(git symbolic-ref --quiet HEAD 2>/dev/null || true)"
checked_out_elsewhere=false
while IFS= read -r line; do
  [[ "$line" == "branch $local_ref" ]] && checked_out_elsewhere=true
done < <(git worktree list --porcelain)
[[ "$current_branch" == "$local_ref" ]] && checked_out_elsewhere=false
if [[ "$checked_out_elsewhere" == true ]]; then
  fail "$child_branch is checked out in another worktree; sync it there"
fi

# Moves the local child to the remote one: reset --keep when it is checked out here
# (it refuses to drop local changes), update-ref with the expected old value otherwise.
move_local_child() {
  if [[ "$current_branch" == "$local_ref" ]]; then
    git reset --quiet --keep "$remote_child" 2>/dev/null \
      || fail "git reset --keep $remote/$child_branch refused: the working tree has changes it would lose"
  else
    git update-ref "$local_ref" "$remote_child" "$local_child" \
      || fail "could not move $child_branch (it changed while syncing)"
  fi
}

if git merge-base --is-ancestor "$local_child" "$remote_child"; then
  move_local_child
  report FAST_FORWARDED
fi

# Rewritten by GitHub: only the child's own commits (after the old parent tip) must be
# present in the remote child, as the same commit or an equivalent patch. `git cherry`
# skips merge commits, so a local-only merge (with conflict resolutions or other changes)
# is refused on its own: its changes cannot be proven to be in the remote child.
local_merges="$(git rev-list --count --merges "$local_child" "^$remote_child" "^$old_parent_tip")"
if [[ "$local_merges" -gt 0 ]]; then
  fail "$child_branch has $local_merges merge commit(s) that $remote/$child_branch does not have; integrate them by hand"
fi
local_only="$(git cherry "$remote_child" "$local_child" "$old_parent_tip" 2>/dev/null | grep -c '^+' || true)"
if [[ "$local_only" -gt 0 ]]; then
  fail "$child_branch has $local_only commit(s) that $remote/$child_branch does not have; integrate them by hand"
fi

backup_ref="refs/heads/backup/stacked-pr/$run_id/$child_branch-${local_child:0:8}"
git update-ref "$backup_ref" "$local_child" "$ZERO_OID" 2>/dev/null \
  || fail "could not create the backup $backup_ref (does it already exist?)"
move_local_child
report SYNCED "$backup_ref"
