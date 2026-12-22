#!/usr/bin/env bats

# The script only reads GitHub through `gh api`; a fake `gh` on PATH answers each endpoint from a
# JSON file and applies the real --jq filter, so the filters of the script are covered too.

bats_require_minimum_version 1.5.0

setup() {
  repository_root="$(cd "$BATS_TEST_DIRNAME/../../../../.." && pwd)"
  script="$repository_root/plugins/golfo-github/skills/codex-autofix-loop/scripts/check-commit-signatures.sh"
  export RESPONSES="$(mktemp -d)"
  fake_bin="$RESPONSES/bin"
  mkdir -p "$fake_bin"
  cat > "$fake_bin/gh" <<'FAKE_GH'
#!/usr/bin/env bash
[[ "$1" == "api" ]] || { echo "unexpected gh command: $*" >&2; exit 1; }
shift
filter=. endpoint=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --jq) filter="$2"; shift 2 ;;
    --paginate) shift ;;
    -*) echo "unexpected option: $1" >&2; exit 1 ;;
    *) endpoint="$1"; shift ;;
  esac
done
case "$endpoint" in
  */commits\?*) name=commits ;;
  */pulls/*) name=pull ;;
  */rules/branches/*) name=rules ;;
  */protection/required_signatures) name=classic ;;
  */branches/*) name=branch ;;
esac
echo "$endpoint" >> "$RESPONSES/calls"
if [[ -f "$RESPONSES/$name.error" ]]; then cat "$RESPONSES/$name.error" >&2; exit 1; fi
jq -r "$filter" "$RESPONSES/$name.json"
FAKE_GH
  chmod +x "$fake_bin/gh"
  export PATH="$fake_bin:$PATH"
  respond pull '{"commits":2,"base":{"ref":"main"}}'
  respond commits "[$(commit aaaaaaa1 true valid),$(commit bbbbbbb2 false unsigned)]"
  respond rules '[{"type":"deletion"},{"type":"required_signatures"}]'
  fail_with classic 'gh: Branch not protected (HTTP 404)'
}

teardown() {
  rm -rf "$RESPONSES"
}

respond() { rm -f "$RESPONSES/$1.error"; printf '%s' "$2" > "$RESPONSES/$1.json"; }
fail_with() { printf '%s\n' "$2" > "$RESPONSES/$1.error"; }
commit() { printf '{"sha":"%s","commit":{"verification":{"verified":%s,"reason":"%s"}}}' "$1" "$2" "$3"; }

@test "an unsigned commit blocks the merge when a ruleset requires signatures" {
  run "$script" --repo owner/repo --pr 7
  [ "$status" -eq 1 ]
  [ "$output" = "UNSIGNED bbbbbbb:unsigned" ]
}

@test "lists every unverified commit with the reason GitHub gives" {
  respond commits "[$(commit aaaaaaa1 false unknown_key),$(commit bbbbbbb2 false unsigned)]"
  run "$script" --repo owner/repo --pr 7
  [ "$status" -eq 1 ]
  [ "$output" = "UNSIGNED aaaaaaa:unknown_key bbbbbbb:unsigned" ]
}

@test "all signed commits are OK without reading the rules" {
  respond commits "[$(commit aaaaaaa1 true valid),$(commit bbbbbbb2 true valid)]"
  fail_with rules 'gh: Not Found (HTTP 404)'
  run "$script" --repo owner/repo --pr 7
  [ "$status" -eq 0 ]
  [ "$output" = "OK los 2 commits están firmados" ]
}

@test "unsigned commits are OK when neither rulesets nor protection require signatures" {
  respond rules '[{"type":"deletion"}]'
  run "$script" --repo owner/repo --pr 7
  [ "$status" -eq 0 ]
  [ "$output" = "OK main no exige commits firmados" ]
}

@test "classic branch protection also requires signatures" {
  respond rules '[]'
  respond classic '{"enabled":true}'
  run "$script" --repo owner/repo --pr 7
  [ "$status" -eq 1 ]
  [ "$output" = "UNSIGNED bbbbbbb:unsigned" ]
}

@test "without access to the protection, an unprotected branch is OK and a protected one is UNKNOWN" {
  respond rules '[]'
  fail_with classic 'gh: Not Found (HTTP 404)'
  respond branch '{"protection":{"enabled":false}}'
  run "$script" --repo owner/repo --pr 7
  [ "$status" -eq 0 ]
  respond branch '{"protection":{"enabled":true}}'
  run "$script" --repo owner/repo --pr 7
  [ "$status" -eq 3 ]
  [ "$output" = "UNKNOWN no se pudo saber si main exige firmas; sin verificar: bbbbbbb:unsigned" ]
}

@test "encodes a base branch with slashes in the protection endpoint" {
  respond pull '{"commits":2,"base":{"ref":"release/1.0"}}'
  respond rules '[]'
  run "$script" --repo owner/repo --pr 7
  [ "$status" -eq 0 ]
  grep -qx 'repos/owner/repo/branches/release%2F1.0/protection/required_signatures' "$RESPONSES/calls"
}

@test "a partial commit list never proves that every commit is signed" {
  respond pull '{"commits":300,"base":{"ref":"main"}}'
  respond commits "[$(commit aaaaaaa1 true valid)]"
  run "$script" --repo owner/repo --pr 7
  [ "$status" -eq 3 ]
  [ "$output" = "UNKNOWN GitHub listó 1 de 300 commits y main exige firmas" ]
}

@test "API failures are UNKNOWN, never OK" {
  for name in pull commits rules; do
    fail_with "$name" 'gh: Resource not accessible (HTTP 403)'
    run "$script" --repo owner/repo --pr 7
    [ "$status" -eq 3 ]
    [ "${output%% *}" = "UNKNOWN" ]
    rm "$RESPONSES/$name.error"
  done
}

@test "rejects invalid usage" {
  run "$script" --repo notarepo --pr 7
  [ "$status" -eq 2 ]
  run "$script" --repo owner/repo --pr abc
  [ "$status" -eq 2 ]
  run "$script" --repo owner/repo --pr 7 --other
  [ "$status" -eq 2 ]
}
