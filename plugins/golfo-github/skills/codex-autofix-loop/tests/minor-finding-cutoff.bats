#!/usr/bin/env bats

# The helper only reads GitHub through `gh api`; a fake `gh` on PATH answers each
# endpoint from a fixture file, so every test builds the review it wants to decide.

setup() {
  repository_root="$(cd "$BATS_TEST_DIRNAME/../../../../.." && pwd)"
  helper="$repository_root/plugins/golfo-github/skills/codex-autofix-loop/scripts/minor-finding-cutoff.sh"
  test_root="$(mktemp -d)"
  fake_bin="$test_root/bin"
  export FAKE_GH_DIR="$test_root/gh"
  mkdir -p "$fake_bin" "$FAKE_GH_DIR"
  cat > "$fake_bin/gh" <<'FAKE_GH'
#!/usr/bin/env bash
case "$*" in
  *"/reviews"*) kind=reviews ;;
  *"pulls/"*"/comments"*) kind=inline ;;
  *"issues/"*"/comments"*) kind=general ;;
  *) echo "fake gh: unexpected call: $*" >&2; exit 64 ;;
esac
[[ -f "$FAKE_GH_DIR/$kind.fail" ]] && exit 1
cat "$FAKE_GH_DIR/$kind" 2>/dev/null || echo '[]'
FAKE_GH
  chmod +x "$fake_bin/gh"
  export PATH="$fake_bin:$PATH"
  bot='chatgpt-codex-connector[bot]'
  head_sha='abc1234def5678abc1234def5678abc1234def56'
}

teardown() {
  rm -rf "$test_root"
}

# Codex review receipt for one commit, as the review body.
write_review() {
  local review_id="$1" sha="$2"
  printf '[{"id":%s,"user":{"login":"%s"},"body":"<!-- codex-review-receipt:v1 -->\\n**Reviewed commit:** `%s`"}]\n' \
    "$review_id" "$bot" "${sha:0:10}" > "$FAKE_GH_DIR/reviews"
}

# Inline finding with a severity badge (or none) that opens a thread of one review.
finding() {
  local comment_id="$1" review_id="$2" level="$3" reply_to="${4:-null}"
  local badge=""
  [[ -n "$level" ]] && badge="**<sub><sub>![$level Badge](https://img.shields.io/badge/$level-yellow?style=flat)</sub></sub>  "
  printf '{"id":%s,"user":{"login":"%s"},"pull_request_review_id":%s,"in_reply_to_id":%s,"body":"%sTitle"}' \
    "$comment_id" "$bot" "$review_id" "$reply_to" "$badge"
}

# Codex summary comment with its codex-review-state:v1 marker.
write_state() {
  local sha="$1" status="$2" security_findings="${3:-null}"
  printf '[{"id":1,"user":{"login":"%s"},"body":"<!-- codex-pull-request-review-summary -->\\n<!-- codex-review-state:v1 {\\"code_review\\":{\\"commit_sha\\":\\"%s\\",\\"status\\":\\"%s\\"},\\"security_review\\":{\\"has_any_findings\\":%s}} -->"}]\n' \
    "$bot" "$sha" "$status" "$security_findings" > "$FAKE_GH_DIR/general"
}

run_helper() {
  run bash "$helper" --repo acme/widgets --pr 42 "$@"
}

@test "a single P2 finding is the last round" {
  write_state "$head_sha" completed
  write_review 10 "$head_sha"
  printf '[%s]\n' "$(finding 100 10 P2)" > "$FAKE_GH_DIR/inline"
  run_helper --sha "$head_sha"
  [ "$status" -eq 0 ]
  [ "$output" = "APPLIES 100 P2 $head_sha" ]
}

@test "a single P3 finding is the last round" {
  write_state "$head_sha" completed
  write_review 10 "$head_sha"
  printf '[%s]\n' "$(finding 100 10 P3)" > "$FAKE_GH_DIR/inline"
  run_helper --sha "$head_sha"
  [ "$status" -eq 0 ]
  [[ "$output" == "APPLIES 100 P3 "* ]]
}

@test "two P2 findings keep the normal flow" {
  write_state "$head_sha" completed
  write_review 10 "$head_sha"
  printf '[%s,%s]\n' "$(finding 100 10 P2)" "$(finding 101 10 P2)" > "$FAKE_GH_DIR/inline"
  run_helper --sha "$head_sha"
  [ "$status" -eq 1 ]
  [ "$output" = "NOT_APPLIES la review trajo 2 hallazgos" ]
}

@test "a single P1 finding keeps the normal flow" {
  write_state "$head_sha" completed
  write_review 10 "$head_sha"
  printf '[%s]\n' "$(finding 100 10 P1)" > "$FAKE_GH_DIR/inline"
  run_helper --sha "$head_sha"
  [ "$status" -eq 1 ]
  [ "$output" = "NOT_APPLIES el único hallazgo es P1" ]
}

@test "a finding without a badge keeps the normal flow" {
  write_state "$head_sha" completed
  write_review 10 "$head_sha"
  printf '[%s]\n' "$(finding 100 10 "")" > "$FAKE_GH_DIR/inline"
  run_helper --sha "$head_sha"
  [ "$status" -eq 1 ]
  [[ "$output" == "NOT_APPLIES el hallazgo 100 no tiene badge"* ]]
}

@test "replies and comments of other reviews are not counted" {
  write_state "$head_sha" completed
  write_review 10 "$head_sha"
  printf '[%s,%s,%s]\n' "$(finding 100 10 P2)" "$(finding 101 10 P1 100)" "$(finding 102 9 P0)" > "$FAKE_GH_DIR/inline"
  run_helper --sha "$head_sha"
  [ "$status" -eq 0 ]
  [ "$output" = "APPLIES 100 P2 $head_sha" ]
}

@test "a finding in the review body keeps the normal flow" {
  write_state "$head_sha" completed
  printf '[{"id":10,"user":{"login":"%s"},"submitted_at":"2026-01-01T00:00:00Z","body":"**Reviewed commit:** `%s`\\n**<sub><sub>![P1 Badge](https://img.shields.io/badge/P1-orange?style=flat)</sub></sub>  Body finding**"}]\n' \
    "$bot" "${head_sha:0:10}" > "$FAKE_GH_DIR/reviews"
  printf '[%s]\n' "$(finding 100 10 P2)" > "$FAKE_GH_DIR/inline"
  run_helper --sha "$head_sha"
  [ "$status" -eq 1 ]
  [ "$output" = "NOT_APPLIES el body de la review trae hallazgos" ]
}

@test "a finding in a general comment after the review keeps the normal flow" {
  printf '[{"id":10,"user":{"login":"%s"},"submitted_at":"2026-01-01T00:00:00Z","body":"**Reviewed commit:** `%s`"}]\n' \
    "$bot" "${head_sha:0:10}" > "$FAKE_GH_DIR/reviews"
  printf '[{"id":7,"user":{"login":"%s"},"created_at":"2025-12-31T00:00:00Z","body":"![P1 Badge](x) old round"},{"id":8,"user":{"login":"%s"},"created_at":"2026-01-01T00:00:05Z","body":"![P1 Badge](x) General finding"}]\n' \
    "$bot" "$bot" > "$FAKE_GH_DIR/general"
  printf '[%s]\n' "$(finding 100 10 P2)" > "$FAKE_GH_DIR/inline"
  run_helper --sha "$head_sha"
  [ "$status" -eq 1 ]
  [ "$output" = "NOT_APPLIES hay hallazgos en comentarios generales (8)" ]
}

@test "a general finding of an earlier round does not block the cutoff" {
  printf '[{"id":10,"user":{"login":"%s"},"submitted_at":"2026-01-01T00:00:00Z","body":"**Reviewed commit:** `%s`"}]\n' \
    "$bot" "${head_sha:0:10}" > "$FAKE_GH_DIR/reviews"
  printf '[{"id":7,"user":{"login":"%s"},"created_at":"2025-12-31T00:00:00Z","body":"![P1 Badge](x) old round"}]\n' \
    "$bot" > "$FAKE_GH_DIR/general"
  printf '[%s]\n' "$(finding 100 10 P2)" > "$FAKE_GH_DIR/inline"
  run_helper --sha "$head_sha"
  [ "$status" -eq 0 ]
  [ "$output" = "APPLIES 100 P2 $head_sha" ]
}

@test "pages of every endpoint are joined before counting" {
  write_state "$head_sha" completed
  write_review 10 "$head_sha"
  printf '[%s]\n[%s]\n' "$(finding 100 10 P2)" "$(finding 101 10 P3)" > "$FAKE_GH_DIR/inline"
  run_helper --sha "$head_sha"
  [ "$status" -eq 1 ]
  [ "$output" = "NOT_APPLIES la review trajo 2 hallazgos" ]
}

@test "a running review cannot be decided" {
  write_state "$head_sha" running
  write_review 10 "$head_sha"
  printf '[%s]\n' "$(finding 100 10 P2)" > "$FAKE_GH_DIR/inline"
  run_helper --sha "$head_sha"
  [ "$status" -eq 3 ]
  [ "$output" = "UNKNOWN la review de Codex no terminó (running)" ]
}

@test "a summary state of another commit cannot be decided" {
  write_state "fff0000fff0000fff0000fff0000fff0000fff00" completed
  write_review 10 "$head_sha"
  printf '[%s]\n' "$(finding 100 10 P2)" > "$FAKE_GH_DIR/inline"
  run_helper --sha "$head_sha"
  [ "$status" -eq 3 ]
  [[ "$output" == "UNKNOWN el estado de Codex es de otro commit"* ]]
}

@test "security review findings keep the normal flow" {
  write_state "$head_sha" completed true
  write_review 10 "$head_sha"
  printf '[%s]\n' "$(finding 100 10 P2)" > "$FAKE_GH_DIR/inline"
  run_helper --sha "$head_sha"
  [ "$status" -eq 1 ]
  [ "$output" = "NOT_APPLIES la security review trajo hallazgos" ]
}

@test "without --sha it adopts the last completed review" {
  write_state "$head_sha" completed
  write_review 10 "$head_sha"
  printf '[%s]\n' "$(finding 100 10 P2)" > "$FAKE_GH_DIR/inline"
  run_helper
  [ "$status" -eq 0 ]
  [ "$output" = "APPLIES 100 P2 $head_sha" ]
}

@test "without --sha nor a completed review it cannot be decided" {
  write_state "$head_sha" running
  run_helper
  [ "$status" -eq 3 ]
  [[ "$output" == "UNKNOWN sin commit revisado"* ]]
}

@test "the old format without summary state decides from the receipt" {
  write_review 10 "$head_sha"
  printf '[%s]\n' "$(finding 100 10 P2)" > "$FAKE_GH_DIR/inline"
  run_helper --sha "${head_sha:0:7}"
  [ "$status" -eq 0 ]
  [ "$output" = "APPLIES 100 P2 ${head_sha:0:7}" ]
}

@test "no review of the commit cannot be decided" {
  write_state "$head_sha" completed
  run_helper --sha "$head_sha"
  [ "$status" -eq 3 ]
  [[ "$output" == "UNKNOWN no hay review de Codex"* ]]
}

@test "a GitHub failure cannot be decided" {
  touch "$FAKE_GH_DIR/inline.fail"
  run_helper --sha "$head_sha"
  [ "$status" -eq 3 ]
  [ "$output" = "UNKNOWN no se pudo leer pulls/42/comments del PR #42" ]
}

@test "invalid arguments exit with usage" {
  run bash "$helper" --repo acme/widgets --pr 42 --sha 'not-a-sha'
  [ "$status" -eq 2 ]
  run bash "$helper" --repo 'acme widgets' --pr 42
  [ "$status" -eq 2 ]
  run bash "$helper" --repo acme/widgets --pr 0
  [ "$status" -eq 2 ]
}
