#!/bin/bash

# run-evals.sh — Central eval runner for the skill marketplace
# Runs with-skill evals (optionally against a no-skill baseline) using eval-config.json
#
# Usage:
#   run-evals [path/to/skill]        Run evals for a specific skill
#   run-evals path/to/rules-dir      Run evals for a directory of rules (rules/*.md, no SKILL.md)
#   run-evals                         Run evals for skill in current directory
#   run-evals --all                   Run evals for all skills with eval-config.json
#   run-evals --jobs N [...]          Run N cases in parallel (default: 4, env: EVAL_JOBS)
#   run-evals --provider codex [...]    Run evals with Codex instead of auto-detecting
#   run-evals --baseline [...]        Also run and grade each case without the skill (env: EVAL_BASELINE=1)
#   run-evals --repeat N [...]        Run every case N times and report flaky cases (env: EVAL_REPEAT)
#   run-evals --config FILE [...]     Use an eval-config.json outside the skill tree (env: EVAL_CONFIG)
#
# Each skill only needs evals/eval-config.json — this script handles the rest.

set -e

# ── Colors ──────────────────────────────────────────────
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
BOLD='\033[1m'
NC='\033[0m'

# ── Defaults ────────────────────────────────────────────
# Each job fires 1 agent call (with-skill), or 2 concurrent calls when the
# baseline is enabled. Lower EVAL_JOBS if rate-limited.
EVAL_JOBS="${EVAL_JOBS:-4}"
# The no-skill baseline is opt-in and doubles cost. Its response is graded with the same assertions,
# so the report tells which cases pass without the skill: those do not discriminate. Only the
# with-skill response decides whether a case passes.
EVAL_BASELINE="${EVAL_BASELINE:-0}"
# Grades of the no-skill response in one run: it passes the case's assertions, it fails them, or the
# provider failed and nothing was graded. Across --repeat runs, a case that passes without the skill in
# some graded runs only is flaky.
BASELINE_PASSED="passed"
BASELINE_FAILED="failed"
BASELINE_INFRASTRUCTURE="infrastructure"
BASELINE_FLAKY="flaky"
# Runs per case: with more than one, a case passes only when every run passes, and one that
# passes some runs is reported as flaky, so a variable eval is not mistaken for a broken one. The case
# line then shows the first failing run and lists every run in run_results, each with its own artifacts.
EVAL_REPEAT="${EVAL_REPEAT:-1}"
# Optional eval-config.json outside the skill tree (for example a held-out set). The agent under
# evaluation never sees it: the skill is always exposed through a copy without its evals/ dir.
EVAL_CONFIG="${EVAL_CONFIG:-}"
# --triggers: measure the description instead of the contract (run_trigger_evals). --config then names
# a trigger evals file instead of an eval-config.json.
EVAL_TRIGGERS="${EVAL_TRIGGERS:-0}"
TRIGGER_EVALS_FILE_NAME="trigger-evals.json"
TRIGGER_MAX_TURNS=2
# Agent Skills specification: a name has 1-64 characters.
SKILL_NAME_MAX_LENGTH=64
TRIGGER_TRIGGERED="triggered"
TRIGGER_NOT_TRIGGERED="not_triggered"
# Assertion types the grader implements. An unknown type (for example a typo) is rejected when the
# config is validated: grading it would only print a warning and let the case pass unchecked.
SUPPORTED_ASSERTION_TYPES_JSON='["contains","contains_any","not_contains_any","regex"]'
# Entries never copied into the isolated skill view: VCS data, installed dependencies and
# previous eval results are heavy and are not skill content.
VIEW_EXCLUDED_ENTRY_NAMES=(".git" "node_modules" ".eval-results")
# Markers of the plugin or repository root that bounds the isolated skill view: the skill's
# siblings and its parent's siblings are copied only when they sit inside that root.
VIEW_BOUNDARY_MARKERS=(".claude-plugin" ".codex-plugin" ".git")
# What an eval target is: a skill (a SKILL.md) or a directory of rules (rules/*.md and no SKILL.md),
# such as a stack, a profile or base/ of a content pack. Rules are not skills, so their evals live
# next to them, in <dir>/evals/eval-config.json, and the agent is told to apply the rules.
TARGET_KIND_SKILL="skill"
TARGET_KIND_RULES="rules"
RULES_DIRECTORY_NAME="rules"
GOLFO_MARKETPLACE_EVAL_MODEL="${GOLFO_MARKETPLACE_EVAL_MODEL:-}"
GOLFO_MARKETPLACE_EVAL_REASONING_EFFORT="${GOLFO_MARKETPLACE_EVAL_REASONING_EFFORT:-}"
# Machine-readable JSONL is the default so CI, tests, and real eval runs are
# reproducible and easy to parse. Use --pretty for the human-readable report.
EVAL_JSONL="${EVAL_JSONL:-1}"
GOLFO_MARKETPLACE_EVAL_PROVIDER="${GOLFO_MARKETPLACE_EVAL_PROVIDER:-auto}"
RESOLVED_EVAL_PROVIDER=""

# ── Resolve paths ──────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# ── Functions ──────────────────────────────────────────

usage() {
    echo -e "${BLUE}════════════════════════════════════════${NC}"
    echo -e "${BLUE}  Skill Eval Runner${NC}"
    echo -e "${BLUE}════════════════════════════════════════${NC}"
    echo ""
    echo "Usage:"
    echo "  run-evals [path/to/skill]    Run evals for a specific skill"
    echo "  run-evals path/to/dir        Run evals for a directory of rules (rules/*.md and"
    echo "                               no SKILL.md, such as a stack of a content pack),"
    echo "                               with its evals in <dir>/evals/eval-config.json"
    echo "  run-evals                    Run evals for skill in current directory"
    echo "  run-evals --all              Run evals for all skills with evals/"
    echo ""
    echo "Options:"
    echo "  --jobs N, -j N               Run N cases in parallel (default: 4)"
    echo "                               Each case runs 1 agent call (2 concurrent calls"
    echo "                               with --baseline). Lower if rate-limited."
    echo "  --model M, -m M              Agent model to use (defaults: claude-sonnet-5-5:medium"
    echo "                               for Claude, gpt-6-luna:high for Codex)"
    echo "                               Accepts aliases (haiku, sonnet, opus) or full model IDs."
    echo "                               Also configurable via GOLFO_MARKETPLACE_EVAL_MODEL env var."
    echo "  --reasoning-effort E, -e E   Reasoning effort: low, medium, high, max (default: medium"
    echo "                               for Claude, high for Codex)."
    echo "                               Also configurable via GOLFO_MARKETPLACE_EVAL_REASONING_EFFORT."
    echo "  --provider P                 Agent provider: auto, codex, or claude (default: auto,"
    echo "                               prefers codex > claude)."
    echo "                               Also configurable via GOLFO_MARKETPLACE_EVAL_PROVIDER env var."
    echo "  --jsonl, -J                  Emit machine-readable JSONL on stdout. This is"
    echo "                               the default and can also be set with EVAL_JSONL=1."
    echo "  --pretty, -P                 Emit the human-readable colored report instead"
    echo "                               of JSONL. Equivalent to EVAL_JSONL=0."
    echo "  --baseline, -B               Also run each case without the skill and grade that"
    echo "                               response with the same assertions: the report lists"
    echo "                               the cases that pass without the skill (they do not"
    echo "                               discriminate). Only the with-skill run decides pass"
    echo "                               or fail. Doubles agent calls. Equivalent to"
    echo "                               EVAL_BASELINE=1."
    echo "  --repeat N, -r N             Run every case N times (default: 1). A case passes"
    echo "                               only when every run passes; mixed runs are reported"
    echo "                               as flaky. Equivalent to EVAL_REPEAT=N."
    echo "  --config FILE, -c FILE       Use this eval-config.json instead of"
    echo "                               <skill>/evals/eval-config.json (for example a held-out"
    echo "                               set kept outside the skill). Not valid with --all."
    echo "                               Equivalent to EVAL_CONFIG=FILE."
    echo ""
    echo "  --triggers, -T               Measure the description instead: run each request of"
    echo "                               <skill>/evals/trigger-evals.json ([{query,"
    echo "                               should_trigger}], or --config FILE) against a copy"
    echo "                               of the frontmatter and report whether the first tool"
    echo "                               call picks the skill. Claude only; not with --all."
    echo ""
    echo "The agent under evaluation always reads a copy of the skill without its evals/"
    echo "directory, so it cannot see the assertions it is graded against. With Claude it"
    echo "may read only its working directory and that copy (the baseline, only its empty"
    echo "directory); each denied read counts in usage.permission_denials."
    echo ""
}

check_dependencies() {
    local missing=0

    resolve_eval_provider

    if ! command -v "$RESOLVED_EVAL_PROVIDER" &> /dev/null; then
        echo -e "${RED}ERROR: $RESOLVED_EVAL_PROVIDER CLI not found.${NC}"
        missing=1
    fi
    if ! command -v jq &> /dev/null; then
        echo -e "${RED}ERROR: jq not found. Install with: brew install jq${NC}"
        missing=1
    fi
    if [ "$missing" -eq 1 ]; then
        exit 1
    fi
}

resolve_eval_provider() {
    case "$GOLFO_MARKETPLACE_EVAL_PROVIDER" in
        claude|codex)
            RESOLVED_EVAL_PROVIDER="$GOLFO_MARKETPLACE_EVAL_PROVIDER"
            ;;
        auto)
            if command -v codex &> /dev/null; then
                RESOLVED_EVAL_PROVIDER="codex"
            elif command -v claude &> /dev/null; then
                RESOLVED_EVAL_PROVIDER="claude"
            else
                echo -e "${RED}ERROR: No supported provider CLI found. Install Codex or Claude Code.${NC}" >&2
                exit 1
            fi
            ;;
        *)
            echo -e "${RED}ERROR: Invalid provider '$GOLFO_MARKETPLACE_EVAL_PROVIDER'. Use auto, codex, or claude.${NC}" >&2
            exit 1
            ;;
    esac

    if [ -z "$GOLFO_MARKETPLACE_EVAL_MODEL" ]; then
        case "$RESOLVED_EVAL_PROVIDER" in
            codex) GOLFO_MARKETPLACE_EVAL_MODEL="gpt-6-luna" ;;
            *)     GOLFO_MARKETPLACE_EVAL_MODEL="claude-sonnet-5-5" ;;
        esac
    fi

    if [ -z "$GOLFO_MARKETPLACE_EVAL_REASONING_EFFORT" ]; then
        case "$RESOLVED_EVAL_PROVIDER" in
            codex) GOLFO_MARKETPLACE_EVAL_REASONING_EFFORT="high" ;;
            *)     GOLFO_MARKETPLACE_EVAL_REASONING_EFFORT="medium" ;;
        esac
    fi
}

# Sends one prompt to the provider from <cwd> and writes the response to <output_file>, with Claude's
# usage in <output_file>.usage.json. <readable_dir>, when given, is the one directory outside <cwd>
# that a Claude agent may read (the isolated copy of the skill); see the claude branch.
run_agent_prompt() {
    local cwd="$1"
    local input="$2"
    local output_file="$3"
    local codex_home="${4:-}"
    local readable_dir="${5:-}"
    local stderr_file="${output_file}.stderr"
    # Drop usage left by a previous run so it is never reported for this one.
    rm -f "${output_file}.usage.json"

    case "$RESOLVED_EVAL_PROVIDER" in
        claude)
            # Restricting --tools and skipping user MCP servers keeps unused tool schemas out of every
            # eval prompt. Read, Glob and Grep are not in --allowedTools on purpose: allowed there they
            # read any path, and the agent found installed copies of the skill (plugin caches, the
            # marketplace clone, with their evals/). Without it, claude -p denies them outside <cwd> and
            # --add-dir, and lists each attempt in permission_denials.
            # CLAUDE_CODE_DISABLE_CLAUDE_MDS keeps the user's global CLAUDE.md out of both runs:
            # --setting-sources project does not drop it, and a global rule equivalent to the one under
            # test makes the no-skill baseline pass and hides whether the contract changes behavior.
            local add_dir_flag=()
            [ -n "$readable_dir" ] && add_dir_flag=(--add-dir "$readable_dir")
            local claude_json_file="${output_file}.json"
            local claude_status=0
            (cd "$cwd" && env -u CLAUDECODE CLAUDE_CODE_DISABLE_CLAUDE_MDS=1 claude -p "$input" \
                --model "$GOLFO_MARKETPLACE_EVAL_MODEL" \
                --effort "$GOLFO_MARKETPLACE_EVAL_REASONING_EFFORT" \
                --setting-sources project \
                --tools "Read,Glob,Grep" \
                "${add_dir_flag[@]}" \
                --strict-mcp-config \
                --no-session-persistence \
                --output-format json) \
                > "$claude_json_file" 2> "$stderr_file" || claude_status=$?

            # Keep the plain response for assertions and record usage separately;
            # fall back to the raw output when it is not the expected JSON result.
            if jq -e 'type == "object" and has("result")' "$claude_json_file" > /dev/null 2>&1; then
                jq -r '.result // ""' "$claude_json_file" > "$output_file"
                jq -c '{
                    cost_usd: (.total_cost_usd // null),
                    num_turns: (.num_turns // null),
                    input_tokens: (.usage.input_tokens // null),
                    cache_creation_input_tokens: (.usage.cache_creation_input_tokens // null),
                    cache_read_input_tokens: (.usage.cache_read_input_tokens // null),
                    output_tokens: (.usage.output_tokens // null),
                    permission_denials: ((.permission_denials // []) | length)
                }' "$claude_json_file" > "${output_file}.usage.json"
            else
                cp "$claude_json_file" "$output_file"
            fi
            rm -f "$claude_json_file"
            return "$claude_status"
            ;;
        codex)
            local event_stream_file
            event_stream_file=$(mktemp)

            local reasoning_effort_flag=()
            if [ -n "${GOLFO_MARKETPLACE_EVAL_REASONING_EFFORT:-}" ]; then
                reasoning_effort_flag=(-c "model_reasoning_effort=\"$GOLFO_MARKETPLACE_EVAL_REASONING_EFFORT\"")
            fi

            # The status of codex exec is the status of the call: kept apart from the extraction below, so
            # a failed request stays an infrastructure failure even where errexit is off (run-evals --all).
            local codex_status=0
            CODEX_HOME="$codex_home" codex exec \
                --model "$GOLFO_MARKETPLACE_EVAL_MODEL" \
                "${reasoning_effort_flag[@]}" \
                --cd "$cwd" \
                --skip-git-repo-check \
                --ephemeral \
                --ignore-rules \
                --sandbox read-only \
                --color never \
                --json \
                "$input" \
                < /dev/null \
                > "$event_stream_file" 2> "$stderr_file" || codex_status=$?

            jq -Rsr '
                split("\n")
                | map(
                    fromjson?
                    | select(.type == "item.completed" and .item.type == "agent_message")
                    | .item.text
                )
                | last // ""
            ' "$event_stream_file" > "$output_file"

            if [ ! -s "$output_file" ] || ! grep -q '[^[:space:]]' "$output_file"; then
                cp "$event_stream_file" "$output_file"
            fi

            rm -f "$event_stream_file"
            return "$codex_status"
            ;;
    esac
}

create_codex_eval_home() {
    local target_home="$1"
    local source_config="${CODEX_HOME:-$HOME/.codex}/config.toml"
    local source_home
    source_home="$(cd "$(dirname "$source_config")" 2>/dev/null && pwd || dirname "$source_config")"

    mkdir -p "$target_home/skills" "$target_home/plugins" "$target_home/marketplaces"

    if [ -f "$source_config" ]; then
        awk '
            BEGIN { keep = 0 }
            /^model[[:space:]]*=/ || /^model_provider[[:space:]]*=/ || /^model_reasoning_effort[[:space:]]*=/ {
                print
                next
            }
            /^\[model_providers\./ {
                keep = 1
                print
                next
            }
            /^\[/ {
                keep = 0
            }
            keep {
                print
            }
        ' "$source_config" > "$target_home/config.toml"
    fi

    local auth_file
    for auth_file in \
        "$source_home"/auth.json \
        "$source_home"/credentials.json \
        "$source_home"/.codex-auth.json \
        "$source_home"/state_*.sqlite \
        "$source_home"/state_*.sqlite-shm \
        "$source_home"/state_*.sqlite-wal; do
        if [ -e "$auth_file" ]; then
            cp -p "$auth_file" "$target_home/" 2>/dev/null || true
        fi
    done
}

preflight_eval_provider() {
    local check_cwd
    local output_file
    check_cwd=$(mktemp -d)
    output_file=$(mktemp)

    local codex_home=""
    if [ "$RESOLVED_EVAL_PROVIDER" = "codex" ]; then
        codex_home=$(mktemp -d)
        create_codex_eval_home "$codex_home"
    fi

    if ! run_agent_prompt "$check_cwd" "Reply exactly: eval-provider-ready" "$output_file" "$codex_home"; then
        echo -e "${RED}ERROR: $RESOLVED_EVAL_PROVIDER provider preflight failed.${NC}" >&2
        echo "The selected provider did not complete a minimal eval prompt." >&2
        echo "Check authentication and provider configuration before running evals." >&2
        if [ "$RESOLVED_EVAL_PROVIDER" = "codex" ]; then
            echo "For Codex, verify $HOME/.codex/config.toml, auth, and proxy settings." >&2
        fi
        echo "No fallback provider was used; set --provider claude or GOLFO_MARKETPLACE_EVAL_PROVIDER=claude explicitly if that is intended." >&2
        echo "Preflight output:" >&2
        sed -n '1,40p' "$output_file" >&2
        rm -rf "$check_cwd" "$output_file" "$codex_home"
        return 1
    fi

    if ! grep -qi 'eval-provider-ready' "$output_file"; then
        echo -e "${RED}ERROR: $RESOLVED_EVAL_PROVIDER provider preflight returned an unexpected response.${NC}" >&2
        echo "No eval cases were run. Check provider configuration and model availability." >&2
        echo "Preflight output:" >&2
        sed -n '1,40p' "$output_file" >&2
        rm -rf "$check_cwd" "$output_file" "$codex_home"
        return 1
    fi

    rm -rf "$check_cwd" "$output_file" "$codex_home"
    return 0
}

# Copies every entry of a directory except `skipped_name`, VIEW_EXCLUDED_ENTRY_NAMES and any
# entry that contains `view_root` (copying it would copy the view into itself).
copy_view_entries() {
    local source_dir="$1"
    local target_dir="$2"
    local skipped_name="$3"
    local view_root="$4"
    local entry entry_name excluded_name
    for entry in "$source_dir"/* "$source_dir"/.[!.]*; do
        [ -e "$entry" ] || [ -L "$entry" ] || continue
        entry_name=$(basename "$entry")
        [ "$entry_name" = "$skipped_name" ] && continue
        for excluded_name in "${VIEW_EXCLUDED_ENTRY_NAMES[@]}"; do
            [ "$entry_name" = "$excluded_name" ] && continue 2
        done
        case "$view_root/" in
            "$entry"/*) continue ;;
        esac
        cp -R "$entry" "$target_dir/"
    done
}

# Prints the nearest ancestor of the skill that holds a VIEW_BOUNDARY_MARKERS entry (the plugin
# or repository root), or nothing when the skill lives outside any plugin or repository.
find_skill_view_boundary() {
    local directory marker
    directory=$(dirname "$1")
    while [ "$directory" != "/" ] && [ "$directory" != "." ]; do
        for marker in "${VIEW_BOUNDARY_MARKERS[@]}"; do
            if [ -e "$directory/$marker" ]; then
                echo "$directory"
                return 0
            fi
        done
        directory=$(dirname "$directory")
    done
}

# True when `directory` is `boundary` or sits inside it.
is_within_view_boundary() {
    local directory="$1"
    local boundary="$2"
    [ -n "$boundary" ] || return 1
    case "$directory/" in
        "$boundary"/*) return 0 ;;
    esac
    return 1
}

# Builds a read-only view of the skill for the agent under evaluation: a copy of the skill
# directory without its top-level evals/ (assertions must stay hidden from the agent), plus
# copies of the skill's siblings and its parent's siblings so relative references such as
# ../other-skill/... or ../../references/... keep resolving. Those ancestors are copied only
# inside the skill's plugin or repository root (find_skill_view_boundary), so a standalone skill
# under /tmp or the home directory never copies unrelated trees. Everything is copied, never
# symlinked: a link would resolve `..` inside the original tree and expose the skill's evals/
# again (for example $view/../sibling-skill/../<skill>/evals). An explicit eval config that
# lives inside the copied tree is removed from the view too. Prints the view path.
# Prints the kind of eval target <dir> is (TARGET_KIND_SKILL or TARGET_KIND_RULES), or fails when
# it is neither: a SKILL.md wins, so a skill that bundles its own rules/ stays a skill.
eval_target_kind() {
    local target_dir="$1"
    local rule_file

    if [ -f "$target_dir/SKILL.md" ]; then
        echo "$TARGET_KIND_SKILL"
        return 0
    fi
    for rule_file in "$target_dir/$RULES_DIRECTORY_NAME"/*.md; do
        if [ -f "$rule_file" ]; then
            echo "$TARGET_KIND_RULES"
            return 0
        fi
    done
    return 1
}

# Prints the instruction that opens every with-skill prompt: read the skill, or the rules, from the
# isolated view at <view_prompt_path> before answering.
contract_preamble_for() {
    local target_kind="$1"
    local view_prompt_path="$2"
    local closing="Do not use external services or Bash; answer only from those bundled contracts."

    if [ "$target_kind" = "$TARGET_KIND_RULES" ]; then
        printf '%s' "This is a contract evaluation. Read the rules in $view_prompt_path/$RULES_DIRECTORY_NAME/, apply every rule that covers this task and every file those rules direct you to. $closing"
    else
        printf '%s' "This is a contract evaluation. Read and apply $view_prompt_path/SKILL.md and every reference it directs you to for this task. $closing"
    fi
}

create_isolated_skill_view() {
    local source_path="$1"
    local view_root="$2"
    local config_file="${3:-}"
    local skill_dir_name parent_path parent_name grandparent_path view_path boundary
    local copy_root mirror_root
    view_root=$(cd "$view_root" && pwd -P)
    skill_dir_name=$(basename "$source_path")
    parent_path=$(dirname "$source_path")
    parent_name=$(basename "$parent_path")
    grandparent_path=$(dirname "$parent_path")
    view_path="$view_root/$parent_name/$skill_dir_name"
    mkdir -p "$view_path"
    boundary=$(find_skill_view_boundary "$source_path")

    copy_view_entries "$source_path" "$view_path" "evals" "$view_root"
    copy_root="$source_path"
    mirror_root="$view_path"
    if is_within_view_boundary "$parent_path" "$boundary"; then
        copy_view_entries "$parent_path" "$view_root/$parent_name" "$skill_dir_name" "$view_root"
        copy_root="$parent_path"
        mirror_root="$view_root/$parent_name"
        if [ "$grandparent_path" != "/" ] && is_within_view_boundary "$grandparent_path" "$boundary"; then
            copy_view_entries "$grandparent_path" "$view_root" "$parent_name" "$view_root"
            copy_root="$grandparent_path"
            mirror_root="$view_root"
        fi
    fi
    if [ "$copy_root" = "$grandparent_path" ]; then
        copy_plugin_dependency_skills "$source_path" "$view_root/$parent_name" "$view_root"
    fi
    case "$config_file" in
        "$copy_root"/*) rm -f "$mirror_root/${config_file#"$copy_root"/}" ;;
    esac
    echo "$view_path"
}

# Prints, one per line, the plugins a skill declares in `metadata.plugin-dependencies` of its
# SKILL.md frontmatter (a comma-separated string).
read_plugin_dependencies() {
    local skill_file="$1/SKILL.md"
    [ -f "$skill_file" ] || return 0
    awk '
        NR == 1 && $0 == "---" { in_frontmatter = 1; next }
        in_frontmatter && $0 == "---" { exit }
        in_frontmatter && /^[[:space:]]+plugin-dependencies:/ {
            sub(/^[^:]*:[[:space:]]*/, "")
            gsub(/["\047]/, "")
            count = split($0, names, ",")
            for (index_name = 1; index_name <= count; index_name++) {
                name = names[index_name]
                gsub(/^[[:space:]]+|[[:space:]]+$/, "", name)
                if (name != "") print name
            }
        }
    ' "$skill_file"
}

# Each plugin is installed on its own, so a skill names the skills of other plugins instead of
# linking them, and declares those plugins in metadata.plugin-dependencies. Copies the skills of
# every declared plugin found next to the skill's plugin into the view's skills directory, each
# without its evals/, so the agent sees the companions an installation would have.
copy_plugin_dependency_skills() {
    local source_path="$1"
    local view_skills_dir="$2"
    local view_root="$3"
    local plugins_dir dependency dependency_skill dependency_name
    plugins_dir=$(dirname "$(dirname "$(dirname "$source_path")")")
    while IFS= read -r dependency; do
        [ -d "$plugins_dir/$dependency/skills" ] || continue
        for dependency_skill in "$plugins_dir/$dependency/skills"/*; do
            [ -f "$dependency_skill/SKILL.md" ] || continue
            dependency_name=$(basename "$dependency_skill")
            [ -e "$view_skills_dir/$dependency_name" ] && continue
            mkdir -p "$view_skills_dir/$dependency_name"
            copy_view_entries "$dependency_skill" "$view_skills_dir/$dependency_name" "evals" "$view_root"
        done
    done < <(read_plugin_dependencies "$source_path")
}

find_eval_config() {
    local skill_path="$1"

    # An explicit config (--config / EVAL_CONFIG) wins over the skill's own evals/.
    if [ -n "$EVAL_CONFIG" ]; then
        if [ -f "$EVAL_CONFIG" ]; then
            echo "$(cd "$(dirname "$EVAL_CONFIG")" && pwd -P)/$(basename "$EVAL_CONFIG")"
            return 0
        fi
        echo ""
        return 1
    fi

    # Check evals/eval-config.json
    if [ -f "$skill_path/evals/eval-config.json" ]; then
        echo "$skill_path/evals/eval-config.json"
        return 0
    fi

    echo ""
    return 1
}

validate_eval_config() {
    local config_file="$1"

    jq -e '
        (.schema_version // 1) as $schema_version
        | ($schema_version == 1 or $schema_version == 2)
        and (.skill | type == "string" and length > 0)
        and (.test_cases | type == "array" and length > 0)
        and ([.test_cases[].id] | all(type == "string" and length > 0) and length == (unique | length))
        and all(.test_cases[]; .input | type == "string")
        and all(.test_cases[]; (has("control") | not) or (.control | type == "string" and length > 0))
        and all(.test_cases[];
            (.assertions | type == "array")
            and all(.assertions[]; .type | type == "string" and IN($supported_types[]))
        )
    ' --argjson supported_types "$SUPPORTED_ASSERTION_TYPES_JSON" "$config_file" >/dev/null 2>&1
}

# One line per paragraph, list item or heading: consecutive lines join, and a blank line, a new list item
# or a heading starts a new one. Stricter than normalize_response_continuations, which also carries text
# past blank lines (useful to catch mixed steps, wrong for a positive match).
join_wrapped_lines() {
    awk '
        function flush() { if (buffer != "") print buffer; buffer = "" }
        /^[[:space:]]*$/ { flush(); next }
        /^[[:space:]]*#/ { flush(); print; next }
        /^[[:space:]]*([0-9]+[.)]|[-*])[[:space:]]/ { flush(); buffer = $0; next }
        { buffer = (buffer == "") ? $0 : buffer " " $0 }
        END { flush() }
    ' <<< "$1"
}

# A UTF-8 locale for grading, the first one this machine has: under the C locale (Git Bash's default)
# a bracket such as [oó] never matches the two bytes of "ó", and -i does not fold "Ó" to "ó", so an
# assertion written in Spanish would fail on a correct response. Empty when there is none.
assertion_locale() {
    local available candidate
    available=$(locale -a 2>/dev/null | tr -d '\r') || available=""
    for candidate in C.UTF-8 C.utf8 en_US.UTF-8 en_US.utf8; do
        if printf '%s\n' "$available" | grep -qx -- "$candidate"; then
            printf '%s' "$candidate"
            return 0
        fi
    done
}
ASSERTION_LOCALE="$(assertion_locale)"

# True when an argument has a character outside the Basic Multilingual Plane (an emoji such as U+1F6A8):
# its UTF-8 encoding starts with a byte from F0 to F4.
has_astral_character() {
    # Byte by byte: in a UTF-8 locale bash would read the emoji as one character and miss its lead byte.
    local LC_ALL=C argument
    for argument in "$@"; do
        case "$argument" in
            *$'\xf0'* | *$'\xf1'* | *$'\xf2'* | *$'\xf3'* | *$'\xf4'*) return 0 ;;
        esac
    done
    return 1
}

# True when grep under ASSERTION_LOCALE cannot match a character outside the BMP. Git Bash's grep on Windows
# (16-bit wchar_t) never matches one in a UTF-8 locale; Linux and macOS do, and keep Unicode semantics.
astral_needs_c_locale() {
    local emoji=$'\xf0\x9f\x9a\xa8'
    [ -n "$ASSERTION_LOCALE" ] || return 1
    ! printf '%s\n' "$emoji" | LC_ALL="$ASSERTION_LOCALE" grep -q "$emoji" 2>/dev/null
}
ASTRAL_NEEDS_C_LOCALE=0
if astral_needs_c_locale; then
    ASTRAL_NEEDS_C_LOCALE=1
fi

# grep for grading a response, under ASSERTION_LOCALE when there is one. Only where that grep cannot match an
# emoji (ASTRAL_NEEDS_C_LOCALE), a pattern with a character outside the BMP runs under the C locale: the emoji's
# bytes match the response's bytes, at the cost of byte semantics for the rest of that pattern (`[oó]` and case
# folding of accented letters stop working in it). Everywhere else the pattern keeps the UTF-8 locale.
assertion_grep() {
    if [ "$ASTRAL_NEEDS_C_LOCALE" = 1 ] && has_astral_character "$@"; then
        LC_ALL=C grep "$@"
    elif [ -n "$ASSERTION_LOCALE" ]; then
        LC_ALL="$ASSERTION_LOCALE" grep "$@"
    else
        grep "$@"
    fi
}

# Positive assertions match the raw response or the same text with each paragraph and list item on one
# line: a model often wraps a sentence, and a line-based grep would miss a phrase split across lines.
response_matches() {
    local response="$1"
    shift
    printf '%s\n' "$response" | assertion_grep -qi "$@" && return 0
    join_wrapped_lines "$response" | assertion_grep -qi "$@"
}

validate_assertion_contains() {
    local response="$1"
    local value="$2"
    response_matches "$response" -- "$value"
}

validate_assertion_contains_any() {
    local response="$1"
    local config_file="$2"
    local case_idx="$3"
    local assert_idx="$4"

    local values_count
    values_count=$(jq ".test_cases[$case_idx].assertions[$assert_idx].values | length" "$config_file")

    for k in $(seq 0 $((values_count - 1))); do
        local v
        v=$(jq -r ".test_cases[$case_idx].assertions[$assert_idx].values[$k]" "$config_file")
        if response_matches "$response" -- "$v"; then
            return 0
        fi
    done
    return 1
}

normalize_response_continuations() {
    local response="$1"

    awk '
        function flush_step() {
            if (logical_step != "") {
                print logical_step
                logical_step = ""
            }
        }
        function indentation(line) {
            match(line, /^[[:space:]]*/)
            return RLENGTH
        }
        function starts_list_item(line) {
            return line ~ /^[[:space:]]*([0-9]+[.)]|[-*])[[:space:]]/
        }
        BEGIN {
            step_indent = -1
        }
        /^[[:space:]]*$/ {
            print ""
            after_blank = 1
            next
        }
        {
            line_indent = indentation($0)
            if (starts_list_item($0) && (step_indent < 0 || line_indent <= step_indent)) {
                flush_step()
                logical_step = $0
                step_indent = line_indent
            } else if (after_blank && step_indent >= 0 && line_indent <= step_indent) {
                # As in Markdown, an unindented paragraph after a blank line ends the
                # list, so commentary after the steps never joins the last step.
                flush_step()
                logical_step = $0
                step_indent = -1
            } else if (logical_step == "") {
                logical_step = $0
            } else {
                logical_step = logical_step " " $0
            }
            after_blank = 0
        }
        END {
            flush_step()
        }
    ' <<< "$response"
}

validate_assertion_not_contains_any() {
    local response="$1"
    local config_file="$2"
    local case_idx="$3"
    local assert_idx="$4"

    local values_count normalized_response
    values_count=$(jq ".test_cases[$case_idx].assertions[$assert_idx].values | length" "$config_file")
    normalized_response=$(normalize_response_continuations "$response")

    for k in $(seq 0 $((values_count - 1))); do
        local v
        v=$(jq -r ".test_cases[$case_idx].assertions[$assert_idx].values[$k]" "$config_file")
        if printf '%s\n' "$response" | assertion_grep -qi -- "$v" ||
            printf '%s\n' "$normalized_response" | assertion_grep -qi -- "$v"; then
            return 1
        fi
    done
    return 0
}

validate_assertion_regex() {
    local response="$1"
    local pattern="$2"
    response_matches "$response" -E -- "$pattern"
}

# Records a failed assertion as one JSON object into the failures file (if set),
# so the JSONL report can list exactly which assertions broke and why.
record_failure() {
    local failures_file="$1"
    local type="$2"
    local desc="$3"
    local detail="$4"
    [ -n "$failures_file" ] || return 0
    jq -nc --arg type "$type" --arg description "$desc" --arg detail "$detail" \
        '{type: $type, description: $description, detail: $detail}' >> "$failures_file"
}

read_failures_json() {
    local failures_file="$1"

    if [ -f "$failures_file" ] && [ -s "$failures_file" ]; then
        jq -cs '.' "$failures_file" 2>/dev/null || printf '[]'
        return 0
    fi

    printf '[]'
}

# Prints the provider usage of one call (<response>.usage.json, Claude only) as JSON, or null when
# the provider wrote none or it is not valid JSON.
read_usage_json() {
    local usage_file="$1"

    if [ -s "$usage_file" ] && jq -e . "$usage_file" > /dev/null 2>&1; then
        jq -c . "$usage_file"
        return 0
    fi

    printf 'null'
}

write_case_result_jsonl() {
    local result_dir="$1"
    local case_idx="$2"
    local skill_name="$3"
    local id="$4"
    local description="$5"
    local input="$6"
    local total="$7"
    local status_str="$8"
    local elapsed="$9"
    local failed_json="${10}"
    local workspace="${11}"

    local baseline_artifact=""
    # The grade of the no-skill response (score_baseline_response); null without --baseline. A case
    # that never reached the baseline call (a setup failure, a worker that died) counts as infrastructure.
    local baseline_json="null"
    if [ "$EVAL_BASELINE" = "1" ]; then
        baseline_artifact="$workspace/without-skill/$id.txt"
        local baseline_status
        baseline_status=$(cat "$result_dir/$case_idx.baseline-status" 2>/dev/null || echo "$BASELINE_INFRASTRUCTURE")
        baseline_json=$(jq -nc --arg status "$baseline_status" \
            --argjson failed "$(read_failures_json "$result_dir/$case_idx.baseline-failures")" \
            --argjson usage "$(read_usage_json "$workspace/without-skill/$id.txt.usage.json")" \
            '{status: $status, failed_assertions: $failed, usage: $usage}')
    fi
    # Provider usage (Claude only) for the with-skill call; null when unavailable.
    local usage_json
    usage_json=$(read_usage_json "$workspace/with-skill/$id.txt.usage.json")

    jq -nc \
        --arg skill "$skill_name" \
        --arg provider "$RESOLVED_EVAL_PROVIDER" \
        --arg id "$id" \
        --arg description "$description" \
        --arg input "$input" \
        --argjson index "$((case_idx + 1))" \
        --argjson total "$total" \
        --arg status "$status_str" \
        --argjson duration "$elapsed" \
        --argjson failed "$failed_json" \
        --arg with_skill "$workspace/with-skill/$id.txt" \
        --arg baseline "$baseline_artifact" \
        --argjson usage "$usage_json" \
        --argjson baseline_grade "$baseline_json" \
        '{event: "case", provider: $provider, skill: $skill, id: $id, description: $description, input: $input, index: $index, total: $total, status: $status, duration_seconds: $duration, failed_assertions: $failed, usage: $usage, baseline: $baseline_grade, artifacts: {with_skill: $with_skill, baseline: (if $baseline == "" then null else $baseline end)}}' \
        > "$result_dir/$case_idx.jsonl"
}

# Grades the no-skill response with the case's own assertions and writes <case>.baseline-status (passed,
# failed or infrastructure) and <case>.baseline-failures next to the case result, outside the *.txt
# results that count finished cases. A case whose assertions pass without the skill does not
# discriminate: it would pass whether the skill helps or not.
score_baseline_response() {
    local response_file="$1"
    local config_file="$2"
    local case_idx="$3"
    local result_dir="$4"
    local provider_status="$5"
    local failures_file="$result_dir/$case_idx.baseline-failures"
    local response

    : > "$failures_file"
    response=$(cat "$response_file" 2>/dev/null || true)
    if [ "$provider_status" -ne 0 ] || [ -z "${response//[[:space:]]/}" ]; then
        local provider_error
        provider_error=$(head -40 "$response_file.stderr" 2>/dev/null || true)
        record_failure "$failures_file" "infrastructure" "baseline provider execution failed" "${provider_error:-exit status $provider_status}"
        echo "$BASELINE_INFRASTRUCTURE" > "$result_dir/$case_idx.baseline-status"
        echo -e "  ${YELLOW}BASELINE: ⚠ the provider failed, so the response was not graded${NC}"
    elif run_assertions "$response" "$config_file" "$case_idx" "$failures_file" > /dev/null; then
        echo "$BASELINE_PASSED" > "$result_dir/$case_idx.baseline-status"
        local control_reason
        control_reason=$(jq -r ".test_cases[$case_idx].control // empty" "$config_file" | tr -d '\r')
        if [ -n "$control_reason" ]; then
            echo -e "  BASELINE: passes without the skill, as a control case: $control_reason"
        else
            echo -e "  ${YELLOW}BASELINE: passes without the skill (the case does not discriminate)${NC}"
        fi
    else
        echo "$BASELINE_FAILED" > "$result_dir/$case_idx.baseline-status"
        echo -e "  ${GREEN}BASELINE: fails without the skill${NC}"
    fi
}

# The path an agent reads from the prompt text. A native agent CLI on Windows cannot open a POSIX path
# such as /tmp/tmp.X, and Git Bash converts arguments but never a path inside one, so with cygpath
# (Git Bash, MSYS2, Cygwin) the prompt names the mixed form, C:/...; elsewhere the path stays as it is.
prompt_path() {
    if command -v cygpath > /dev/null 2>&1; then
        cygpath -m "$1"
    else
        printf '%s\n' "$1"
    fi
}

# Every repetition writes the same response files, so with --repeat each run's responses are copied to
# run-N/ and that run's results point to the copies: a failing run keeps its own evidence.
preserve_run_artifacts() {
    local workspace="$1"
    local run="$2"
    local run_result_dir="$3"
    local total="$4"
    local i id variant result_file
    for i in $(seq 0 $((total - 1))); do
        result_file="$run_result_dir/$i.jsonl"
        [ -f "$result_file" ] || continue
        id=$(jq -r '.id' "$result_file")
        for variant in with-skill without-skill; do
            [ -f "$workspace/$variant/$id.txt" ] || continue
            mkdir -p "$workspace/run-$run/$variant"
            cp "$workspace/$variant/$id.txt"* "$workspace/run-$run/$variant/"
        done
        jq -c --arg from "$workspace/" --arg to "$workspace/run-$run/" \
            '.artifacts |= with_entries(if (.value | type) == "string" and (.value | startswith($from)) then .value = $to + (.value | ltrimstr($from)) else . end)' \
            "$result_file" > "$result_file.tmp" && mv "$result_file.tmp" "$result_file"
    done
}

record_case_setup_failure() {
    local result_dir="$1"
    local case_idx="$2"
    local skill_name="$3"
    local id="$4"
    local description="$5"
    local input="$6"
    local total="$7"
    local workspace="$8"
    local detail="$9"
    local elapsed="${10}"
    local output_dir="${11}"
    local failed_json

    failed_json=$(jq -nc --arg detail "$detail" \
        '[{type: "infrastructure", description: "Eval runner failed before executing case", detail: $detail}]')
    printf '1\n' > "$result_dir/$case_idx.txt"
    write_case_result_jsonl "$result_dir" "$case_idx" "$skill_name" "$id" "$description" "$input" "$total" "failed" "$elapsed" "$failed_json" "$workspace"

    # Write a minimal case-output artifact so the pretty print phase doesn't abort.
    if [ -n "$output_dir" ]; then
        {
            echo "─────────────────────────────────────────"
            echo -e "${BOLD}CASE [$((case_idx + 1))/$total]: $id${NC}"
            echo "DESC: $description"
            echo "INPUT: $input"
            echo ""
            echo -e "  ${RED}⚠ INFRASTRUCTURE FAILURE: $detail${NC}"
            echo ""
            echo -e "  ${RED}RESULT: ❌ FAILED${NC}"
            echo ""
        } > "$output_dir/$case_idx.txt" 2>/dev/null || true
    fi
}

run_assertions() {
    local response="$1"
    local config_file="$2"
    local case_idx="$3"
    local failures_file="$4"
    local case_passed=true

    local assertion_count
    assertion_count=$(jq ".test_cases[$case_idx].assertions | length" "$config_file")

    for j in $(seq 0 $((assertion_count - 1))); do
        local type desc
        type=$(jq -r ".test_cases[$case_idx].assertions[$j].type" "$config_file")
        desc=$(jq -r ".test_cases[$case_idx].assertions[$j].description // \"\"" "$config_file")

        case "$type" in
            contains)
                local value
                value=$(jq -r ".test_cases[$case_idx].assertions[$j].value" "$config_file")
                if validate_assertion_contains "$response" "$value"; then
                    echo -e "  ${GREEN}✅ $desc${NC}"
                else
                    echo -e "  ${RED}❌ $desc${NC} (expected: '$value')"
                    case_passed=false
                    record_failure "$failures_file" "$type" "$desc" "expected to contain: $value"
                fi
                ;;

            contains_any)
                if validate_assertion_contains_any "$response" "$config_file" "$case_idx" "$j"; then
                    echo -e "  ${GREEN}✅ $desc${NC}"
                else
                    echo -e "  ${RED}❌ $desc${NC}"
                    case_passed=false
                    local values
                    values=$(jq -c ".test_cases[$case_idx].assertions[$j].values" "$config_file")
                    record_failure "$failures_file" "$type" "$desc" "expected to contain any of: $values"
                fi
                ;;

            not_contains_any)
                if validate_assertion_not_contains_any "$response" "$config_file" "$case_idx" "$j"; then
                    echo -e "  ${GREEN}✅ $desc${NC}"
                else
                    echo -e "  ${RED}❌ $desc${NC} (found unwanted content)"
                    case_passed=false
                    local values
                    values=$(jq -c ".test_cases[$case_idx].assertions[$j].values" "$config_file")
                    record_failure "$failures_file" "$type" "$desc" "found unwanted content from: $values"
                fi
                ;;

            regex)
                local pattern
                pattern=$(jq -r ".test_cases[$case_idx].assertions[$j].pattern" "$config_file")
                if validate_assertion_regex "$response" "$pattern"; then
                    echo -e "  ${GREEN}✅ $desc${NC}"
                else
                    echo -e "  ${RED}❌ $desc${NC} (pattern: '$pattern')"
                    case_passed=false
                    record_failure "$failures_file" "$type" "$desc" "did not match pattern: $pattern"
                fi
                ;;

            *)
                echo -e "  ${YELLOW}⚠ Unknown assertion type: $type${NC}"
                ;;
        esac
    done

    if [ "$case_passed" = true ]; then
        return 0
    fi
    return 1
}

# Runs a single eval case in isolation; all output buffered to a file.
# Called as a background job by run_skill_evals.
# output_dir and result_dir are passed explicitly so stale jobs from interrupted
# runs hold their old paths — if those dirs were cleaned up, the guard below exits early.
run_single_case() {
    local i="$1"
    local config_file="$2"
    local workspace="$3"
    local total="$4"
    local output_dir="$5"
    local result_dir="$6"
    local skill_cwd="$7"
    local baseline_cwd="$8"
    local skill_codex_home="$9"
    local baseline_codex_home="${10}"
    local contract_preamble="${11}"
    local skill_view_root="${12}"

    local id input description skill_name
    id=$(jq -r ".test_cases[$i].id" "$config_file")
    input=$(jq -r ".test_cases[$i].input" "$config_file")
    description=$(jq -r ".test_cases[$i].description" "$config_file")
    skill_name=$(jq -r '.skill' "$config_file")
    local start_time=$SECONDS

    # Per-case file collecting failed-assertion JSON objects (one per line).
    local failures_file="$result_dir/$i.failures"
    mkdir -p "$result_dir" || {
        echo "ERROR: Case setup failed: could not create result directory: $result_dir" >&2
        return 1
    }
    touch "$failures_file" || {
        local setup_elapsed=$(( SECONDS - start_time ))
        echo "ERROR: Case setup failed: could not create failures file: $failures_file" >&2
        record_case_setup_failure "$result_dir" "$i" "$skill_name" "$id" "$description" "$input" "$total" "$workspace" "could not create failures file: $failures_file" "$setup_elapsed" "$output_dir"
        echo -e "  ${RED}❌ [$((i + 1))/$total] $id${NC}  ${setup_elapsed}s (infrastructure failure)" >&2
        return 0
    }

    {
        echo "─────────────────────────────────────────"
        echo -e "${BOLD}CASE [$((i + 1))/$total]: $id${NC}"
        echo "DESC: $description"
        echo "INPUT: $input"
        echo ""

        # Fire agent calls in parallel (baseline only when enabled); responses
        # land in workspace files.
        # Contract evals must read the full skill (or the rules) before answering so behavior does
        # not depend on provider-specific lazy skill activation.
        local contract_input
        contract_input=$(printf '%s\n\n%s\n' "$contract_preamble" "$input")
        run_agent_prompt "$skill_cwd" "$contract_input" "$workspace/with-skill/$id.txt" "$skill_codex_home" "$skill_view_root" &
        local pid_with=$!

        local pid_base=""
        if [ "$EVAL_BASELINE" = "1" ]; then
            run_agent_prompt "$baseline_cwd" "$input" "$workspace/without-skill/$id.txt" "$baseline_codex_home" &
            pid_base=$!
        fi

        local with_status=0 base_status=0
        wait "$pid_with" || with_status=$?
        if [ -n "$pid_base" ]; then
            wait "$pid_base" || base_status=$?
        fi

        local response_with
        response_with=$(cat "$workspace/with-skill/$id.txt" 2>/dev/null || true)

        local with_infrastructure_failure=false
        if [ "$with_status" -ne 0 ] || [ -z "${response_with//[[:space:]]/}" ]; then
            local provider_error
            provider_error=$(head -40 "$workspace/with-skill/$id.txt.stderr" 2>/dev/null || true)
            record_failure "$failures_file" "infrastructure" "with-skill provider execution failed" "${provider_error:-exit status $with_status}"
            with_infrastructure_failure=true
        fi

        # With skill
        echo -e "→ ${BLUE}[WITH SKILL]${NC}"
        echo "$response_with" | head -30
        echo ""

        if [ "$EVAL_BASELINE" = "1" ]; then
            echo -e "→ ${BLUE}[BASELINE]${NC}"
            head -30 "$workspace/without-skill/$id.txt" 2>/dev/null || true
            echo ""
        fi

        # Assertions only run when the with-skill provider completed normally.
        if [ "$with_infrastructure_failure" = true ]; then
            echo ""
            echo -e "  ${RED}RESULT: ❌ INFRASTRUCTURE FAILURE${NC}"
            echo "1" > "$result_dir/$i.txt"
        elif run_assertions "$response_with" "$config_file" "$i" "$failures_file"; then
            echo ""
            echo -e "  ${GREEN}RESULT: ✅ PASSED${NC}"
            echo "0" > "$result_dir/$i.txt"
        else
            echo ""
            echo -e "  ${RED}RESULT: ❌ FAILED${NC}"
            echo "1" > "$result_dir/$i.txt"
        fi
        if [ "$EVAL_BASELINE" = "1" ]; then
            score_baseline_response "$workspace/without-skill/$id.txt" "$config_file" "$i" "$result_dir" "$base_status"
        fi
        echo ""
    } > "$output_dir/$i.txt" 2>&1

    # Guard: if our output file doesn't exist, this is a stale job from a previous
    # interrupted run whose dirs were already cleaned up — suppress the completion notice.
    [ -f "$output_dir/$i.txt" ] || return 0

    # Completion count = number of result files written so far (including this one)
    local done_count
    done_count=$(ls "$result_dir"/*.txt 2>/dev/null | wc -l | tr -d ' ')

    local elapsed=$(( SECONDS - start_time ))
    local duration
    if [ "$elapsed" -ge 60 ]; then
        duration="${elapsed}s ($(( elapsed / 60 ))m $(( elapsed % 60 ))s)"
    else
        duration="${elapsed}s"
    fi

    local result
    result=$(cat "$result_dir/$i.txt" 2>/dev/null || echo "1")

    # Build the per-case JSONL line (consumed in the print phase when --jsonl is set).
    local status_str="passed"
    [ "$result" -eq 0 ] || status_str="failed"
    local failed_json
    failed_json=$(read_failures_json "$failures_file")
    write_case_result_jsonl "$result_dir" "$i" "$skill_name" "$id" "$description" "$input" "$total" "$status_str" "$elapsed" "$failed_json" "$workspace"

    if [ "$result" -eq 0 ]; then
        echo -e "  ${GREEN}✅ [$done_count/$total] $id${NC}  ${duration}" >&2
    else
        echo -e "  ${RED}❌ [$done_count/$total] $id${NC}  ${duration}" >&2
    fi
}

run_skill_evals() {
    local skill_path="$1"
    local config_file
    # find_eval_config returns 1 when nothing is found; under `set -e` that would end the
    # script silently before the "not found" message below.
    config_file=$(find_eval_config "$skill_path") || true

    if [ -z "$config_file" ]; then
        if [ -n "$EVAL_CONFIG" ]; then
            echo -e "${RED}ERROR: eval config not found: $EVAL_CONFIG${NC}" >&2
        else
            echo -e "${YELLOW}⚠ No eval-config.json found in $skill_path/evals/${NC}"
        fi
        return 1
    fi

    if ! validate_eval_config "$config_file"; then
        echo -e "${RED}ERROR: Invalid eval-config.json: $config_file${NC}" >&2
        return 1
    fi

    local skill_name
    skill_name=$(jq -r '.skill' "$config_file")
    local canonical_skill_path target_kind
    canonical_skill_path=$(cd "$skill_path" && pwd -P)
    if ! target_kind=$(eval_target_kind "$canonical_skill_path"); then
        echo -e "${RED}ERROR: $skill_path has neither a SKILL.md nor rules in $RULES_DIRECTORY_NAME/*.md: nothing to evaluate${NC}" >&2
        return 1
    fi
    local total
    total=$(jq '.test_cases | length' "$config_file")

    # Persistent workspace for reviewable artifacts; ephemeral subdirs are per-invocation
    # (named by $$) so stale background jobs from interrupted runs write to their own
    # old dirs, not ours. All previous run dirs are wiped at start.
    local workspace="$REPO_ROOT/.eval-results/$skill_name"
    local output_dir="$workspace/case-output-$$"
    local result_dir="$workspace/case-results-$$"
    mkdir -p "$workspace/with-skill" "$workspace/without-skill"
    rm -rf "$workspace"/case-output-* "$workspace"/case-results-*
    mkdir -p "$output_dir" "$result_dir"

    # Shared temp dirs: with-skill has the skill symlinked for all supported
    # providers; baseline is a plain empty dir with no project-local skills.
    # A Claude agent reads only its cwd and, with the skill, the copy of the skill (its view root,
    # resolved like the paths inside it); the baseline reads only its empty dir.
    local skill_cwd baseline_cwd skill_codex_home baseline_codex_home skill_view_root skill_view_path skill_view_prompt_path
    local skill_view_root_prompt_path
    skill_cwd=$(mktemp -d)
    baseline_cwd=$(mktemp -d)
    skill_view_root=$(mktemp -d)
    skill_view_path=$(create_isolated_skill_view "$canonical_skill_path" "$skill_view_root" "$config_file")
    skill_view_prompt_path=$(prompt_path "$skill_view_path")
    skill_view_root_prompt_path=$(prompt_path "$(cd "$skill_view_root" && pwd -P)")
    local contract_preamble
    contract_preamble=$(contract_preamble_for "$target_kind" "$skill_view_prompt_path")
    # Only a skill is installed as one; rules are named in the prompt and read from the view.
    if [ "$target_kind" = "$TARGET_KIND_SKILL" ]; then
        mkdir -p "$skill_cwd/.claude/skills"
        ln -s "$skill_view_path" "$skill_cwd/.claude/skills/$skill_name"
        mkdir -p "$skill_cwd/.codex/skills"
        ln -s "$skill_view_path" "$skill_cwd/.codex/skills/$skill_name"
    fi
    skill_codex_home=""
    baseline_codex_home=""
    if [ "$RESOLVED_EVAL_PROVIDER" = "codex" ]; then
        skill_codex_home=$(mktemp -d)
        baseline_codex_home=$(mktemp -d)
        create_codex_eval_home "$skill_codex_home"
        create_codex_eval_home "$baseline_codex_home"
        [ "$target_kind" = "$TARGET_KIND_SKILL" ] && ln -s "$skill_view_path" "$skill_codex_home/skills/$skill_name"
    fi
    trap "rm -rf '$skill_cwd' '$baseline_cwd' '$skill_codex_home' '$baseline_codex_home' '$skill_view_root'" RETURN

    local suite_start=$SECONDS

    # In JSONL mode keep stdout pure (data only): send the human header to stderr.
    local header_fd=1
    [ "$EVAL_JSONL" = "1" ] && header_fd=2
    {
        echo -e "${BLUE}════════════════════════════════════════${NC}"
        echo -e "${BLUE}  Evaluations: ${BOLD}$skill_name${NC}"
        echo -e "${BLUE}════════════════════════════════════════${NC}"
        echo ""
        echo -e "  Config:    $config_file"
        echo -e "  Skill:     $skill_path"
        echo -e "  Cases:     $total"
        echo -e "  Jobs:      $EVAL_JOBS (parallel)"
        echo -e "  Model:     $GOLFO_MARKETPLACE_EVAL_MODEL"
        if [ -n "${GOLFO_MARKETPLACE_EVAL_REASONING_EFFORT:-}" ]; then
            echo -e "  Effort:    $GOLFO_MARKETPLACE_EVAL_REASONING_EFFORT"
        fi
        echo -e "  Provider:  $RESOLVED_EVAL_PROVIDER"
        if [ "$EVAL_BASELINE" = "1" ]; then
            echo -e "  Baseline:  on"
        else
            echo -e "  Baseline:  off (use --baseline to compare)"
        fi
        echo -e "  Runs:      $EVAL_REPEAT per case"
        echo -e "  Results:   $workspace"
        echo ""
    } >&"$header_fd"

    # ── Dispatch phase: spawn cases in parallel, pool-limited; once per run with --repeat ──
    # Runs go one after another (each in its own result dir), so a case never races itself
    # for its response file; the last run's responses stay as the reviewable artifacts.
    local run
    for run in $(seq 1 "$EVAL_REPEAT"); do
        local run_output_dir="$output_dir/run-$run" run_result_dir="$result_dir/run-$run"
        mkdir -p "$run_output_dir" "$run_result_dir"
        [ "$EVAL_REPEAT" -gt 1 ] && echo -e "  ${BLUE}Run $run/$EVAL_REPEAT${NC}" >&2
        local pids=()
        for i in $(seq 0 $((total - 1))); do
            # Drain finished PIDs until pool has room
            while [ ${#pids[@]} -ge "$EVAL_JOBS" ]; do
                local running=()
                for pid in "${pids[@]}"; do
                    kill -0 "$pid" 2>/dev/null && running+=("$pid")
                done
                pids=("${running[@]}")
                [ ${#pids[@]} -ge "$EVAL_JOBS" ] && sleep 0.2
            done

            run_single_case "$i" "$config_file" "$workspace" "$total" "$run_output_dir" "$run_result_dir" "$skill_cwd" "$baseline_cwd" "$skill_codex_home" "$baseline_codex_home" "$contract_preamble" "$skill_view_root_prompt_path" &
            pids+=($!)
        done

        # Wait for all remaining jobs (|| true: pass/fail handled via result files)
        wait || true
        [ "$EVAL_REPEAT" -gt 1 ] && preserve_run_artifacts "$workspace" "$run" "$run_result_dir" "$total"
    done
    local last_output_dir="$output_dir/run-$EVAL_REPEAT" last_result_dir="$result_dir/run-$EVAL_REPEAT"

    # ── Print phase: output in original order, aggregate counts ──
    if [ "$EVAL_JSONL" != "1" ]; then
        echo -e "${BLUE}════════════════════════════════════════${NC}"
        echo -e "${BLUE}  Case Results: ${BOLD}$skill_name${NC}"
        echo -e "${BLUE}════════════════════════════════════════${NC}"
        echo ""
    fi
    local passed=0
    local failed=0
    local flaky=0
    # With --baseline: cases that pass without the skill in every graded run (they do not discriminate),
    # and cases that pass without it in some graded runs only.
    local baseline_passed=0
    local baseline_flaky=0
    local baseline_passed_ids=()
    local baseline_control=0
    local baseline_control_ids=()
    for i in $(seq 0 $((total - 1))); do
        # Every run whose worker died before writing its result gets an infrastructure failure, so the
        # run picked for the report below always has a case line.
        local missing_run_dir
        for run in $(seq 1 "$EVAL_REPEAT"); do
            missing_run_dir="$result_dir/run-$run"
            if [ ! -f "$missing_run_dir/$i.txt" ] || [ ! -f "$missing_run_dir/$i.jsonl" ]; then
                mkdir -p "$missing_run_dir" 2>/dev/null || true
                local missing_id missing_input missing_description missing_elapsed missing_failed_json
                missing_id=$(jq -r ".test_cases[$i].id" "$config_file")
                missing_input=$(jq -r ".test_cases[$i].input" "$config_file")
                missing_description=$(jq -r ".test_cases[$i].description" "$config_file")
                missing_elapsed=$(( SECONDS - suite_start ))
                missing_failed_json=$(jq -nc --argjson run "$run" \
                    '[{type: "infrastructure", description: "Eval runner did not write a case result", detail: "run \($run) finished before writing result files"}]')
                printf '1\n' > "$missing_run_dir/$i.txt" 2>/dev/null || true
                write_case_result_jsonl "$missing_run_dir" "$i" "$skill_name" "$missing_id" "$missing_description" "$missing_input" "$total" "failed" "$missing_elapsed" "$missing_failed_json" "$workspace" 2>/dev/null || true
            fi
        done
        # A case passes only when every run passes; mixed runs are flaky (and still count as failed).
        # The report shows the first failing run, so a flaky case keeps the evidence of its failure.
        local passes=0 run_result report_run=""
        for run in $(seq 1 "$EVAL_REPEAT"); do
            run_result=$(cat "$result_dir/run-$run/$i.txt" 2>/dev/null || echo "1")
            if [ "$run_result" -eq 0 ]; then passes=$((passes + 1)); elif [ -z "$report_run" ]; then report_run="$run"; fi
        done
        report_run="${report_run:-$EVAL_REPEAT}"
        local case_status="passed"
        if [ "$passes" -eq "$EVAL_REPEAT" ]; then
            passed=$((passed + 1))
        else
            failed=$((failed + 1))
            case_status="failed"
            if [ "$passes" -gt 0 ]; then
                case_status="flaky"
                flaky=$((flaky + 1))
            fi
        fi
        # Without the skill, a run whose provider failed is not graded; the case does not discriminate
        # when it passes in every graded run.
        local baseline_aggregate_json="null" baseline_passes=0 baseline_graded=0 baseline_case_status="" baseline_run_status
        local control_reason
        control_reason=$(jq -r ".test_cases[$i].control // empty" "$config_file" | tr -d '\r')
        if [ "$EVAL_BASELINE" = "1" ]; then
            for run in $(seq 1 "$EVAL_REPEAT"); do
                baseline_run_status=$(cat "$result_dir/run-$run/$i.baseline-status" 2>/dev/null || echo "$BASELINE_INFRASTRUCTURE")
                case "$baseline_run_status" in
                    "$BASELINE_PASSED") baseline_passes=$((baseline_passes + 1)); baseline_graded=$((baseline_graded + 1)) ;;
                    "$BASELINE_FAILED") baseline_graded=$((baseline_graded + 1)) ;;
                esac
            done
            if [ "$baseline_graded" -eq 0 ]; then
                baseline_case_status="$BASELINE_INFRASTRUCTURE"
            elif [ "$baseline_passes" -eq "$baseline_graded" ]; then
                baseline_case_status="$BASELINE_PASSED"
                # A control case passes without the skill on purpose (its reason is in "control"): it is
                # reported apart and is not counted among the cases that fail to discriminate.
                if [ -n "$control_reason" ]; then
                    baseline_control=$((baseline_control + 1))
                    baseline_control_ids+=("$(jq -r ".test_cases[$i].id" "$config_file"): $control_reason")
                else
                    baseline_passed=$((baseline_passed + 1))
                    baseline_passed_ids+=("$(jq -r ".test_cases[$i].id" "$config_file")")
                fi
            elif [ "$baseline_passes" -gt 0 ]; then
                baseline_case_status="$BASELINE_FLAKY"
                baseline_flaky=$((baseline_flaky + 1))
            else
                baseline_case_status="$BASELINE_FAILED"
            fi
            baseline_aggregate_json=$(jq -nc --arg status "$baseline_case_status" --argjson runs "$EVAL_REPEAT" \
                --argjson graded "$baseline_graded" --argjson passes "$baseline_passes" --arg control "$control_reason" \
                '{status: $status, runs: $runs, graded: $graded, passes: $passes} + (if $control == "" then {} else {control: $control} end)')
        fi
        if [ "$EVAL_JSONL" = "1" ]; then
            local run_results="[]"
            if [ "$EVAL_REPEAT" -gt 1 ]; then
                run_results=$(for run in $(seq 1 "$EVAL_REPEAT"); do
                    jq -c --argjson run "$run" '{run: $run, status, failed_assertions, usage, baseline, artifacts}' "$result_dir/run-$run/$i.jsonl" 2>/dev/null \
                        || jq -nc --argjson run "$run" '{run: $run, status: "failed", failed_assertions: [{type: "infrastructure", description: "Eval runner did not write a case result"}], usage: null, baseline: null, artifacts: null}'
                done | jq -cs '.')
            fi
            # With one run the case keeps the failed assertions of its baseline; with more, each run has them.
            jq -c --argjson runs "$EVAL_REPEAT" --argjson passes "$passes" --arg status "$case_status" --argjson run_results "$run_results" \
                --argjson baseline_aggregate "$baseline_aggregate_json" \
                '. + {status: $status, runs: $runs, passes: $passes} + (if $runs > 1 then {run_results: $run_results} else {} end)
                   + (if $baseline_aggregate == null then {} else {baseline: ((if $runs == 1 then (.baseline // {}) else {} end) + $baseline_aggregate)} end)' \
                "$result_dir/run-$report_run/$i.jsonl" 2>/dev/null || true
        else
            cat "$output_dir/run-$report_run/$i.txt" 2>/dev/null || cat "$last_output_dir/$i.txt"
            [ "$EVAL_REPEAT" -gt 1 ] && echo -e "  Runs: $passes/$EVAL_REPEAT passed ($case_status)" && echo ""
            if [ "$EVAL_BASELINE" = "1" ] && [ "$EVAL_REPEAT" -gt 1 ]; then
                echo -e "  Without the skill: $baseline_passes/$baseline_graded graded runs passed ($baseline_case_status)"
                echo ""
            fi
        fi
    done

    # Summary
    local suite_elapsed=$(( SECONDS - suite_start ))
    local suite_duration
    if [ "$suite_elapsed" -ge 60 ]; then
        suite_duration="${suite_elapsed}s ($(( suite_elapsed / 60 ))m $(( suite_elapsed % 60 ))s)"
    else
        suite_duration="${suite_elapsed}s"
    fi

    local baseline_on=false
    [ "$EVAL_BASELINE" = "1" ] && baseline_on=true
    if [ "$EVAL_JSONL" = "1" ]; then
        jq -nc \
            --arg skill "$skill_name" \
            --arg provider "$RESOLVED_EVAL_PROVIDER" \
            --argjson total "$total" \
            --argjson passed "$passed" \
            --argjson failed "$failed" \
            --argjson duration "$suite_elapsed" \
            --argjson runs "$EVAL_REPEAT" \
            --argjson flaky "$flaky" \
            --argjson baseline_on "$baseline_on" \
            --argjson baseline_passed "$baseline_passed" \
            --argjson baseline_flaky "$baseline_flaky" \
            --argjson baseline_control "$baseline_control" \
            '{event: "summary", provider: $provider, skill: $skill, total: $total, passed: $passed, failed: $failed, flaky: $flaky, runs: $runs, duration_seconds: $duration}
             + (if $baseline_on then {baseline_passed: $baseline_passed, baseline_flaky: $baseline_flaky, baseline_control: $baseline_control} else {} end)'
    else
        echo -e "${BLUE}════════════════════════════════════════${NC}"
        echo -e "${BLUE}  Summary: ${BOLD}$skill_name${NC}"
        echo -e "${BLUE}════════════════════════════════════════${NC}"
        echo ""
        echo -e "  Total:   $total"
        echo -e "  Passed:  ${GREEN}$passed ✅${NC}"
        echo -e "  Failed:  ${RED}$failed ❌${NC}"
        if [ "$EVAL_REPEAT" -gt 1 ]; then
            echo -e "  Flaky:   ${YELLOW}$flaky${NC} (of the failed: passed some of the $EVAL_REPEAT runs)"
        fi
        if [ "$baseline_on" = true ]; then
            echo -e "  Without the skill: ${YELLOW}$baseline_passed${NC} pass, so they do not discriminate"
            local baseline_passed_id
            for baseline_passed_id in "${baseline_passed_ids[@]}"; do
                echo -e "    - $baseline_passed_id"
            done
            if [ "$EVAL_REPEAT" -gt 1 ]; then
                echo -e "  Without the skill, in some runs only: ${YELLOW}$baseline_flaky${NC}"
            fi
            if [ "$baseline_control" -gt 0 ]; then
                echo -e "  Control cases that pass without the skill on purpose: $baseline_control"
                local baseline_control_id
                for baseline_control_id in "${baseline_control_ids[@]}"; do
                    echo -e "    - $baseline_control_id"
                done
            fi
        fi
        echo -e "  Time:    $suite_duration"
        echo ""

        if [ "$failed" -gt 0 ]; then
            echo -e "  ${YELLOW}Review failed cases in: $workspace/with-skill/${NC}"
        fi
    fi

    if [ "$failed" -gt 0 ]; then
        return 1
    fi
    return 0
}

# ── Trigger evals ──────────────────────────────────────
# Whether the description makes the agent pick the skill. evals/trigger-evals.json lists requests,
# each with should_trigger (the format of skill-creator). Every request runs in an empty directory
# where a copy of the skill's frontmatter, under a unique name, is the only project skill: the run
# triggers when the agent's first tool call invokes that copy. Claude only.
validate_trigger_evals() {
    jq -e 'type == "array" and length > 0
        and all(.[]; type == "object" and (.query | type == "string" and length > 0) and (.should_trigger | type == "boolean"))' \
        "$1" >/dev/null 2>&1
}

# Writes <stub_dir>/SKILL.md: the frontmatter of <skill_md> under <stub_name>, and a body that only
# names it, so a run measures the description and nothing else.
write_trigger_skill_stub() {
    local skill_md="$1"
    local stub_dir="$2"
    local stub_name="$3"
    mkdir -p "$stub_dir"
    awk -v name="$stub_name" '
        NR == 1 && /^---[[:space:]]*$/ { print; inside = 1; next }
        inside && /^---[[:space:]]*$/ { print; exit }
        inside && /^name:/ { print "name: " name; next }
        inside { print }
    ' "$skill_md" > "$stub_dir/SKILL.md"
    printf '\n# %s\n\nTrigger evaluation copy of the skill: it only carries the description.\n' "$stub_name" >> "$stub_dir/SKILL.md"
}

# Prints TRIGGER_TRIGGERED, TRIGGER_NOT_TRIGGERED or BASELINE_INFRASTRUCTURE for one run of <query>.
run_trigger_query() {
    local skill_md="$1"
    local skill_name="$2"
    local query="$3"
    local work_dir="$4"
    local cwd="$work_dir/cwd"
    # A skill name has at most SKILL_NAME_MAX_LENGTH characters: the prefix gives way to the suffix
    # that makes the copy unique, and never ends in a hyphen.
    local stub_suffix="-trigger-$(basename "$work_dir")"
    local stub_prefix="${skill_name:0:$((SKILL_NAME_MAX_LENGTH - ${#stub_suffix}))}"
    stub_prefix="${stub_prefix%%-}"
    local stub_name="${stub_prefix}${stub_suffix}"
    local stream_file="$work_dir/stream.jsonl"
    mkdir -p "$cwd"
    write_trigger_skill_stub "$skill_md" "$cwd/.claude/skills/$stub_name" "$stub_name"
    # --setting-sources project leaves out the user's skills and plugins (an installed copy of this
    # skill would compete with the stub), and CLAUDE_CODE_DISABLE_CLAUDE_MDS leaves out the user's global
    # CLAUDE.md, which can name the skill; TRIGGER_MAX_TURNS is enough to see the first tool call.
    (cd "$cwd" && env -u CLAUDECODE CLAUDE_CODE_DISABLE_CLAUDE_MDS=1 claude -p "$query" \
        --model "$GOLFO_MARKETPLACE_EVAL_MODEL" \
        --effort "$GOLFO_MARKETPLACE_EVAL_REASONING_EFFORT" \
        --setting-sources project \
        --strict-mcp-config \
        --no-session-persistence \
        --max-turns "$TRIGGER_MAX_TURNS" \
        --output-format stream-json \
        --verbose) > "$stream_file" 2> "$work_dir/stderr" || true
    # A copy the session did not load says nothing about the description.
    if ! jq -e --arg name "$stub_name" 'select(.type == "system" and .subtype == "init") | .skills // [] | index($name)' \
        "$stream_file" >/dev/null 2>&1; then
        echo "$BASELINE_INFRASTRUCTURE"
        return 0
    fi
    # The first tool call decides, whatever ends the run afterwards (TRIGGER_MAX_TURNS cuts it on
    # purpose). Without one, only a run that finished successfully answered in text: a failed or
    # truncated run says nothing about the description.
    jq -rs --arg name "$stub_name" --arg triggered "$TRIGGER_TRIGGERED" --arg not_triggered "$TRIGGER_NOT_TRIGGERED" \
        --arg infrastructure "$BASELINE_INFRASTRUCTURE" '
        ([.[] | select(.type == "assistant") | .message.content[]? | select(.type == "tool_use")] | first) as $call
        | ([.[] | select(.type == "result")] | last) as $result
        | if $call == null then
            (if $result != null and ($result.is_error | not) and $result.subtype == "success" then $not_triggered else $infrastructure end)
          elif $call.name == "Skill" and (($call.input.skill // "") | contains($name)) then $triggered
          elif $call.name == "Read" and (($call.input.file_path // "") | contains($name)) then $triggered
          else $not_triggered end
    ' "$stream_file" 2>/dev/null || echo "$BASELINE_INFRASTRUCTURE"
}

run_trigger_evals() {
    local skill_path="$1"
    local canonical_skill_path skill_md trigger_file skill_name total
    canonical_skill_path=$(cd "$skill_path" && pwd -P)
    skill_md="$canonical_skill_path/SKILL.md"
    if [ ! -f "$skill_md" ]; then
        echo -e "${RED}ERROR: --triggers measures a skill's description, and $skill_path has no SKILL.md${NC}" >&2
        return 1
    fi
    trigger_file="${EVAL_CONFIG:-$canonical_skill_path/evals/$TRIGGER_EVALS_FILE_NAME}"
    if [ ! -f "$trigger_file" ]; then
        echo -e "${RED}ERROR: trigger evals not found: $trigger_file${NC}" >&2
        return 1
    fi
    if ! validate_trigger_evals "$trigger_file"; then
        echo -e "${RED}ERROR: Invalid trigger evals: $trigger_file needs a non-empty array of {query, should_trigger}${NC}" >&2
        return 1
    fi
    # The scalar, without the YAML quotes a valid frontmatter may put around it.
    skill_name=$(awk '/^name:[[:space:]]*/ { sub(/^name:[[:space:]]*/, ""); print; exit }' "$skill_md" | tr -d '\r' \
        | sed -E "s/[[:space:]]+\$//; s/^\"(.*)\"\$/\\1/; s/^'(.*)'\$/\\1/")
    total=$(jq 'length' "$trigger_file")

    local work_root
    work_root=$(mktemp -d)
    trap "rm -rf '$work_root'" RETURN
    echo -e "${BLUE}Trigger evals: ${BOLD}$skill_name${NC} — $total requests, $EVAL_REPEAT run(s) each" >&2

    local i run pids=()
    for i in $(seq 0 $((total - 1))); do
        local query
        query=$(jq -r ".[$i].query" "$trigger_file")
        for run in $(seq 1 "$EVAL_REPEAT"); do
            while [ ${#pids[@]} -ge "$EVAL_JOBS" ]; do
                local running=() pid
                for pid in "${pids[@]}"; do
                    kill -0 "$pid" 2>/dev/null && running+=("$pid")
                done
                pids=("${running[@]+"${running[@]}"}")
                [ ${#pids[@]} -ge "$EVAL_JOBS" ] && sleep 0.2
            done
            local work_dir="$work_root/q$i-r$run"
            mkdir -p "$work_dir"
            ( run_trigger_query "$skill_md" "$skill_name" "$query" "$work_dir" > "$work_dir.result" ) &
            pids+=($!)
        done
    done
    wait || true

    local passed=0 failed=0 flaky=0 infrastructure=0 positives=0 negatives=0
    local positive_runs=0 positive_triggered=0 negative_runs=0 negative_triggered=0
    for i in $(seq 0 $((total - 1))); do
        local query should_trigger triggered_runs=0 graded=0 result status passes
        query=$(jq -r ".[$i].query" "$trigger_file")
        should_trigger=$(jq -r ".[$i].should_trigger" "$trigger_file")
        for run in $(seq 1 "$EVAL_REPEAT"); do
            result=$(cat "$work_root/q$i-r$run.result" 2>/dev/null || echo "$BASELINE_INFRASTRUCTURE")
            case "$result" in
                "$TRIGGER_TRIGGERED") triggered_runs=$((triggered_runs + 1)); graded=$((graded + 1)) ;;
                "$TRIGGER_NOT_TRIGGERED") graded=$((graded + 1)) ;;
            esac
        done
        if [ "$should_trigger" = "true" ]; then
            positives=$((positives + 1)); positive_runs=$((positive_runs + graded)); positive_triggered=$((positive_triggered + triggered_runs))
            passes=$triggered_runs
        else
            negatives=$((negatives + 1)); negative_runs=$((negative_runs + graded)); negative_triggered=$((negative_triggered + triggered_runs))
            passes=$((graded - triggered_runs))
        fi
        # An ungraded run shrinks the sample the request asked for, so it never passes as a whole: the
        # request is infrastructure, with the runs it did grade still in the line.
        if [ "$graded" -lt "$EVAL_REPEAT" ]; then
            status="$BASELINE_INFRASTRUCTURE"; infrastructure=$((infrastructure + 1)); failed=$((failed + 1))
        elif [ "$passes" -eq "$graded" ]; then
            status="passed"; passed=$((passed + 1))
        else
            status="failed"; failed=$((failed + 1))
            [ "$passes" -gt 0 ] && status="flaky" && flaky=$((flaky + 1))
        fi
        if [ "$EVAL_JSONL" = "1" ]; then
            jq -nc --arg skill "$skill_name" --arg provider "$RESOLVED_EVAL_PROVIDER" --arg query "$query" \
                --argjson index "$((i + 1))" --argjson total "$total" --argjson should "$should_trigger" \
                --argjson runs "$EVAL_REPEAT" --argjson graded "$graded" --argjson triggered "$triggered_runs" --arg status "$status" \
                '{event: "trigger", provider: $provider, skill: $skill, index: $index, total: $total, query: $query,
                  should_trigger: $should, runs: $runs, graded: $graded, triggered: $triggered, status: $status}'
        else
            local mark="${GREEN}✅" expected="should trigger"
            [ "$status" = "passed" ] || mark="${RED}❌"
            [ "$should_trigger" = "true" ] || expected="should not trigger"
            echo -e "  $mark [$((i + 1))/$total] $expected: triggered $triggered_runs/$graded${NC}  $query"
        fi
    done

    if [ "$EVAL_JSONL" = "1" ]; then
        jq -nc --arg skill "$skill_name" --arg provider "$RESOLVED_EVAL_PROVIDER" --argjson total "$total" \
            --argjson passed "$passed" --argjson failed "$failed" --argjson flaky "$flaky" --argjson infrastructure "$infrastructure" \
            --argjson positives "$positives" --argjson negatives "$negatives" --argjson runs "$EVAL_REPEAT" \
            --argjson positive_runs "$positive_runs" --argjson positive_triggered "$positive_triggered" \
            --argjson negative_runs "$negative_runs" --argjson negative_triggered "$negative_triggered" \
            '{event: "trigger_summary", provider: $provider, skill: $skill, total: $total, passed: $passed, failed: $failed,
              flaky: $flaky, infrastructure: $infrastructure, runs: $runs, positives: $positives, negatives: $negatives,
              trigger_rate: (if $positive_runs > 0 then ($positive_triggered / $positive_runs) else null end),
              false_trigger_rate: (if $negative_runs > 0 then ($negative_triggered / $negative_runs) else null end)}'
    else
        echo -e "  Requests that should trigger: triggered $positive_triggered/$positive_runs runs"
        echo -e "  Requests that should not:     triggered $negative_triggered/$negative_runs runs"
        echo -e "  Passed: ${GREEN}$passed${NC}  Failed: ${RED}$failed${NC} (flaky $flaky, infrastructure $infrastructure)"
    fi
    [ "$failed" -eq 0 ]
}

run_all_evals() {
    # In JSONL mode keep stdout pure: decorative banners go to stderr.
    local banner_fd=1
    [ "$EVAL_JSONL" = "1" ] && banner_fd=2
    {
        echo -e "${BLUE}════════════════════════════════════════${NC}"
        echo -e "${BLUE}  Running ALL skill evals${NC}"
        echo -e "${BLUE}════════════════════════════════════════${NC}"
        echo ""
    } >&"$banner_fd"

    local total_skills=0
    local passed_skills=0
    local failed_skills=0

    # Search in skills/ and plugins/
    for dir in "$REPO_ROOT"/skills/*/evals "$REPO_ROOT"/plugins/*/skills/*/evals; do
        [ -d "$dir" ] || continue
        [ -f "$dir/eval-config.json" ] || continue

        local skill_path
        skill_path=$(dirname "$dir")
        total_skills=$((total_skills + 1))

        if run_skill_evals "$skill_path"; then
            passed_skills=$((passed_skills + 1))
        else
            failed_skills=$((failed_skills + 1))
        fi
        [ "$EVAL_JSONL" = "1" ] || echo ""
    done

    if [ "$total_skills" -eq 0 ]; then
        echo -e "${YELLOW}No skills with evals/eval-config.json found.${NC}" >&"$banner_fd"
        return 0
    fi

    if [ "$EVAL_JSONL" = "1" ]; then
        jq -nc \
            --argjson skills "$total_skills" \
            --argjson all_passed "$passed_skills" \
            --argjson with_failures "$failed_skills" \
            '{event: "global_summary", skills_evaluated: $skills, all_passed: $all_passed, with_failures: $with_failures}'
    else
        echo -e "${BLUE}════════════════════════════════════════${NC}"
        echo -e "${BLUE}  Global Summary${NC}"
        echo -e "${BLUE}════════════════════════════════════════${NC}"
        echo ""
        echo -e "  Skills evaluated: $total_skills"
        echo -e "  All passed:       ${GREEN}$passed_skills ✅${NC}"
        echo -e "  With failures:    ${RED}$failed_skills ❌${NC}"
        echo ""
    fi

    if [ "$failed_skills" -gt 0 ]; then
        return 1
    fi
    return 0
}

has_eval_targets() {
    local dir
    for dir in "$REPO_ROOT"/skills/*/evals "$REPO_ROOT"/plugins/*/skills/*/evals; do
        [ -d "$dir" ] || continue
        [ -f "$dir/eval-config.json" ] || continue
        return 0
    done
    return 1
}

target_requires_provider() {
    case "${1:-}" in
        --all)
            has_eval_targets
            ;;
        "")
            if [ -f "SKILL.md" ] || [ -f "../SKILL.md" ]; then
                return 0
            fi
            echo -e "${RED}ERROR: No SKILL.md found in current directory.${NC}"
            echo "Run from a skill directory or pass the path: run-evals path/to/skill"
            exit 1
            ;;
        *)
            if [ -d "$1" ]; then
                return 0
            fi
            echo -e "${RED}ERROR: Directory not found: $1${NC}"
            exit 1
            ;;
    esac
}

# ── Main ───────────────────────────────────────────────

# Help doesn't need dependencies
case "${1:-}" in
    --help|-h)
        usage
        exit 0
        ;;
esac

# Pre-parse --jobs / -j (may appear anywhere in args)
args=()
while [ $# -gt 0 ]; do
    case "$1" in
        --jobs|-j)
            EVAL_JOBS="$2"
            shift 2
            ;;
        --model|-m)
            GOLFO_MARKETPLACE_EVAL_MODEL="$2"
            shift 2
            ;;
        --reasoning-effort|-e)
            GOLFO_MARKETPLACE_EVAL_REASONING_EFFORT="$2"
            shift 2
            ;;
        --provider)
            GOLFO_MARKETPLACE_EVAL_PROVIDER="$2"
            shift 2
            ;;
        --jsonl|-J)
            EVAL_JSONL=1
            shift
            ;;
        --pretty|-P)
            EVAL_JSONL=0
            shift
            ;;
        --baseline|-B)
            EVAL_BASELINE=1
            shift
            ;;
        --repeat|-r)
            EVAL_REPEAT="${2:-}"
            shift 2 || shift
            ;;
        --config|-c)
            EVAL_CONFIG="${2:-}"
            shift 2 || shift
            ;;
        --triggers|-T)
            EVAL_TRIGGERS=1
            shift
            ;;
        *)
            args+=("$1")
            shift
            ;;
    esac
done
set -- "${args[@]+"${args[@]}"}"

if ! [[ "$EVAL_REPEAT" =~ ^[1-9][0-9]*$ ]]; then
    echo -e "${RED}ERROR: --repeat needs a positive integer (got \"$EVAL_REPEAT\")${NC}" >&2
    exit 2
fi

if target_requires_provider "$@"; then
    check_dependencies
    preflight_eval_provider
fi

if [ "${1:-}" = "--all" ] && [ -n "$EVAL_CONFIG" ]; then
    echo -e "${RED}ERROR: --config applies to a single skill; it cannot be combined with --all${NC}" >&2
    exit 2
fi

# The contract evals of a skill, or with --triggers how its description triggers it.
run_target_evals() {
    if [ "$EVAL_TRIGGERS" = "1" ]; then
        run_trigger_evals "$1"
    else
        run_skill_evals "$1"
    fi
}

if [ "$EVAL_TRIGGERS" = "1" ]; then
    if [ "${1:-}" = "--all" ] || [ "$EVAL_BASELINE" = "1" ]; then
        echo -e "${RED}ERROR: --triggers measures one skill's description; it cannot be combined with --all or --baseline${NC}" >&2
        exit 2
    fi
    if [ "$RESOLVED_EVAL_PROVIDER" != "claude" ]; then
        echo -e "${RED}ERROR: --triggers needs the claude provider: codex does not report which skill it activates${NC}" >&2
        exit 2
    fi
fi

case "${1:-}" in
    --all)
        run_all_evals
        ;;
    "")
        # No args — look for skill in current directory
        if [ -f "SKILL.md" ]; then
            run_target_evals "$(pwd)"
        elif [ -f "../SKILL.md" ]; then
            # Inside evals/ directory
            run_target_evals "$(cd .. && pwd)"
        else
            echo -e "${RED}ERROR: No SKILL.md found in current directory.${NC}"
            echo "Run from a skill directory or pass the path: run-evals path/to/skill"
            exit 1
        fi
        ;;
    *)
        # Path to skill provided
        if [ -d "$1" ]; then
            run_target_evals "$1"
        else
            echo -e "${RED}ERROR: Directory not found: $1${NC}"
            exit 1
        fi
        ;;
esac
