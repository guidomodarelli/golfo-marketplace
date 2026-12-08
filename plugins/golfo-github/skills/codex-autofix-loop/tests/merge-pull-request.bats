#!/usr/bin/env bats

# A fake `gh` on PATH logs every call and answers from fixture files, so each test
# decides how `gh pr merge`, merge-async and `gh pr view` behave.

setup() {
  repository_root="$(cd "$BATS_TEST_DIRNAME/../../../../.." && pwd)"
  helper="$repository_root/plugins/golfo-github/skills/codex-autofix-loop/scripts/merge-pull-request.sh"
  test_root="$(mktemp -d)"
  fake_bin="$test_root/bin"
  export FAKE_GH_DIR="$test_root/gh"
  mkdir -p "$fake_bin" "$FAKE_GH_DIR"
  cat > "$fake_bin/gh" <<'FAKE_GH'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$FAKE_GH_DIR/calls"
case "$*" in
  "pr merge "*)
    if [[ -f "$FAKE_GH_DIR/merge.error" ]]; then cat "$FAKE_GH_DIR/merge.error" >&2; exit 1; fi
    echo MERGED > "$FAKE_GH_DIR/state" ;;
  "api -X PUT "*"/merge-async"*)
    if [[ -f "$FAKE_GH_DIR/async.error" ]]; then cat "$FAKE_GH_DIR/async.error" >&2; exit 1; fi
    [[ -f "$FAKE_GH_DIR/async.keeps-open" ]] || echo MERGED > "$FAKE_GH_DIR/state"
    echo '{"status":"merged"}' ;;
  *"--json headRefOid"*) echo 'abc1234def5678abc1234def5678abc1234def56' ;;
  *"--json state"*) cat "$FAKE_GH_DIR/state" 2>/dev/null || echo OPEN ;;
  *"--json mergeCommit"*) echo 'fedcba9876543210fedcba9876543210fedcba98' ;;
  *) echo "fake gh: unexpected call: $*" >&2; exit 64 ;;
esac
FAKE_GH
  chmod +x "$fake_bin/gh"
  export PATH="$fake_bin:$PATH"
  export MERGE_PULL_REQUEST_POLL_ATTEMPTS=3
  export MERGE_PULL_REQUEST_POLL_SECONDS=0
  stack_error='GraphQL: Pull request #42 is part of a stack and must be merged using the asynchronous merge REST API (mergePullRequest)'
}

teardown() {
  rm -rf "$test_root"
}

run_helper() {
  run bash "$helper" --repo acme/widgets --pr 42 --method merge "$@"
}

@test "a pull request outside a stack merges with gh pr merge" {
  run_helper --delete-branch --match-head-commit abc1234
  [ "$status" -eq 0 ]
  [ "$output" = "MERGED gh fedcba9876543210fedcba9876543210fedcba98" ]
  grep -qx 'pr merge 42 --repo acme/widgets --merge --delete-branch --match-head-commit abc1234' "$FAKE_GH_DIR/calls"
  ! grep -q merge-async "$FAKE_GH_DIR/calls"
}

@test "a stack refusal falls back to merge-async with the head that passed CI" {
  printf '%s\n' "$stack_error" > "$FAKE_GH_DIR/merge.error"
  run_helper --delete-branch --match-head-commit abc1234
  [ "$status" -eq 0 ]
  [ "$output" = "MERGED stack fedcba9876543210fedcba9876543210fedcba98" ]
  grep -qx 'api -X PUT repos/acme/widgets/pulls/42/merge-async -f merge_method=merge -f merge_action=direct_merge -f sha=abc1234' "$FAKE_GH_DIR/calls"
}

@test "without --match-head-commit merge-async uses the current head" {
  printf '%s\n' "$stack_error" > "$FAKE_GH_DIR/merge.error"
  run_helper
  [ "$status" -eq 0 ]
  grep -q 'sha=abc1234def5678abc1234def5678abc1234def56$' "$FAKE_GH_DIR/calls"
}

@test "any other merge failure is reported without trying merge-async" {
  printf 'X Pull request #42 is not mergeable: the base branch policy prohibits the merge.\n' > "$FAKE_GH_DIR/merge.error"
  run_helper
  [ "$status" -eq 1 ]
  [ "$output" = "FAILED gh pr merge: X Pull request #42 is not mergeable: the base branch policy prohibits the merge." ]
  ! grep -q merge-async "$FAKE_GH_DIR/calls"
}

@test "a rejected merge-async is a failure" {
  printf '%s\n' "$stack_error" > "$FAKE_GH_DIR/merge.error"
  printf 'gh: Head branch was modified. Review and try the merge again. (HTTP 409)\n' > "$FAKE_GH_DIR/async.error"
  run_helper --match-head-commit abc1234
  [ "$status" -eq 1 ]
  [ "$output" = "FAILED merge-async: gh: Head branch was modified. Review and try the merge again. (HTTP 409)" ]
}

@test "merge-async that never lands is a failure, not a merge" {
  printf '%s\n' "$stack_error" > "$FAKE_GH_DIR/merge.error"
  touch "$FAKE_GH_DIR/async.keeps-open"
  run_helper --match-head-commit abc1234
  [ "$status" -eq 1 ]
  [ "$output" = "FAILED merge-async accepted, but pull request #42 still reads OPEN" ]
  [ "$(grep -c -- '--json state' "$FAKE_GH_DIR/calls")" -eq 3 ]
}

@test "the gh pr merge flag works as the method" {
  printf '%s\n' "$stack_error" > "$FAKE_GH_DIR/merge.error"
  run bash "$helper" --repo acme/widgets --pr 42 --squash --match-head-commit abc1234
  [ "$status" -eq 0 ]
  grep -qx 'pr merge 42 --repo acme/widgets --squash --match-head-commit abc1234' "$FAKE_GH_DIR/calls"
  grep -q 'merge_method=squash ' "$FAKE_GH_DIR/calls"
}

@test "invalid arguments exit with 2" {
  run bash "$helper" --repo acme/widgets --pr 42 --method fast-forward
  [ "$status" -eq 2 ]
  run bash "$helper" --repo acme --pr 42 --method merge
  [ "$status" -eq 2 ]
  run bash "$helper" --repo acme/widgets --pr 42 --method merge --match-head-commit not-a-sha
  [ "$status" -eq 2 ]
}
