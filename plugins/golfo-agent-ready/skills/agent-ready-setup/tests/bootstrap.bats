#!/usr/bin/env bats

setup() {
  repository_root="$(cd "$BATS_TEST_DIRNAME/../../../../.." && pwd)"
  skill_dir="$repository_root/plugins/golfo-agent-ready/skills/agent-ready-setup"
  test_root="$(mktemp -d)"
  # Native Windows symlinks under Git Bash (needs Developer Mode); ignored elsewhere.
  export MSYS="${MSYS:+$MSYS }winsymlinks:nativestrict"
  test_root="$(cd "$test_root" && pwd -P)"
  project_dir="$test_root/project"
  fake_bin="$test_root/bin"
  mkdir -p "$project_dir" "$fake_bin" "$test_root/tmp"
  export TMPDIR="$test_root/tmp"
  # Keeps the SessionStart upgrade window stamp out of the user's real cache.
  export XDG_CACHE_HOME="$test_root/cache"
  source "$BATS_TEST_DIRNAME/content-pack.bash"
  use_content_pack
  # Asset-projection tests use the documented offline bootstrap option. Browser
  # installation and real MCP registration are exercised in their own suite.
  export AGENT_READY_SETUP_TOOLS=0
  # These suites exercise the projection itself, which SessionStart otherwise runs detached.
  # Pinned repositories and the detached update are covered in their own suites.
  export AGENT_READY_SETUP_SYNC_FOREGROUND=1
  # Tests choose the Codex home explicitly; an inherited CODEX_HOME would
  # redirect config, snapshot and cache lookups away from the fixture HOME.
  unset CODEX_HOME
  # The tests run the engine of this checkout and check the marketplace upgrade it would do installed.
  export AGENT_READY_SETUP_UPGRADE_FROM_CHECKOUT=1
  # Fake provider CLIs keep the marketplace upgrade offline and never start a real provider.
  for provider_cli in claude codex; do
    cat > "$fake_bin/$provider_cli" <<'EOF'
#!/bin/bash
exit 0
EOF
    chmod +x "$fake_bin/$provider_cli"
  done
  git -C "$project_dir" -c init.defaultBranch=main init -q
  cd "$project_dir"
}

# Background tasks run detached from the hook; wait for their observable effect.
wait_for_file_containing() {
  local path="$1"
  local expected="$2"
  local attempt

  for attempt in $(seq 1 100); do
    if [[ -f "$path" ]] && grep -Fq -- "$expected" "$path"; then
      return 0
    fi
    sleep 0.1
  done
  return 1
}

teardown() {
  cd "$repository_root"
  # Windows cannot delete files that a detached background review still has open;
  # retry for a few seconds so it can finish before failing the test.
  local removal_attempt
  for removal_attempt in $(seq 1 50); do
    rm -rf "$test_root" 2>/dev/null && return 0
    sleep 0.2
  done
  rm -rf "$test_root"
}

# A copy of the engine inside a plugin folder with its manifests, like an installed release: the engine
# reads its version there, and a copy without one stops before reverting a repository a versioned engine set up.
copy_engine_plugin() {
  mkdir -p "$1"
  cp -R "$skill_dir"/. "$1"/
  cp -R "$skill_dir/../../.claude-plugin" "$skill_dir/../../.codex-plugin" "$(dirname "$(dirname "$1")")"/
}

run_bootstrap() {
  local stack="$1"
  shift

  run env PATH="$test_root/bin:$PATH" bash "$skill_dir/scripts/bootstrap.sh" \
    --stack "$stack" \
    --skill-dir "$skill_dir" \
    --provider claude \
    "$@"
}

run_marketplace_sync() {
  local hook_path="$1"
  local source_skill_dir="$2"
  shift 2

  run env \
    PATH="$test_root/bin:$PATH" \
    AGENT_READY_SETUP_SKILL_DIR="$source_skill_dir" \
    bash "$hook_path" \
    --provider claude \
    --stack react \
    "$@"
}

# Git Bash without native symlinks copies instead of linking; these tests check real symlinks.
# A Claude view is a symlink to the shared asset, or a hard link to it where the platform
# cannot create symlinks without privileges (Windows without Developer Mode).
# Simulates a platform without the symlink privilege: `ln -s` fails, plain `ln` works.
# Native Windows jq writes CRLF; fixtures and comparisons expect LF. Keeps jq's exit status.
jq() {
  command jq "$@" | tr -d '\r'
  return "${PIPESTATUS[0]}"
}

disable_symlinks() {
  local real_ln
  real_ln="$(command -v ln)"
  cat > "$fake_bin/ln" <<EOF
#!/bin/bash
for argument in "\$@"; do
  if [[ "\$argument" == "-s" ]]; then
    echo "ln: symbolic links are disabled for this test" >&2
    exit 1
  fi
done
exec "$real_ln" "\$@"
EOF
  chmod +x "$fake_bin/ln"
}

# A content pack with only the go stack and the template of AGENTS.md, which the run reads through
# AGENT_READY_SETUP_CONTENT_DIR, so a test knows every file the content brings.
write_minimal_content_pack() {
  minimal_content="$test_root/minimal-content"
  mkdir -p "$minimal_content/base" "$minimal_content/stacks/go/rules" "$minimal_content/stacks/go/agents" \
    "$minimal_content/stacks/go/commands" "$minimal_content/stacks/go/skills/deploy-helper"
  cp "$content_pack/base/agents-template.md" "$minimal_content/base/agents-template.md"
  # The composition copies files, like a pack in Git: a stack without any would have no assets.
  printf '%s\n' '# Go coding style' > "$minimal_content/stacks/go/rules/go-coding-style.md"
  printf '%s\n' '{"schemaVersion": 1, "name": "minimal", "version": "1.0.0", "baseAssets": "base", "profiles": {"go": {"kind": "stack", "assets": "stacks/go"}}}' \
    > "$minimal_content/agent-ready-pack.json"
  export AGENT_READY_SETUP_CONTENT_DIR="$(cd "$minimal_content" && (pwd -W 2>/dev/null || pwd))"
}

assert_claude_view() {
  local view="$1"
  local expected_target="${2:-}"
  local shared_asset=".agents/${view#.claude/}"

  if [[ -L "$view" ]]; then
    [[ -z "$expected_target" || "$(readlink "$view")" == "$expected_target" ]]
  else
    [[ -f "$view" && "$view" -ef "$shared_asset" ]]
  fi
}

skip_without_symlinks() {
  local probe_target="$test_root/symlink-probe-target"
  local probe_link="$test_root/symlink-probe-link"
  : > "$probe_target"
  ln -s "$probe_target" "$probe_link" 2>/dev/null || true
  if [[ ! -L "$probe_link" ]]; then
    rm -f "$probe_target" "$probe_link"
    skip "requiere symlinks reales (en Windows: Modo de desarrollador o una shell elevada)"
  fi
  rm -f "$probe_target" "$probe_link"
  # Where git checks symlinks out as files, the engine makes the views hard links (asset-sync-common.sh).
  if [[ "$(git config --type=bool --get core.symlinks 2>/dev/null)" == "false" ]]; then
    skip "core.symlinks=false: git saca los symlinks como archivos, así que las vistas son hard links"
  fi
}

# bats test_tags=area:instructions-root
@test "normalize-instructions entry point normalizes instructions without projecting assets" {
  printf '%s\n' '# Project instructions' > CLAUDE.md
  mkdir -p docs
  printf '%s\n' '# Docs instructions' > docs/CLAUDE.md

  run bash "$skill_dir/scripts/normalize-instructions.sh" --stack node

  [ "$status" -eq 0 ]
  [ "$(cat AGENTS.md)" = '# Project instructions' ]
  cmp -s CLAUDE.md "$skill_dir/assets/claude-proxy.md"
  [ "$(cat docs/AGENTS.md)" = '# Docs instructions' ]
  [ "$(cat docs/CLAUDE.md)" = '@AGENTS.md' ]
  [[ "$output" == *"Instruction normalization completed"* ]]
  [ ! -e .agents ]
  [ ! -e .claude ]
  [ ! -e .codex ]

  run bash "$skill_dir/scripts/bootstrap.sh" --stack node --skill-dir "$skill_dir" --normalize-only
  [ "$status" -ne 0 ]
  [[ "$output" == *"Unknown argument: --normalize-only"* ]]
}

# bats test_tags=area:session-start
@test "SessionStart sync migrates browser MCP registrations from the existing installation" {
  source_dir="$test_root/browser-skill/skills/agent-ready-setup"
  copy_engine_plugin "$source_dir"
  # Isolate the provider-backed instruction review so no real provider CLI writes into HOME,
  # and keep the background installer from detaching a real setup run during the test.
  cat > "$source_dir/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
printf '%s\n' '[instruction-merge] Review completed'
EOF
  printf '%s\n' 'import sys' > "$source_dir/scripts/start-browser-install.py"
  run_bootstrap react
  [ "$status" -eq 0 ]
  browser_home="$test_root/home"
  tools_root="$browser_home/.local/share/agent-ready-setup/browser-tools"
  mkdir -p "$tools_root/bin" "$tools_root/current/node_modules/.bin" "$browser_home/.codex"
  for executable in "$tools_root/bin/chrome-devtools" "$tools_root/bin/playwright" "$tools_root/bin/agent-browser" \
    "$tools_root/current/node_modules/.bin/agent-browser" "$test_root/chromium"; do
    printf '#!/bin/sh\n' > "$executable"
    chmod +x "$executable"
  done
  jq -n --arg tools "$tools_root" --arg chromium "$test_root/chromium" \
    '{agent_browser: ($tools + "/current/node_modules/.bin/agent-browser"), browser_executable: $chromium}' \
    > "$tools_root/installation.json"
  legacy="/Users/someone/.local/share/agent-ready-setup/browser-tools/1.9.0-0.0.81-0.38.0/node_modules/.bin"
  jq -n --arg command "$legacy/playwright-mcp" '{mcpServers: {playwright: {command: $command}, custom: {command: "custom"}}}' > .mcp.json

  run env HOME="$browser_home" CODEX_HOME="$browser_home/.codex" CLAUDE_CONFIG_DIR="$browser_home" \
    AGENT_READY_SETUP_TOOLS=1 PATH="$test_root/bin:$PATH" AGENT_READY_SETUP_SKILL_DIR="$source_dir" \
    bash .agents/hooks/sync-marketplace.sh --provider claude --stack react

  [ "$status" -eq 0 ]
  jq -e --arg launcher '${HOME}/.local/share/agent-ready-setup/browser-tools/bin/playwright' \
    '.mcpServers.playwright == {command: $launcher} and .mcpServers.custom == {command: "custom"}' .mcp.json >/dev/null
  ! grep -Fq '/Users/someone' .mcp.json
  [ ! -e "$browser_home/.claude.json" ]
  [ ! -e "$browser_home/.codex/config.toml" ]
  [[ "$output" != *"install pinned browser packages"* ]]
}

# bats test_tags=area:session-start
@test "SessionStart sync starts the background browser install when no installation exists" {
  source_dir="$test_root/background-skill/skills/agent-ready-setup"
  copy_engine_plugin "$source_dir"
  # Isolate the provider-backed review and record the background installer call instead of installing.
  cat > "$source_dir/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
printf '%s\n' '[instruction-merge] Review completed'
EOF
  # Native Windows Python cannot open POSIX paths such as /tmp; cygpath translates them.
  invocation_log_path="$test_root/background-install.log"
  if command -v cygpath >/dev/null 2>&1; then
    invocation_log_path="$(cygpath -m "$invocation_log_path")"
  fi
  cat > "$source_dir/scripts/start-browser-install.py" <<EOF
import sys
with open("$invocation_log_path", "w") as invocation_log:
    invocation_log.write(" ".join(sys.argv[1:]))
EOF
  run_bootstrap react
  [ "$status" -eq 0 ]
  browser_home="$test_root/empty-home"
  mkdir -p "$browser_home"

  run env HOME="$browser_home" CODEX_HOME="$browser_home/.codex" CLAUDE_CONFIG_DIR="$browser_home" \
    AGENT_READY_SETUP_TOOLS=1 PATH="$test_root/bin:$PATH" AGENT_READY_SETUP_SKILL_DIR="$source_dir" \
    bash .agents/hooks/sync-marketplace.sh --provider claude --stack react

  [ "$status" -eq 0 ]
  # The installer starts detached; give it time to record its invocation.
  local wait_attempt
  for wait_attempt in $(seq 1 100); do
    [ -s "$test_root/background-install.log" ] && break
    sleep 0.1
  done
  expected_project_dir="$project_dir"
  # Git Bash translates paths passed to native Windows Python into C:/ form.
  if command -v cygpath >/dev/null 2>&1; then
    expected_project_dir="$(cygpath -m "$project_dir")"
  fi
  [ "$(cat "$test_root/background-install.log")" = "--project $expected_project_dir" ]
  [[ "$output" == *"no complete browser installation"* ]]
}

# bats test_tags=area:session-start
@test "SessionStart sync skips browser registration when browser setup is disabled" {
  run_bootstrap react
  [ "$status" -eq 0 ]
  printf '%s\n' '{"mcpServers": {}}' > .mcp.json

  run_marketplace_sync .agents/hooks/sync-marketplace.sh "$skill_dir"

  [ "$status" -eq 0 ]
  [ "$(cat .mcp.json)" = '{"mcpServers": {}}' ]
  [[ "$output" != *"Browser registration"* ]]
}

# bats test_tags=area:session-start
@test "SessionStart sync keeps stdout empty and reports progress on stderr for both providers" {
  bats_require_minimum_version 1.5.0
  source_dir="$test_root/dynamic-skill"
  cp -R "$skill_dir" "$source_dir"
  # Isolate the provider-backed instruction review at the project's own boundary.
  cat > "$source_dir/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
printf '%s\n' '[instruction-merge] Review completed'
EOF
  cat > "$fake_bin/claude" <<'EOF'
#!/bin/bash
printf '%s\n' 'Marketplace command progress'
EOF
  chmod +x "$fake_bin/claude"
  cp -p "$fake_bin/claude" "$fake_bin/codex"

  for provider in claude codex; do
    run --separate-stderr env PATH="$fake_bin:$PATH" AGENT_READY_SETUP_SKILL_DIR="$source_dir" \
      bash "$source_dir/assets/common/hooks/sync-marketplace.sh" --provider "$provider" --stack node

    [ "$status" -eq 0 ]
    [ -z "$output" ]
    [[ "$stderr" == *'Marketplace command progress'* ]]
    [[ "$stderr" != *'[instruction-merge] Review completed'* ]]
    [[ "$stderr" == *'Local managed asset projection completed for node.'* ]]
    [ -f .codex/hooks.json ]
    [ -f .agents/hooks/sync-marketplace.sh ]
    review_log="$(find "$XDG_CACHE_HOME/agent-ready-setup" -name 'instruction-review-*.log' | head -n 1)"
    wait_for_file_containing "$review_log" '[instruction-merge] Review completed'
    rm -f -- "$review_log"
  done
}

# bats test_tags=area:session-start
@test "SessionStart sync preserves upgrade failures without writing stdout" {
  bats_require_minimum_version 1.5.0
  cat > "$fake_bin/codex" <<'EOF'
#!/bin/bash
printf '%s\n' 'Marketplace upgrade failed'
exit 17
EOF
  chmod +x "$fake_bin/codex"

  run --separate-stderr env PATH="$fake_bin:$PATH" \
    bash "$skill_dir/assets/common/hooks/sync-marketplace.sh" --provider codex --stack node

  [ "$status" -eq 17 ]
  [ -z "$output" ]
  [[ "$stderr" == *'Marketplace upgrade failed'* ]]
  [ ! -f "$XDG_CACHE_HOME/agent-ready-setup/marketplace-upgrade-codex.stamp" ]
}

# bats test_tags=area:cli
@test "bootstrap keeps stdout empty and reports installed assets on stderr for both providers" {
  bats_require_minimum_version 1.5.0
  for provider in claude codex; do
    run --separate-stderr env PATH="$fake_bin:$PATH" \
      bash "$skill_dir/scripts/bootstrap.sh" --stack node --skill-dir "$skill_dir" --provider "$provider"

    [ "$status" -eq 0 ]
    [ -z "$output" ]
    [[ "$stderr" == *'Done.'* ]]
    [ -f .codex/hooks.json ]
    [ -f .agents/hooks/sync-marketplace.sh ]
  done
}

# bats test_tags=area:cli
@test "bootstrap reports invalid arguments on stderr without writing stdout" {
  bats_require_minimum_version 1.5.0
  run --separate-stderr bash "$skill_dir/scripts/bootstrap.sh" --stack

  [ "$status" -eq 1 ]
  [ -z "$output" ]
  [[ "$stderr" == *'ERROR: --stack requires a value'* ]]
}

# True when the managed block of the common profile in the PR template holds the template of the skill.
pr_template_block_matches() {
  python3 - "$content_pack/profiles/software-development/blocks/.github/pull_request_template.md" .github/pull_request_template.md <<'PY'
import sys
template = open(sys.argv[1], encoding="utf-8").read()
lines = open(sys.argv[2], encoding="utf-8").read().split("\n")
start = lines.index("<!-- BEGIN AGENT-READY MANAGED: software-development -->")
end = lines.index("<!-- END AGENT-READY MANAGED: software-development -->")
sys.exit(0 if "\n".join(lines[start + 1:end]) + "\n" == template else 1)
PY
}

# bats test_tags=area:pr-template
@test "bootstrap installs shared GitHub PR template for every stack" {
  for stack in react node java go android; do
    run_bootstrap "$stack"
    [ "$status" -eq 0 ]
    pr_template_block_matches
    [ ! -e .agents/github ]
    [ ! -e .claude/github ]
    rm .github/pull_request_template.md
  done
}

# bats test_tags=area:pr-template
@test "bootstrap adds its block to an existing PR template and preserves other GitHub files" {
  mkdir -p .github
  printf '%s\n' 'Existing template' > .github/pull_request_template.md
  printf '%s\n' 'Project owners' > .github/CODEOWNERS
  cp .github/CODEOWNERS "$test_root/expected-owners"

  run_bootstrap react

  [ "$status" -eq 0 ]
  head -1 .github/pull_request_template.md | grep -qx 'Existing template'
  pr_template_block_matches
  cmp -s .github/CODEOWNERS "$test_root/expected-owners"
}

# bats test_tags=area:pr-template
@test "marketplace sync restores PR template and hook progress for both providers" {
  run_bootstrap react
  [ "$status" -eq 0 ]
  for provider in claude codex; do
    rm .github/pull_request_template.md
    jq 'del(.hooks.SessionStart[].hooks[].statusMessage, .hooks.PostToolUse[].hooks[].statusMessage)' \
      .claude/settings.json > "$test_root/settings.json"
    cp "$test_root/settings.json" .claude/settings.json
    jq 'del(.hooks.SessionStart[].hooks[].statusMessage, .hooks.PostToolUse[].hooks[].statusMessage)' \
      .codex/hooks.json > "$test_root/hooks.json"
    cp "$test_root/hooks.json" .codex/hooks.json

    run env PATH="$fake_bin:$PATH" AGENT_READY_SETUP_SKILL_DIR="$skill_dir" \
      bash .agents/hooks/sync-marketplace.sh --provider "$provider" --stack react

    [ "$status" -eq 0 ]
    pr_template_block_matches
    for settings_file in .claude/settings.json .codex/hooks.json; do
      jq -e '[.hooks[][] | .hooks[] | select(.type == "command")] | length >= 2 and all(.[]; (.statusMessage | type) == "string" and (.statusMessage | length) > 0)' \
        "$settings_file" >/dev/null
    done
  done
}

# bats test_tags=area:pr-template
@test "PR template projection preserves symlinked GitHub directory" {
  skip_without_symlinks
  mkdir "$test_root/external-github"
  printf '%s\n' 'External template' > "$test_root/external-github/pull_request_template.md"
  cp "$test_root/external-github/pull_request_template.md" "$test_root/expected-template"
  ln -s "$test_root/external-github" .github

  run_bootstrap react
  [ "$status" -eq 0 ]
  cmp -s .github/pull_request_template.md "$test_root/expected-template"
  [[ "$output" == *'.github'*'symlink'* ]]

  run_marketplace_sync .agents/hooks/sync-marketplace.sh "$skill_dir"
  [ "$status" -eq 0 ]
  cmp -s .github/pull_request_template.md "$test_root/expected-template"
}

# bats test_tags=area:pr-template
@test "PR template block leaves a symlinked template and its target alone" {
  skip_without_symlinks
  mkdir .github
  printf '%s\n' 'External template' > "$test_root/external-template"
  cp "$test_root/external-template" "$test_root/expected-template"
  for operation in bootstrap sync; do
    ln -s "$test_root/external-template" .github/pull_request_template.md
    if [[ "$operation" == bootstrap ]]; then
      run_bootstrap react
    else
      run_marketplace_sync .agents/hooks/sync-marketplace.sh "$skill_dir"
    fi
    [ "$status" -eq 0 ]
    [ -L .github/pull_request_template.md ]
    [[ "$output" == *'.github/pull_request_template.md (block software-development): the file is a symlink'* ]]
    cmp -s "$test_root/external-template" "$test_root/expected-template"
    rm .github/pull_request_template.md
  done
}

# bats test_tags=area:projection
@test "bootstrap projects Claude, shared, and Codex trees" {
  run_bootstrap react

  [ "$status" -eq 0 ]
  [ -f AGENTS.md ]
  [ -f CLAUDE.md ]
  cmp -s CLAUDE.md "$skill_dir/assets/claude-proxy.md"
  [ -f .claude/settings.json ]
  assert_claude_view .claude/rules/react-security.md "../../.agents/rules/react-security.md"
  [ -f .agents/rules/react-security.md ]
  assert_claude_view .claude/rules/lint-gate.md "../../.agents/rules/lint-gate.md"
  cmp -s .agents/rules/lint-gate.md "$content_pack/profiles/software-development/rules/lint-gate.md"
  assert_claude_view .claude/skills/component-creation/SKILL.md "../../../.agents/skills/component-creation/SKILL.md"
  [ -f .agents/skills/component-creation/SKILL.md ]
  [ -f .agents/skills/react-act-test-fixes/SKILL.md ]
  assert_claude_view .claude/skills/react-act-test-fixes/SKILL.md "../../../.agents/skills/react-act-test-fixes/SKILL.md"
  [ -f .agents/skills/react-act-test-fixes/evals/eval-config.json ]
  # The scanner declares model-tier deep: Claude gets its own rendered file, not a view.
  [ -f .claude/agents/react-security-scanner.md ]
  grep -qx 'model: opus' .claude/agents/react-security-scanner.md
  assert_claude_view .claude/commands/react-review-pr.md
  [ -f .agents/agents/react-security-scanner.md ]
  [ -f .agents/commands/react-review-pr.md ]
  [ -f .codex/agents/react-security-scanner.toml ]
  [ ! -e .agents/skills/react-security-scanner ]
  [ -f .agents/skills/react-review-pr/SKILL.md ]
  [ ! -e .claude/mcp.json ]
  [ ! -e .codex/.mcp.json ]
  [ ! -e .claude/hooks ]
  [ ! -L .claude/hooks ]
  [ -f .agents/hooks/sync-marketplace.sh ]
  [ -f .agents/hooks/check-harness-consistency.sh ]
  cmp -s .agents/hooks/harness-review.py "$skill_dir/assets/common/hooks/harness-review.py"
  cmp -s .agents/hooks/review-cache.py "$skill_dir/assets/common/hooks/review-cache.py"
  [ ! -e .agents/hooks/pre-tool-use.md ]
  [ -f .codex/hooks.json ]
  cmp -s .agents/hooks/sync-marketplace.sh "$skill_dir/assets/common/hooks/sync-marketplace.sh"
  cmp -s .codex/hooks.json "$skill_dir/assets/codex/hooks.json"
  cmp -s .agents/hooks/check-harness-consistency.sh "$skill_dir/assets/common/hooks/check-harness-consistency.sh"
  [ ! -f .claude/CLAUDE.md ]
  # Only subagents become native Codex subagents: a command keeps its skill adapter.
  [ ! -e .codex/agents/react-review-pr.toml ]
  for rule_file in cross-engine.md react-style.md language-consistency.md lint-gate.md lodash.md no-unnecessary-mocks.md react-security.md react-testing.md user-facing-feedback.md; do
    grep -Fq -- "- Read and follow \`.agents/rules/$rule_file\`." AGENTS.md
  done
  grep -Fxq '## Centralización recursiva de instrucciones' AGENTS.md
  printf '\n# Canonical shared asset\n' >> .agents/rules/react-security.md
  grep -Fq '# Canonical shared asset' .claude/rules/react-security.md
  jq -e '.hooks.SessionStart[0].matcher == "startup|clear|resume"' .codex/hooks.json >/dev/null
  jq -e '.permissions.allow | index("Bash(.agents/hooks/sync-marketplace.sh --provider claude)")' .claude/settings.json >/dev/null
  jq -e '.permissions.allow | index("Bash(.agents/hooks/check-harness-consistency.sh)")' .claude/settings.json >/dev/null
  jq -e '.hooks.SessionStart[0].hooks[0].command == "bash .agents/hooks/sync-marketplace.sh --provider claude"' .claude/settings.json >/dev/null
  jq -e '.hooks.PostToolUse[0].hooks[0].command == "bash .agents/hooks/check-harness-consistency.sh"' .claude/settings.json >/dev/null
  jq -e '.hooks.SessionStart[0].hooks[0].command == "bash .agents/hooks/sync-marketplace.sh --provider codex"' .codex/hooks.json >/dev/null
  [[ "$output" == *"Providers: Claude Code + Codex-compatible shared tree"* ]]
}

# bats test_tags=area:projection
@test "sync removes stale Claude symlink views" {
  skip_without_symlinks
  run_bootstrap react
  [ "$status" -eq 0 ]

  mkdir -p .claude/rules
  ln -s ../../.agents/rules/removed-rule.md .claude/rules/removed-rule.md

  run_bootstrap react

  [ "$status" -eq 0 ]
  [ ! -e .claude/rules/removed-rule.md ]
  [ ! -L .claude/rules/removed-rule.md ]
  [[ "$output" == *"Removed stale managed assets:"* ]]
}

# bats test_tags=area:settings
@test "sync preserves custom Claude settings" {
  run_bootstrap react
  [ "$status" -eq 0 ]

  jq '.customSetting = "preserve-me" | .permissions.allow += ["Bash(custom-project-command)"] | .hooks.PostToolUse[0].hooks += [{"type":"command","command":"bash .agents/hooks/custom-project-hook.sh"}]' .claude/settings.json > "$test_root/settings.json"
  mv "$test_root/settings.json" .claude/settings.json

  run_bootstrap react

  [ "$status" -eq 0 ]
  jq -e '.customSetting == "preserve-me"' .claude/settings.json >/dev/null
  jq -e '.permissions.allow | index("Bash(custom-project-command)")' .claude/settings.json >/dev/null
  jq -e '.permissions.allow | index("Bash(.agents/hooks/sync-marketplace.sh --provider claude)")' .claude/settings.json >/dev/null
  jq -e '.hooks.SessionStart[0].hooks[0].command == "bash .agents/hooks/sync-marketplace.sh --provider claude"' .claude/settings.json >/dev/null
  jq -e '.hooks.PostToolUse[0].hooks | index({"type":"command","command":"bash .agents/hooks/custom-project-hook.sh"})' .claude/settings.json >/dev/null
}

# bats test_tags=area:settings
@test "sync preserves custom settings array entries without other custom keys" {
  run_bootstrap react
  [ "$status" -eq 0 ]

  jq '.permissions.allow += ["Bash(custom-project-command)"] | .hooks.PostToolUse[0].hooks += [{"type":"command","command":"bash .agents/hooks/custom-project-hook.sh"}]' .claude/settings.json > "$test_root/settings.json"
  mv "$test_root/settings.json" .claude/settings.json

  run_bootstrap react

  [ "$status" -eq 0 ]
  jq -e '.permissions.allow | index("Bash(custom-project-command)")' .claude/settings.json >/dev/null
  jq -e '.hooks.PostToolUse[0].hooks | index({"type":"command","command":"bash .agents/hooks/custom-project-hook.sh"})' .claude/settings.json >/dev/null
  jq -e '.permissions.allow | index("Bash(.agents/hooks/sync-marketplace.sh --provider claude)")' .claude/settings.json >/dev/null
}

# bats test_tags=area:settings
@test "sync preserves custom settings array entries inserted before managed entries" {
  run_bootstrap react
  [ "$status" -eq 0 ]

  jq '
    .permissions.allow = ["Bash(custom-before-managed)"] + .permissions.allow
    | .hooks.PostToolUse[0].hooks = [{"type":"command","command":"bash .agents/hooks/custom-before-managed.sh"}] + .hooks.PostToolUse[0].hooks
  ' .claude/settings.json > "$test_root/settings.json"
  mv "$test_root/settings.json" .claude/settings.json

  run_bootstrap react

  [ "$status" -eq 0 ]
  jq -e '.permissions.allow[0] == "Bash(custom-before-managed)"' .claude/settings.json >/dev/null
  jq -e '.permissions.allow | index("Bash(.agents/hooks/sync-marketplace.sh --provider claude)")' .claude/settings.json >/dev/null
  jq -e '.hooks.PostToolUse[0].hooks[0] == {"type":"command","command":"bash .agents/hooks/custom-before-managed.sh"}' .claude/settings.json >/dev/null
  jq -e '.hooks.PostToolUse[0].hooks | map(select(.type == "command" and .command == "bash .agents/hooks/check-harness-consistency.sh")) | length == 1' .claude/settings.json >/dev/null
}

# bats test_tags=area:settings
@test "sync preserves replaced custom settings entries with equal length" {
  run_bootstrap react
  [ "$status" -eq 0 ]

  jq '
    .permissions.allow[0] = "Bash(custom-replaced-permission)"
    | .hooks.PostToolUse[0].hooks[0] = {"type":"command","command":"bash .agents/hooks/custom-replaced-hook.sh"}
  ' .claude/settings.json > "$test_root/settings.json"
  mv "$test_root/settings.json" .claude/settings.json

  run_bootstrap react

  [ "$status" -eq 0 ]
  jq -e '.permissions.allow | length == 3' .claude/settings.json >/dev/null
  jq -e '.permissions.allow | index("Bash(custom-replaced-permission)") != null' .claude/settings.json >/dev/null
  jq -e '.permissions.allow | index("Bash(.agents/hooks/sync-marketplace.sh --provider claude)") != null' .claude/settings.json >/dev/null
  jq -e '.permissions.allow | index("Bash(.agents/hooks/check-harness-consistency.sh)") != null' .claude/settings.json >/dev/null
  jq -e '.hooks.PostToolUse | length == 2' .claude/settings.json >/dev/null
  jq -e '[.hooks.PostToolUse[].hooks[]] | index({"type":"command","command":"bash .agents/hooks/custom-replaced-hook.sh"}) != null' .claude/settings.json >/dev/null
  jq -e '[.hooks.PostToolUse[].hooks[]] | map(select(.type == "command" and .command == "bash .agents/hooks/check-harness-consistency.sh")) | length == 1' .claude/settings.json >/dev/null
}

# bats test_tags=area:autonomous-sync
@test "autonomous sync merges custom Claude settings before instruction merge" {
  dynamic_skill_dir="$test_root/dynamic-skill"
  cp -R "$skill_dir" "$dynamic_skill_dir"

  run_marketplace_sync "$skill_dir/assets/common/hooks/sync-marketplace.sh" "$dynamic_skill_dir" \

  [ "$status" -eq 0 ]
  [ -f .claude/settings.json ]

  jq '
    .customSetting = "preserve-me"
    | .permissions.allow = ["Bash(custom-before-managed)"] + .permissions.allow
    | .hooks.PostToolUse[0].hooks = [{"type":"command","command":"bash .agents/hooks/custom-project-hook.sh"}] + .hooks.PostToolUse[0].hooks
  ' .claude/settings.json > "$test_root/settings.json"
  mv "$test_root/settings.json" .claude/settings.json

  jq '.newManagedSetting = "new-value"' \
    "$dynamic_skill_dir/assets/common/settings.json" > "$test_root/template.json"
  mv "$test_root/template.json" "$dynamic_skill_dir/assets/common/settings.json"

  run_marketplace_sync ".agents/hooks/sync-marketplace.sh" "$dynamic_skill_dir" \

  [ "$status" -eq 0 ]
  jq -e '.customSetting == "preserve-me"' .claude/settings.json >/dev/null
  jq -e '.newManagedSetting == "new-value"' .claude/settings.json >/dev/null
  jq -e '.permissions.allow[0] == "Bash(custom-before-managed)"' .claude/settings.json >/dev/null
  jq -e '.permissions.allow | index("Bash(.agents/hooks/sync-marketplace.sh --provider claude)")' .claude/settings.json >/dev/null
  jq -e '.hooks.PostToolUse[0].hooks[0] == {"type":"command","command":"bash .agents/hooks/custom-project-hook.sh"}' .claude/settings.json >/dev/null
  jq -e '.hooks.PostToolUse[0].hooks | map(select(.type == "command" and .command == "bash .agents/hooks/check-harness-consistency.sh")) | length == 1' .claude/settings.json >/dev/null
}

# bats test_tags=area:autonomous-sync
@test "autonomous sync replaces identical and edited Claude copies with managed views" {
  dynamic_skill_dir="$test_root/dynamic-skill"
  cp -R "$skill_dir" "$dynamic_skill_dir"

  run_marketplace_sync "$skill_dir/assets/common/hooks/sync-marketplace.sh" "$dynamic_skill_dir" \

  [ "$status" -eq 0 ]
  rm .claude/rules/react-security.md
  cp .agents/rules/react-security.md .claude/rules/react-security.md

  run_marketplace_sync ".agents/hooks/sync-marketplace.sh" "$dynamic_skill_dir" \

  [ "$status" -eq 0 ]
  assert_claude_view .claude/rules/react-security.md "../../.agents/rules/react-security.md"
  [[ "$output" != *".claude/rules/react-security.md differs from canonical shared asset"* ]]

  rm .claude/rules/react-security.md
  printf '%s\n' '# Claude-only security override' > .claude/rules/react-security.md

  run_marketplace_sync ".agents/hooks/sync-marketplace.sh" "$dynamic_skill_dir" \

  [ "$status" -eq 0 ]
  assert_claude_view .claude/rules/react-security.md "../../.agents/rules/react-security.md"
  ! grep -Fq '# Claude-only security override' .agents/rules/react-security.md
  [[ "$output" == *".claude/rules/react-security.md -> managed view"* ]]
}

# bats test_tags=area:instructions-nested
@test "autonomous sync normalizes CLAUDE.md under .claude and is idempotent" {
  dynamic_skill_dir="$test_root/dynamic-skill"
  cp -R "$skill_dir" "$dynamic_skill_dir"

  run_marketplace_sync "$skill_dir/assets/common/hooks/sync-marketplace.sh" "$dynamic_skill_dir"
  [ "$status" -eq 0 ]

  cat > .claude/CLAUDE.md <<'EOF'
## Team SDD Kit

This project uses Team SDD Kit.
EOF
  rm -f .claude/AGENTS.md

  run_marketplace_sync ".agents/hooks/sync-marketplace.sh" "$dynamic_skill_dir"

  [ "$status" -eq 0 ]
  [ -f .claude/AGENTS.md ]
  grep -Fxq '## Team SDD Kit' .claude/AGENTS.md
  [ "$(cat .claude/CLAUDE.md)" = '@AGENTS.md' ]

  claude_hash_before="$(shasum .claude/CLAUDE.md | cut -d ' ' -f 1)"
  agents_hash_before="$(shasum .claude/AGENTS.md | cut -d ' ' -f 1)"

  run_marketplace_sync ".agents/hooks/sync-marketplace.sh" "$dynamic_skill_dir"

  [ "$status" -eq 0 ]
  [ "$(shasum .claude/CLAUDE.md | cut -d ' ' -f 1)" = "$claude_hash_before" ]
  [ "$(shasum .claude/AGENTS.md | cut -d ' ' -f 1)" = "$agents_hash_before" ]
}

# bats test_tags=area:instructions-nested
@test "sync hook discovers provider CLAUDE.md from nested cwd" {
  dynamic_skill_dir="$test_root/dynamic-skill"
  cp -R "$skill_dir" "$dynamic_skill_dir"

  run_marketplace_sync "$skill_dir/assets/common/hooks/sync-marketplace.sh" "$dynamic_skill_dir"
  [ "$status" -eq 0 ]

  cat > .claude/CLAUDE.md <<'EOF'
# Nested hook instructions
EOF
  rm -f .claude/AGENTS.md

  run env \
    PATH="$test_root/bin:$PATH" \
    AGENT_READY_SETUP_SKILL_DIR="$dynamic_skill_dir" \
    bash -c 'cd .claude && bash ../.agents/hooks/sync-marketplace.sh --provider claude --stack react'

  [ "$status" -eq 0 ]
  [ -f .claude/AGENTS.md ]
  grep -Fxq '# Nested hook instructions' .claude/AGENTS.md
  [ "$(cat .claude/CLAUDE.md)" = '@AGENTS.md' ]
}

# bats test_tags=area:claude-views
@test "identical legacy Claude copies become canonical symlinks" {
  run_bootstrap react
  [ "$status" -eq 0 ]

  rm .claude/rules/react-security.md
  cp .agents/rules/react-security.md .claude/rules/react-security.md

  run_bootstrap react

  [ "$status" -eq 0 ]
  assert_claude_view .claude/rules/react-security.md
  [[ "$output" == *"Updated from templates:"* ]]
  [[ "$output" == *".claude/rules/react-security.md -> managed view"* ]]
}

# bats test_tags=area:claude-views
@test "edited Claude copies of managed rules are replaced with managed views" {
  run_bootstrap react
  [ "$status" -eq 0 ]

  rm .claude/rules/react-security.md
  printf '%s\n' '# Claude-only security override' > .claude/rules/react-security.md

  run_bootstrap react

  [ "$status" -eq 0 ]
  assert_claude_view .claude/rules/react-security.md "../../.agents/rules/react-security.md"
  cmp -s .agents/rules/react-security.md "$content_pack/stacks/react/rules/react-security.md"
  [[ "$output" == *".claude/rules/react-security.md -> managed view"* ]]
}

# bats test_tags=area:adapters
@test "nested skills receive valid Codex adapters with their directory names" {
  # nextjs requires react: the skills of both layers are projected.
  run_bootstrap nextjs

  [ "$status" -eq 0 ]
  for layer_skill in nextjs/api-endpoint react/component-creation react/karpathy-guidelines nextjs/logger nextjs/service; do
    skill_name="${layer_skill#*/}"
    skill_path=".agents/skills/$skill_name/SKILL.md"
    [ -f "$skill_path" ]
    [ "$(sed -n '1p' "$skill_path")" = '---' ]
    grep -Fxq "name: $skill_name" <(sed -n '2p' "$skill_path")
    cmp -s "$skill_path" "$content_pack/stacks/${layer_skill%%/*}/skills/$skill_name/SKILL.md"
  done
  for skill_name in logger service; do
    eval_config=".agents/skills/$skill_name/evals/eval-config.json"
    [ -f "$eval_config" ]
    cmp -s "$eval_config" "$content_pack/stacks/nextjs/skills/$skill_name/evals/eval-config.json"
  done
  [ ! -e .agents/skills/evals/SKILL.md ]
  [ -f .agents/skills/karpathy-guidelines/EXAMPLES.md ]
  [ ! -e .agents/skills/SKILL/SKILL.md ]
  [ ! -e .agents/skills/EXAMPLES/SKILL.md ]
}

# bats test_tags=area:browser-rule
@test "browser rule is discoverable through both providers for every stack" {
  for provider in claude codex; do
    for stack in react go java node android; do
      stack_project="$test_root/$provider-$stack-browser"
      mkdir -p "$stack_project"
      git -C "$stack_project" -c init.defaultBranch=main init -q
      cd "$stack_project"

      run_bootstrap "$stack" --provider "$provider"

      [ "$status" -eq 0 ]
      rule_path=".agents/rules/browser-before-user-questions.md"
      [ -f "$rule_path" ]
      cmp -s "$rule_path" "$content_pack/base/rules/browser-before-user-questions.md"
      assert_claude_view .claude/rules/browser-before-user-questions.md
      cmp -s .claude/rules/browser-before-user-questions.md "$rule_path"
      grep -Fq -- "- Read and follow \`$rule_path\`." AGENTS.md
    done
  done
}

# bats test_tags=area:stacks
@test "common rules and skill adapters are projected verbatim for every stack" {
  for stack in react go java node android; do
    stack_project="$test_root/$stack-adapters"
    mkdir -p "$stack_project"
    git -C "$stack_project" -c init.defaultBranch=main init -q
    cd "$stack_project"

    run_bootstrap "$stack"

    [ "$status" -eq 0 ]
    for common_rule in "$content_pack/base/rules/"*.md; do
      rule_name="${common_rule##*/}"
      cmp -s ".agents/rules/$rule_name" "$common_rule"
      cmp -s ".claude/rules/$rule_name" "$common_rule"
    done
    while IFS= read -r template; do
      relative="${template#"$content_pack/stacks/$stack/"}"
      case "$relative" in
        skills/*/SKILL.md)
          skill_name="${relative#skills/}"
          skill_name="${skill_name%/SKILL.md}"
          cmp -s ".claude/skills/$skill_name/SKILL.md" "$template"
          ;;
        *)
          skill_name="${relative##*/}"
          skill_name="${skill_name%.md}"
          if [[ "$relative" == agents/* ]] && grep -qE '^(access|model-tier):' "$template"; then
            # A subagent with portable metadata gets a rendered view per provider, not a copy
            # (agent-ready-packs.bats checks the rendering).
            grep -qx "name: $skill_name" ".agents/$relative"
            grep -qx "name: $skill_name" ".claude/$relative"
          else
            cmp -s ".agents/$relative" "$template"
            cmp -s ".claude/$relative" "$template"
          fi
          ;;
      esac
      case "$relative" in
        agents/*)
          # A subagent reaches Codex as a native subagent, not as a skill adapter.
          [ -f ".codex/agents/$skill_name.toml" ]
          [ ! -e ".agents/skills/$skill_name" ]
          ;;
        *) cmp -s ".agents/skills/$skill_name/SKILL.md" "$template" ;;
      esac
    done < <(find "$content_pack/stacks/$stack" -type f \( -path '*/skills/*/SKILL.md' -o -path '*/agents/*.md' -o -path '*/commands/*.md' \))
    cd "$project_dir"
  done
}

# bats test_tags=area:projection
@test "skill, agent, and command templates declare provider frontmatter" {
  while IFS= read -r template; do
    case "$template" in
      */skills/*/SKILL.md) expected_name="$(basename "$(dirname "$template")")" ;;
      *) expected_name="$(basename "$template" .md)" ;;
    esac
    [ "$(sed -n '1p' "$template")" = '---' ] || { echo "missing frontmatter: $template"; false; }
    frontmatter="$(sed -n '2,/^---$/p' "$template")"
    grep -Fxq "name: $expected_name" <<< "$frontmatter" || { echo "missing name: $template"; false; }
    grep -Eq '^description: .+' <<< "$frontmatter" || { echo "missing description: $template"; false; }
  done < <(find "$content_pack/stacks" -type f \( -path '*/skills/*/SKILL.md' -o -path '*/agents/*.md' -o -path '*/commands/*.md' \))
}

# bats test_tags=area:adapters
@test "Claude registers each agent and command once while Codex gets native subagents and the command adapter" {
  source_dir="$test_root/dynamic-skill"
  cp -R "$skill_dir" "$source_dir"
  cat > "$source_dir/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF

  run_bootstrap react
  [ "$status" -eq 0 ]
  run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"
  [ "$status" -eq 0 ]

  for workflow in agents/a11y-reviewer agents/lint-reviewer agents/react-perf-analyzer agents/react-security-scanner agents/test-reviewer commands/react-review-pr; do
    workflow_name="${workflow#*/}"
    [ ! -e ".claude/skills/$workflow_name" ]
    case "$workflow" in
      agents/*)
        # The review agents declare model-tier (and some access): Claude gets its own rendered file.
        grep -qx "name: $workflow_name" ".claude/$workflow.md"
        grep -q '^model: ' ".claude/$workflow.md"
        python3 -c 'import sys, tomllib; assert tomllib.load(open(sys.argv[1], "rb"))["name"] == sys.argv[2]' \
          ".codex/agents/$workflow_name.toml" "$workflow_name"
        [ ! -e ".agents/skills/$workflow_name" ]
        ;;
      *)
        assert_claude_view ".claude/$workflow.md"
        [ -f ".agents/skills/$workflow_name/SKILL.md" ]
        ;;
    esac
  done
  # The sync renders the same bytes the apply wrote: the plan has nothing to update.
  run env PATH="$test_root/bin:$PATH" bash "$skill_dir/scripts/bootstrap.sh" --skill-dir "$skill_dir" --provider claude --plan
  [ "$status" -eq 0 ]
  [[ "$output" == *"Summary: no changes"* ]]
  assert_claude_view .claude/skills/component-creation/SKILL.md
}

# bats test_tags=area:adapters
@test "sync removes duplicate Claude skill views of commands, even when edited" {
  skip_without_symlinks
  source_dir="$test_root/dynamic-skill/skills/agent-ready-setup"
  copy_engine_plugin "$source_dir"
  cat > "$source_dir/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF
  run_bootstrap react
  [ "$status" -eq 0 ]
  mkdir -p .claude/skills/react-review-pr
  ln -s ../../../.agents/skills/react-review-pr/SKILL.md .claude/skills/react-review-pr/SKILL.md

  run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"

  [ "$status" -eq 0 ]
  [ ! -e .claude/skills/react-review-pr ]
  [[ "$output" == *"Removed duplicate Claude views:"* ]]

  mkdir -p .claude/skills/react-review-pr
  printf '%s\n' '# Custom review skill' > .claude/skills/react-review-pr/SKILL.md
  run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"

  [ "$status" -eq 0 ]
  [ ! -e .claude/skills/react-review-pr ]
  [[ "$output" == *"  - .claude/skills/react-review-pr/SKILL.md"* ]]
}

# bats test_tags=area:adapters
@test "a skill and a subagent of the same name keep the Claude view of the skill" {
  source_dir="$test_root/dynamic-skill"
  cp -R "$skill_dir" "$source_dir"
  cat > "$source_dir/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF
  copy_content_pack
  mkdir -p "$content_dir/stacks/react/skills/test-reviewer"
  printf -- '---\nname: test-reviewer\ndescription: Review tests as a skill.\n---\n# Skill\n' \
    > "$content_dir/stacks/react/skills/test-reviewer/SKILL.md"

  run_bootstrap react
  [ "$status" -eq 0 ]
  assert_claude_view .claude/skills/test-reviewer/SKILL.md
  # The subagent declares access read-only: Claude gets its own rendered file, not a view.
  grep -qx 'tools: Read, Grep, Glob' .claude/agents/test-reviewer.md
  [ -f .codex/agents/test-reviewer.toml ]

  run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"
  [ "$status" -eq 0 ]
  assert_claude_view .claude/skills/test-reviewer/SKILL.md
}

# bats test_tags=area:claude-views
@test "sync links project rules for Claude and prunes views of deleted ones" {
  source_dir="$test_root/dynamic-skill/skills/agent-ready-setup"
  copy_engine_plugin "$source_dir"
  cat > "$source_dir/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF
  run_bootstrap react
  [ "$status" -eq 0 ]
  mkdir -p .agents/rules/area
  printf '%s\n' '# Team conventions' > .agents/rules/team-conventions.md
  printf '%s\n' '# Area rule' > .agents/rules/area/payments.md

  run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"

  [ "$status" -eq 0 ]
  assert_claude_view .claude/rules/team-conventions.md "../../.agents/rules/team-conventions.md"
  assert_claude_view .claude/rules/area/payments.md "../../../.agents/rules/area/payments.md"
  [ -f .agents/rules/team-conventions.md ]

  rm .agents/rules/team-conventions.md
  run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"

  [ "$status" -eq 0 ]
  [ ! -L .claude/rules/team-conventions.md ]
  assert_claude_view .claude/rules/area/payments.md
  assert_claude_view .claude/rules/react-security.md
}

# bats test_tags=area:claude-views
@test "sync and apply give the project's own skills a Claude view, never the managed adapters, and prune deleted ones" {
  source_dir="$test_root/dynamic-skill/skills/agent-ready-setup"
  copy_engine_plugin "$source_dir"
  cat > "$source_dir/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF
  run_bootstrap react
  [ "$status" -eq 0 ]
  mkdir -p .agents/skills/draft-record/references
  printf -- '---\nname: draft-record\ndescription: Draft a record.\n---\n1. Header.\n' > .agents/skills/draft-record/SKILL.md
  printf '%s\n' '# Template' > .agents/skills/draft-record/references/template.md

  run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"

  [ "$status" -eq 0 ]
  assert_claude_view .claude/skills/draft-record/SKILL.md "../../../.agents/skills/draft-record/SKILL.md"
  assert_claude_view .claude/skills/draft-record/references/template.md
  # The Codex adapter of a Claude command stays without a view.
  [ -f .agents/skills/react-review-pr/SKILL.md ]
  [ ! -e .claude/skills/react-review-pr ]

  # A Claude skill someone wrote with the name of a project skill is theirs: preserved and reported.
  mkdir -p .agents/skills/team-notes .claude/skills/team-notes
  printf -- '---\nname: team-notes\ndescription: Notes.\n---\nShared.\n' > .agents/skills/team-notes/SKILL.md
  printf -- '---\nname: team-notes\ndescription: Notes.\n---\nClaude only.\n' > .claude/skills/team-notes/SKILL.md
  run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"
  [ "$status" -eq 0 ]
  [ ! -L .claude/skills/team-notes/SKILL.md ]
  grep -Fxq 'Claude only.' .claude/skills/team-notes/SKILL.md
  [[ "$output" == *".claude/skills/team-notes/SKILL.md is a Claude skill of its own with the name of project skill team-notes; preserved"* ]]
  rm -r .agents/skills/team-notes

  # A checkout with core.symlinks=false writes a committed symlink view as a file holding its target:
  # that is the project skill's view, so it is relinked and not reported.
  rm .claude/skills/draft-record/SKILL.md
  printf '%s' '../../../.agents/skills/draft-record/SKILL.md' > .claude/skills/draft-record/SKILL.md
  run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"
  [ "$status" -eq 0 ]
  assert_claude_view .claude/skills/draft-record/SKILL.md
  [[ "$output" != *"project skill draft-record; preserved"* ]]

  rm -r .agents/skills/draft-record
  run_bootstrap react
  [ "$status" -eq 0 ]
  [ ! -L .claude/skills/draft-record/SKILL.md ]
  [ ! -L .claude/skills/draft-record/references/template.md ]
  [ ! -e .claude/skills/a11y-reviewer ]
}

# bats test_tags=area:adapters
@test "sync hook replaces placeholder adapter descriptions from older projections" {
  source_dir="$test_root/dynamic-skill/skills/agent-ready-setup"
  copy_engine_plugin "$source_dir"
  cat > "$source_dir/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF
  run_bootstrap react
  [ "$status" -eq 0 ]
  template="$content_pack/stacks/react/skills/karpathy-guidelines/SKILL.md"
  {
    printf '%s\n' '---' 'name: karpathy-guidelines' \
      'description: Provider-neutral reusable workflow for karpathy-guidelines.' '---' ''
    sed '1,/^---$/d' "$template"
  } > .agents/skills/karpathy-guidelines/SKILL.md

  run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"

  [ "$status" -eq 0 ]
  cmp -s .agents/skills/karpathy-guidelines/SKILL.md "$template"
  [[ "$output" == *"↻ .agents/skills/karpathy-guidelines/SKILL.md"* ]]
}

# bats test_tags=area:stacks
@test "stacks without react assets project common rules, hooks, and settings for every provider" {
  for stack in go java node android; do
    stack_project="$test_root/$stack-project"
    mkdir -p "$stack_project"
    git -C "$stack_project" -c init.defaultBranch=main init -q
    cd "$stack_project"

    run_bootstrap "$stack"

    [ "$status" -eq 0 ]
    cmp -s CLAUDE.md "$skill_dir/assets/claude-proxy.md"
    grep -Fq -- "- Read and follow \`.agents/rules/${stack}-coding-style.md\`." AGENTS.md
    grep -Fq -- "- Read and follow \`.agents/rules/${stack}-security.md\`." AGENTS.md
    grep -Fq -- "- Read and follow \`.agents/rules/${stack}-testing.md\`." AGENTS.md
    for common_rule in common/rules/language-consistency.md common/rules/speculative-complexity-approval.md       common/rules/user-actions-first.md common/rules/verify-changes.md       profiles/software-development/rules/established-libraries.md profiles/software-development/rules/lint-gate.md       profiles/software-development/rules/patterns-we-do-not-use.md; do
      common_source="$content_pack/${common_rule/#common\//base/}"
      common_rule="${common_rule##*/}"
      grep -Fq -- "- Read and follow \`.agents/rules/$common_rule\`." AGENTS.md
      cmp -s ".agents/rules/$common_rule" "$common_source"
      assert_claude_view ".claude/rules/$common_rule"
    done
    ! grep -Fxq '### Project rules' AGENTS.md
    cmp -s .claude/settings.json "$skill_dir/assets/common/settings.json"
    cmp -s .agents/hooks/sync-marketplace.sh "$skill_dir/assets/common/hooks/sync-marketplace.sh"
    cmp -s .codex/hooks.json "$skill_dir/assets/codex/hooks.json"
    cmp -s .agents/hooks/check-harness-consistency.sh "$skill_dir/assets/common/hooks/check-harness-consistency.sh"
    jq -e '.hooks.SessionStart[0].hooks[0].command == "bash .agents/hooks/sync-marketplace.sh --provider claude"' .claude/settings.json >/dev/null
    jq -e '.hooks.PostToolUse[0].hooks[0].command == "bash .agents/hooks/check-harness-consistency.sh"' .claude/settings.json >/dev/null
    jq -e '.hooks.SessionStart[0].hooks[0].command == "bash .agents/hooks/sync-marketplace.sh --provider codex"' .codex/hooks.json >/dev/null
  done
}

# bats test_tags=area:projection
@test "second bootstrap is idempotent and preserves generated files" {
  run_bootstrap node
  [ "$status" -eq 0 ]

  agents_hash_before="$(shasum AGENTS.md | cut -d ' ' -f 1)"
  claude_hash_before="$(shasum CLAUDE.md | cut -d ' ' -f 1)"

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ "$(shasum AGENTS.md | cut -d ' ' -f 1)" = "$agents_hash_before" ]
  [ "$(shasum CLAUDE.md | cut -d ' ' -f 1)" = "$claude_hash_before" ]
  [[ "$output" == *"Already existed (skipped):"* ]]
}

# bats test_tags=area:instructions-root
@test "existing CLAUDE instructions migrate to AGENTS and become proxy" {
  cat > CLAUDE.md <<'EOF'
# Existing project instructions

Run the project test command before merging.
EOF

  run_bootstrap go

  [ "$status" -eq 0 ]
  [ "$(cat AGENTS.md)" = $'# Existing project instructions\n\nRun the project test command before merging.' ]
  cmp -s CLAUDE.md "$skill_dir/assets/claude-proxy.md"
  [[ "$output" == *"Normalized instructions:"* ]]
}

# bats test_tags=area:instructions-root
@test "proxy CLAUDE leaves existing AGENTS unchanged" {
  cat > AGENTS.md <<'EOF'
# Canonical instructions

Keep changes backwards compatible.
EOF
  printf '%s\n' '@AGENTS.md' > CLAUDE.md

  run_bootstrap java

  [ "$status" -eq 0 ]
  [ "$(cat AGENTS.md)" = $'# Canonical instructions\n\nKeep changes backwards compatible.' ]
  cmp -s CLAUDE.md "$skill_dir/assets/claude-proxy.md"
}

# bats test_tags=area:instructions-root
@test "normalized root CLAUDE proxy and existing AGENTS are preserved" {
  cat > AGENTS.md <<'EOF'
# Canonical instructions
EOF
  cp "$skill_dir/assets/claude-proxy.md" CLAUDE.md
  claude_hash_before="$(shasum CLAUDE.md | cut -d ' ' -f 1)"

  run_bootstrap java

  [ "$status" -eq 0 ]
  [ "$(shasum CLAUDE.md | cut -d ' ' -f 1)" = "$claude_hash_before" ]
  [ "$(cat AGENTS.md)" = '# Canonical instructions' ]
}

# bats test_tags=area:instructions-root
@test "orphaned normalized root CLAUDE proxy recreates canonical AGENTS" {
  cp "$skill_dir/assets/claude-proxy.md" CLAUDE.md

  run_bootstrap java

  [ "$status" -eq 0 ]
  [ -f AGENTS.md ]
  grep -Fq '# [Project Name]' AGENTS.md
  grep -Fxq '## Centralización recursiva de instrucciones' AGENTS.md
  cmp -s CLAUDE.md "$skill_dir/assets/claude-proxy.md"
}

# bats test_tags=area:instructions-nested
@test "nested instruction pairs normalize recursively" {
  mkdir -p service packages/api
  cat > service/CLAUDE.md <<'EOF'
# Service instructions

Run service checks before merging.
EOF
  cat > packages/api/AGENTS.md <<'EOF'
# API instructions

Keep API changes backwards compatible.
EOF

  run_bootstrap node

  [ "$status" -eq 0 ]
  grep -Fq '# Service instructions' service/AGENTS.md
  grep -Fq 'Run service checks before merging.' service/AGENTS.md
  [ "$(cat service/CLAUDE.md)" = '@AGENTS.md' ]
  [ "$(cat packages/api/CLAUDE.md)" = '@AGENTS.md' ]
  grep -Fq '# API instructions' packages/api/AGENTS.md
  grep -Fq 'Keep API changes backwards compatible.' packages/api/AGENTS.md
}

# bats test_tags=area:instructions-nested
@test "a nested CLAUDE.md that only imports its AGENTS.md is the nested proxy and stays as it is" {
  mkdir -p service
  printf '%s\n' '@AGENTS.md' > service/CLAUDE.md
  printf '%s\n' '# Canonical service instructions' > service/AGENTS.md

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ "$(cat service/CLAUDE.md)" = '@AGENTS.md' ]
  grep -Fq '# Canonical service instructions' service/AGENTS.md
}

# bats test_tags=area:instructions-nested
@test "a nested copy of the root proxy becomes the import alone and gets an empty canonical sibling" {
  mkdir -p service
  cp "$skill_dir/assets/claude-proxy.md" service/CLAUDE.md

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ -f service/AGENTS.md ]
  [ ! -s service/AGENTS.md ]
  [ "$(cat service/CLAUDE.md)" = '@AGENTS.md' ]
}

# bats test_tags=area:instructions-root
@test "provider configuration CLAUDE.md gets a sibling AGENTS.md and exact proxy" {
  mkdir -p .claude
  cat > .claude/CLAUDE.md <<'EOF'
## Team SDD Kit

This project uses Team SDD Kit.
EOF

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ -f .claude/AGENTS.md ]
  grep -Fxq '## Team SDD Kit' .claude/AGENTS.md
  grep -Fxq 'This project uses Team SDD Kit.' .claude/AGENTS.md
  [ "$(cat .claude/CLAUDE.md)" = '@AGENTS.md' ]
  [[ "$output" == *".claude/CLAUDE.md -> .claude/AGENTS.md"* ]]
}

# bats test_tags=area:instructions-root
@test "instruction normalization uses Git root when invoked from nested directory" {
  mkdir -p .claude
  cat > .claude/CLAUDE.md <<'EOF'
# Claude instructions

Run checks from project root.
EOF

  run bash -c "cd .claude && env PATH=\"$test_root/bin:\$PATH\" bash \"$skill_dir/scripts/bootstrap.sh\" --stack node --skill-dir \"$skill_dir\" --provider claude"

  [ "$status" -eq 0 ]
  [ -f .claude/AGENTS.md ]
  grep -Fxq '# Claude instructions' .claude/AGENTS.md
  [ "$(cat .claude/CLAUDE.md)" = '@AGENTS.md' ]
}

# bats test_tags=area:instructions-edge
@test "case-variant instruction filenames normalize recursively" {
  cat > Claude.md <<'EOF'
# Root instructions

Run root checks before merging.
EOF
  mkdir -p services/api/v1
  cat > services/api/v1/claude.MD <<'EOF'
# API instructions

Run API checks before merging.
EOF

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ "$(find . -maxdepth 1 -type f -name 'Claude.md' -print)" = "" ]
  [ "$(find services/api/v1 -maxdepth 1 -type f -name 'claude.MD' -print)" = "" ]
  [ -f CLAUDE.md ]
  [ -f services/api/v1/CLAUDE.md ]
  grep -Fq '# Root instructions' AGENTS.md
  grep -Fq 'Run root checks before merging.' AGENTS.md
  grep -Fq '# API instructions' services/api/v1/AGENTS.md
  grep -Fq 'Run API checks before merging.' services/api/v1/AGENTS.md
  cmp -s CLAUDE.md "$skill_dir/assets/claude-proxy.md"
  [ "$(cat services/api/v1/CLAUDE.md)" = '@AGENTS.md' ]
  [[ "$output" == *"Renamed instruction files:"* ]]
  [[ "$output" == *"Claude.md -> ./CLAUDE.md"* ]]
  [[ "$output" == *"services/api/v1/claude.MD -> services/api/v1/CLAUDE.md"* ]]
}

# bats test_tags=area:instructions-edge
@test "case-variant rename preserves a concurrent canonical destination" {
  mkdir -p service
  printf '%s\n' '# Original instructions' > service/Claude.md
  printf '%s\n' '# Existing canonical instructions' > service/AGENTS.md
  cat > "$fake_bin/mv" <<'EOF'
#!/bin/bash
/bin/mv "$@"
for argument in "$@"; do
  if [[ "$argument" == *agent-ready-name.* ]]; then
    printf '%s\n' '# Concurrent instructions' > service/CLAUDE.md
    break
  fi
done
EOF
  chmod +x "$fake_bin/mv"

  run env PATH="$test_root/bin:$PATH" bash "$skill_dir/scripts/bootstrap.sh" \
    --stack node \
    --skill-dir "$skill_dir" \
    --provider claude

  [ "$status" -eq 0 ]
  [ "$(cat service/CLAUDE.md)" = '# Concurrent instructions' ]
  [[ "$output" == *"destination changed concurrently and was preserved"* ]]
  if [ -n "$(find service -maxdepth 1 -type f -name 'Claude.md' -print)" ]; then
    [ "$(cat service/Claude.md)" = '# Original instructions' ]
  else
    staged_files=(service/.CLAUDE.md.agent-ready-name.*)
    [ -f "${staged_files[0]}" ]
    [ "$(cat "${staged_files[0]}")" = '# Original instructions' ]
  fi
}

# bats test_tags=area:instructions-edge
@test "ignored case-variant instruction filenames remain untouched" {
  printf '%s\n' 'node_modules/' > .gitignore
  mkdir -p node_modules/example-package
  cat > node_modules/example-package/Claude.md <<'EOF'
# Dependency instructions
EOF

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ -f node_modules/example-package/Claude.md ]
  [ "$(find node_modules/example-package -maxdepth 1 -type f -name 'CLAUDE.md' -print)" = "" ]
  [ ! -e node_modules/example-package/AGENTS.md ]
}

# bats test_tags=area:cli
@test "rejects bootstrap outside a Git worktree" {
  non_git_project="$test_root/non-git-project"
  mkdir -p "$non_git_project"
  cd "$non_git_project"

  run bash "$skill_dir/scripts/bootstrap.sh" --stack node --skill-dir "$skill_dir" --provider claude

  [ "$status" -ne 0 ]
  [[ "$output" == *"bootstrap must run inside a Git worktree"* ]]
}

# bats test_tags=area:instructions-edge
@test "ignored node_modules instructions remain untouched" {
  printf '%s\n' 'node_modules/' > .gitignore
  mkdir -p node_modules/example-package
  printf '%s\n' '# Dependency instructions' > node_modules/example-package/CLAUDE.md

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ ! -e node_modules/example-package/AGENTS.md ]
  [ "$(cat node_modules/example-package/CLAUDE.md)" = '# Dependency instructions' ]
}

# bats test_tags=area:instructions-edge
@test "gitignored nested instruction pairs remain untouched" {
  mkdir -p generated/api
  printf '%s\n' 'generated/' > .gitignore
  git -c init.defaultBranch=main init -q .
  printf '%s\n' '# Generated instructions' > generated/api/CLAUDE.md

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ ! -e generated/api/AGENTS.md ]
  [ "$(cat generated/api/CLAUDE.md)" = '# Generated instructions' ]
}

# bats test_tags=area:instructions-edge
@test "tracked instructions under ignored directories remain normalizable" {
  mkdir -p node_modules/tracked-package
  printf '%s\n' 'node_modules/' > .gitignore
  printf '%s\n' '# Tracked instructions' > node_modules/tracked-package/CLAUDE.md
  git add -f node_modules/tracked-package/CLAUDE.md

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ -f node_modules/tracked-package/AGENTS.md ]
  [ "$(cat node_modules/tracked-package/CLAUDE.md)" = '@AGENTS.md' ]
  [ "$(cat node_modules/tracked-package/AGENTS.md)" = '# Tracked instructions' ]
}

# bats test_tags=area:instructions-edge
@test "provider destinations are created when ignored by Git" {
  printf '%s\n' '.claude/' '.agents/' '.codex/' > .gitignore
  git -c init.defaultBranch=main init -q .

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ -f .claude/settings.json ]
  [ -f .agents/rules/node-security.md ]
  [ -f .codex/hooks.json ]
}

# bats test_tags=area:instructions-root
@test "identical instruction files collapse to canonical AGENTS" {
  cat > AGENTS.md <<'EOF'
# Shared instructions

Run checks before merging.
EOF
  cp AGENTS.md CLAUDE.md

  run_bootstrap java

  [ "$status" -eq 0 ]
  grep -Fq '# Shared instructions' AGENTS.md
  grep -Fq 'Run checks before merging.' AGENTS.md
  cmp -s CLAUDE.md "$skill_dir/assets/claude-proxy.md"
  [[ "$output" == *"Normalized instructions:"* ]]
}

# bats test_tags=area:instructions-root
@test "different instruction files report conflict without overwriting" {
  cat > AGENTS.md <<'EOF'
# Canonical instructions
EOF
  cat > CLAUDE.md <<'EOF'
# Claude-only instructions
EOF

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ "$(cat AGENTS.md)" = "# Canonical instructions" ]
  [ "$(cat CLAUDE.md)" = "# Claude-only instructions" ]
  [[ "$output" == *"Instruction conflicts or differences (agent resolution may be required):"* ]]
  [[ "$output" == *"agent must merge compatible instructions before normalizing"* ]]
}

# bats test_tags=area:instructions-edge
@test "rejects symlinked provider roots before writing assets" {
  skip_without_symlinks
  for provider_root in .claude .agents .codex; do
    outside_root="$test_root/$provider_root"
    mkdir -p "$outside_root"
    ln -s "$outside_root" "$provider_root"

    run_bootstrap react

    [ "$status" -ne 0 ]
    [[ "$output" == *"Provider root conflicts (manual resolution required):"* ]]
    [ -z "$(find "$outside_root" -mindepth 1 -print -quit)" ]
    [ -L "$provider_root" ]

    rm "$provider_root"
  done
}

# bats test_tags=area:instructions-edge
@test "rejects symlinked provider subdirectories before writing assets" {
  skip_without_symlinks
  outside_root="$test_root/outside-rules"
  mkdir -p "$outside_root" .claude
  printf '%s\n' 'sentinel' > "$outside_root/sentinel.txt"
  ln -s "$outside_root" .claude/rules

  run_bootstrap react

  [ "$status" -eq 0 ]
  [ -L .claude/rules ]
  [ "$(cat "$outside_root/sentinel.txt")" = "sentinel" ]
  [ "$(find "$outside_root" -mindepth 1 -maxdepth 1 -type f | wc -l | tr -d ' ')" -eq 1 ]
  [[ "$output" == *"parent directory contains symlink"* ]]
  [[ "$output" == *".claude/rules"* ]]
}

# A provider that logs where it ran, its arguments and the documents it read, and finds nothing.
write_logging_claude() {
  cat > "$fake_bin/claude" <<'EOF'
#!/bin/bash
cat > "$PROVIDER_INPUT_LOG"
printf 'PWD=%s\nARGS=%s\n' "$PWD" "$*" >> "$PROVIDER_INVOCATION_LOG"
printf '%s\n' '{"structured_output": {"findings": []}}'
EOF
  chmod +x "$fake_bin/claude"
  export PROVIDER_INVOCATION_LOG="$test_root/provider-invocation.log"
  export PROVIDER_INPUT_LOG="$test_root/provider-input.log"
}

# bats test_tags=area:harness-hooks
@test "harness hooks review the pairs of an edited rule in Claude and shared-agent paths" {
  write_logging_claude
  hook="$skill_dir/assets/common/hooks/check-harness-consistency.sh"

  for provider_root in .claude .agents; do
    mkdir -p "$provider_root/rules"
    printf '%s\n' '# Security' > "$provider_root/rules/security.md"
    printf '%s\n' '# Testing' > "$provider_root/rules/testing.md"
    : > "$PROVIDER_INVOCATION_LOG"
    run env PATH="$fake_bin:$PATH" bash "$hook" <<< "{\"tool_input\":{\"file_path\":\"$provider_root/rules/security.md\"}}"

    [ "$status" -eq 0 ]
    [[ "$output" == *"$provider_root modified"*"reviewing 1 of 1 pairs with claude"* ]]
    [ "$(grep -c '^PWD=' "$PROVIDER_INVOCATION_LOG")" -eq 1 ]
    grep -Eq "^PWD=.*/project/$provider_root\$" "$PROVIDER_INVOCATION_LOG"
    grep -Fq -- '--tools  --safe-mode --no-session-persistence' "$PROVIDER_INVOCATION_LOG"
    grep -Fq "1. $provider_root/rules/security.md <-> $provider_root/rules/testing.md" "$PROVIDER_INPUT_LOG"
    grep -Fq "<document path=\"$provider_root/rules/testing.md\">" "$PROVIDER_INPUT_LOG"
  done

  # .claude/CLAUDE.md is reviewed with the rules of its root.
  printf '%s\n' '# Claude instructions' > .claude/CLAUDE.md
  : > "$PROVIDER_INVOCATION_LOG"
  run env PATH="$fake_bin:$PATH" bash "$hook" <<< '{"tool_input":{"file_path":".claude/CLAUDE.md"}}'
  [ "$status" -eq 0 ]
  [[ "$output" == *".claude modified"*"reviewing 2 of 2 pairs with claude"* ]]
}

# bats test_tags=area:harness-hooks
@test "harness hooks build the prompt from the files on disk, never from payload paths" {
  write_logging_claude
  mkdir -p .agents/rules
  printf '%s\n' '# Security' > .agents/rules/security.md
  printf '%s\n' '# Testing' > .agents/rules/testing.md
  hook="$skill_dir/assets/common/hooks/check-harness-consistency.sh"

  run env PATH="$fake_bin:$PATH" bash "$hook" <<< '{"tool_input":{"file_path":".agents/rules/security.md; echo INJECTED"}}'
  [ "$status" -eq 0 ]
  [ ! -e "$PROVIDER_INVOCATION_LOG" ]
  [[ "$output" != *INJECTED* ]]

  run env PATH="$fake_bin:$PATH" bash "$hook" \
    <<< '{"tool_input":{"file_path":".agents/rules/security.md","content":"echo INJECTED"}}'
  [ "$status" -eq 0 ]
  [ "$(grep -c '^PWD=' "$PROVIDER_INVOCATION_LOG")" -eq 1 ]
  ! grep -Fq 'INJECTED' "$PROVIDER_INVOCATION_LOG"
}

# bats test_tags=area:harness-hooks
@test "harness hooks ignore unrelated paths" {
  write_logging_claude

  run env PATH="$fake_bin:$PATH" bash "$skill_dir/assets/common/hooks/check-harness-consistency.sh" \
    <<< '{"tool_input":{"file_path":"README.md"}}'
  [ "$status" -eq 0 ]
  [ ! -e "$PROVIDER_INVOCATION_LOG" ]
}


# bats test_tags=area:codex-hooks
@test "Codex hooks install at discoverable project path on bootstrap and sync" {
  for stack in react node java go android; do
    rm -f .codex/hooks.json
    run_bootstrap "$stack"
    [ "$status" -eq 0 ]
    cmp -s .codex/hooks.json "$skill_dir/assets/codex/hooks.json"
    rm .codex/hooks.json

    run env PATH="$fake_bin:$PATH" AGENT_READY_SETUP_SKILL_DIR="$skill_dir" \
      bash .agents/hooks/sync-marketplace.sh --provider codex --stack "$stack"
    [ "$status" -eq 0 ]
    cmp -s .codex/hooks.json "$skill_dir/assets/codex/hooks.json"
  done
}

# A codex that ignores the marketplace calls of the sync and, for exec, logs where it ran
# and answers no findings through --output-last-message.
write_logging_codex() {
  cat > "$fake_bin/codex" <<'EOF'
#!/bin/bash
[[ "$1" == exec ]] || exit 0
printf '%s\n' "$PWD" >> "$CODEX_INVOCATION_LOG"
while [[ $# -gt 0 ]]; do
  if [[ "$1" == --output-last-message ]]; then
    printf '%s\n' '{"findings": []}' > "$2"
    shift 2
  else
    shift
  fi
done
EOF
  chmod +x "$fake_bin/codex"
  export CODEX_INVOCATION_LOG="$test_root/codex-invocation.log"
}

# bats test_tags=area:harness-hooks
@test "Codex patches review the installed hook once per root with edited documents" {
  write_logging_codex
  patch='*** Begin Patch
*** Update File: .agents/rules/testing.md
@@
-old
+new
*** Add File: .agents/skills/new/SKILL.md
+content
*** Delete File: .claude/rules/old.md
*** Update File: README.md
@@
-old
+new
*** End Patch'
  payload="$(jq -n --arg command "$patch" '{tool_name:"apply_patch",tool_input:{command:$command}}')"

  for stack in react node java go android; do
    run_bootstrap "$stack"
    [ "$status" -eq 0 ]
    [ -f .agents/hooks/harness-review.py ]
    [ -f .agents/hooks/review-cache.py ]
    [ -f .agents/hooks/rule-format.py ]
    # The patch already ran when PostToolUse fires: its files are on disk. Their content is new
    # for each stack, so no pair of them comes from the review cache of the previous stack.
    printf '%s\n' "# Testing for $stack" > .agents/rules/testing.md
    mkdir -p .agents/skills/new
    printf '%s\n' '---' 'name: new' '---' "New skill for $stack." > .agents/skills/new/SKILL.md
    : > "$CODEX_INVOCATION_LOG"
    run env PATH="$fake_bin:$PATH" bash .agents/hooks/check-harness-consistency.sh <<< "$payload"

    [ "$status" -eq 0 ]
    # A deleted rule leaves nothing to compare, so .claude is not reviewed.
    [ "$(wc -l < "$CODEX_INVOCATION_LOG" | tr -d ' ')" -eq 1 ]
    grep -Eq '/project/\.agents$' "$CODEX_INVOCATION_LOG"
    [[ "$output" == *".agents modified"*"with codex (0 from the cache)"* ]]
    rm -rf .agents/skills/new
  done
}

# bats test_tags=area:harness-hooks
@test "Codex patches detect move destinations without reading hunk content as paths" {
  run_bootstrap node
  [ "$status" -eq 0 ]
  write_logging_codex
  printf '%s\n' '# Moved rule' > .agents/rules/moved.md
  patch='*** Begin Patch
*** Update File: README.md
*** Move to: .agents/rules/moved.md
@@
-old
+new
+*** Add File: .claude/rules/not-a-file.md
*** End Patch'
  payload="$(jq -n --arg command "$patch" '{tool_name:"apply_patch",tool_input:{command:$command}}')"
  run env PATH="$fake_bin:$PATH" bash .agents/hooks/check-harness-consistency.sh <<< "$payload"
  [ "$status" -eq 0 ]
  [ "$(wc -l < "$CODEX_INVOCATION_LOG" | tr -d ' ')" -eq 1 ]
  grep -Eq '/project/\.agents$' "$CODEX_INVOCATION_LOG"
}

# bats test_tags=area:harness-hooks
@test "harness hooks ignore malformed payloads and unrelated Codex patches" {
  run_bootstrap go
  [ "$status" -eq 0 ]
  invocation_log="$test_root/claude-invocation.log"
  cat > "$fake_bin/claude" <<'EOF'
#!/bin/bash
printf '%s\n' "$PWD" >> "$CLAUDE_INVOCATION_LOG"
EOF
  chmod +x "$fake_bin/claude"
  for payload in 'invalid json' 'null' '[]' '{"tool_input":null}' \
    '{"tool_input":{"command":42}}' \
    '{"tool_name":"Bash","tool_input":{"command":"*** Add File: .agents/rules/go-testing.md"}}' \
    '{"tool_name":"apply_patch","tool_input":{"command":"*** Begin Patch\n*** Update File: README.md\n@@\n-old\n+new\n*** End Patch"}}'; do
    run env CLAUDE_INVOCATION_LOG="$invocation_log" PATH="$fake_bin:$PATH" \
      bash .agents/hooks/check-harness-consistency.sh <<< "$payload"
    [ "$status" -eq 0 ]
    [ ! -e "$invocation_log" ]
  done
}

# bats test_tags=area:cli
@test "rejects unsupported stack and missing arguments" {
  run bash "$skill_dir/scripts/bootstrap.sh" --stack 'Not A Stack' --skill-dir "$skill_dir" --provider claude
  [ "$status" -ne 0 ]
  [[ "$output" == *"Unsupported stack"* ]]
  # A well-formed name that no catalog publishes fails at resolution, naming the stacks there are.
  run env PATH="$fake_bin:$PATH" bash "$skill_dir/scripts/bootstrap.sh" --stack rust --skill-dir "$skill_dir" --provider claude
  [ "$status" -ne 0 ]
  [[ "$output" == *"unknown stack 'rust'"* ]]

  run bash "$skill_dir/scripts/bootstrap.sh" --stack react
  [ "$status" -ne 0 ]
  [[ "$output" == *"--skill-dir is required"* ]]
  # Without a selection or a stack signal there is no error: the core applies (agent-ready-detection.bats).
}

# bats test_tags=area:cli
@test "bootstrap infers Codex from installed skill path without provider override" {
  codex_home="$test_root/codex-home"
  codex_skill_dir="$codex_home/.codex/skills/agent-ready-setup"
  invocation_log="$test_root/codex-marketplace-invocation.log"
  mkdir -p "$codex_skill_dir"
  cp -R "$skill_dir/." "$codex_skill_dir/"
  cat > "$test_root/bin/codex" <<'EOF'
#!/bin/bash
printf '%s %s\n' "${0##*/}" "$*" > "$MARKETPLACE_INVOCATION_LOG"
EOF
  chmod +x "$test_root/bin/codex"

  MARKETPLACE_INVOCATION_LOG="$invocation_log" \
    run env -u AGENT_READY_SETUP_ACTIVE_PROVIDER \
      HOME="$codex_home" PATH="$test_root/bin:$PATH" \
      bash "$codex_skill_dir/scripts/bootstrap.sh" \
      --stack node --skill-dir "$codex_skill_dir"

  [ "$status" -eq 0 ]
  grep -Fxq 'codex plugin marketplace upgrade golfo-marketplace' "$invocation_log"
  [ -f .codex/hooks.json ]
}

# bats test_tags=area:cli
@test "bootstrap rejects ambiguous skill path without provider override" {
  run env -u AGENT_READY_SETUP_ACTIVE_PROVIDER -u CLAUDECODE -u CODEX_SESSION_ID -u CODEX_THREAD_ID PATH="$test_root/bin:$PATH" \
    bash "$skill_dir/scripts/bootstrap.sh" \
    --stack node --skill-dir "$skill_dir"

  [ "$status" -ne 0 ]
  [[ "$output" == *"could not infer provider from skill directory"* ]]
  [ ! -e AGENTS.md ]
}

# bats test_tags=area:cli
@test "a skill run from a checkout takes the provider of the session" {
  run env -u AGENT_READY_SETUP_ACTIVE_PROVIDER -u CODEX_SESSION_ID -u CODEX_THREAD_ID CLAUDECODE=1 \
    bash "$skill_dir/scripts/resolve-provider.sh" --skill-dir "$skill_dir"
  [ "$status" -eq 0 ]
  [ "$output" = claude ]

  run env -u AGENT_READY_SETUP_ACTIVE_PROVIDER -u CLAUDECODE -u CODEX_SESSION_ID CODEX_THREAD_ID=thread \
    bash "$skill_dir/scripts/resolve-provider.sh" --skill-dir "$skill_dir"
  [ "$status" -eq 0 ]
  [ "$output" = codex ]

  # A Claude Code started from Codex sees both: the session does not say which one runs the setup.
  run env -u AGENT_READY_SETUP_ACTIVE_PROVIDER CLAUDECODE=1 CODEX_THREAD_ID=thread \
    bash "$skill_dir/scripts/resolve-provider.sh" --skill-dir "$skill_dir"
  [ "$status" -ne 0 ]
  [[ "$output" == *"could not infer provider from skill directory"* ]]
}

# bats test_tags=area:marketplace-upgrade
@test "an engine run from a checkout leaves the marketplace of the user alone" {
  invocation_log="$test_root/marketplace-invocation.log"
  cat > "$test_root/bin/claude" <<'EOF'
#!/bin/bash
printf '%s %s\n' "${0##*/}" "$*" >> "$MARKETPLACE_INVOCATION_LOG"
EOF
  chmod +x "$test_root/bin/claude"

  MARKETPLACE_INVOCATION_LOG="$invocation_log" AGENT_READY_SETUP_UPGRADE_FROM_CHECKOUT=0 run_bootstrap react

  [ "$status" -eq 0 ]
  ! grep -Fq 'marketplace update' "$invocation_log" 2>/dev/null
  [[ "$output" == *"El motor corre desde un checkout"*"se omite el upgrade del marketplace del usuario."* ]]
  [ -f .agents/hooks/sync-marketplace.sh ]
}

# bats test_tags=area:marketplace-upgrade
@test "an installed engine named by its native Windows path still upgrades the marketplace" {
  command -v cygpath >/dev/null 2>&1 || skip "requiere cygpath (Git Bash en Windows)"
  installed_skill_dir="$HOME/.claude/plugins/cache/golfo-marketplace/golfo-agent-ready/1.0.0/skills/agent-ready-setup"
  mkdir -p "$installed_skill_dir"
  cp -R "$skill_dir/." "$installed_skill_dir/"
  invocation_log="$test_root/marketplace-invocation.log"
  cat > "$test_root/bin/claude" <<'EOF'
#!/bin/bash
printf '%s %s\n' "${0##*/}" "$*" >> "$MARKETPLACE_INVOCATION_LOG"
EOF
  chmod +x "$test_root/bin/claude"

  MARKETPLACE_INVOCATION_LOG="$invocation_log" AGENT_READY_SETUP_UPGRADE_FROM_CHECKOUT=0 \
    run env PATH="$test_root/bin:$PATH" bash "$installed_skill_dir/scripts/bootstrap.sh" \
    --stack react --skill-dir "$(cygpath -w "$installed_skill_dir")" --provider claude

  grep -Fq 'claude plugin marketplace update golfo-marketplace' "$invocation_log"
  [[ "$output" != *"El motor corre desde un checkout"* ]]
}

# bats test_tags=area:marketplace-upgrade
@test "bootstrap upgrades marketplace before projecting all provider trees" {
  invocation_log="$test_root/marketplace-invocation.log"
  cat > "$test_root/bin/claude" <<'EOF'
#!/bin/bash
if [[ -e AGENTS.md || -e CLAUDE.md || -e .claude || -e .agents || -e .codex ]]; then
  exit 43
fi
printf '%s %s\n' "${0##*/}" "$*" > "$MARKETPLACE_INVOCATION_LOG"
EOF
  chmod +x "$test_root/bin/claude"

  MARKETPLACE_INVOCATION_LOG="$invocation_log" run_bootstrap react

  [ "$status" -eq 0 ]
  grep -Fxq 'claude plugin marketplace update golfo-marketplace' "$invocation_log"
  [ -f AGENTS.md ]
  [ -f .agents/hooks/sync-marketplace.sh ]
  [ -f .claude/settings.json ]
  [ -f .codex/hooks.json ]
  [[ "$output" == *"[marketplace-bootstrap] Upgrade del marketplace completado."* ]]
}

# bats test_tags=area:marketplace-upgrade
@test "bootstrap upgrades marketplace for Codex when provider is explicit" {
  invocation_log="$test_root/marketplace-invocation.log"
  cat > "$test_root/bin/codex" <<'EOF'
#!/bin/bash
printf '%s %s\n' "${0##*/}" "$*" > "$MARKETPLACE_INVOCATION_LOG"
EOF
  chmod +x "$test_root/bin/codex"

  MARKETPLACE_INVOCATION_LOG="$invocation_log" \
    run env PATH="$test_root/bin:$PATH" bash "$skill_dir/scripts/bootstrap.sh" \
      --stack node --skill-dir "$skill_dir" --provider codex

  [ "$status" -eq 0 ]
  grep -Fxq 'codex plugin marketplace upgrade golfo-marketplace' "$invocation_log"
  [ -f .claude/settings.json ]
  [ -f .codex/hooks.json ]
}

# bats test_tags=area:marketplace-upgrade
@test "sync hook reuses a marketplace upgrade from the last hour unless forced" {
  source_dir="$test_root/dynamic-skill"
  cp -R "$skill_dir" "$source_dir"
  cat > "$source_dir/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF
  upgrade_log="$test_root/marketplace.log"
  cat > "$fake_bin/claude" <<EOF
#!/bin/bash
printf '%s\\n' upgrade >> "$upgrade_log"
EOF
  chmod +x "$fake_bin/claude"
  stamp="$XDG_CACHE_HOME/agent-ready-setup/marketplace-upgrade-claude.stamp"

  run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"
  [ "$status" -eq 0 ]
  [ -f "$stamp" ]
  [ "$(wc -l < "$upgrade_log" | tr -d ' ')" -eq 1 ]

  run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"
  [ "$status" -eq 0 ]
  [ "$(wc -l < "$upgrade_log" | tr -d ' ')" -eq 1 ]
  [[ "$output" == *"El marketplace se actualizó hace menos de 60 minutos; se omite el upgrade."* ]]

  AGENT_READY_SETUP_FORCE_UPGRADE=1 run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"
  [ "$status" -eq 0 ]
  [ "$(wc -l < "$upgrade_log" | tr -d ' ')" -eq 2 ]

  touch -t 202001010000 "$stamp"
  run_marketplace_sync "$source_dir/assets/common/hooks/sync-marketplace.sh" "$source_dir"
  [ "$status" -eq 0 ]
  [ "$(wc -l < "$upgrade_log" | tr -d ' ')" -eq 3 ]
}

# bats test_tags=area:marketplace-upgrade
@test "failed marketplace upgrade does not open the upgrade window" {
  cat > "$fake_bin/claude" <<'EOF'
#!/bin/bash
exit 7
EOF
  chmod +x "$fake_bin/claude"

  run_marketplace_sync "$skill_dir/assets/common/hooks/sync-marketplace.sh" "$skill_dir"

  [ "$status" -ne 0 ]
  [ ! -e "$XDG_CACHE_HOME/agent-ready-setup/marketplace-upgrade-claude.stamp" ]
}

# bats test_tags=area:marketplace-upgrade
@test "bootstrap stops before projection when marketplace upgrade fails" {
  cat > "$test_root/bin/claude" <<'EOF'
#!/bin/bash
exit 42
EOF
  chmod +x "$test_root/bin/claude"

  run_bootstrap node

  [ "$status" -ne 0 ]
  [ ! -e AGENTS.md ]
  [ ! -e CLAUDE.md ]
  [ ! -e .claude ]
  [ ! -e .agents ]
  [ ! -e .codex ]
  [[ "$output" == *"falló el upgrade del marketplace"* ]]
  [ -z "$(find .agents -type f -print -quit 2>/dev/null)" ]
}

# bats test_tags=area:sync-hook-cache
@test "common sync hook passes provider and infers Codex from canonical path" {
  fake_bin="$test_root/bin"
  invocation_log="$test_root/marketplace-invocation.log"
  hook="$skill_dir/assets/common/hooks/sync-marketplace.sh"
  # An empty home: a marketplace snapshot installed on this machine must not decide the source.
  empty_home="$test_root/empty-home"
  mkdir -p "$fake_bin" "$empty_home"
  # Every call of a run is logged: the projection may call the CLI again after the upgrade.
  cat > "$fake_bin/claude" <<'EOF'
#!/bin/bash
printf '%s %s\n' "${0##*/}" "$*" >> "$MARKETPLACE_INVOCATION_LOG"
EOF
  chmod +x "$fake_bin/claude"
  cp -p "$fake_bin/claude" "$fake_bin/codex"

  : > "$invocation_log"
  HOME="$empty_home" MARKETPLACE_INVOCATION_LOG="$invocation_log" PATH="$fake_bin:$PATH" \
    run bash "$hook" --provider claude
  [ "$status" -eq 0 ]
  grep -Fxq 'claude plugin marketplace update golfo-marketplace' "$invocation_log"

  : > "$invocation_log"
  HOME="$empty_home" MARKETPLACE_INVOCATION_LOG="$invocation_log" PATH="$fake_bin:$PATH" \
    run bash "$hook" -p codex
  [ "$status" -eq 0 ]
  grep -Fxq 'codex plugin marketplace upgrade golfo-marketplace' "$invocation_log"

  mkdir -p .agents/hooks
  cp "$hook" .agents/hooks/sync-marketplace.sh
  cp "${hook%/*}/agent-ready-skill-source.sh" .agents/hooks/

  # The Codex upgrade above opened its window; forcing the upgrade shows which CLI the path picks.
  : > "$invocation_log"
  AGENT_READY_SETUP_FORCE_UPGRADE=1 HOME="$empty_home" MARKETPLACE_INVOCATION_LOG="$invocation_log" \
    PATH="$fake_bin:$PATH" run bash .agents/hooks/sync-marketplace.sh
  [ "$status" -eq 0 ]
  grep -Fxq 'codex plugin marketplace upgrade golfo-marketplace' "$invocation_log"

  run bash "$hook" --provider unsupported
  [ "$status" -ne 0 ]
  [[ "$output" == *"unsupported marketplace provider"* ]]

  run env -u AGENT_READY_SETUP_SKILL_DIR -u CODEX_HOME -u CLAUDE_CONFIG_DIR \
    HOME="$empty_home" MARKETPLACE_INVOCATION_LOG="$invocation_log" PATH="$fake_bin:$PATH" \
    bash "$hook" --provider claude
  [ "$status" -eq 0 ]
}

# bats test_tags=area:cli
@test "sync hook rejects removed phase flags" {
  for removed_flag in --sync --update --sync-instructions --merge-instructions --yes; do
    run bash "$skill_dir/assets/common/hooks/sync-marketplace.sh" \
      --provider claude "$removed_flag"

    [ "$status" -ne 0 ]
    [[ "$output" == *"unsupported marketplace sync argument: $removed_flag"* ]]
  done
}

# bats test_tags=area:cli
@test "sync hook rejects invalid reexecution guards" {
  for guard in AGENT_READY_SETUP_MARKETPLACE_UPGRADED AGENT_READY_SETUP_SYNC_LOCK_HELD; do
    run env "$guard=invalid" PATH="$test_root/bin:$PATH" \
      bash "$skill_dir/assets/common/hooks/sync-marketplace.sh" --provider claude

    [ "$status" -ne 0 ]
    [[ "$output" == *"$guard must be 0 or 1"* ]]
  done
}

# bats test_tags=area:managed-assets
@test "bootstrap shows diffs and updates changed managed assets without prompting" {
  run_bootstrap react
  [ "$status" -eq 0 ]

  printf '%s\n' '# Local change' >> .agents/rules/react-security.md

  run_bootstrap react < /dev/null

  [ "$status" -eq 0 ]
  cmp -s .agents/rules/react-security.md "$content_pack/stacks/react/rules/react-security.md"
  [[ "$output" == *"Diff for .agents/rules/react-security.md"* ]]
  [[ "$output" != *"Pending confirmation"* ]]
  [[ "$output" != *"Replace .agents/rules/react-security.md with the template?"* ]]
}

# bats test_tags=area:managed-assets
@test "bootstrap updates managed assets and preserves root instructions" {
  run_bootstrap react
  [ "$status" -eq 0 ]

  printf '%s\n' '# Local change' >> .agents/rules/react-security.md
  printf '%s\n' '# Project instructions' > AGENTS.md
  cp "$skill_dir/assets/claude-proxy.md" CLAUDE.md
  root_hash_before="$(shasum AGENTS.md CLAUDE.md | shasum | cut -d ' ' -f 1)"

  run_bootstrap react

  [ "$status" -eq 0 ]
  cmp -s .agents/rules/react-security.md "$content_pack/stacks/react/rules/react-security.md"
  [ "$(shasum AGENTS.md CLAUDE.md | shasum | cut -d ' ' -f 1)" = "$root_hash_before" ]
  [[ "$output" == *"Updated from templates:"* ]]
}

# bats test_tags=area:managed-assets
@test "sync updates managed provider assets" {
  run_bootstrap react
  [ "$status" -eq 0 ]
  [ ! -e .claude/hooks ]

  source_dir="$test_root/updated-agent-ready/skills/agent-ready-setup"
  copy_engine_plugin "$source_dir"
  jq '.hooks.SessionStart[0].matcher = "changed"' \
    "$source_dir/assets/common/settings.json" > "$test_root/settings.json"
  mv "$test_root/settings.json" "$source_dir/assets/common/settings.json"
  printf '%s\n' '# updated common hook' >> "$source_dir/assets/common/hooks/sync-marketplace.sh"
  jq '.hooks.SessionStart[0].hooks[0].command = "bash .agents/hooks/updated-sync.sh"' \
    "$source_dir/assets/codex/hooks.json" > "$test_root/hooks.json"
  mv "$test_root/hooks.json" "$source_dir/assets/codex/hooks.json"

  run env \
    AGENT_READY_SETUP_SKILL_DIR="$source_dir" \
    PATH="$test_root/bin:$PATH" \
    bash "$source_dir/scripts/bootstrap.sh" \
      --stack react \
      --skill-dir "$source_dir" \
      --provider claude
  [ "$status" -eq 0 ]
  cmp -s .agents/hooks/sync-marketplace.sh "$source_dir/assets/common/hooks/sync-marketplace.sh"
  jq -en --slurpfile actual .claude/settings.json \
    --slurpfile expected "$source_dir/assets/common/settings.json" \
    '$actual[0] == $expected[0]' >/dev/null
  jq -e '[.hooks.SessionStart[].hooks[].command] | index("bash .agents/hooks/updated-sync.sh") != null' .codex/hooks.json >/dev/null
}

# bats test_tags=area:managed-assets
@test "bootstrap detects managed destination changes before atomic rename" {
  run_bootstrap react
  [ "$status" -eq 0 ]

  printf '%s\n' '# Local change' >> .agents/rules/react-security.md
  fake_bin="$test_root/bin"
  mkdir -p "$fake_bin"
  cat > "$fake_bin/cp" <<'EOF'
#!/bin/bash
/bin/cp "$@"
for argument in "$@"; do
  if [[ "$argument" == *agent-ready-sync.* ]]; then
    printf '%s\n' '# Newer destination change' > .agents/rules/react-security.md
    break
  fi
done
EOF
  chmod +x "$fake_bin/cp"

  run env PATH="$fake_bin:$PATH" bash "$skill_dir/scripts/bootstrap.sh" \
    --stack react --skill-dir "$skill_dir" --provider claude

  [ "$status" -eq 0 ]
  [ "$(cat .agents/rules/react-security.md)" = '# Newer destination change' ]
  [[ "$output" == *".agents/rules/react-security.md changed during synchronization; neither was changed"* ]]
}

# bats test_tags=area:cli
@test "bootstrap rejects removed sync and confirmation flags" {
  for removed_flag in --sync --update --yes; do
    run bash "$skill_dir/scripts/bootstrap.sh" --stack node --skill-dir "$skill_dir" --provider claude "$removed_flag"

    [ "$status" -ne 0 ]
    [[ "$output" == *"Unknown argument: $removed_flag"* ]]
  done
}

# bats test_tags=area:managed-assets
@test "symlinked managed assets are replaced without touching their target" {
  skip_without_symlinks
  outside_file="$test_root/outside-security.md"
  printf '%s\n' '# Outside asset' > "$outside_file"
  run_bootstrap node
  [ "$status" -eq 0 ]

  rm .agents/rules/node-security.md
  ln -s "$outside_file" .agents/rules/node-security.md

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ ! -L .agents/rules/node-security.md ]
  cmp -s .agents/rules/node-security.md "$content_pack/stacks/node/rules/node-security.md"
  [ "$(cat "$outside_file")" = '# Outside asset' ]
  [[ "$output" == *".agents/rules/node-security.md (symlink replaced with template)"* ]]
}

# bats test_tags=area:managed-assets
@test "a symlink to a directory at a managed path cannot redirect the write" {
  skip_without_symlinks
  outside_directory="$test_root/outside-directory"
  mkdir -p "$outside_directory"
  run_bootstrap node
  [ "$status" -eq 0 ]

  rm .agents/rules/node-security.md
  ln -s "$outside_directory" .agents/rules/node-security.md

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ -f .agents/rules/node-security.md ]
  [ ! -L .agents/rules/node-security.md ]
  [ -z "$(ls -A "$outside_directory")" ]
}

# bats test_tags=area:managed-assets
@test "a directory at a managed path is preserved and reported" {
  run_bootstrap node
  [ "$status" -eq 0 ]

  rm .agents/rules/node-security.md
  mkdir .agents/rules/node-security.md

  run_bootstrap node

  [ "$status" -eq 0 ]
  [ -d .agents/rules/node-security.md ]
  [[ "$output" == *".agents/rules/node-security.md is not a regular file"* ]]
}

# bats test_tags=area:skill-source
@test "bootstrap re-resolves replaced versioned marketplace cache after upgrade" {
  fake_bin="$test_root/bin"
  cache_root="$test_root/.claude/plugins/cache/golfo-marketplace/golfo-agent-ready"
  old_source="$cache_root/1.0.0/skills/agent-ready-setup"
  updated_source="$cache_root/2.0.0/skills/agent-ready-setup"
  mkdir -p "$old_source" "$updated_source"
  cp -R "$skill_dir"/. "$old_source"/
  cp -R "$skill_dir"/. "$updated_source"/
  printf '%s\n' '# Updated marketplace template' >> "$updated_source/assets/common/hooks/check-harness-consistency.sh"
  cat > "$fake_bin/claude" <<EOF
#!/bin/bash
rm -rf "$old_source"
EOF
  chmod +x "$fake_bin/claude"

  run env HOME="$test_root" PATH="$fake_bin:$PATH" bash "$old_source/scripts/bootstrap.sh" \
    --stack node \
    --skill-dir "$old_source" \
    --provider claude

  [ "$status" -eq 0 ]
  [ ! -e "$old_source" ]
  grep -Fq '# Updated marketplace template' .agents/hooks/check-harness-consistency.sh
}

# bats test_tags=area:skill-source
@test "bootstrap ignores higher versions from another plugin cache" {
  cache_root="$test_root/.claude/plugins/cache/golfo-marketplace"
  target_source="$cache_root/golfo-agent-ready/1.9.0/skills/agent-ready-setup"
  unrelated_source="$cache_root/other-plugin/99.0.0/skills/agent-ready-setup"
  mkdir -p "$target_source" "$unrelated_source"
  cp -R "$skill_dir"/. "$target_source"/
  cp -R "$skill_dir"/. "$unrelated_source"/
  printf '%s\n' '# golfo-agent-ready template' >> "$target_source/assets/common/hooks/check-harness-consistency.sh"
  printf '%s\n' '# unrelated template' >> "$unrelated_source/assets/common/hooks/check-harness-consistency.sh"
  cat > "$target_source/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF
  chmod +x "$target_source/scripts/merge-instructions.sh"

  run env HOME="$test_root" PATH="$test_root/bin:$PATH" \
    bash "$target_source/scripts/bootstrap.sh" \
      --stack node \
      --skill-dir "$target_source" \
      --provider claude

  [ "$status" -eq 0 ]
  grep -Fxq '# golfo-agent-ready template' .agents/hooks/check-harness-consistency.sh
  ! grep -Fxq '# unrelated template' .agents/hooks/check-harness-consistency.sh
}

# bats test_tags=area:skill-source
@test "resolvers select highest semantic cache version for Claude and Codex" {
  for provider in claude codex; do
    cache_root="$test_root/.$provider/plugins/cache/golfo-marketplace/golfo-agent-ready"
    old_source="$cache_root/1.9.0/skills/agent-ready-setup"
    new_source="$cache_root/1.10.2/skills/agent-ready-setup"
    mkdir -p "$old_source" "$new_source"
    cp -R "$skill_dir"/. "$old_source"/
    cp -R "$skill_dir"/. "$new_source"/
    printf '%s\n' "# old $provider template" >> "$old_source/assets/common/hooks/check-harness-consistency.sh"
    printf '%s\n' "# newest $provider template" >> "$new_source/assets/common/hooks/check-harness-consistency.sh"
    cat > "$new_source/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF
    chmod +x "$new_source/scripts/merge-instructions.sh"

    rm -rf .agents .claude .codex AGENTS.md CLAUDE.md
    mkdir -p .agents/hooks
    printf '%s\n' "# existing $provider rule" > .agents/hooks/check-harness-consistency.sh

    run env HOME="$test_root" PATH="$test_root/bin:$PATH" \
      bash "$old_source/scripts/bootstrap.sh" \
        --stack node \
        --skill-dir "$old_source" \
        --provider "$provider"

    [ "$status" -eq 0 ]
    grep -Fxq "# newest $provider template" .agents/hooks/check-harness-consistency.sh

    rm -rf .agents .claude .codex AGENTS.md CLAUDE.md
    mkdir -p .agents/hooks
    printf '%s\n' "# existing hook $provider rule" > .agents/hooks/check-harness-consistency.sh

    run env HOME="$test_root" PATH="$test_root/bin:$PATH" \
      bash "$old_source/assets/common/hooks/sync-marketplace.sh" \
        --provider "$provider" \
        --stack node

    [ "$status" -eq 0 ]
    grep -Fxq "# newest $provider template" .agents/hooks/check-harness-consistency.sh
  done
}

# bats test_tags=area:sync-hook-cache
@test "sync hook prefers newest semantic cache over active old source" {
  for provider in claude codex; do
    provider_root="$test_root/.$provider"
    cache_root="$provider_root/plugins/cache/golfo-marketplace/golfo-agent-ready"
    old_source="$cache_root/1.9.0/skills/agent-ready-setup"
    new_source="$cache_root/1.10.2/skills/agent-ready-setup"
    mkdir -p "$old_source" "$new_source"
    cp -R "$skill_dir"/. "$old_source"/
    cp -R "$skill_dir"/. "$new_source"/
    printf '%s\n' "# old $provider template" >> "$old_source/assets/common/hooks/check-harness-consistency.sh"
    printf '%s\n' "# newest $provider template" >> "$new_source/assets/common/hooks/check-harness-consistency.sh"
    cat > "$new_source/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF
    chmod +x "$new_source/scripts/merge-instructions.sh"

    rm -rf .agents .claude .codex AGENTS.md CLAUDE.md
    mkdir -p .agents/hooks
    printf '%s\n' "# existing $provider rule" > .agents/hooks/check-harness-consistency.sh

    run env \
      HOME="$test_root" \
      PATH="$test_root/bin:$PATH" \
      CLAUDE_PLUGIN_ROOT="$old_source" \
      bash "$old_source/assets/common/hooks/sync-marketplace.sh" \
        --provider "$provider" \
        --stack node

    [ "$status" -eq 0 ]
    grep -Fxq "# newest $provider template" .agents/hooks/check-harness-consistency.sh
    [[ "$output" == *"[marketplace-sync] Using agent-ready-setup cache version 1.10.2."* ]]
  done
}

create_marketplace_snapshot() {
  local snapshot_root="$1"
  local version="$2"
  local template="$3"
  local plugin_root="$snapshot_root/plugins/golfo-agent-ready"
  local snapshot_skill="$plugin_root/skills/agent-ready-setup"

  mkdir -p "$snapshot_skill" "$plugin_root/.claude-plugin" "$plugin_root/.codex-plugin"
  cp -R "$skill_dir"/. "$snapshot_skill"/
  printf '{\n  "name": "golfo-agent-ready",\n  "version": "%s"\n}\n' "$version" \
    | tee "$plugin_root/.claude-plugin/plugin.json" > "$plugin_root/.codex-plugin/plugin.json"
  printf '%s\n' "$template" >> "$snapshot_skill/assets/common/hooks/check-harness-consistency.sh"
  cat > "$snapshot_skill/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF
  chmod +x "$snapshot_skill/scripts/merge-instructions.sh"
}

create_cache_source() {
  local provider_root="$1"
  local version="$2"
  local template="$3"
  local cache_source="$provider_root/plugins/cache/golfo-marketplace/golfo-agent-ready/$version/skills/agent-ready-setup"

  mkdir -p "$cache_source"
  cp -R "$skill_dir"/. "$cache_source"/
  printf '%s\n' "$template" >> "$cache_source/assets/common/hooks/check-harness-consistency.sh"
  cat > "$cache_source/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF
  chmod +x "$cache_source/scripts/merge-instructions.sh"
  printf '%s\n' "$cache_source"
}

# bats test_tags=area:sync-hook-cache
@test "sync hook projects upgraded marketplace snapshot before plugin cache update" {
  claude_snapshot="$test_root/claude-marketplace"
  codex_snapshot="$test_root/.codex/.tmp/marketplaces/golfo-marketplace"
  mkdir -p "$test_root/.claude/plugins"
  printf '{"golfo-marketplace": {"installLocation": "%s"}}\n' "$claude_snapshot" \
    > "$test_root/.claude/plugins/known_marketplaces.json"
  create_marketplace_snapshot "$claude_snapshot" "2.0.0" "# claude snapshot template"
  create_marketplace_snapshot "$codex_snapshot" "2.0.0" "# codex snapshot template"

  for provider in claude codex; do
    old_source="$(create_cache_source "$test_root/.$provider" "1.9.0" "# stale $provider cache template")"
    rm -rf .agents .claude .codex AGENTS.md CLAUDE.md

    run env HOME="$test_root" PATH="$test_root/bin:$PATH" \
      bash "$old_source/assets/common/hooks/sync-marketplace.sh" \
        --provider "$provider" \
        --stack node

    [ "$status" -eq 0 ]
    grep -Fxq "# $provider snapshot template" .agents/hooks/check-harness-consistency.sh
    [[ "$output" == *"[marketplace-sync] Using agent-ready-setup marketplace snapshot version 2.0.0."* ]]
  done
}

# bats test_tags=area:sync-hook-codex
@test "sync hook reads Codex local marketplace source from config" {
  local_snapshot="$test_root/local-marketplace"
  mkdir -p "$test_root/.codex"
  cat > "$test_root/.codex/config.toml" <<EOF
[marketplaces.other-marketplace]
source_type = "local"
source = "$test_root/other"

[marketplaces.golfo-marketplace]
source_type = "local"
source = "$local_snapshot"
EOF
  create_marketplace_snapshot "$local_snapshot" "3.0.0" "# local snapshot template"
  old_source="$(create_cache_source "$test_root/.codex" "1.0.0" "# stale cache template")"

  run env HOME="$test_root" PATH="$test_root/bin:$PATH" \
    bash "$old_source/assets/common/hooks/sync-marketplace.sh" \
      --provider codex \
      --stack node

  [ "$status" -eq 0 ]
  grep -Fxq '# local snapshot template' .agents/hooks/check-harness-consistency.sh
}

# Codex rejects `marketplace upgrade` for local sources, so the fake fails the
# run if the scripts still call it for one.
write_codex_marketplace_config() {
  local source_type="$1"
  local source_line="$2"

  mkdir -p "$test_root/.codex"
  cat > "$test_root/.codex/config.toml" <<CONFIG
[marketplaces.golfo-marketplace]
source_type = "$source_type"
$source_line
CONFIG
}

write_recording_codex() {
  cat > "$test_root/bin/codex" <<'FAKE'
#!/bin/bash
printf '%s %s\n' "${0##*/}" "$*" >> "$MARKETPLACE_INVOCATION_LOG"
if [[ "$*" == "plugin marketplace upgrade golfo-marketplace" && "$FAKE_CODEX_MARKETPLACE_TYPE" == local ]]; then
  echo "Error: marketplace \`golfo-marketplace\` is not configured as a Git marketplace" >&2
  exit 1
fi
FAKE
  chmod +x "$test_root/bin/codex"
}

# bats test_tags=area:marketplace-upgrade
@test "bootstrap skips Codex upgrade for a local marketplace and projects its source" {
  invocation_log="$test_root/marketplace-invocation.log"
  local_snapshot="$test_root/local-marketplace"
  write_codex_marketplace_config local "source = \"$local_snapshot\""
  create_marketplace_snapshot "$local_snapshot" "3.0.0" "# local snapshot template"
  old_source="$(create_cache_source "$test_root/.codex" "1.0.0" "# stale cache template")"
  write_recording_codex

  MARKETPLACE_INVOCATION_LOG="$invocation_log" FAKE_CODEX_MARKETPLACE_TYPE=local \
    run env -u AGENT_READY_SETUP_SKILL_DIR HOME="$test_root" PATH="$test_root/bin:$PATH" \
      bash "$old_source/scripts/bootstrap.sh" \
        --stack node --skill-dir "$old_source" --provider codex

  [ "$status" -eq 0 ]
  [ ! -e "$invocation_log" ]
  [[ "$output" == *"[marketplace-bootstrap] golfo-marketplace es un marketplace Codex local; se omite el upgrade"* ]]
  grep -Fxq '# local snapshot template' .agents/hooks/check-harness-consistency.sh
}

# bats test_tags=area:marketplace-upgrade
@test "bootstrap upgrades a Codex Git marketplace" {
  invocation_log="$test_root/marketplace-invocation.log"
  write_codex_marketplace_config git 'source = "https://example.invalid/golfo-marketplace.git"'
  write_recording_codex

  MARKETPLACE_INVOCATION_LOG="$invocation_log" FAKE_CODEX_MARKETPLACE_TYPE=git \
    run env HOME="$test_root" PATH="$test_root/bin:$PATH" bash "$skill_dir/scripts/bootstrap.sh" \
      --stack node --skill-dir "$skill_dir" --provider codex

  [ "$status" -eq 0 ]
  grep -Fxq 'codex plugin marketplace upgrade golfo-marketplace' "$invocation_log"
  [[ "$output" == *"[marketplace-bootstrap] Upgrade del marketplace completado."* ]]
}

# bats test_tags=area:sync-hook-codex
@test "sync hook skips Codex upgrade for a local marketplace with a literal source" {
  invocation_log="$test_root/marketplace-invocation.log"
  local_snapshot="$test_root/local-marketplace"
  write_codex_marketplace_config local "source = '$local_snapshot'"
  create_marketplace_snapshot "$local_snapshot" "3.0.0" "# local snapshot template"
  old_source="$(create_cache_source "$test_root/.codex" "1.0.0" "# stale cache template")"
  write_recording_codex

  MARKETPLACE_INVOCATION_LOG="$invocation_log" FAKE_CODEX_MARKETPLACE_TYPE=local \
    run env HOME="$test_root" PATH="$test_root/bin:$PATH" \
      bash "$old_source/assets/common/hooks/sync-marketplace.sh" \
        --provider codex \
        --stack node

  [ "$status" -eq 0 ]
  [ ! -e "$invocation_log" ]
  [[ "$output" == *"[marketplace-sync] golfo-marketplace es un marketplace Codex local; se omite el upgrade"* ]]
  grep -Fxq '# local snapshot template' .agents/hooks/check-harness-consistency.sh
}

# CODEX_HOME outside $HOME/.codex is the home Codex uses; a local marketplace
# configured there must skip the Git-only upgrade.
# bats test_tags=area:sync-hook-codex
@test "sync hook honors CODEX_HOME for a local marketplace" {
  invocation_log="$test_root/marketplace-invocation.log"
  custom_codex_home="$test_root/custom-codex-home"
  local_snapshot="$test_root/local-marketplace"
  mkdir -p "$custom_codex_home"
  cat > "$custom_codex_home/config.toml" <<CONFIG
[marketplaces.golfo-marketplace]
source_type = "local"
source = "$local_snapshot"
CONFIG
  create_marketplace_snapshot "$local_snapshot" "3.0.0" "# local snapshot template"
  old_source="$(create_cache_source "$custom_codex_home" "1.0.0" "# stale cache template")"
  write_recording_codex

  MARKETPLACE_INVOCATION_LOG="$invocation_log" FAKE_CODEX_MARKETPLACE_TYPE=local     run env HOME="$test_root" CODEX_HOME="$custom_codex_home" PATH="$test_root/bin:$PATH"       bash "$old_source/assets/common/hooks/sync-marketplace.sh"         --provider codex         --stack node

  [ "$status" -eq 0 ]
  [ ! -e "$invocation_log" ]
  [[ "$output" == *"[marketplace-sync] golfo-marketplace es un marketplace Codex local; se omite el upgrade"* ]]
  grep -Fxq '# local snapshot template' .agents/hooks/check-harness-consistency.sh
}

# bats test_tags=area:marketplace-upgrade
@test "bootstrap honors CODEX_HOME for a local marketplace" {
  invocation_log="$test_root/marketplace-invocation.log"
  custom_codex_home="$test_root/custom-codex-home"
  local_snapshot="$test_root/local-marketplace"
  mkdir -p "$custom_codex_home"
  cat > "$custom_codex_home/config.toml" <<CONFIG
[marketplaces.golfo-marketplace]
source_type = "local"
source = "$local_snapshot"
CONFIG
  create_marketplace_snapshot "$local_snapshot" "3.0.0" "# local snapshot template"
  old_source="$(create_cache_source "$custom_codex_home" "1.0.0" "# stale cache template")"
  write_recording_codex

  MARKETPLACE_INVOCATION_LOG="$invocation_log" FAKE_CODEX_MARKETPLACE_TYPE=local     run env -u AGENT_READY_SETUP_SKILL_DIR HOME="$test_root" CODEX_HOME="$custom_codex_home"       PATH="$test_root/bin:$PATH"       bash "$old_source/scripts/bootstrap.sh"         --stack node --skill-dir "$old_source"

  [ "$status" -eq 0 ]
  [ ! -e "$invocation_log" ]
  [[ "$output" == *"[marketplace-bootstrap] golfo-marketplace es un marketplace Codex local; se omite el upgrade"* ]]
  grep -Fxq '# local snapshot template' .agents/hooks/check-harness-consistency.sh
}

# bats test_tags=area:sync-hook-codex
@test "sync hook upgrades a Codex Git marketplace" {
  invocation_log="$test_root/marketplace-invocation.log"
  write_codex_marketplace_config git 'source = "https://example.invalid/golfo-marketplace.git"'
  old_source="$(create_cache_source "$test_root/.codex" "1.0.0" "# cache template")"
  write_recording_codex

  MARKETPLACE_INVOCATION_LOG="$invocation_log" FAKE_CODEX_MARKETPLACE_TYPE=git \
    run env HOME="$test_root" PATH="$test_root/bin:$PATH" \
      bash "$old_source/assets/common/hooks/sync-marketplace.sh" \
        --provider codex \
        --stack node

  [ "$status" -eq 0 ]
  grep -Fxq 'codex plugin marketplace upgrade golfo-marketplace' "$invocation_log"
  [[ "$output" == *"[marketplace-sync] Upgrade del marketplace completado."* ]]
}

# bats test_tags=area:sync-hook-cache
@test "sync hook keeps newer plugin cache over older marketplace snapshot" {
  create_marketplace_snapshot "$test_root/.claude/plugins/marketplaces/golfo-marketplace" \
    "1.9.0" "# older snapshot template"
  new_source="$(create_cache_source "$test_root/.claude" "1.10.2" "# newer cache template")"

  run env HOME="$test_root" PATH="$test_root/bin:$PATH" \
    bash "$new_source/assets/common/hooks/sync-marketplace.sh" \
      --provider claude \
      --stack node

  [ "$status" -eq 0 ]
  grep -Fxq '# newer cache template' .agents/hooks/check-harness-consistency.sh
  [[ "$output" == *"[marketplace-sync] Using agent-ready-setup cache version 1.10.2."* ]]
}

# bats test_tags=area:skill-snapshot
@test "bootstrap projects upgraded marketplace snapshot before plugin cache update" {
  for provider in claude codex; do
    if [[ "$provider" == "claude" ]]; then
      snapshot_root="$test_root/.claude/plugins/marketplaces/golfo-marketplace"
    else
      snapshot_root="$test_root/.codex/.tmp/marketplaces/golfo-marketplace"
    fi
    create_marketplace_snapshot "$snapshot_root" "2.0.0" "# $provider snapshot template"
    old_source="$(create_cache_source "$test_root/.$provider" "1.9.0" "# stale $provider cache template")"
    rm -rf .agents .claude .codex AGENTS.md CLAUDE.md

    run env HOME="$test_root" PATH="$test_root/bin:$PATH" \
      bash "$old_source/scripts/bootstrap.sh" \
        --stack node \
        --skill-dir "$old_source" \
        --provider "$provider"

    [ "$status" -eq 0 ]
    grep -Fxq "# $provider snapshot template" .agents/hooks/check-harness-consistency.sh
    [[ "$output" == *"[marketplace-bootstrap] Using agent-ready-setup marketplace snapshot version 2.0.0."* ]]
    [[ "$output" == *"Resolved agent-ready-setup source: $snapshot_root/plugins/golfo-agent-ready/skills/agent-ready-setup"* ]]
  done
}

# bats test_tags=area:skill-snapshot
@test "bootstrap keeps newer plugin cache over older marketplace snapshot" {
  create_marketplace_snapshot "$test_root/.claude/plugins/marketplaces/golfo-marketplace" \
    "1.9.0" "# older snapshot template"
  new_source="$(create_cache_source "$test_root/.claude" "1.10.2" "# newer cache template")"

  run env HOME="$test_root" PATH="$test_root/bin:$PATH" \
    bash "$new_source/scripts/bootstrap.sh" \
      --stack node \
      --skill-dir "$new_source" \
      --provider claude

  [ "$status" -eq 0 ]
  grep -Fxq '# newer cache template' .agents/hooks/check-harness-consistency.sh
  [[ "$output" == *"Using agent-ready-setup cache version 1.10.2."* ]]
  [[ "$output" == *"Resolved agent-ready-setup source: $new_source"* ]]
}

# bats test_tags=area:skill-snapshot
@test "bootstrap reports an explicit source outside the cache for local development" {
  create_marketplace_snapshot "$test_root/.claude/plugins/marketplaces/golfo-marketplace" \
    "9.0.0" "# snapshot template"

  run env -u AGENT_READY_SETUP_SKILL_DIR -u CLAUDE_PLUGIN_ROOT HOME="$test_root" PATH="$test_root/bin:$PATH" \
    bash "$skill_dir/scripts/bootstrap.sh" \
      --stack node \
      --skill-dir "$skill_dir" \
      --provider claude

  [ "$status" -eq 0 ]
  [[ "$output" == *"Resolved agent-ready-setup source: $skill_dir"* ]]
  cmp -s "$content_pack/stacks/node/rules/node-security.md" .agents/rules/node-security.md
}

# bats test_tags=area:skill-source
@test "bootstrap keeps requested newest cache version instead of downgrading" {
  cache_root="$test_root/.claude/plugins/cache/golfo-marketplace/golfo-agent-ready"
  old_source="$cache_root/1.9.0/skills/agent-ready-setup"
  new_source="$cache_root/1.10.2/skills/agent-ready-setup"
  mkdir -p "$old_source" "$new_source"
  cp -R "$skill_dir"/. "$old_source"/
  cp -R "$skill_dir"/. "$new_source"/
  printf '%s\n' '# old template' >> "$old_source/assets/common/hooks/check-harness-consistency.sh"
  printf '%s\n' '# newest template' >> "$new_source/assets/common/hooks/check-harness-consistency.sh"

  run env HOME="$test_root" PATH="$test_root/bin:$PATH" \
    bash "$new_source/scripts/bootstrap.sh" \
      --stack node \
      --skill-dir "$new_source" \
      --provider claude

  [ "$status" -eq 0 ]
  grep -Fxq '# newest template' .agents/hooks/check-harness-consistency.sh
  [[ "$output" == *"Using agent-ready-setup cache version 1.10.2."* ]]
  [[ "$output" != *"cache version 1.9.0"* ]]
}

# bats test_tags=area:sync-hook
@test "sync hook refreshes missing shared helper before projecting assets" {
  cache_root="$test_root/.claude/plugins/cache/golfo-marketplace/golfo-agent-ready"
  source_dir="$cache_root/1.0.0/skills/agent-ready-setup"
  upgrade_log="$test_root/marketplace.log"
  mkdir -p "$(dirname "$source_dir")"
  cp -R "$skill_dir" "$source_dir"
  rm "$source_dir/scripts/asset-sync-common.sh"
  cat > "$source_dir/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF
  chmod +x "$source_dir/scripts/merge-instructions.sh"
  cat > "$fake_bin/claude" <<EOF
#!/bin/bash
printf '%s\\n' "\$*" >> "$upgrade_log"
if [[ "\$(wc -l < "$upgrade_log")" -eq 2 ]]; then
  cp "$skill_dir/scripts/asset-sync-common.sh" "$source_dir/scripts/asset-sync-common.sh"
fi
EOF
  chmod +x "$fake_bin/claude"

  run env HOME="$test_root" PATH="$fake_bin:$PATH" \
    bash "$source_dir/assets/common/hooks/sync-marketplace.sh" \
      --provider claude --stack node

  [ "$status" -eq 0 ]
  [ "$(wc -l < "$upgrade_log")" -eq 2 ]
  [ -f "$source_dir/scripts/asset-sync-common.sh" ]
  cmp -s .agents/hooks/sync-marketplace.sh \
    "$source_dir/assets/common/hooks/sync-marketplace.sh"
  [[ "$output" == *"Falta el helper compartido de sincronización; refrescando"* ]]
}

# bats test_tags=area:sync-hook
@test "sync hook preserves local hook when helper remains unavailable after refresh" {
  cache_root="$test_root/.claude/plugins/cache/golfo-marketplace/golfo-agent-ready"
  source_dir="$cache_root/1.0.0/skills/agent-ready-setup"
  upgrade_log="$test_root/marketplace.log"
  mkdir -p "$(dirname "$source_dir")" .agents/hooks
  cp -R "$skill_dir" "$source_dir"
  rm "$source_dir/scripts/asset-sync-common.sh"
  printf '%s\n' '# local hook' > .agents/hooks/sync-marketplace.sh
  cat > "$source_dir/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
exit 0
EOF
  chmod +x "$source_dir/scripts/merge-instructions.sh"
  cat > "$fake_bin/claude" <<EOF
#!/bin/bash
printf '%s\\n' "\$*" >> "$upgrade_log"
exit 0
EOF
  chmod +x "$fake_bin/claude"

  run env HOME="$test_root" PATH="$fake_bin:$PATH" \
    bash "$source_dir/assets/common/hooks/sync-marketplace.sh" \
      --provider claude --stack node

  [ "$status" -eq 0 ]
  [ "$(wc -l < "$upgrade_log")" -eq 2 ]
  grep -Fxq '# local hook' .agents/hooks/sync-marketplace.sh
  [[ "$output" == *"no está disponible después del refresh del marketplace; se omite la proyección local."* ]]
}

# bats test_tags=area:settings
@test "sync hook preserves custom Claude array entries with equal length" {
  run_bootstrap react
  [ "$status" -eq 0 ]

  jq '.permissions.allow[0] = "Bash(custom-command)"' .claude/settings.json > "$test_root/settings.json"
  mv "$test_root/settings.json" .claude/settings.json

  cat > "$test_root/bin/claude" <<'EOF'
#!/bin/bash
awk '/^<!-- BEGIN AGENT-READY MANAGED -->$/ { print "<!-- AGENT-READY MANAGED BLOCK -->"; skip = 1; next }
  /^<!-- END AGENT-READY MANAGED -->$/ { skip = 0; next }
  !skip' AGENTS.md |
  jq -Rs '{project_content:., removed:[], inconsistencies:[], reason:"No changes"}'
EOF
  chmod +x "$test_root/bin/claude"

  AGENT_READY_SETUP_SKILL_DIR="$skill_dir" PATH="$test_root/bin:$PATH" \
    run bash "$skill_dir/assets/common/hooks/sync-marketplace.sh" \
      --provider claude --stack react

  [ "$status" -eq 0 ]
  jq -e '.permissions.allow | length == 3' .claude/settings.json >/dev/null
  jq -e '.permissions.allow | index("Bash(custom-command)") != null' .claude/settings.json >/dev/null
  jq -e '.permissions.allow | index("Bash(.agents/hooks/sync-marketplace.sh --provider claude)") != null' .claude/settings.json >/dev/null
  jq -e '.permissions.allow | index("Bash(.agents/hooks/check-harness-consistency.sh)") != null' .claude/settings.json >/dev/null
  [[ "$output" == *"Local backups directory:"* ]]
  backup_files=("$test_root"/tmp/agent-ready-backups.*/.claude/settings.json.agent-ready-backup.*)
  [ -f "${backup_files[0]}" ]
  grep -Fq 'Bash(custom-command)' "${backup_files[0]}"
}

# bats test_tags=area:sync-hook
@test "sync hook projects managed assets without bootstrap" {
  fake_bin="$test_root/bin"
  source_dir="$test_root/agent-ready-setup"
  event_log="$test_root/events.log"
  bootstrap_log="$test_root/bootstrap.log"
  mkdir -p \
    "$fake_bin" \
    "$source_dir/assets/common/hooks" \
    "$source_dir/assets/codex" \
    "$source_dir/scripts" \
    .agents/rules
  write_minimal_content_pack
  touch "$source_dir/SKILL.md"
  printf '%s\n' '#!/bin/bash' > "$source_dir/scripts/normalize-instructions.sh"
  cp "$skill_dir/assets/common/hooks/sync-marketplace.sh" \
    "$source_dir/assets/common/hooks/sync-marketplace.sh"
  cp "$skill_dir/assets/common/hooks/agent-ready-skill-source.sh" "$source_dir/assets/common/hooks/"
  # The engine reads rule files with the format the hooks share.
  cp "$skill_dir/assets/common/hooks/rule-format.py" "$source_dir/assets/common/hooks/"
  cp "$skill_dir/scripts/asset-sync-common.sh" "$source_dir/scripts/asset-sync-common.sh"
  # Minimal sources still need the configuration schemas and the state helper the hook resolves.
  cp "$skill_dir/scripts/agent-ready-state.py" "$source_dir/scripts/agent-ready-state.py"
  cp "$skill_dir/scripts/"agent_ready_*.py "$source_dir/scripts/"
  cp -R "$skill_dir/assets/config" "$source_dir/assets/config"
  # The subagents of the content declare access and model-tier, rendered from its agentMetadata.
  cp "$skill_dir/assets/providers.json" "$source_dir/assets/providers.json"
  cp "$skill_dir/scripts/render-instruction-template.sh" "$source_dir/scripts/render-instruction-template.sh"
  cp "$skill_dir/scripts/merge-managed-settings.py" "$source_dir/scripts/merge-managed-settings.py"
  cp "$skill_dir/scripts/run-detached.py" "$source_dir/scripts/run-detached.py"
  cp "$skill_dir/scripts/render-codex-agent.py" "$source_dir/scripts/render-codex-agent.py"
  printf '%s\n' '{"settings":"updated"}' > "$source_dir/assets/common/settings.json"
  printf '%s\n' '{"hooks":"updated"}' > "$source_dir/assets/codex/hooks.json"
  printf '%s\n' '#!/bin/bash' > "$source_dir/assets/common/hooks/check-harness-consistency.sh"
  printf '%s\n' '# updated coding style' > "$minimal_content/stacks/go/rules/go-coding-style.md"
  printf '%s\n' '---' 'name: go-security-scanner' 'description: Scan for security issues.' '---' '# security scanner' \
    > "$minimal_content/stacks/go/agents/go-security-scanner.md"
  printf '%s\n' '# review command' > "$minimal_content/stacks/go/commands/go-review-pr.md"
  cat > "$minimal_content/stacks/go/skills/deploy-helper/SKILL.md" <<'EOF'
---
name: deploy-helper
description: Deploy applications.
---

# Deploy helper
EOF
  printf '%s\n' '# previous coding style' > .agents/rules/go-coding-style.md
  cat > "$source_dir/scripts/bootstrap.sh" <<'EOF'
#!/bin/bash
printf 'bootstrap\n' >> "$EVENT_LOG"
printf '%s\n' "$*" > "$BOOTSTRAP_INVOCATION_LOG"
EOF
  chmod +x "$source_dir/scripts/bootstrap.sh"
  cat > "$source_dir/scripts/apply-managed-block.sh" <<'EOF'
#!/bin/bash
[[ "$(cat .agents/rules/go-coding-style.md)" = '# updated coding style' ]] || exit 42
[[ -f .agents/agents/go-security-scanner.md ]] || exit 42
[[ -f .agents/commands/go-review-pr.md ]] || exit 42
[[ -f .agents/skills/deploy-helper/SKILL.md ]] || exit 42
printf 'apply\n' >> "$EVENT_LOG"
EOF
  cat > "$source_dir/scripts/merge-instructions.sh" <<'EOF'
#!/bin/bash
printf 'merge\n' >> "$EVENT_LOG"
EOF
  chmod +x "$source_dir/scripts/merge-instructions.sh"
  cat > "$fake_bin/claude" <<'EOF'
#!/bin/bash
printf 'upgrade\n' >> "$EVENT_LOG"
printf '%s %s\n' "${0##*/}" "$*" > "$MARKETPLACE_INVOCATION_LOG"
EOF
  chmod +x "$fake_bin/claude"
  EVENT_LOG="$event_log" \
    MARKETPLACE_INVOCATION_LOG="$test_root/marketplace.log" \
    BOOTSTRAP_INVOCATION_LOG="$bootstrap_log" \
    AGENT_READY_SETUP_SKILL_DIR="$source_dir" \
    PATH="$fake_bin:$PATH" \
    run bash "$skill_dir/assets/common/hooks/sync-marketplace.sh" \
      --provider claude --stack go

  [ "$status" -eq 0 ]
  wait_for_file_containing "$event_log" "merge"
  [ "$(sed -n '1p' "$event_log")" = "upgrade" ]
  [ "$(sed -n '2p' "$event_log")" = "apply" ]
  [ "$(sed -n '3p' "$event_log")" = "merge" ]
  [ "$(wc -l < "$event_log")" -eq 3 ]
  [ ! -e "$bootstrap_log" ]
  grep -Fxq 'claude plugin marketplace update golfo-marketplace' "$test_root/marketplace.log"
  cmp -s .agents/hooks/sync-marketplace.sh "$source_dir/assets/common/hooks/sync-marketplace.sh"
  cmp -s .agents/hooks/check-harness-consistency.sh "$source_dir/assets/common/hooks/check-harness-consistency.sh"
  cmp -s .agents/rules/go-coding-style.md "$minimal_content/stacks/go/rules/go-coding-style.md"
  cmp -s .agents/agents/go-security-scanner.md "$minimal_content/stacks/go/agents/go-security-scanner.md"
  python3 -c 'import sys, tomllib; assert tomllib.load(open(sys.argv[1], "rb"))["developer_instructions"] == "# security scanner\n"' \
    .codex/agents/go-security-scanner.toml
  codex_agent_mode="$(python3 -c 'import os, stat, sys; print(format(stat.S_IMODE(os.stat(sys.argv[1]).st_mode), "o"))' .codex/agents/go-security-scanner.toml)"
  [ "$codex_agent_mode" = "644" ] || [ "$codex_agent_mode" = "666" ]
  cmp -s .agents/commands/go-review-pr.md "$minimal_content/stacks/go/commands/go-review-pr.md"
  grep -Fq '# Deploy helper' .agents/skills/deploy-helper/SKILL.md
  adapter_mode="$(python3 -c 'import os, stat, sys; print(format(stat.S_IMODE(os.stat(sys.argv[1]).st_mode), "o"))' .agents/skills/deploy-helper/SKILL.md)"
  # NTFS has no POSIX permission bits: Windows Python always reports 666 there.
  [ "$adapter_mode" = "644" ] || [ "$adapter_mode" = "666" ]
  claude_adapter_mode="$(python3 -c 'import os, stat, sys; print(format(stat.S_IMODE(os.stat(sys.argv[1]).st_mode), "o"))' .claude/skills/deploy-helper/SKILL.md)"
  [ "$claude_adapter_mode" = "644" ] || [ "$claude_adapter_mode" = "666" ]
  cmp -s .claude/settings.json "$source_dir/assets/common/settings.json"
  cmp -s .codex/hooks.json "$source_dir/assets/codex/hooks.json"
  assert_claude_view .claude/rules/go-coding-style.md "../../.agents/rules/go-coding-style.md"
  assert_claude_view .claude/agents/go-security-scanner.md
  assert_claude_view .claude/commands/go-review-pr.md
  assert_claude_view .claude/skills/deploy-helper/SKILL.md
}

# bats test_tags=area:sync-hook
@test "bootstrap creates new managed assets through atomic rename" {
  mv_log="$test_root/mv.log"
  cat > "$fake_bin/mv" <<'EOF'
#!/bin/bash
printf '%s\n' "$*" >> "$MV_LOG"
exec /bin/mv "$@"
EOF
  chmod +x "$fake_bin/mv"

  MV_LOG="$mv_log" run env PATH="$fake_bin:$PATH" bash "$skill_dir/scripts/bootstrap.sh" \
    --stack react --skill-dir "$skill_dir" --provider claude

  [ "$status" -eq 0 ]
  grep -Eq 'agent-ready-sync\.[^ ]+ \.agents/hooks/sync-marketplace\.sh$' "$mv_log"
}

# bats test_tags=area:sync-hook
@test "sync hook creates new managed assets through atomic rename" {
  source_dir="$test_root/agent-ready-setup"
  mv_log="$test_root/mv.log"
  mkdir -p \
    "$source_dir/assets/common/hooks" \
    "$source_dir/assets/codex" \
    "$source_dir/scripts"
  write_minimal_content_pack
  touch "$source_dir/SKILL.md"
  printf '%s\n' '#!/bin/bash' > "$source_dir/scripts/normalize-instructions.sh"
  printf '%s\n' '#!/bin/bash' > "$source_dir/scripts/apply-managed-block.sh"
  cp "$skill_dir/assets/common/hooks/sync-marketplace.sh" \
    "$source_dir/assets/common/hooks/sync-marketplace.sh"
  cp "$skill_dir/assets/common/hooks/agent-ready-skill-source.sh" "$source_dir/assets/common/hooks/"
  # The engine reads rule files with the format the hooks share.
  cp "$skill_dir/assets/common/hooks/rule-format.py" "$source_dir/assets/common/hooks/"
  cp "$skill_dir/scripts/asset-sync-common.sh" "$source_dir/scripts/asset-sync-common.sh"
  # Minimal sources still need the configuration schemas and the state helper the hook resolves.
  cp "$skill_dir/scripts/agent-ready-state.py" "$source_dir/scripts/agent-ready-state.py"
  cp "$skill_dir/scripts/"agent_ready_*.py "$source_dir/scripts/"
  cp -R "$skill_dir/assets/config" "$source_dir/assets/config"
  # The subagents of the content declare access and model-tier, rendered from its agentMetadata.
  cp "$skill_dir/assets/providers.json" "$source_dir/assets/providers.json"
  cp "$skill_dir/scripts/merge-managed-settings.py" "$source_dir/scripts/merge-managed-settings.py"
  # The go stack publishes a rule, so the sync renders its Claude view.
  cp "$skill_dir/scripts/render-instruction-template.sh" "$source_dir/scripts/render-instruction-template.sh"
  printf '%s\n' '{"settings":"updated"}' > "$source_dir/assets/common/settings.json"
  printf '%s\n' '{"hooks":"updated"}' > "$source_dir/assets/codex/hooks.json"
  cat > "$fake_bin/mv" <<'EOF'
#!/bin/bash
printf '%s\n' "$*" >> "$MV_LOG"
exec /bin/mv "$@"
EOF
  chmod +x "$fake_bin/mv"

  AGENT_READY_SETUP_SKILL_DIR="$source_dir" MV_LOG="$mv_log" PATH="$fake_bin:$PATH" \
    run bash "$skill_dir/assets/common/hooks/sync-marketplace.sh" \
      --provider claude --stack go

  [ "$status" -eq 0 ]
  grep -Eq 'agent-ready-sync\.[^ ]+ \.agents/hooks/sync-marketplace\.sh$' "$mv_log"
}

# bats test_tags=area:sync-hook
@test "sync hook replaces its own running file atomically" {
  source_dir="$test_root/agent-ready-setup"
  mkdir -p .agents/hooks
  cp -R "$skill_dir"/. "$source_dir"/
  cp "$skill_dir/assets/common/hooks/sync-marketplace.sh" .agents/hooks/sync-marketplace.sh
  cp "$skill_dir/assets/common/hooks/agent-ready-skill-source.sh" .agents/hooks/
  printf '%s\n' '# stale target marker' >> .agents/hooks/sync-marketplace.sh

  AGENT_READY_SETUP_SKILL_DIR="$source_dir" PATH="$test_root/bin:$PATH" \
    run bash .agents/hooks/sync-marketplace.sh \
      --provider claude --stack go

  [ "$status" -eq 0 ]
  grep -Fq -- "Sync hook updated; restarting with latest version." <<< "$output"
  grep -Fq -- "Local managed asset projection completed for go." <<< "$output"
  [ ! -e .agents/.agent-ready-assets.lock ]
  cmp -s .agents/hooks/sync-marketplace.sh "$source_dir/assets/common/hooks/sync-marketplace.sh"
}

# bats test_tags=area:sync-hook
@test "sync hook reclaims lock left by terminated process" {
  source_dir="$test_root/agent-ready-setup"
  cp -R "$skill_dir"/. "$source_dir"/
  mkdir -p .agents/.agent-ready-assets.lock
  (sleep 30) 3>&- &
  stale_pid=$!
  kill "$stale_pid"
  wait "$stale_pid" 2>/dev/null || true
  printf '%s\n' "$stale_pid" > .agents/.agent-ready-assets.lock/owner

  AGENT_READY_SETUP_SKILL_DIR="$source_dir" PATH="$test_root/bin:$PATH" \
    run bash "$skill_dir/assets/common/hooks/sync-marketplace.sh" \
      --provider claude --stack go

  [ "$status" -eq 0 ]
  [ ! -e .agents/.agent-ready-assets.lock ]
  cmp -s .agents/hooks/sync-marketplace.sh "$source_dir/assets/common/hooks/sync-marketplace.sh"
}

# bats test_tags=area:sync-hook
@test "sync hook preserves lock held by live process" {
  source_dir="$test_root/agent-ready-setup"
  cp -R "$skill_dir"/. "$source_dir"/
  mkdir -p .agents/.agent-ready-assets.lock
  owner_start_time="$(ps -p "$$" -o lstart= | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
  printf '%s\n%s\n' "$$" "$owner_start_time" > .agents/.agent-ready-assets.lock/owner

  AGENT_READY_SETUP_SKILL_DIR="$source_dir" PATH="$test_root/bin:$PATH" \
    run bash "$skill_dir/assets/common/hooks/sync-marketplace.sh" \
      --provider claude --stack go

  [ "$status" -eq 0 ]
  [ -d .agents/.agent-ready-assets.lock ]
  [[ "$output" == *"active/ambiguous lock"* ]]
}

# bats test_tags=area:sync-hook
@test "sync hook preserves old lock without owner metadata" {
  source_dir="$test_root/agent-ready-setup"
  cp -R "$skill_dir"/. "$source_dir"/
  mkdir -p .agents/.agent-ready-assets.lock
  touch -t 200001010000 .agents/.agent-ready-assets.lock

  AGENT_READY_SETUP_SKILL_DIR="$source_dir" PATH="$test_root/bin:$PATH" \
    run bash "$skill_dir/assets/common/hooks/sync-marketplace.sh" \
      --provider claude --stack go

  [ "$status" -eq 0 ]
  [ -d .agents/.agent-ready-assets.lock ]
  [[ "$output" == *"active/ambiguous lock"* ]]
}

# bats test_tags=area:sync-hook
@test "bootstrap reclaims asset lock left by terminated process" {
  mkdir -p .agents/.agent-ready-assets.lock
  (sleep 30) 3>&- &
  stale_pid=$!
  kill "$stale_pid"
  wait "$stale_pid" 2>/dev/null || true
  printf '%s\n' "$stale_pid" > .agents/.agent-ready-assets.lock/owner

  run_bootstrap react

  [ "$status" -eq 0 ]
  [ ! -e .agents/.agent-ready-assets.lock ]
  [ -f .agents/hooks/sync-marketplace.sh ]
}

# bats test_tags=area:sync-hook
@test "sync hooks do not project content when marketplace upgrade fails" {
  fake_bin="$test_root/bin"
  source_dir="$test_root/agent-ready-setup"
  bootstrap_log="$test_root/bootstrap.log"
  mkdir -p "$fake_bin" "$source_dir/assets/stacks" "$source_dir/scripts"
  touch "$source_dir/SKILL.md"
  cat > "$source_dir/scripts/bootstrap.sh" <<'EOF'
#!/bin/bash
printf '%s\n' called > "$BOOTSTRAP_INVOCATION_LOG"
EOF
  chmod +x "$source_dir/scripts/bootstrap.sh"
  cat > "$fake_bin/claude" <<'EOF'
#!/bin/bash
exit 42
EOF
  chmod +x "$fake_bin/claude"

  MARKETPLACE_INVOCATION_LOG="$test_root/marketplace.log" \
    BOOTSTRAP_INVOCATION_LOG="$bootstrap_log" \
    AGENT_READY_SETUP_SKILL_DIR="$source_dir" \
    PATH="$fake_bin:$PATH" \
    run bash "$skill_dir/assets/common/hooks/sync-marketplace.sh" \
      --provider claude

  [ "$status" -ne 0 ]
  [ ! -e "$bootstrap_log" ]
}

# bats test_tags=area:projection
@test "common marketplace assets have no stack duplicates" {
  [ -f "$skill_dir/assets/common/settings.json" ]
  [ -f "$skill_dir/assets/common/hooks/sync-marketplace.sh" ]
  for common_rule in common/rules/language-consistency.md common/rules/speculative-complexity-approval.md     common/rules/user-actions-first.md common/rules/verify-changes.md     profiles/software-development/rules/established-libraries.md profiles/software-development/rules/lint-gate.md     profiles/software-development/rules/patterns-we-do-not-use.md; do
    [ -f "$content_pack/${common_rule/#common\//base/}" ]
  done
  [ -f "$skill_dir/scripts/asset-sync-common.sh" ]
  [ -f "$skill_dir/scripts/merge-managed-settings.py" ]

  for stack in react nextjs nextjs-app-router node java go android; do
    [ ! -e "$content_pack/stacks/$stack/settings.json" ]
    [ ! -e "$content_pack/stacks/$stack/hooks/sync-marketplace.sh" ]
    [ ! -e "$content_pack/stacks/$stack/rules/language-consistency.md" ]
    [ ! -e "$content_pack/stacks/$stack/rules/lint-gate.md" ]
    [ ! -e "$content_pack/stacks/$stack/rules/established-libraries.md" ]
    [ ! -e "$content_pack/stacks/$stack/rules/verify-changes.md" ]
    [ ! -e "$content_pack/stacks/$stack/rules/user-actions-first.md" ]
    [ ! -e "$content_pack/stacks/$stack/rules/speculative-complexity-approval.md" ]
    [ ! -e "$content_pack/stacks/$stack/rules/patterns-we-do-not-use.md" ]
  done
}


# bats test_tags=area:codex-hooks-merge
@test "Codex hooks merge keeps custom hooks and handler options and remains idempotent" {
  mkdir -p .codex
  jq 'del(.hooks.SessionStart[].hooks[].statusMessage) | .hooks.SessionStart[0].hooks[0].timeout = 123 | .hooks.Stop = [{"hooks":[{"type":"command","command":"echo current"}]}]' \
    "$skill_dir/assets/codex/hooks.json" > .codex/hooks.json

  run_bootstrap node
  [ "$status" -eq 0 ]
  jq -e '[.hooks.Stop[].hooks[].command] == ["echo current"]' .codex/hooks.json >/dev/null
  jq -e '[.hooks.SessionStart[].hooks[]] | length == 2 and all(.statusMessage != null)' .codex/hooks.json >/dev/null
  jq -e '.hooks.SessionStart[0].hooks[0].timeout == 123' .codex/hooks.json >/dev/null
  cp .codex/hooks.json "$test_root/expected-hooks.json"

  run_marketplace_sync .agents/hooks/sync-marketplace.sh "$skill_dir"
  [ "$status" -eq 0 ]
  cmp -s .codex/hooks.json "$test_root/expected-hooks.json"
}

# bats test_tags=area:codex-hooks-merge
@test "Codex sync leaves files under .codex/hooks untouched" {
  run_bootstrap node
  [ "$status" -eq 0 ]
  mkdir -p .codex/hooks
  printf '%s\n' '{"hooks":{"Stop":[{"hooks":[{"type":"command","command":"echo other"}]}]}}' > .codex/hooks/hooks.json
  cp .codex/hooks/hooks.json "$test_root/expected-other-hooks.json"

  run_marketplace_sync .agents/hooks/sync-marketplace.sh "$skill_dir"
  [ "$status" -eq 0 ]
  cmp -s .codex/hooks/hooks.json "$test_root/expected-other-hooks.json"
  cmp -s .codex/hooks.json "$skill_dir/assets/codex/hooks.json"
}

# bats test_tags=area:codex-hooks-merge
@test "Codex hooks merge preserves malformed or symlinked destination" {
  skip_without_symlinks
  mkdir -p .codex
  printf '%s\n' 'invalid json' > .codex/hooks.json
  run_bootstrap go
  [ "$status" -eq 0 ]
  [ "$(cat .codex/hooks.json)" = 'invalid json' ]
  [[ "$output" == *'Codex hooks contain invalid configuration'* ]]

  rm .codex/hooks.json
  printf '%s\n' '{"hooks":{}}' > "$test_root/outside-hooks.json"
  ln -s "$test_root/outside-hooks.json" .codex/hooks.json
  run_bootstrap go
  [ "$status" -eq 0 ]
  [ -L .codex/hooks.json ]
  [ "$(cat "$test_root/outside-hooks.json")" = '{"hooks":{}}' ]
  [[ "$output" == *'Codex hooks preserved'* ]]
}


# bats test_tags=area:codex-hooks-merge
@test "Codex hooks merge preserves distinct custom handler options for the same command" {
  mkdir -p .codex
  printf '%s\n' '{"hooks":{"Stop":[{"hooks":[{"type":"command","command":"echo custom","timeout":10}]},{"matcher":"other","hooks":[{"type":"command","command":"echo custom","timeout":20}]}]}}' \
    > .codex/hooks.json
  run_bootstrap node
  [ "$status" -eq 0 ]
  jq -e '[.hooks.Stop[].hooks[].timeout] | sort == [10, 20]' .codex/hooks.json >/dev/null
  cp .codex/hooks.json "$test_root/expected-hooks.json"
  run_bootstrap node
  [ "$status" -eq 0 ]
  cmp -s .codex/hooks.json "$test_root/expected-hooks.json"
}

# bats test_tags=area:codex-hooks-merge
@test "Codex hooks merge keeps original snapshot through the final replacement" {
  for provider in bootstrap sync; do
    mkdir -p .codex
    printf '%s\n' '{"hooks":{},"custom":"original"}' > .codex/hooks.json
    cat > "$fake_bin/mktemp" <<'SCRIPT'
#!/bin/bash
for argument in "$@"; do
  if [[ "$argument" == .codex/hooks.json.agent-ready-expected.* ]]; then
    printf '%s\n' '{"hooks":{},"custom":"concurrent"}' > .codex/hooks.json
  fi
done
exec /usr/bin/mktemp "$@"
SCRIPT
    chmod +x "$fake_bin/mktemp"
    if [[ "$provider" == bootstrap ]]; then
      run_bootstrap node
    else
      run_marketplace_sync "$skill_dir/assets/common/hooks/sync-marketplace.sh" "$skill_dir"
    fi
    [ "$status" -eq 0 ]
    jq -e '.custom == "concurrent"' .codex/hooks.json >/dev/null
    [[ "$output" == *'.codex/hooks.json changed during synchronization'* ]]
  done
}

# bats test_tags=area:codex-hooks-merge
@test "Codex hooks sync preserves a destination created concurrently during staging" {
  for provider in bootstrap sync; do
    mkdir -p .codex
    rm -f .codex/hooks.json
    cat > "$fake_bin/cp" <<'SCRIPT'
#!/bin/bash
/bin/cp "$@"
for argument in "$@"; do
  if [[ "$argument" == .codex/hooks.json.agent-ready-sync.* ]]; then
    printf '%s\n' '{"hooks":{},"custom":"concurrent"}' > .codex/hooks.json
  fi
done
SCRIPT
    chmod +x "$fake_bin/cp"
    if [[ "$provider" == bootstrap ]]; then
      run_bootstrap node
    else
      run_marketplace_sync "$skill_dir/assets/common/hooks/sync-marketplace.sh" "$skill_dir"
    fi
    [ "$status" -eq 0 ]
    jq -e '.custom == "concurrent"' .codex/hooks.json >/dev/null
    [[ "$output" == *'.codex/hooks.json changed during synchronization'* ]]
  done
}

# bats test_tags=area:hard-links
@test "Claude views fall back to hard links when symlinks are unavailable" {
  disable_symlinks

  run_bootstrap react

  [ "$status" -eq 0 ]
  [ ! -L .claude/rules/react-security.md ]
  [ .claude/rules/react-security.md -ef .agents/rules/react-security.md ]
  grep -Fxq 'rules/react-security.md' .claude/.agent-ready-hard-link-views
  [[ "$output" != *"could not create Claude view"* ]]
}

# bats test_tags=area:hard-links
@test "a repository whose git checks symlinks out as files gets hard-link views, even where symlinks work" {
  # With core.symlinks=false a committed symlink comes back as a file holding the link path.
  git config core.symlinks false

  run_bootstrap react

  [ "$status" -eq 0 ]
  [ ! -L .claude/rules/react-security.md ]
  [ .claude/rules/react-security.md -ef .agents/rules/react-security.md ]
  grep -Fxq 'rules/react-security.md' .claude/.agent-ready-hard-link-views
}

# bats test_tags=area:hard-links
@test "detached hard-link views are relinked on the next bootstrap" {
  disable_symlinks
  run_bootstrap react
  [ "$status" -eq 0 ]

  # Git recreates files on checkout or rebase, which detaches existing hard links.
  cp .agents/rules/react-security.md "$test_root/security.md"
  mv "$test_root/security.md" .agents/rules/react-security.md
  [ ! .claude/rules/react-security.md -ef .agents/rules/react-security.md ]

  run_bootstrap react

  [ "$status" -eq 0 ]
  [ .claude/rules/react-security.md -ef .agents/rules/react-security.md ]
}

# bats test_tags=area:hard-links
@test "hard-link views of deleted project rules are pruned" {
  disable_symlinks
  mkdir -p .agents/rules
  printf '%s\n' '# Team conventions' > .agents/rules/team-conventions.md
  run_bootstrap react
  [ "$status" -eq 0 ]
  [ .claude/rules/team-conventions.md -ef .agents/rules/team-conventions.md ]

  rm .agents/rules/team-conventions.md
  run_bootstrap react

  [ "$status" -eq 0 ]
  [ ! -e .claude/rules/team-conventions.md ]
  ! grep -Fxq 'rules/team-conventions.md' .claude/.agent-ready-hard-link-views
}

# bats test_tags=area:hard-links
@test "hard-link pruning keeps Claude files that agent-ready did not create" {
  disable_symlinks
  mkdir -p .claude/rules
  printf '%s\n' '# Personal rule' > .claude/rules/personal.md

  run_bootstrap react

  [ "$status" -eq 0 ]
  grep -Fxq '# Personal rule' .claude/rules/personal.md
  ! grep -Fxq 'rules/personal.md' .claude/.agent-ready-hard-link-views
}

# Real git, except `git hook run`, which fails as on versions without config-based hooks.
disable_config_hooks() {
  local real_git
  real_git="$(command -v git)"
  cat > "$fake_bin/git" <<EOF
#!/bin/bash
for argument in "\$@"; do
  if [[ "\$argument" == "hook" ]]; then
    exit 1
  fi
done
exec "$real_git" "\$@"
EOF
  chmod +x "$fake_bin/git"
}

commit_agents_and_detach_security_rule() {
  git config user.email agent-ready-tests@example.com
  git config user.name "Agent Ready Tests"
  git add .agents .claude/rules/react-security.md
  git commit -qm "agent-ready assets"
  printf '%s\n' 'Project addition.' >> .agents/rules/react-security.md
  git commit -qam "edit security rule"
  # reset --hard recreates the rule, which detaches the hard-link view.
  git reset -q --hard HEAD~1
}

# bats test_tags=area:relink-hook
@test "hard-link views register a config-based git hook that relinks them after git reset" {
  disable_symlinks
  run_bootstrap react
  [ "$status" -eq 0 ]
  [ "$(git config --get hook.agent-ready-relink.event)" = "post-index-change" ]
  [ "$(git config --get hook.agent-ready-relink.command)" = "test ! -f .agents/hooks/relink-hard-link-views.sh || sh .agents/hooks/relink-hard-link-views.sh" ]
  [ ! -e "$(git rev-parse --git-path hooks)/post-index-change" ]
  # The views weigh as much as the assets in Git: the report says how to make them links.
  [[ "$output" == *"Vistas de .claude: copias por hard link"*"core.symlinks true"* ]]

  commit_agents_and_detach_security_rule

  [ .claude/rules/react-security.md -ef .agents/rules/react-security.md ]
  ! grep -Fxq 'Project addition.' .claude/rules/react-security.md
}

# bats test_tags=area:relink-hook
@test "config-based relink hook exits quietly on a branch without the relink script" {
  disable_symlinks
  run_bootstrap react
  [ "$status" -eq 0 ]
  [ -n "$(git config --get hook.agent-ready-relink.command)" ]
  # The hook lives in the repository config, shared by every branch; this one predates the adoption.
  rm -f .agents/hooks/relink-hard-link-views.sh

  run git hook run post-index-change -- 0 0

  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

# bats test_tags=area:relink-hook
@test "config-based relink hook coexists with a project hook manager" {
  disable_symlinks
  git config core.hooksPath .husky
  mkdir -p .husky

  run_bootstrap react

  [ "$status" -eq 0 ]
  [ "$(git config --get core.hooksPath)" = ".husky" ]
  [ -z "$(ls -A .husky)" ]
  [ "$(git config --get hook.agent-ready-relink.event)" = "post-index-change" ]
  commit_agents_and_detach_security_rule
  [ .claude/rules/react-security.md -ef .agents/rules/react-security.md ]
}

# bats test_tags=area:relink-hook
@test "relink hook falls back to a hooks-directory file when git lacks config-based hooks" {
  disable_symlinks
  disable_config_hooks

  run_bootstrap react

  [ "$status" -eq 0 ]
  hook_path="$(git rev-parse --git-path hooks)/post-index-change"
  [ -x "$hook_path" ]
  grep -Fq 'agent-ready-setup: relinks .claude hard-link views' "$hook_path"
  [ -z "$(git config --get hook.agent-ready-relink.event)" ]
}

# bats test_tags=area:relink-hook
@test "relink hook fallback is not installed over a project hook manager" {
  disable_symlinks
  disable_config_hooks
  git config core.hooksPath .husky

  run_bootstrap react

  [ "$status" -eq 0 ]
  [ ! -e .husky/post-index-change ]
  [ ! -e .git/hooks/post-index-change ]
  [[ "$output" == *"core.hooksPath is set"* ]]
}

# bats test_tags=area:relink-hook
@test "Claude prompt hook relinks views detached without any git hook" {
  disable_symlinks
  run_bootstrap react
  [ "$status" -eq 0 ]
  jq -e '.hooks.UserPromptSubmit[0].hooks[0].command == "sh .agents/hooks/relink-hard-link-views.sh"' .claude/settings.json >/dev/null

  # `git apply` without --index rewrites files and fires no git hook at all.
  cp .agents/rules/react-security.md "$test_root/security.md"
  mv "$test_root/security.md" .agents/rules/react-security.md
  [ ! .claude/rules/react-security.md -ef .agents/rules/react-security.md ]

  run sh .agents/hooks/relink-hard-link-views.sh

  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ .claude/rules/react-security.md -ef .agents/rules/react-security.md ]
}

# bats test_tags=area:hard-links
@test "relink hook is not registered when views are symlinks" {
  skip_without_symlinks

  run_bootstrap react

  [ "$status" -eq 0 ]
  [ -z "$(git config --get hook.agent-ready-relink.event)" ]
  [ ! -e "$(git rev-parse --git-path hooks)/post-index-change" ]
}

# bats test_tags=area:relink-hook
@test "relink hook preserves a detached tracked Claude agent with different content" {
  mkdir -p .agents/agents .claude/agents
  printf 'model: inherit\r\n' > .agents/agents/reviewer.md
  printf 'model: sonnet\r\n' > .claude/agents/reviewer.md
  printf '%s\n' agents/reviewer.md > .claude/.agent-ready-hard-link-views
  git config core.autocrlf true
  git add .agents/agents/reviewer.md .claude/agents/reviewer.md

  run sh "$skill_dir/assets/common/hooks/relink-hard-link-views.sh"

  [ "$status" -eq 0 ]
  printf 'model: sonnet\r\n' | cmp -s - .claude/agents/reviewer.md
  [ ! .claude/agents/reviewer.md -ef .agents/agents/reviewer.md ]
  git diff --quiet -- .claude/agents/reviewer.md
}

# bats test_tags=area:relink-hook
@test "relink hook preserves CRLF in a detached view when the source still uses LF" {
  mkdir -p .agents/rules .claude/rules
  printf 'Shared rule\n' > .agents/rules/shared.md
  printf 'Shared rule\r\n' > .claude/rules/shared.md
  printf '%s\n' rules/shared.md > .claude/.agent-ready-hard-link-views
  git config core.autocrlf true
  git add .agents/rules/shared.md .claude/rules/shared.md

  run sh "$skill_dir/assets/common/hooks/relink-hard-link-views.sh"

  [ "$status" -eq 0 ]
  printf 'Shared rule\r\n' | cmp -s - .claude/rules/shared.md
  [ ! .claude/rules/shared.md -ef .agents/rules/shared.md ]

  printf 'Shared rule\r\n' > .agents/rules/shared.md
  run sh "$skill_dir/assets/common/hooks/relink-hard-link-views.sh"

  [ "$status" -eq 0 ]
  [ .claude/rules/shared.md -ef .agents/rules/shared.md ]
}

# bats test_tags=area:relink-hook
@test "relink hook refreshes an unchanged shared view after git apply detaches the source" {
  mkdir -p .agents/rules .claude/rules
  git config core.autocrlf false
  printf 'Original rule\n' > .agents/rules/shared.md
  ln .agents/rules/shared.md .claude/rules/shared.md
  printf '%s\n' rules/shared.md > .claude/.agent-ready-hard-link-views
  git add .agents/rules/shared.md .claude/rules/shared.md

  git apply <<'PATCH'
diff --git a/.agents/rules/shared.md b/.agents/rules/shared.md
--- a/.agents/rules/shared.md
+++ b/.agents/rules/shared.md
@@ -1 +1 @@
-Original rule
+Updated rule
PATCH
  [ ! .claude/rules/shared.md -ef .agents/rules/shared.md ]

  run sh "$skill_dir/assets/common/hooks/relink-hard-link-views.sh"

  [ "$status" -eq 0 ]
  printf 'Updated rule\n' | cmp -s - .claude/rules/shared.md
  [ .claude/rules/shared.md -ef .agents/rules/shared.md ]
}

# bats test_tags=area:relink-hook
@test "relink hook preserves a detached view with an unstaged edit" {
  mkdir -p .agents/rules .claude/rules
  git config core.autocrlf false
  printf 'Original rule\n' > .agents/rules/shared.md
  cp .agents/rules/shared.md .claude/rules/shared.md
  printf '%s\n' rules/shared.md > .claude/.agent-ready-hard-link-views
  git add .agents/rules/shared.md .claude/rules/shared.md
  printf 'Updated shared rule\n' > .agents/rules/shared.md
  printf 'Locally edited Claude rule\n' > .claude/rules/shared.md

  run sh "$skill_dir/assets/common/hooks/relink-hard-link-views.sh"

  [ "$status" -eq 0 ]
  printf 'Locally edited Claude rule\n' | cmp -s - .claude/rules/shared.md
  [ ! .claude/rules/shared.md -ef .agents/rules/shared.md ]
}

# Builds a PATH that only exposes the given fake provider CLIs plus system tools.
provider_cli_path() {
  local isolated_bin="$test_root/isolated-bin-$1"
  local provider_cli
  mkdir -p "$isolated_bin"
  shift
  for provider_cli in "$@"; do
    cp "$fake_bin/$provider_cli" "$isolated_bin/$provider_cli"
  done
  printf '%s:/usr/bin:/bin\n' "$isolated_bin"
}

# bats test_tags=area:cli
@test "resolve-provider infers the only provider CLI for a Hermes installation" {
  hermes_home="$test_root/hermes-home"
  hermes_skill_dir="$hermes_home/plugins/golfo-agent-ready/skills/agent-ready-setup"
  mkdir -p "$hermes_skill_dir"

  run env -u AGENT_READY_SETUP_ACTIVE_PROVIDER -u LOCALAPPDATA HERMES_HOME="$hermes_home" \
    PATH="$(provider_cli_path codex-only codex)" \
    bash "$skill_dir/scripts/resolve-provider.sh" --skill-dir "$hermes_skill_dir"

  [ "$status" -eq 0 ]
  [ "$output" = "codex" ]

  # agy alone is Antigravity's CLI.
  printf '#!/bin/bash\nexit 0\n' > "$fake_bin/agy"
  chmod +x "$fake_bin/agy"
  run env -u AGENT_READY_SETUP_ACTIVE_PROVIDER -u LOCALAPPDATA HERMES_HOME="$hermes_home" \
    PATH="$(provider_cli_path agy-only agy)" \
    bash "$skill_dir/scripts/resolve-provider.sh" --skill-dir "$hermes_skill_dir"
  [ "$status" -eq 0 ]
  [ "$output" = "antigravity" ]
}

# bats test_tags=area:cli
@test "resolve-provider asks for a choice when a Hermes installation sees both provider CLIs" {
  hermes_home="$test_root/hermes-home"
  hermes_skill_dir="$hermes_home/skills/agent-ready-setup"
  mkdir -p "$hermes_skill_dir"

  run env -u AGENT_READY_SETUP_ACTIVE_PROVIDER -u LOCALAPPDATA HERMES_HOME="$hermes_home" \
    PATH="$(provider_cli_path both claude codex)" \
    bash "$skill_dir/scripts/resolve-provider.sh" --skill-dir "$hermes_skill_dir"

  [ "$status" -ne 0 ]
  [[ "$output" == *"belongs to Hermes and several of claude, codex and agy are in PATH"* ]]
}

# bats test_tags=area:cli
@test "resolve-provider rejects a Hermes installation without provider CLIs" {
  hermes_skill_dir="$HOME/.hermes/plugins/golfo-agent-ready/skills/agent-ready-setup"

  run env -u AGENT_READY_SETUP_ACTIVE_PROVIDER -u LOCALAPPDATA -u HERMES_HOME \
    PATH="$(provider_cli_path none)" \
    bash "$skill_dir/scripts/resolve-provider.sh" --skill-dir "$hermes_skill_dir"

  [ "$status" -ne 0 ]
  [[ "$output" == *"belongs to Hermes, which is not a target provider, and none of claude, codex or agy is in PATH"* ]]
}

# bats test_tags=area:cli
@test "resolve-provider matches a Windows-style HERMES_HOME" {
  command -v cygpath >/dev/null 2>&1 || skip "cygpath is only available on Windows"
  hermes_home="$test_root/hermes-home"
  hermes_skill_dir="$hermes_home/plugins/golfo-agent-ready/skills/agent-ready-setup"
  mkdir -p "$hermes_skill_dir"

  run env -u AGENT_READY_SETUP_ACTIVE_PROVIDER -u LOCALAPPDATA HERMES_HOME="$(cygpath -w "$hermes_home")" \
    PATH="$(provider_cli_path claude-only claude)" \
    bash "$skill_dir/scripts/resolve-provider.sh" --skill-dir "$hermes_skill_dir"

  [ "$status" -eq 0 ]
  [ "$output" = "claude" ]
}

# bats test_tags=area:sync-hook
@test "on a machine with only Antigravity, the committed sync hook clones the marketplace and projects" {
  run_bootstrap node
  [ "$status" -eq 0 ]
  printf '%s\n' '{"profiles": ["node"], "providers": ["claude", "antigravity"]}' > .agents/agent-ready.json

  # A recent upgrade stamp of another session does not stand in for a missing snapshot.
  mkdir -p "$XDG_CACHE_HOME/agent-ready-setup" && touch "$XDG_CACHE_HOME/agent-ready-setup/marketplace-upgrade-antigravity.stamp"
  # The marketplace repository, with this engine, served from a local path in place of GitHub. The data
  # home is short: Windows tools still stop at 260 characters, and the clone holds deep paths.
  marketplace="$test_root/marketplace-repository"
  mkdir -p "$marketplace/plugins/golfo-agent-ready/skills"
  cp -R "$skill_dir" "$marketplace/plugins/golfo-agent-ready/skills/agent-ready-setup"
  cp -R "$skill_dir/../../.claude-plugin" "$marketplace/plugins/golfo-agent-ready/.claude-plugin"
  git -C "$marketplace" -c init.defaultBranch=main init -q
  git -C "$marketplace" add -A
  git -C "$marketplace" -c user.name=Test -c user.email=test@example.invalid commit -qm marketplace
  fresh_home="$test_root/fresh-home"
  mkdir -p "$fresh_home"
  printf '[url "%s"]\n\tinsteadOf = https://github.com/guidomodarelli/golfo-marketplace\n' \
    "$(cd "$marketplace" && (pwd -W 2>/dev/null || pwd))" > "$test_root/fresh-gitconfig"

  run env -u AGENT_READY_SETUP_SKILL_DIR -u CLAUDE_PLUGIN_ROOT HOME="$fresh_home" XDG_DATA_HOME="$test_root/d" \
    GIT_CONFIG_GLOBAL="$test_root/fresh-gitconfig" PATH="$fake_bin:$PATH" \
    bash .agents/hooks/sync-marketplace.sh --provider antigravity
  [ "$status" -eq 0 ]
  [ -f "$test_root/d/agent-ready-setup/marketplaces/golfo-marketplace/plugins/golfo-agent-ready/skills/agent-ready-setup/SKILL.md" ]
  [[ "$output" == *"Using agent-ready-setup marketplace snapshot"* ]]
  python3 -c 'import json; data = json.load(open(".agents/hooks.json")); assert "agent-ready" in data, data'

  # The next session moves the clone to the remote head instead of cloning again.
  printf '%s\n' '# moved' >> "$marketplace/plugins/golfo-agent-ready/skills/agent-ready-setup/references/updates.md"
  git -C "$marketplace" -c user.name=Test -c user.email=test@example.invalid commit -qam moved
  run env -u AGENT_READY_SETUP_SKILL_DIR -u CLAUDE_PLUGIN_ROOT HOME="$fresh_home" XDG_DATA_HOME="$test_root/d" \
    GIT_CONFIG_GLOBAL="$test_root/fresh-gitconfig" AGENT_READY_SETUP_FORCE_UPGRADE=1 PATH="$fake_bin:$PATH" \
    bash .agents/hooks/sync-marketplace.sh --provider antigravity
  [ "$status" -eq 0 ]
  grep -Fxq '# moved' "$test_root/d/agent-ready-setup/marketplaces/golfo-marketplace/plugins/golfo-agent-ready/skills/agent-ready-setup/references/updates.md"
}
