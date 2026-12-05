#!/usr/bin/env bats

# Real git repositories in a temporary directory: a bare "origin", a clone that plays
# the agent's checkout and a second clone that plays GitHub rewriting the branches.

setup() {
  repository_root="$(cd "$BATS_TEST_DIRNAME/../../../../.." && pwd)"
  helper="$repository_root/plugins/golfo-github/skills/stacked-pr/scripts/sync-child-after-stack-merge.sh"
  test_root="$(mktemp -d)"
  export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.com GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.com
  export GIT_CONFIG_NOSYSTEM=1 HOME="$test_root"
  git init --quiet --bare -b main "$test_root/origin.git"
  git clone --quiet "$test_root/origin.git" "$test_root/github" 2>/dev/null
  cd "$test_root/github"
  commit base
  git push --quiet origin main
  git switch --quiet -c feature/parent
  commit parent
  git push --quiet origin feature/parent
  old_parent_tip="$(git rev-parse HEAD)"
  git switch --quiet -c feature/child
  commit child
  git push --quiet origin feature/child
  git clone --quiet "$test_root/origin.git" "$test_root/local" 2>/dev/null
  git -C "$test_root/local" branch --quiet feature/child origin/feature/child
}

teardown() {
  cd /
  rm -rf "$test_root"
}

commit() {
  printf '%s\n' "$1" > "$1.txt"
  git add "$1.txt"
  git commit --quiet -m "$1"
}

# GitHub merges the parent with a merge commit and rebases the child onto main.
github_merges_and_rebases() {
  cd "$test_root/github"
  git switch --quiet main
  git merge --quiet --no-ff -m "merge parent" feature/parent
  git push --quiet origin main
  git switch --quiet feature/child
  git rebase --quiet main
  git push --quiet --force origin feature/child
}

# GitHub squashes the parent into main and leaves the child untouched.
github_squashes_parent() {
  cd "$test_root/github"
  git switch --quiet main
  git merge --quiet --squash feature/parent
  git commit --quiet -m "squash parent"
  git push --quiet origin main
}

run_helper() {
  cd "$test_root/local"
  run bash "$helper" --child-branch feature/child --integration-branch main --old-parent-tip "$old_parent_tip" --run-id test-run "$@"
}

@test "a child that GitHub rebased is aligned with a backup and needs no manual rebase" {
  github_merges_and_rebases
  old_local="$(git -C "$test_root/local" rev-parse feature/child)"
  run_helper
  [ "$status" -eq 0 ]
  remote_child="$(git -C "$test_root/local" rev-parse origin/feature/child)"
  [ "$output" = "SYNCED rebase=not-needed lease=$remote_child backup=refs/heads/backup/stacked-pr/test-run/feature/child-${old_local:0:8}" ]
  [ "$(git -C "$test_root/local" rev-parse feature/child)" = "$remote_child" ]
  [ "$(git -C "$test_root/local" rev-parse "refs/heads/backup/stacked-pr/test-run/feature/child-${old_local:0:8}")" = "$old_local" ]
}

@test "the checked-out child is aligned with reset --keep" {
  github_merges_and_rebases
  git -C "$test_root/local" switch --quiet feature/child
  run_helper
  [ "$status" -eq 0 ]
  [[ "$output" == SYNCED* ]]
  [ "$(git -C "$test_root/local" rev-parse HEAD)" = "$(git -C "$test_root/local" rev-parse origin/feature/child)" ]
}

@test "a squashed parent leaves the child needing the manual rebase" {
  github_squashes_parent
  run_helper
  [ "$status" -eq 0 ]
  [[ "$output" == "UP_TO_DATE rebase=needed lease="* ]]
}

@test "local commits that the remote lacks stop the sync without moving anything" {
  github_merges_and_rebases
  cd "$test_root/local"
  git switch --quiet feature/child
  commit local-only
  before="$(git rev-parse HEAD)"
  run_helper
  [ "$status" -eq 1 ]
  [[ "$output" == "FAILED feature/child has 1 commit(s) that origin/feature/child does not have"* ]]
  [ "$(git -C "$test_root/local" rev-parse HEAD)" = "$before" ]
  [ -z "$(git -C "$test_root/local" for-each-ref refs/heads/backup/)" ]
}

@test "a local-only merge commit stops the sync without moving anything" {
  github_merges_and_rebases
  cd "$test_root/local"
  git switch --quiet -c side "$old_parent_tip"
  commit side-change
  git switch --quiet feature/child
  git merge --quiet --no-ff -m "merge side" side
  before="$(git rev-parse HEAD)"
  run_helper
  [ "$status" -eq 1 ]
  [[ "$output" == "FAILED feature/child has 1 merge commit(s) that origin/feature/child does not have"* ]]
  [ "$(git -C "$test_root/local" rev-parse HEAD)" = "$before" ]
  [ -f "$test_root/local/side-change.txt" ]
}

@test "a single-branch clone still fetches the integration branch" {
  github_merges_and_rebases
  rm -rf "$test_root/local"
  git clone --quiet --single-branch -b feature/parent "$test_root/origin.git" "$test_root/local" 2>/dev/null
  git -C "$test_root/local" fetch --quiet origin "$old_parent_tip" 2>/dev/null || true
  run_helper
  [ "$status" -eq 0 ]
  [[ "$output" == "REMOTE_ONLY rebase=not-needed lease="* ]]
  git -C "$test_root/local" rev-parse --verify --quiet refs/remotes/origin/main >/dev/null
}

@test "a local branch behind the remote is fast-forwarded without a backup" {
  cd "$test_root/github"
  commit child-2
  git push --quiet origin feature/child
  run_helper
  [ "$status" -eq 0 ]
  [[ "$output" == "FAST_FORWARDED rebase=needed lease="* ]]
  [ -z "$(git -C "$test_root/local" for-each-ref refs/heads/backup/)" ]
}

@test "without a local branch there is nothing to sync" {
  git -C "$test_root/local" branch --quiet -D feature/child
  run_helper
  [ "$status" -eq 0 ]
  [[ "$output" == REMOTE_ONLY* ]]
}

@test "invalid arguments exit with 2" {
  cd "$test_root/local"
  run bash "$helper" --child-branch feature/child --integration-branch main --old-parent-tip not-a-sha
  [ "$status" -eq 2 ]
  run bash "$helper" --child-branch 'bad..name' --integration-branch main --old-parent-tip "$old_parent_tip"
  [ "$status" -eq 2 ]
}
