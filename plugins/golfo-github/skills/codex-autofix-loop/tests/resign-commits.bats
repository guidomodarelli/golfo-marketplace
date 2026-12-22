#!/usr/bin/env bats

# Runs the real git against a local bare repository and signs with a throwaway SSH key.
# Only `gh` is fake: it answers the pull request from a JSON file, with the real --jq filter.

bats_require_minimum_version 1.5.0

setup() {
  repository_root="$(cd "$BATS_TEST_DIRNAME/../../../../.." && pwd)"
  script="$repository_root/plugins/golfo-github/skills/codex-autofix-loop/scripts/resign-commits.sh"
  export TEST_ROOT="$(mktemp -d)"
  export REMOTE="$TEST_ROOT/remote.git"
  source_clone="$TEST_ROOT/source"
  mkdir -p "$TEST_ROOT/bin" "$TEST_ROOT/hooks"
  cat > "$TEST_ROOT/bin/gh" <<'FAKE_GH'
#!/usr/bin/env bash
[[ "$1" == "api" && "$3" == "--jq" ]] || { echo "unexpected gh command: $*" >&2; exit 1; }
jq -r "$4" "$TEST_ROOT/pull.json"
FAKE_GH
  chmod +x "$TEST_ROOT/bin/gh"
  export PATH="$TEST_ROOT/bin:$PATH"

  ssh-keygen -q -t ed25519 -N '' -f "$TEST_ROOT/key"
  export GIT_CONFIG_GLOBAL="$TEST_ROOT/gitconfig" GIT_CONFIG_NOSYSTEM=1
  git config --global user.name Signer
  git config --global user.email signer@example.com
  git config --global gpg.format ssh
  git config --global user.signingkey "$TEST_ROOT/key.pub"
  git config --global core.hooksPath "$TEST_ROOT/hooks"
  git config --global init.defaultBranch main

  git init -q --bare "$REMOTE"
  git clone -q "$REMOTE" "$source_clone" 2>/dev/null
  add_commit base
  git -C "$source_clone" push -q origin HEAD:refs/heads/main
  git -C "$source_clone" checkout -q -b feature/x
  add_commit first
  add_commit second
  publish
}

teardown() {
  rm -rf "$TEST_ROOT"
}

add_commit() {
  echo "$1" > "$source_clone/$1.txt"
  git -C "$source_clone" add "$1.txt"
  git -C "$source_clone" -c user.name=Author -c user.email=author@example.com commit -q -m "$1"
}

publish() {
  git -C "$source_clone" push -q origin HEAD:refs/heads/feature/x
  head="$(git -C "$source_clone" rev-parse HEAD)"
  jq -n --arg sha "$head" --arg url "$REMOTE" \
    '{head: {sha: $sha, ref: "feature/x", repo: {clone_url: $url}}, base: {ref: "main", repo: {clone_url: $url}}}' \
    > "$TEST_ROOT/pull.json"
}

remote_head() { git --git-dir="$REMOTE" rev-parse refs/heads/feature/x; }
resign() { run "$script" --repo owner/repo --pr 7 --expected-head "$head"; }

@test "signs every commit and keeps trees, authors and messages" {
  resign
  [ "$status" -eq 0 ]
  new_head="$(remote_head)"
  [ "$output" = "RESIGNED $head $new_head" ]
  [ "$new_head" != "$head" ]
  [ "$(git --git-dir="$REMOTE" log --format='%T %an %at %s' main..feature/x)" = "$(git -C "$source_clone" log --format='%T %an %at %s' "origin/main..$head")" ]
  for commit in $(git --git-dir="$REMOTE" rev-list main..feature/x); do
    git --git-dir="$REMOTE" cat-file commit "$commit" | grep -q '^gpgsig'
  done
}

@test "does not bring the new commits of the base branch" {
  git -C "$source_clone" checkout -q main
  add_commit later
  git -C "$source_clone" push -q origin main
  resign
  [ "$status" -eq 0 ]
  [ "$(git --git-dir="$REMOTE" rev-parse feature/x^{tree})" = "$(git -C "$source_clone" rev-parse "$head^{tree}")" ]
}

@test "refuses when the pull request head is not the authorized one" {
  authorized="$head"
  add_commit third
  publish
  run "$script" --repo owner/repo --pr 7 --expected-head "$authorized"
  [ "$status" -eq 1 ]
  [ "${output%% *}" = "FAILED" ]
  [ "$(remote_head)" = "$head" ]
}

@test "refuses when the branch advanced after GitHub answered" {
  add_commit third
  git -C "$source_clone" push -q origin HEAD:refs/heads/feature/x
  advanced="$(remote_head)"
  resign
  [ "$status" -eq 1 ]
  [ "$(remote_head)" = "$advanced" ]
}

@test "does not overwrite a push that lands while it is pushing" {
  add_commit third
  git -C "$source_clone" push -q origin HEAD:refs/heads/other
  export CONCURRENT="$(git -C "$source_clone" rev-parse HEAD)"
  cat > "$TEST_ROOT/hooks/pre-push" <<'HOOK'
#!/usr/bin/env bash
env -u GIT_DIR git --git-dir="$REMOTE" update-ref refs/heads/feature/x "$CONCURRENT"
HOOK
  chmod +x "$TEST_ROOT/hooks/pre-push"
  resign
  [ "$status" -eq 1 ]
  [ "$(remote_head)" = "$CONCURRENT" ]
}

@test "refuses to push when the rewrite changes the content" {
  cat > "$TEST_ROOT/hooks/post-rewrite" <<'HOOK'
#!/usr/bin/env bash
# The amend below also runs this hook, with "amend" as its argument.
[[ "$1" == "rebase" ]] || exit 0
echo changed > extra.txt
git add extra.txt
git commit -q --amend -S --no-edit
HOOK
  chmod +x "$TEST_ROOT/hooks/post-rewrite"
  resign
  [ "$status" -eq 1 ]
  [[ "$output" == *"no conservan el contenido"* ]] || false
  [ "$(remote_head)" = "$head" ]
}

@test "refuses a branch with merge commits" {
  git -C "$source_clone" checkout -q -b side HEAD~1
  add_commit side
  git -C "$source_clone" checkout -q feature/x
  git -C "$source_clone" merge -q --no-ff -m merge side
  publish
  resign
  [ "$status" -eq 1 ]
  [[ "$output" == *"merge commits"* ]] || false
  [ "$(remote_head)" = "$head" ]
}

@test "reports a missing signing key without pushing" {
  git config --global user.signingkey "$TEST_ROOT/missing.pub"
  resign
  [ "$status" -eq 1 ]
  [[ "$output" == *"clave de firma"* ]] || false
  [ "$(remote_head)" = "$head" ]
}

@test "rejects invalid usage" {
  run "$script" --repo notarepo --pr 7 --expected-head "$head"
  [ "$status" -eq 2 ]
  run "$script" --repo owner/repo --pr x --expected-head "$head"
  [ "$status" -eq 2 ]
  run "$script" --repo owner/repo --pr 7 --expected-head "${head:0:7}"
  [ "$status" -eq 2 ]
}
