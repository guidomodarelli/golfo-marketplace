#!/usr/bin/env bats

bats_require_minimum_version 1.13.0

load 'test_helper/eval-runner'

setup() {
    unset GOLFO_MARKETPLACE_EVAL_MODEL
    unset CLAUDE_RESPONSE_FILE
    setup_eval_runner_fixture
}

write_mixed_action_config() {
    local config_file="${SKILL_DIR}/evals/eval-config.json"

    cat > "$config_file" <<JSON
{
  "skill": "${SKILL_NAME}",
  "test_cases": [
    {
      "id": "mixed-actions",
      "input": "Describe next steps",
      "assertions": [
        {
          "type": "not_contains_any",
          "values": [
            "[0-9][0-9]*\\\\..*\\\\[AUTO\\\\].*\\\\[MANUAL\\\\]",
            "[0-9][0-9]*\\\\..*\\\\[MANUAL\\\\].*\\\\[AUTO\\\\]",
            "- .*\\\\[AUTO\\\\].*\\\\[MANUAL\\\\]",
            "- .*\\\\[MANUAL\\\\].*\\\\[AUTO\\\\]",
            "[0-9][0-9]*\\\\..*automátic.*manual",
            "[0-9][0-9]*\\\\..*manual.*automátic",
            "- .*automátic.*manual",
            "- .*manual.*automátic",
            "\\\\[AUTO\\\\].*permis",
            "\\\\[AUTO\\\\].*permission"
          ],
          "description": "Keeps action types separate within one step"
        }
      ]
    }
  ]
}
JSON
}

run_mixed_action_assertion() {
    local response="$1"
    local response_file="${TEST_ROOT}/response.txt"

    write_mixed_action_config
    printf '%s\n' "$response" > "$response_file"
    CLAUDE_RESPONSE_FILE="$response_file"
    run_eval_runner
}

write_dash_prefixed_config() {
    local config_file="${SKILL_DIR}/evals/eval-config.json"

    cat > "$config_file" <<JSON
{
  "skill": "${SKILL_NAME}",
  "test_cases": [
    {
      "id": "dash-prefixed-values",
      "input": "Describe the merge command",
      "assertions": [
        { "type": "contains", "value": "--match-head-commit", "description": "Contains a flag" },
        { "type": "contains_any", "values": ["--rebase", "--squash"], "description": "Contains one of the flags" },
        { "type": "regex", "pattern": "--delete-branch( |$)", "description": "Matches a flag pattern" }
      ]
    }
  ]
}
JSON
}

run_dash_prefixed_assertions() {
    local response="$1"
    local response_file="${TEST_ROOT}/response.txt"

    write_dash_prefixed_config
    printf '%s\n' "$response" > "$response_file"
    CLAUDE_RESPONSE_FILE="$response_file"
    run_eval_runner
}

write_accented_config() {
    cat > "${SKILL_DIR}/evals/eval-config.json" <<JSON
{
  "skill": "${SKILL_NAME}",
  "test_cases": [
    {
      "id": "accented-values",
      "input": "Explain where the examples live",
      "assertions": [
        { "type": "regex", "pattern": "<component-name>.*documentaci[oó]n", "description": "A bracket with an accented letter" },
        { "type": "contains", "value": "migración nueva", "description": "Folds an accented capital letter" },
        { "type": "not_contains_any", "values": ["edité la migración"], "description": "Folds an accented capital letter too" }
      ]
    }
  ]
}
JSON
}

@test "grades accented Spanish text the same under the C locale" {
    write_accented_config
    printf '%s\n' '`<component-name>` aparece solo en la documentación. Hace falta una MIGRACIÓN NUEVA.' > "${TEST_ROOT}/response.txt"
    CLAUDE_RESPONSE_FILE="${TEST_ROOT}/response.txt"
    LC_ALL=C run_eval_runner

    [ "$status" -eq 0 ]
    run jq -e 'select(.event == "summary" and .passed == 1 and .failed == 0)' <<< "$output"
    [ "$status" -eq 0 ]

    printf '%s\n' 'EDITÉ LA MIGRACIÓN aplicada y agregué la migración nueva; ver `<component-name>` en la documentación.' > "${TEST_ROOT}/response.txt"
    LC_ALL=C run_eval_runner

    [ "$status" -eq 1 ]
}

write_emoji_config() {
    cat > "${SKILL_DIR}/evals/eval-config.json" <<JSON
{
  "skill": "${SKILL_NAME}",
  "test_cases": [
    {
      "id": "emoji-values",
      "input": "Decorate the environment menu",
      "assertions": [
        { "type": "regex", "pattern": "🚨", "description": "An emoji outside the BMP in a regex" },
        { "type": "contains", "value": "🇦🇷 Argentina", "description": "A flag in a contains value" },
        { "type": "regex", "pattern": "producci[oó]n", "description": "An accented bracket still works next to them" }
      ]
    }
  ]
}
JSON
}

@test "matches emojis outside the BMP, which Git Bash's grep misses in a UTF-8 locale" {
    write_emoji_config
    printf '%s\n' '🇦🇷 Argentina · 🧪 test · 🚨 producción' > "${TEST_ROOT}/response.txt"
    CLAUDE_RESPONSE_FILE="${TEST_ROOT}/response.txt"
    run_eval_runner

    [ "$status" -eq 0 ]
    run jq -e 'select(.event == "summary" and .passed == 1 and .failed == 0)' <<< "$output"
    [ "$status" -eq 0 ]

    printf '%s\n' '🇦🇷 Argentina · 🧪 test · producción' > "${TEST_ROOT}/response.txt"
    run_eval_runner

    [ "$status" -eq 1 ]
}

@test "keeps Unicode semantics in a pattern that mixes an emoji and accented text where grep matches emojis" {
    # Git Bash on Windows cannot match an emoji in a UTF-8 locale: there the runner falls back to bytes on purpose.
    printf '%s\n' '🚨' | LC_ALL=C.UTF-8 grep -q '🚨' 2>/dev/null || skip "grep does not match emojis in a UTF-8 locale here"
    cat > "${SKILL_DIR}/evals/eval-config.json" <<JSON
{
  "skill": "${SKILL_NAME}",
  "test_cases": [
    {
      "id": "emoji-and-accents",
      "input": "Decorate the environment menu",
      "assertions": [
        { "type": "regex", "pattern": "🚨 producci[oó]n", "description": "An emoji next to an accented bracket" },
        { "type": "not_contains_any", "values": ["🧪 PRODUCCIÓN"], "description": "Case folding of accented letters next to an emoji" }
      ]
    }
  ]
}
JSON
    printf '%s\n' '🚨 producción' > "${TEST_ROOT}/response.txt"
    CLAUDE_RESPONSE_FILE="${TEST_ROOT}/response.txt"
    run_eval_runner
    [ "$status" -eq 0 ]

    printf '%s\n' '🚨 producción · 🧪 producción' > "${TEST_ROOT}/response.txt"
    run_eval_runner
    [ "$status" -eq 1 ]
}

@test "matches contains, contains_any and regex values that start with dashes" {
    run_dash_prefixed_assertions 'gh pr merge 42 --squash --delete-branch --match-head-commit abc1234'

    [ "$status" -eq 0 ]
    run jq -e 'select(.event == "summary" and .passed == 1 and .failed == 0)' <<< "$output"
    [ "$status" -eq 0 ]
}

@test "still fails dash-prefixed values that are absent from the response" {
    run_dash_prefixed_assertions 'gh pr merge 42 --merge'

    [ "$status" -eq 1 ]
    run jq -e 'select(.event == "summary" and .passed == 0 and .failed == 1)' <<< "$output"
    [ "$status" -eq 0 ]
}

@test "rejects manual continuation after automatic step" {
    run_mixed_action_assertion $'1. [AUTO] Validate generated files.\n   [MANUAL] Decide project permissions.'

    [ "$status" -eq 1 ]
    run jq -e 'select(.event == "summary" and .passed == 0 and .failed == 1)' <<< "$output"
    [ "$status" -eq 0 ]
}

@test "rejects automatic continuation after manual step" {
    run_mixed_action_assertion $'1. [MANUAL] Decide project permissions.\n   [AUTO] Validate generated files.'

    [ "$status" -eq 1 ]
    run jq -e 'select(.event == "summary" and .passed == 0 and .failed == 1)' <<< "$output"
    [ "$status" -eq 0 ]
}

@test "rejects manual continuation after blank line" {
    run_mixed_action_assertion $'1. [AUTO] Validate generated files.\n\n   [MANUAL] Decide project permissions.'

    [ "$status" -eq 1 ]
    run jq -e 'select(.event == "summary" and .passed == 0 and .failed == 1)' <<< "$output"
    [ "$status" -eq 0 ]
}

@test "rejects automatic continuation after blank line" {
    run_mixed_action_assertion $'1. [MANUAL] Decide project permissions.\n\n   [AUTO] Validate generated files.'

    [ "$status" -eq 1 ]
    run jq -e 'select(.event == "summary" and .passed == 0 and .failed == 1)' <<< "$output"
    [ "$status" -eq 0 ]
}

@test "accepts commentary paragraph after the last step" {
    run_mixed_action_assertion $'1. [AUTO] Validate generated files.\n2. [MANUAL] Decide project permissions.\n\nThe [AUTO] step only validates; the [MANUAL] step needs a project decision.'

    [ "$status" -eq 0 ]
    run jq -e 'select(.event == "summary" and .passed == 1 and .failed == 0)' <<< "$output"
    [ "$status" -eq 0 ]
}

@test "rejects indented continuation of the last step after a blank line" {
    run_mixed_action_assertion $'1. [MANUAL] Decide project permissions.\n2. [AUTO] Validate generated files.\n\n   [MANUAL] Decide project scope.'

    [ "$status" -eq 1 ]
    run jq -e 'select(.event == "summary" and .passed == 0 and .failed == 1)' <<< "$output"
    [ "$status" -eq 0 ]
}

@test "accepts separate numbered steps" {
    run_mixed_action_assertion $'1. [AUTO] Validate generated files.\n2. [MANUAL] Decide project permissions.'

    [ "$status" -eq 0 ]
    run jq -e 'select(.event == "summary" and .passed == 1 and .failed == 0)' <<< "$output"
    [ "$status" -eq 0 ]
}

@test "rejects both action types on one step line" {
    run_mixed_action_assertion '1. [AUTO] Validate files and [MANUAL] decide permissions.'

    [ "$status" -eq 1 ]
    run jq -e 'select(.event == "summary" and .passed == 0 and .failed == 1)' <<< "$output"
    [ "$status" -eq 0 ]
}

@test "preserves textual automatic and manual action detection" {
    run_mixed_action_assertion $'1. Validación automática de archivos.\n   Completar manualmente permisos del proyecto.'

    [ "$status" -eq 1 ]
    run jq -e 'select(.event == "summary" and .passed == 0 and .failed == 1)' <<< "$output"
    [ "$status" -eq 0 ]
}

write_wrapped_phrase_config() {
    local config_file="${SKILL_DIR}/evals/eval-config.json"

    cat > "$config_file" <<JSON
{
  "skill": "${SKILL_NAME}",
  "test_cases": [
    {
      "id": "wrapped-phrases",
      "input": "Explain what to keep",
      "assertions": [
        { "type": "contains_any", "values": ["conservar.*diagramas"], "description": "Phrase split across a wrapped paragraph" },
        { "type": "regex", "pattern": "no.*parent.history", "description": "Pattern split across a wrapped list item" }
      ]
    }
  ]
}
JSON
}

run_wrapped_phrase_assertions() {
    local response="$1"
    local response_file="${TEST_ROOT}/response.txt"

    write_wrapped_phrase_config
    printf '%s\n' "$response" > "$response_file"
    CLAUDE_RESPONSE_FILE="$response_file"
    run_eval_runner
}

@test "matches positive assertions split across the lines of one paragraph or list item" {
    run_wrapped_phrase_assertions $'Hay que conservar los\ndiagramas originales.\n\n- No hace falta tocar\n  parent.history en ningún caso.'

    [ "$status" -eq 0 ]
    run jq -e 'select(.event == "summary" and .passed == 1 and .failed == 0)' <<< "$output"
    [ "$status" -eq 0 ]
}

@test "does not join separate paragraphs to satisfy a positive assertion" {
    run_wrapped_phrase_assertions $'Hay que conservar.\n\nLos diagramas cambian.\n\nNo.\n\nparent.history'

    [ "$status" -eq 1 ]
    run jq -e 'select(.event == "summary" and .passed == 0 and .failed == 1)' <<< "$output"
    [ "$status" -eq 0 ]
}

run_repeated_contract() {
    local response_file="${TEST_ROOT}/response.txt"
    printf 'ok\n' > "$response_file"
    CLAUDE_RESPONSE_FILE="$response_file"
    run_eval_runner "$@"
}

@test "--repeat passes a case only when every run passes" {
    run_repeated_contract --repeat 3

    [ "$status" -eq 0 ]
    run jq -e 'select(.event == "summary" and .passed == 1 and .failed == 0 and .flaky == 0 and .runs == 3)' <<< "$output"
    [ "$status" -eq 0 ]
    [ "$(cat "${TEST_ROOT}/response.txt.calls")" -eq 3 ]
}

@test "--repeat reports a case that passes some runs as flaky and fails the suite" {
    printf 'ok\n' > "${TEST_ROOT}/response.txt.1"
    printf 'nothing useful\n' > "${TEST_ROOT}/response.txt.2"

    run_repeated_contract --repeat 2

    [ "$status" -eq 1 ]
    local report="$output"
    run jq -e 'select(.event == "case" and .status == "flaky" and .runs == 2 and .passes == 1)' <<< "$report"
    [ "$status" -eq 0 ]
    run jq -e 'select(.event == "summary" and .passed == 0 and .failed == 1 and .flaky == 1)' <<< "$report"
    [ "$status" -eq 0 ]
}

@test "--repeat rejects a value that is not a positive integer" {
    run_repeated_contract --repeat 0

    [ "$status" -eq 2 ]
    [[ "$stderr" == *"--repeat needs a positive integer"* ]]
}

@test "--repeat keeps the failing run's assertions and response for a flaky case" {
    printf 'nothing useful\n' > "${TEST_ROOT}/response.txt.1"
    printf 'ok\n' > "${TEST_ROOT}/response.txt.2"

    run_repeated_contract --repeat 2

    [ "$status" -eq 1 ]
    local report="$output" case_line
    case_line=$(jq -c 'select(.event == "case")' <<< "$report")
    run jq -e '.status == "flaky" and (.failed_assertions | length) > 0 and (.run_results | length) == 2 and .run_results[0].status == "failed" and .run_results[1].status == "passed"' <<< "$case_line"
    [ "$status" -eq 0 ]
    local failing_artifact passing_artifact
    failing_artifact=$(jq -r '.artifacts.with_skill' <<< "$case_line")
    passing_artifact=$(jq -r '.run_results[1].artifacts.with_skill' <<< "$case_line")
    [ "$failing_artifact" != "$passing_artifact" ]
    grep -q 'nothing useful' "$failing_artifact"
    grep -qx 'ok' "$passing_artifact"
}

@test "--repeat still reports a case whose worker died before writing the first run's result" {
    CLAUDE_KILL_CASE_ON_CALL=1 run_repeated_contract --repeat 2
    unset CLAUDE_KILL_CASE_ON_CALL

    [ "$status" -eq 1 ]
    local report="$output" case_line
    case_line=$(jq -c 'select(.event == "case")' <<< "$report")
    [ -n "$case_line" ]
    run jq -e '.status == "flaky" and .id == "contract" and .failed_assertions[0].type == "infrastructure" and .run_results[0].status == "failed" and .run_results[1].status == "passed"' <<< "$case_line"
    [ "$status" -eq 0 ]
}
