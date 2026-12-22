#!/usr/bin/env bats

# The script only reads GitHub through `gh api`; a fake `gh` on PATH answers the pull request and
# each compare range from JSON files (one per page) and applies the real --jq filter.

bats_require_minimum_version 1.5.0

setup() {
  repository_root="$(cd "$BATS_TEST_DIRNAME/../../../../.." && pwd)"
  script="$repository_root/plugins/golfo-github/skills/codex-autofix-loop/scripts/compare-resigned-head.sh"
  export RESPONSES="$(mktemp -d)"
  mkdir -p "$RESPONSES/bin"
  cat > "$RESPONSES/bin/gh" <<'FAKE_GH'
#!/usr/bin/env bash
[[ "$1" == "api" ]] || { echo "unexpected gh command: $*" >&2; exit 1; }
shift
filter=. endpoint=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --jq) filter="$2"; shift 2 ;;
    --paginate) shift ;;
    *) endpoint="$1"; shift ;;
  esac
done
case "$endpoint" in
  */pulls/*) name=pull ;;
  */compare/*) name="${endpoint##*...}"; name="${name%%\?*}" ;;
esac
if [[ ! -f "$RESPONSES/$name.json" ]]; then echo 'gh: Not Found (HTTP 404)' >&2; exit 1; fi
jq -r "$filter" "$RESPONSES/$name.json"
FAKE_GH
  chmod +x "$RESPONSES/bin/gh"
  export PATH="$RESPONSES/bin:$PATH"
  old_first="$(sha a1)"; old_head="$(sha a2)"; new_first="$(sha b1)"; new_head="$(sha b2)"
  jq -n --arg base "$(sha 0)" --arg head "$new_head" '{base: {sha: $base}, head: {sha: $head}}' > "$RESPONSES/pull.json"
  range "$old_head" base1 2 "$(commit "$old_first" tree1 first)" "$(commit "$old_head" tree2 second)"
  range "$new_head" base1 2 "$(commit "$new_first" tree1 first)" "$(commit "$new_head" tree2 second)"
}

teardown() {
  rm -rf "${RESPONSES:?}"
}

# A full SHA that starts with the given hex text.
sha() { printf '%s%040d' "$1" 0 | cut -c1-40; }

# commit SHA TREE MESSAGE [PARENTS] [AUTHOR]; the committer changes with the SHA, as when signing again.
commit() {
  jq -nc --arg sha "$1" --arg tree "$2" --arg message "$3" --argjson parents "${4:-1}" --arg author "${5:-Author}" \
    '{sha: $sha, parents: [range($parents) | {}], commit: {tree: {sha: $tree}, message: $message,
      author: {name: $author, email: "a@example.com", date: "2026-01-01T00:00:00Z"}, committer: {name: $sha}}}'
}

# range HEAD MERGE_BASE TOTAL COMMIT...
range() {
  local head="$1" base="$2" total="$3"; shift 3
  printf '%s\n' "$@" | jq -s --arg base "$base" --argjson total "$total" \
    '{merge_base_commit: {sha: $base}, total_commits: $total, commits: .}' > "$RESPONSES/$head.json"
}

compare() { run "$script" --repo owner/repo --pr 7 --old "$old_head"; }

@test "commits that were only signed again are equivalent, with one pair per commit" {
  compare
  [ "$status" -eq 0 ]
  [ "$output" = "EQUIVALENT $old_first:$new_first $old_head:$new_head" ]
}

@test "reads every page of the range" {
  range "$new_head" base1 2 "$(commit "$new_first" tree1 first)"
  first_page="$(cat "$RESPONSES/$new_head.json")"
  range "$new_head" base1 2 "$(commit "$new_head" tree2 second)"
  second_page="$(cat "$RESPONSES/$new_head.json")"
  printf '%s\n%s\n' "$first_page" "$second_page" > "$RESPONSES/$new_head.json"
  compare
  [ "$status" -eq 0 ]
  [ "$output" = "EQUIVALENT $old_first:$new_first $old_head:$new_head" ]
}

@test "a changed tree, also in a middle commit, is different" {
  range "$new_head" base1 2 "$(commit "$new_first" other first)" "$(commit "$new_head" tree2 second)"
  compare
  [ "$status" -eq 1 ]
  [ "$output" = "DIFFERENT el commit b100000 no conserva el contenido, el autor o el mensaje" ]
}

@test "a changed author or message is different" {
  range "$new_head" base1 2 "$(commit "$new_first" tree1 first 1 Other)" "$(commit "$new_head" tree2 second)"
  compare
  [ "$status" -eq 1 ]
  range "$new_head" base1 2 "$(commit "$new_first" tree1 first)" "$(commit "$new_head" tree2 changed)"
  compare
  [ "$status" -eq 1 ]
}

@test "the same trees over another merge base are different" {
  range "$new_head" base2 2 "$(commit "$new_first" tree1 first)" "$(commit "$new_head" tree2 second)"
  compare
  [ "$status" -eq 1 ]
  [ "$output" = "DIFFERENT cambió la base de la rama" ]
}

@test "an added commit or a merge commit is different" {
  range "$new_head" base1 3 "$(commit "$new_first" tree1 first)" "$(commit "$(sha b3)" tree2 second)" "$(commit "$new_head" tree3 third)"
  compare
  [ "$status" -eq 1 ]
  [ "$output" = "DIFFERENT la cantidad de commits pasó de 2 a 3" ]
  range "$new_head" base1 2 "$(commit "$new_first" tree1 first)" "$(commit "$new_head" tree2 second 2)"
  compare
  [ "$status" -eq 1 ]
  [ "$output" = "DIFFERENT hay merge commits" ]
}

@test "a head without commits over the base is different" {
  jq -n '{merge_base_commit: {sha: "base1"}, total_commits: 0, commits: []}' \
    | tee "$RESPONSES/$old_head.json" > "$RESPONSES/$new_head.json"
  compare
  [ "$status" -eq 1 ]
}

@test "an incomplete list is UNKNOWN, never equivalent" {
  range "$new_head" base1 300 "$(commit "$new_first" tree1 first)" "$(commit "$new_head" tree2 second)"
  compare
  [ "$status" -eq 3 ]
  [ "${output%% *}" = "UNKNOWN" ]
}

@test "a commit or a pull request that GitHub does not return is UNKNOWN" {
  run "$script" --repo owner/repo --pr 7 --old "$(sha c9)"
  [ "$status" -eq 3 ]
  [ "${output%% *}" = "UNKNOWN" ]
  mv "$RESPONSES/pull.json" "$RESPONSES/unavailable"
  compare
  [ "$status" -eq 3 ]
  [ "${output%% *}" = "UNKNOWN" ]
}

@test "rejects invalid usage" {
  run "$script" --repo notarepo --pr 7 --old "$old_head"
  [ "$status" -eq 2 ]
  run "$script" --repo owner/repo --pr x --old "$old_head"
  [ "$status" -eq 2 ]
  run "$script" --repo owner/repo --pr 7 --old abc1234
  [ "$status" -eq 2 ]
}
