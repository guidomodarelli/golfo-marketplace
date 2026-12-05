#!/usr/bin/env bats

setup() {
  repository_root="$(cd "$BATS_TEST_DIRNAME/.." && pwd)"
  test_root="$(mktemp -d)"
  repo_dir="$test_root/repo"
  mkdir -p "$repo_dir/scripts" "$repo_dir/plugins/golfo-agent-ready/.claude-plugin" "$repo_dir/plugins/golfo-agent-ready/.codex-plugin" \
    "$repo_dir/plugins/golfo-agent-ready/skills/agent-ready-setup/scripts" "$repo_dir/plugins/golfo-kit/skills/vivid-visual-output"
  cp "$repository_root/scripts/detect-test-areas.js" "$repo_dir/scripts/"
  for manifest in plugin.json .claude-plugin/plugin.json .codex-plugin/plugin.json; do
    write_manifest "$manifest" 1.0.0 "https://github.com/example/repo"
  done
  printf '%s\n' 'echo bootstrap' > "$repo_dir/plugins/golfo-agent-ready/skills/agent-ready-setup/scripts/bootstrap.sh"
  printf '%s\n' 'skill' > "$repo_dir/plugins/golfo-kit/skills/vivid-visual-output/SKILL.md"
  write_package '"test:agent-ready": "pnpm run setup:agent-ready && bats suite.bats"' \
    '"setup:agent-ready": "bash prepare.sh"' '"test:other": "node --test other.test.mjs"'
  write_workflow 'pnpm run test:other' 'pnpm run test:agent-ready'

  git -C "$repo_dir" -c init.defaultBranch=main init -q
  git -C "$repo_dir" config user.name "Detect Areas Test"
  git -C "$repo_dir" config user.email "detect-areas-test@example.com"
  git -C "$repo_dir" add -A
  git -C "$repo_dir" commit -qm "Initialize fixture"
  git -C "$repo_dir" switch -qc feature/change
  unset GITHUB_ACTIONS GITHUB_OUTPUT
  export GITHUB_EVENT_NAME=pull_request
  cd "$repo_dir"
}

teardown() {
  cd "$repository_root"
  rm -rf "$test_root"
}

# write_manifest <path under plugins/golfo-agent-ready> <version> <repository>
write_manifest() {
  printf '{\n  "name": "golfo-agent-ready",\n  "version": "%s",\n  "repository": "%s"\n}\n' "$2" "$3" \
    > "$repo_dir/plugins/golfo-agent-ready/$1"
}

# write_package <script entry>... : package.json with one devDependency and these scripts.
write_package() {
  local scripts
  scripts=$(IFS=,; printf '%s' "$*")
  printf '{\n  "name": "fixture",\n  "devDependencies": { "bats": "1.11.0" },\n  "scripts": { %s }\n}\n' "$scripts" \
    > "$repo_dir/package.json"
}

# write_workflow <shell step> <agent-ready step> [extra agent-ready line]: a tests workflow shaped like the real one.
write_workflow() {
  mkdir -p "$repo_dir/.github/workflows"
  cat > "$repo_dir/.github/workflows/tests.yml" <<EOF
name: Tests
on:
  pull_request:
jobs:
  changes:
    runs-on: ubuntu-latest
    outputs:
      agent_ready: \${{ steps.detect.outputs.agent_ready }}
    steps:
      - id: detect
        run: node scripts/detect-test-areas.js

  shell:
    runs-on: ubuntu-latest
    steps:
      - run: $1

  # The Linux run of the agent-ready-setup suites.
  agent-ready-linux:
    needs: changes
    if: needs.changes.outputs.agent_ready == 'true'
    runs-on: ubuntu-latest
    steps:
      - run: $2${3:+
      - run: $3}
EOF
}

# write_gate_workflow <with the extra job: yes|no> [expected agent-ready result] [needs of the extra job]: a workflow
# with a final `tests` gate like the real one; with `yes`, it adds the `extra` job, outside the area, and its check
# in the gate.
write_gate_workflow() {
  local extra_job='' extra_needs='' extra_env='' extra_check=''
  if [ "$1" = yes ]; then
    extra_job="
  extra:
    runs-on: macos-latest${3:+
    needs: $3}
    steps:
      - run: pnpm run test:other
"
    extra_needs=', extra'
    extra_env='
          EXTRA_RESULT: ${{ needs.extra.result }}'
    extra_check='
          if [[ "$EXTRA_RESULT" != success ]]; then
            echo "::error::Extra ended with $EXTRA_RESULT."
            failed=1
          fi'
  fi
  mkdir -p "$repo_dir/.github/workflows"
  cat > "$repo_dir/.github/workflows/tests.yml" <<EOF
name: Tests
on:
  pull_request:
jobs:
  changes:
    runs-on: ubuntu-latest
    outputs:
      agent_ready: \${{ steps.detect.outputs.agent_ready }}
    steps:
      - id: detect
        run: node scripts/detect-test-areas.js

  shell:
    runs-on: ubuntu-latest
    steps:
      - run: pnpm run test:other
$extra_job
  agent-ready-linux:
    needs: changes
    if: needs.changes.outputs.agent_ready == 'true'
    runs-on: ubuntu-latest
    steps:
      - run: pnpm run test:agent-ready

  tests:
    if: always()
    needs: [changes, shell$extra_needs, agent-ready-linux]
    runs-on: ubuntu-latest
    steps:
      - env:
          SHELL_RESULT: \${{ needs.shell.result }}$extra_env
          AGENT_READY_NEEDED: \${{ needs.changes.outputs.agent_ready }}
          AGENT_READY_RESULT: \${{ needs.agent-ready-linux.result }}
        run: |
          failed=0
          if [[ "\$SHELL_RESULT" != success ]]; then
            failed=1
          fi$extra_check
          expected=skipped
          if [[ "\$AGENT_READY_NEEDED" == true ]]; then expected=${2:-success}; fi
          if [[ "\$AGENT_READY_RESULT" != "\$expected" ]]; then
            failed=1
          fi
          exit "\$failed"
EOF
}

# use_as_base <message>: commits the working tree and moves main to it, so the next commit is the only change.
use_as_base() {
  commit_all "$1"
  git branch -f main HEAD
}

commit_all() {
  git add -A
  git commit -qm "$1"
}

run_detect() {
  run node scripts/detect-test-areas.js main
}

@test "a change outside agent-ready-setup skips the agent_ready area" {
  printf '%s\n' 'more' >> plugins/golfo-kit/skills/vivid-visual-output/SKILL.md
  commit_all "Change another skill"

  run_detect
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent_ready=false"* ]]
}

@test "a change under agent-ready-setup runs the agent_ready area" {
  printf '%s\n' 'echo changed' >> plugins/golfo-agent-ready/skills/agent-ready-setup/scripts/bootstrap.sh
  commit_all "Change agent-ready-setup"

  run_detect
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"agent-ready-setup/scripts/bootstrap.sh changed"* ]]
}

@test "a script of another suite and its step in the shell job skip the agent_ready area" {
  write_package '"test:agent-ready": "pnpm run setup:agent-ready && bats suite.bats"' \
    '"setup:agent-ready": "bash prepare.sh"' '"test:other": "node --test other.test.mjs"' \
    '"test:new": "node --test new.test.mjs"' '"test": "pnpm run test:other && pnpm run test:new"'
  write_workflow 'pnpm run test:other && pnpm run test:new' 'pnpm run test:agent-ready'
  commit_all "Add the suite of another skill"

  run_detect
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent_ready=false"* ]]
}

@test "a script the agent-ready jobs run, directly or through another script, runs the agent_ready area" {
  write_package '"test:agent-ready": "pnpm run setup:agent-ready && bats --timing suite.bats"' \
    '"setup:agent-ready": "bash prepare.sh"' '"test:other": "node --test other.test.mjs"'
  commit_all "Change the agent-ready script"
  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"package.json changed: script test:agent-ready"* ]]

  git reset -q --hard main
  write_package '"test:agent-ready": "pnpm run setup:agent-ready && bats suite.bats"' \
    '"setup:agent-ready": "bash prepare.sh --offline"' '"test:other": "node --test other.test.mjs"'
  commit_all "Change a script the agent-ready script calls"
  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"package.json changed: script setup:agent-ready"* ]]
}

@test "an install lifecycle script or a field other than scripts in package.json runs the agent_ready area" {
  write_package '"test:agent-ready": "pnpm run setup:agent-ready && bats suite.bats"' \
    '"setup:agent-ready": "bash prepare.sh"' '"test:other": "node --test other.test.mjs"' '"postinstall": "node setup.js"'
  commit_all "Add a postinstall script"
  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"package.json changed: script postinstall"* ]]

  git reset -q --hard main
  sed -i.bak 's/"bats": "1.11.0"/"bats": "1.12.0"/' package.json && rm -f package.json.bak
  commit_all "Upgrade a devDependency"
  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"package.json changed: field devDependencies"* ]]
}

@test "a change to an agent-ready job or outside the jobs of the workflow runs the agent_ready area" {
  write_workflow 'pnpm run test:other' 'pnpm run test:agent-ready' 'pnpm run setup:browser'
  commit_all "Add a step to the agent-ready job"
  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"tests.yml changed: job agent-ready-linux"* ]]

  git reset -q --hard main
  sed -i.bak 's/^  pull_request:$/  pull_request:\n  workflow_dispatch:/' .github/workflows/tests.yml && rm -f .github/workflows/tests.yml.bak
  commit_all "Add a trigger to the workflow"
  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"tests.yml changed: outside its jobs"* ]]
}

@test "adding a job outside the area with its check in the final gate skips the agent_ready area" {
  write_gate_workflow no
  use_as_base "Add the final gate"
  write_gate_workflow yes
  commit_all "Add a job outside the area and its check"

  run_detect
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent_ready=false"* ]]

  # Taking it out again, or changing only that job, does not count either.
  git branch -f main HEAD
  write_gate_workflow no
  commit_all "Remove the extra job"
  run_detect
  [[ "$output" == *"agent_ready=false"* ]]
}

@test "a change to an agent-ready check or need in the final gate still runs the agent_ready area" {
  write_gate_workflow yes
  use_as_base "Add the final gate with an extra job"
  write_gate_workflow yes failure
  commit_all "Change the expected agent-ready result"
  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"tests.yml changed: job tests"* ]]

  git reset -q --hard main
  sed -i.bak 's/needs: \[changes, shell, extra, agent-ready-linux\]/needs: [changes, shell, extra]/' .github/workflows/tests.yml
  rm -f .github/workflows/tests.yml.bak
  commit_all "Drop the agent-ready job from the gate"
  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"tests.yml changed: job tests"* ]]

  # Changing only the job outside the area does not count.
  git reset -q --hard main
  write_gate_workflow yes success changes
  commit_all "Make the extra job need the detection job"
  run_detect
  [[ "$output" == *"agent_ready=false"* ]]
}

@test "a check on an outside job result that also reads agent-ready logic still runs the agent_ready area" {
  write_gate_workflow yes
  use_as_base "Add the final gate with an extra job"
  sed -i.bak 's/if \[\[ "\$EXTRA_RESULT" != success \]\]; then/if [[ "$EXTRA_RESULT" != success || "$AGENT_READY_NEEDED" == true ]]; then/' .github/workflows/tests.yml
  rm -f .github/workflows/tests.yml.bak
  commit_all "Mix an agent-ready variable into the extra check"
  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"tests.yml changed: job tests"* ]]

  # Agent-ready logic inside the body of that check counts too.
  git reset -q --hard main
  sed -i.bak 's/echo "::error::Extra ended with \$EXTRA_RESULT."/expected="$AGENT_READY_NEEDED"/' .github/workflows/tests.yml
  rm -f .github/workflows/tests.yml.bak
  commit_all "Read an agent-ready variable inside the extra check"
  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"tests.yml changed: job tests"* ]]

  # So does a workflow expression inside it.
  git reset -q --hard main
  sed -i.bak 's/echo "::error::Extra ended with \$EXTRA_RESULT."/echo "${{ needs.changes.outputs.agent_ready }}"/' .github/workflows/tests.yml
  rm -f .github/workflows/tests.yml.bak
  commit_all "Use a workflow expression inside the extra check"
  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"tests.yml changed: job tests"* ]]

  # A check that only writes agent-ready state, without reading it, counts too.
  git reset -q --hard main
  sed -i.bak 's/echo "::error::Extra ended with \$EXTRA_RESULT."/AGENT_READY_NEEDED=true/' .github/workflows/tests.yml
  rm -f .github/workflows/tests.yml.bak
  commit_all "Write an agent-ready variable inside the extra check"
  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"tests.yml changed: job tests"* ]]
}

@test "a step condition on an outside job output in the final gate still runs the agent_ready area" {
  write_gate_workflow yes
  use_as_base "Add the final gate with an extra job"
  sed -i.bak 's/^        run: |$/        if: ${{ needs.shell.outputs.run_tests }}\n&/' .github/workflows/tests.yml
  rm -f .github/workflows/tests.yml.bak
  grep -q '^        if: \${{ needs.shell.outputs.run_tests }}$' .github/workflows/tests.yml
  commit_all "Skip the gate step on an outside job output"
  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"tests.yml changed: job tests"* ]]
}

@test "an if block on an outside job result without its fi runs the agent_ready area" {
  write_gate_workflow no
  use_as_base "Add the final gate"
  write_gate_workflow yes
  sed -i.bak '/echo "::error::Extra ended/{n;n;d;}' .github/workflows/tests.yml && rm -f .github/workflows/tests.yml.bak
  commit_all "Break the block of the extra check"

  run_detect
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"has no closing fi"* ]]
}

@test "a workflow it cannot split into jobs runs the agent_ready area" {
  printf '%s\n' 'name: Tests' 'jobs: {}' > .github/workflows/tests.yml
  commit_all "Rewrite the workflow in flow style"

  run_detect
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"tests.yml changed"* ]]
}

@test "a change to the bats launcher runs the agent_ready area" {
  printf '%s\n' 'exec bash bats "$@"' > scripts/run-bats.sh
  commit_all "Change the bats launcher"

  run_detect
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"scripts/run-bats.sh changed"* ]]
}

@test "a pure version bump of the golfo-agent-ready manifests skips the agent_ready area" {
  for manifest in plugin.json .claude-plugin/plugin.json .codex-plugin/plugin.json; do
    write_manifest "$manifest" 1.1.0 "https://github.com/example/repo"
  done
  printf '%s\n' 'more' >> plugins/golfo-kit/skills/vivid-visual-output/SKILL.md
  commit_all "Bump version"

  run_detect
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent_ready=false"* ]]
}

@test "a manifest change beyond its version runs the agent_ready area" {
  write_manifest .claude-plugin/plugin.json 1.1.0 "https://github.com/example/other"
  commit_all "Change repository"

  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *".claude-plugin/plugin.json changed beyond its version"* ]]
}

@test "adding a file to a manifest folder runs the agent_ready area" {
  printf '%s\n' 'readme' > plugins/golfo-agent-ready/.codex-plugin/README.md
  commit_all "Add a file to the Codex manifest folder"

  run_detect
  [[ "$output" == *"agent_ready=true"* ]]
}

@test "a push or workflow_dispatch runs every area without comparing" {
  printf '%s\n' 'more' >> plugins/golfo-kit/skills/vivid-visual-output/SKILL.md
  commit_all "Change another skill"

  GITHUB_EVENT_NAME=push run_detect
  [[ "$output" == *"agent_ready=true"* ]]
  GITHUB_EVENT_NAME=workflow_dispatch run_detect
  [[ "$output" == *"agent_ready=true"* ]]
}

@test "a base it cannot compare against runs every area instead of failing" {
  run node scripts/detect-test-areas.js does-not-exist
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent_ready=true"* ]]
  [[ "$output" == *"could not compare against does-not-exist"* ]]
}

@test "the decision goes to GITHUB_OUTPUT when it is set" {
  printf '%s\n' 'more' >> plugins/golfo-kit/skills/vivid-visual-output/SKILL.md
  commit_all "Change another skill"

  GITHUB_OUTPUT="$test_root/output" run_detect
  [ "$status" -eq 0 ]
  [ "$(cat "$test_root/output")" = "agent_ready=false" ]
}
