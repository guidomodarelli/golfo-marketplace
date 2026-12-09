#!/usr/bin/env bats

# The helper only reads GitHub through `gh api`; a fake `gh` on PATH answers like the real one
# (JSON on stdout for success; message and HTTP status on stderr for failures).

bats_require_minimum_version 1.5.0

setup() {
  repository_root="$(cd "$BATS_TEST_DIRNAME/../../../../.." && pwd)"
  helper="$repository_root/plugins/golfo-github/skills/codex-autofix-loop/scripts/branch-rules.sh"
  test_root="$(mktemp -d)"
  fake_bin="$test_root/bin"
  mkdir -p "$fake_bin"
  cat > "$fake_bin/gh" <<'FAKE_GH'
#!/usr/bin/env bash
echo "$*" > "$FAKE_GH_CALL_FILE"
if [[ -n "${FAKE_GH_STDERR:-}" ]]; then
  echo "$FAKE_GH_STDERR" >&2
  exit 1
fi
echo "$FAKE_GH_STDOUT"
FAKE_GH
  chmod +x "$fake_bin/gh"
  export PATH="$fake_bin:$PATH"
  export FAKE_GH_CALL_FILE="$test_root/call"
  unset FAKE_GH_STDERR FAKE_GH_STDOUT
}

teardown() {
  rm -rf "$test_root"
}

@test "prints the rules JSON on success and queries the base branch" {
  export FAKE_GH_STDOUT='[{"type":"required_linear_history"}]'
  run "$helper" --repo owner/repo --base main
  [ "$status" -eq 0 ]
  [ "$output" = '[{"type":"required_linear_history"}]' ]
  [ "$(cat "$FAKE_GH_CALL_FILE")" = "api repos/owner/repo/rules/branches/main" ]
}

@test "prints an empty array on the upgrade-required 403" {
  export FAKE_GH_STDERR='gh: Upgrade to GitHub Pro or make this repository public to enable this feature. (HTTP 403)'
  run "$helper" --repo owner/repo --base main
  [ "$status" -eq 0 ]
  [ "$output" = '[]' ]
}

@test "fails with an actionable message on a permissions 403" {
  export FAKE_GH_STDERR='gh: Resource not accessible by personal access token (HTTP 403)'
  run --separate-stderr "$helper" --repo owner/repo --base main
  [ "$status" -eq 1 ]
  [ -z "$output" ]
  [[ "$stderr" == *"owner/repo"* ]]
  [[ "$stderr" == *"Resource not accessible"* ]]
}

@test "fails on 404 and on network errors without printing rules" {
  export FAKE_GH_STDERR='gh: Not Found (HTTP 404)'
  run --separate-stderr "$helper" --repo owner/repo --base main
  [ "$status" -eq 1 ]
  [ -z "$output" ]
  export FAKE_GH_STDERR='error connecting to api.github.com'
  run --separate-stderr "$helper" --repo owner/repo --base main
  [ "$status" -eq 1 ]
  [ -z "$output" ]
}

@test "rejects invalid usage" {
  run "$helper" --repo notarepo --base main
  [ "$status" -eq 2 ]
  run "$helper" --repo owner/repo
  [ "$status" -eq 2 ]
}

@test "--jq filters the rules on success" {
  export FAKE_GH_STDOUT='[{"type":"required_status_checks","parameters":{"required_status_checks":[{"context":"b"},{"context":"a"}]}}]'
  run --separate-stderr "$helper" --repo owner/repo --base main --jq '[.[] | select(.type == "required_status_checks") | .parameters.required_status_checks[].context] | unique'
  [ "$status" -eq 0 ]
  [ "$(jq -c . <<<"$output")" = '["a","b"]' ]
  [ "$(cat "$FAKE_GH_CALL_FILE")" = "api repos/owner/repo/rules/branches/main" ]
}

@test "--jq runs on the empty array of the upgrade-required 403" {
  export FAKE_GH_STDERR='gh: Upgrade to GitHub Pro or make this repository public to enable this feature. (HTTP 403)'
  run --separate-stderr "$helper" --repo owner/repo --base main --jq '{restricted: (length > 0), linear: any(.[]; .type == "required_linear_history")}'
  [ "$status" -eq 0 ]
  [ "$(jq -c . <<<"$output")" = '{"restricted":false,"linear":false}' ]
}

@test "--jq keeps exit 1 and prints nothing on a permissions 403, even when piped without pipefail" {
  export FAKE_GH_STDERR='gh: Resource not accessible by personal access token (HTTP 403)'
  run --separate-stderr "$helper" --repo owner/repo --base main --jq '[.[] | .type]'
  [ "$status" -eq 1 ]
  [ -z "$output" ]
  [[ "$stderr" == *"Resource not accessible"* ]]
}

@test "--jq keeps exit 1 and prints nothing on 404 and network errors" {
  export FAKE_GH_STDERR='gh: Not Found (HTTP 404)'
  run --separate-stderr "$helper" --repo owner/repo --base main --jq '.'
  [ "$status" -eq 1 ]
  [ -z "$output" ]
  export FAKE_GH_STDERR='error connecting to api.github.com'
  run --separate-stderr "$helper" --repo owner/repo --base main --jq '.'
  [ "$status" -eq 1 ]
  [ -z "$output" ]
}

@test "a failing --jq filter exits 1 with a message and no stdout" {
  export FAKE_GH_STDOUT='[]'
  run --separate-stderr "$helper" --repo owner/repo --base main --jq '.[ | bad'
  [ "$status" -eq 1 ]
  [ -z "$output" ]
  [[ "$stderr" == *"--jq filter failed"* ]]
}
