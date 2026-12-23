## What This Repository Is

A multi-provider marketplace of skills and plugins for AI agents. No application code — only skill definitions (SKILL.md), reference docs, eval configs, and installer scripts. Supports multiple providers: **Claude Code**, **Codex** and **Hermes** (through the portable Agent Plugins v1 package).

- `plugins/` — Production-ready plugins for marketplace distribution, one per scope (platform or technology; see **Plugin Scopes**). Each plugin has provider spec directories (`.claude-plugin/`, `.codex-plugin/`), a portable root `plugin.json` (Hermes) + `skills/` directory.
- `shared/` — Canonical source of the files several plugins carry (references and the `skill-coverage` CLI). `pnpm sync-shared-files` copies them into each plugin listed in `shared/shared-files.json`; see **Plugin Scopes**.
- `skills/` — Standalone skills for prototyping. Same internal structure, lighter packaging.
- `skill-eval-runner/` — Central eval runner. Skills only need `evals/eval-config.json`; the runner handles execution, assertions, and reporting. Provider-agnostic.
- Agent Ready (the `golfo-agent-ready` plugin and the `@golfo/agent-ready` npm package) lives in its own repository, [golfo-agent-ready](https://github.com/guidomodarelli/golfo-agent-ready). Do not add it back here.
- `.claude-plugin/marketplace.json` — Claude Code plugin registry. Register plugins here for Claude Code.
- `.agents/plugins/marketplace.json` — Codex plugin registry. Register plugins here for Codex.
- `.agents/skills/` — Repo-local skills that are not distributed (`golfo-marketplace-maintenance`: how to change this repo). Codex and Hermes read them there; Claude Code through the symlinks in `.claude/skills/`. They follow rules 1, 2, 4 and 5 but carry no plugin version.

For local development, skills symlink into each provider's own skills folder (`~/.claude/skills/` for Claude Code, `~/.codex/skills/` for Codex) — see **Local Testing**.

## Mandatory Rules

1. **Use `/skill-creator`** for all skill creation, modification, validation, and description optimization. Never create skills manually from scratch. Exception: work that `/skill-optimizer` performs on its target during its own run (the audit and validation of Phase 1 and the edits of Phase 6) does not go back through `/skill-creator`, so rules 1 and 4 cannot trigger each other in a loop.
2. **Every skill must have `evals/eval-config.json`** (test cases + assertions). Use the central `run-evals` CLI to execute them — no per-skill `run-evals.sh` needed. Use `/skill-creator` to generate evals. (Legacy skills may use `evals/evals.json` — prefer `eval-config.json` for new work.)
3. **All names in kebab-case** — plugins, skills, directories, commands. Names should convey expertise (e.g., `api-docs-expert` not `api-doc-guidelines`).
4. **Run `/skill-optimizer` after every skill creation or modification.** Once `/skill-creator` finishes creating or changing a skill (its `SKILL.md`, references, scripts or evals), run `/skill-optimizer` on that skill with `mode=audit` before reporting the work as done, and include its status and findings in the report. Escalate to `mode=quick` or `mode=full` only if the audit finds a measurable problem and the user agrees. Exceptions: edits made by `/skill-optimizer` itself (it must not invoke itself recursively) and changes limited to metadata such as the `version` field.
5. **Every `SKILL.md` follows the [Agent Skills specification](https://agentskills.io/specification)**, the format that Claude Code, Codex and Hermes read. Frontmatter constraints:
   - `name` (required): 1-64 characters, lowercase letters, digits and hyphens only, no leading, trailing or consecutive hyphens, and equal to the skill directory name.
   - `description` (required): 1-1024 characters, non-empty, saying what the skill does and when to use it. Quote it when it contains `: `, or the YAML frontmatter fails to parse.
   - Optional fields: `license`, `compatibility` (at most 500 characters), `metadata` (string keys to string values, so lists such as `tags` are written as a comma-separated string) and `allowed-tools` (experimental).

   Portable runtimes such as Hermes silently drop a skill whose `name` or `description` breaks these limits. `pnpm validate-portable-plugins` enforces `name` and `description` in CI; the other constraints are checked in review. If the specification changes, it wins over this summary.
6. **Never run on your own on a work machine (`~/.work`).** The user marks work machines with a `~/.work` file or directory in their home. A skill that activates without an explicit request (its description says it loads on its own when some kind of code is touched, or it launches itself after another action such as opening a PR) must not run automatically there:
   - it applies the gate in [`shared/references/work-machine-gate.md`](shared/references/work-machine-gate.md) as its first step, through the plugin's copy (`../../references/work-machine-gate.md`), with one or two examples of what counts as an explicit request for that skill;
   - its description says «(con `~/.work`, solo a pedido)» next to the automatic trigger;
   - its plugin carries the reference through `shared/shared-files.json`.

   Skills that only run when the user asks for exactly their task need no gate. No skill commits, pushes, opens a PR, launches a review loop or merges on its own initiative: it does so when the user asked or the agent's global rules say so, and never on its own initiative when `~/.work` exists (section «Cierres que publican» of the same reference). Review every new or changed skill against this rule.
7. **Prefer scripts, verifiers and reusable components over prose.** When creating a skill or adding or changing instructions in one, put every step that can be deterministic into code the skill ships, instead of describing it for the agent to redo each time:
   - **A script** for any procedure with a fixed result (detect, compute, transform, render, install), under the skill's `scripts/` or the plugin's `tools/`. The `SKILL.md` says when to run it and what to do with its output; it does not restate the steps.
   - **A verifier** for any rule whose compliance can be checked: a formal one (a validator, a lint rule, a schema, a test) or an empirical one (a run in a real terminal or browser, a measurement). It exits non-zero on a violation, so the agent and CI can rely on it. Ship the invocation, inputs and interpretation with the skill so another model can run it without prior conversation. Prefer structured output with stable rule IDs, a suggested fix and separate passed, failed and unchecked results. When adding a checkable requirement, extend the verifier and cover both a compliant case and a violation.
   - **A reusable component** (a module, a template, an example meant to be copied unchanged) for anything several skills or projects would otherwise rewrite on their own.

   Code gives the same result on every run and with every model, smaller ones included, while prose is reinterpreted each time. Keep in prose only the judgment calls a script cannot make (when to apply something, trade-offs, what to ask the user). Every script, verifier or component ships with its tests, wired into CI like the other suites (see **Local Testing**). Example: the skills that record coverage share the `skill-coverage` CLI (`shared/tools/skill-coverage`) instead of describing the coverage file format in each `SKILL.md`.

## Conventions

- **SKILL.md frontmatter**: `name`, `description` (include trigger keywords), `license`, `metadata` (version, author, category, tags, command), within the limits of rule 5. The `description` field drives skill activation — make it count.
- **Branch naming**: `feature/<plugin-or-skill-name>`
- **Commit format**: `feat(marketplace): add <name>` or `feat(skills): add <name>`
- **Reference files are loaded on-demand** — skills declare them but only load when the relevant command executes.
- **Skills EXECUTE actions** — they write files, run installations, produce reports. They don't just show instructions.
- **Start in `skills/`, promote to `plugins/`** when production-ready.
- **Code with versions in several languages** (a script or library that ships in Node, bash, Python, PowerShell…, such as the emoji catalog of `vivid-visual-output`): every change, addition or removal goes to all versions in the same pull request, with its case in the shared conformance suite that compares bytes. Follow the skill `cross-language-parity` (plugin `golfo-engineering`) and run its `scripts/check-parity-diff.mjs` before opening the pull request.

## Plugin Scopes

Every plugin covers one scope, and its name says where it does not apply (`golfo-node-backend` is not for a Java backend, `golfo-react` is not for native Android UI). The catalog with every plugin and its skills lives in [`README.md` → “Plugins”](README.md#-plugins).

- **Where a new skill goes**: in the exclusive plugin of the only scope where it works; if it works in several scopes, in the shared plugin that covers all of them (a skill for web and native mobile goes to `golfo-frontend`, one for React web and React Native to `golfo-react`, one for any language to `golfo-engineering`). Decide it from what the skill really needs (APIs, tools, runtime), not from the examples it uses. Create a new scope plugin when a skill fits none, even if it is the only one.
- **No links across plugins**: each plugin is installed on its own, so a relative link into another plugin breaks once installed. Name the skill and its plugin instead, e.g. “`async-operation-error-handling` (plugin `golfo-engineering`)”.
- **Plugin dependencies**: a skill that names a skill of another plugin lists that plugin in `metadata.plugin-dependencies` of its `SKILL.md`, as a comma-separated string (`plugin-dependencies: "golfo-engineering, golfo-nextjs"`).
- **Shared files**: a reference or tool used by several plugins lives once in `shared/`. Declare which plugins carry it in `shared/shared-files.json`, edit only the source and run `pnpm sync-shared-files`; never edit the copies under `plugins/`. Bump the version of every plugin whose copy changed.
- **Terminal kits**: projects carry copies of the modules under `interactive-cli-design/scripts/prompts/` and `vivid-visual-output/scripts/{launcher,terminal,emoji}/`, and `cli-audit/kit.py` updates them by comparing hashes. After changing one of those modules run `pnpm update-kit-history` and then `pnpm sync-shared-files`; CI runs `pnpm update-kit-history --check`.
- `pnpm check-plugin-boundaries` (`scripts/check-plugin-boundaries.js`) and `pnpm sync-shared-files --check` (`scripts/sync-shared-files.js`) run in CI and enforce all of this; run both after moving a skill, changing a link between skills or editing `shared/`.

## Plugin Structure

A plugin root (`plugins/<name>/`) contains provider-specific spec directories alongside the shared `skills/` directory:

```
plugins/<name>/
  .claude-plugin/plugin.json    ← Claude Code plugin spec (required for Claude)
  .codex-plugin/plugin.json     ← Codex plugin spec (required for Codex)
  plugin.json                   ← Agent Plugins v1 portable manifest (required for Hermes)
  skills/                       ← Shared skill implementations
  references/                   ← Docs shared by several skills (optional)
  tools/                        ← Executable tooling shared by several skills (optional), e.g. `tools/skill-coverage` (a copy of `shared/tools/skill-coverage`)
```

**Portable** `plugin.json` (Agent Plugins v1, installed by Hermes with `hermes plugins install guidomodarelli/golfo-marketplace#plugins/<name>`) may only contain the spec fields (`$schema`, `name`, `version`, `description`, `author`, `homepage`, `repository`, `license`, `keywords`, `extensions`); `$schema` must be `https://agent-plugins.org/schemas/1.0.0/plugin.schema.json`, `name` must equal the plugin directory and `version` must match `.claude-plugin/plugin.json`. Portable runtimes silently drop any skill whose frontmatter `name` differs from its directory or whose `description` is empty or longer than 1024 characters. Hermes also walks `skills/` recursively and installs every nested `SKILL.md` as a skill of its own, except inside the `assets/`, `references/`, `templates/` and `scripts/` directories of a skill: templates and examples that contain a `SKILL.md` go under one of those. `pnpm validate-portable-plugins` (`scripts/validate-portable-plugins.js`, run in CI) enforces all of this; run it after changing a manifest or a skill frontmatter.

**Claude** `.claude-plugin/plugin.json` optional fields:
```json
{
  "agents": "./agents/run.md",
  "mcpServers": "./.mcp.json",
  "hooks": "./hooks/hooks.json"
}
```

**Codex** `.codex-plugin/plugin.json` requires the following minimum schema (a manifest missing any of these fields fails to load):

```json
{
  "name": "<kebab-case>",
  "version": "<must match .claude-plugin/plugin.json>",
  "description": "...",
  "author": { "name": "...", "email": "", "url": "" },
  "keywords": ["..."],
  "skills": "./skills/",
  "interface": {
    "displayName": "Human-readable name",
    "shortDescription": "One-line description",
    "category": "Productivity",
    "capabilities": ["Read", "Write", "Bash"]
  }
}
```

Critical points (see `plugins/golfo-kit/.codex-plugin/plugin.json` as the canonical reference):

- **`version` is mandatory** and must match the sibling `.claude-plugin/plugin.json`. This applies even when the plugin is being added to Codex for the first time while already existing on the Claude side — the "shared version" rule trumps "new plugins start at 1.0.0".
- **`skills: "./skills/"`** is required so Codex's loader resolves the skill directory. Without it, the plugin loads but no skills appear.
- **`interface.capabilities`** is required, not optional. Declare it accurately based on what the skill does: `Read` for file reads, `Write` for file writes, `Bash` for shell-outs. Don't copy blindly from another plugin.
- **`author.email` and `author.url`** must be present even as empty strings — match the structure of existing plugins.

Codex plugins **cannot** include: `commands`, `hooks`, or `agents`.

## Multi-Provider Support

### Universal vs Provider-Specific Plugins

**Universal plugin** (same implementation works for all providers):
```
plugins/<name>/
  .claude-plugin/plugin.json
  .codex-plugin/plugin.json
  skills/
```
Both registries reference `"source": "./plugins/<name>"`.

**Provider-specific plugin** (different implementation per provider, optional):
```
plugins/<name>/
  claude/                     ← Claude-specific implementation
    .claude-plugin/plugin.json
    skills/
  codex/                      ← Codex-specific implementation
    .codex-plugin/plugin.json
    skills/
```
Each registry references its provider's subdirectory path.

### Marketplace Registration Rules

- A plugin is only installed for a provider if it appears in that provider's `marketplace.json`.
- **Never add a `version` field to plugin entries in `marketplace.json`** — version lives in each plugin manifest.
- Plugins must be registered in at least one `marketplace.json`.
- Codex plugin entries in `marketplace.json` must not include `commands`, `hooks`, or `agents`.

### Subcommands pattern (multi-provider, no duplication)

When a plugin needs multiple discrete actions (e.g. `/myplugin setup`, `/myplugin list`, `/myplugin sync`) and you want it to work in **both** Claude Code and Codex, use the **hybrid subcommands pattern**.

**The problem**:
- Codex cannot use the `commands/` directory — only `skills/` is read.
- Claude Code can use `commands/<name>.md` to enable the nicer `/plugin:name` slash syntax.
- Duplicating subcommand bodies across both is a maintenance trap.

**The pattern**: keep the lógica in **one place** inside the skill, and have Claude's `commands/` be thin wrappers that defer to it.

```
plugins/<name>/
├── .claude-plugin/plugin.json
├── .codex-plugin/plugin.json
├── commands/                              ← Only Claude reads this
│   ├── setup.md          ← 3-line wrapper: defers to subcommands/setup.md
│   ├── list.md
│   └── ...
└── skills/<name>/
    ├── SKILL.md          ← Dispatcher: parses argument, reads subcommands/<arg>.md
    ├── subcommands/      ← SINGLE SOURCE OF TRUTH (read by both providers)
    │   ├── setup.md
    │   ├── list.md
    │   └── ...
    └── knowledge/        ← Shared reference files (read on-demand by subcommands)
```

**Skill dispatcher** (`skills/<name>/SKILL.md`) — at activation, parse the first token after the skill name and read the matching `subcommands/<token>.md`. Without a token, show the help table. This is what makes the plugin work in Codex: the skill is the entry point, the dispatcher routes to subcommand files.

**Claude command wrappers** (`commands/<name>.md`) — keep them to ~3 lines, e.g.:
```markdown
---
description: <same as skill table>
argument-hint: <if applicable>
---

Leé y seguí literalmente las instrucciones de `${CLAUDE_PLUGIN_ROOT}/skills/<plugin>/subcommands/<name>.md`, aplicándolas a `$ARGUMENTS`.
```

**Invocation matrix**:

| Provider | User types | What loads |
|----------|-----------|------------|
| Claude Code | `/myplugin:setup` | `commands/setup.md` → reads `subcommands/setup.md` |
| Claude Code | `/myplugin setup` | Skill activates → dispatcher reads `subcommands/setup.md` |
| Codex | `/myplugin setup` | Skill activates → dispatcher reads `subcommands/setup.md` |

## Local Testing

Run the canonical shell test commands documented in [`README.md` → “Correr tests shell localmente”](README.md#-correr-tests-shell-localmente). During a task, run only the suites that cover the change, following “Qué suite correr según el cambio” in the README; CI (`.github/workflows/tests.yml`) runs the rest.

```bash
# One-time setup: install the eval runner (provider-agnostic)
cd skill-eval-runner && ./install.sh

# Install a skill locally (symlink — edits are live, just restart your agent).
# Point it at the skills folder of whichever provider(s) you run:
SKILL_SRC="$PWD/plugins/<plugin-name>/skills/<skill-name>"
ln -sfn "$SKILL_SRC" ~/.claude/skills/<skill-name>   # Claude Code
ln -sfn "$SKILL_SRC" ~/.codex/skills/<skill-name>    # Codex

# Run evals for a specific skill (JSONL by default)
run-evals plugins/<plugin-name>/skills/<skill-name>

# Run the evals of a directory of rules (rules/*.md and no SKILL.md, such as a stack of a content pack);
# its evals live in <dir>/evals/eval-config.json
run-evals ../golfo-agent-profiles/stacks/nextjs

# Run evals for all skills (JSONL by default)
run-evals --all

# Optional human-readable colored report
run-evals plugins/<plugin-name>/skills/<skill-name> --pretty

# Run every case N times and report flaky cases (passed some runs) apart from broken ones
run-evals plugins/<plugin-name>/skills/<skill-name> --repeat 3

# Also run and grade every case without the skill: the case line gets `baseline` and the summary
# `baseline_passed`, the cases that pass without the skill and so do not discriminate (doubles agent calls).
# A case marked `"control": "<reason>"` passes without the skill on purpose and counts in `baseline_control` instead
run-evals plugins/<plugin-name>/skills/<skill-name> --baseline --repeat 3

# Optional provider override (default: auto-detect Codex or Claude)
run-evals plugins/<plugin-name>/skills/<skill-name> --provider codex

# Measure the description: run each request of <skill>/evals/trigger-evals.json ([{query, should_trigger}])
# against a copy of the frontmatter, and report whether the first tool call picks the skill (Claude only)
run-evals plugins/<plugin-name>/skills/<skill-name> --triggers --repeat 3

# Run an eval-config.json kept outside the skill (for example a held-out set); not valid with --all
run-evals plugins/<plugin-name>/skills/<skill-name> --config /path/to/held-out/eval-config.json

# Optional persistent provider override
export GOLFO_MARKETPLACE_EVAL_PROVIDER=codex
```

The agent under evaluation reads a copy of the skill without its `evals/` directory (sibling skills, the plugin folders two levels up and the skills of the plugins declared in `metadata.plugin-dependencies`, each without its `evals/`, are copied with it), so it cannot see the assertions it is graded against. With Claude, the agent may read only its working directory and that copy, and the no-skill baseline only its empty directory, so installed copies of the skill (plugin caches, the marketplace clone) stay out of reach; each read Claude denies counts in `usage.permission_denials`. Codex runs with `--sandbox read-only`, which can read any path. Unknown assertion types make the config invalid instead of passing unchecked. Assertions are graded under a UTF-8 locale when the machine has one (`C.UTF-8` or `en_US.UTF-8`), so an accented bracket such as `[oó]` and case folding of `Ó` work the same in Git Bash, whose default locale is `C`.

## Bumping a plugin version

`pnpm cv` is a short alias of `pnpm create-version` and accepts the same arguments.

```bash
# Interactive: pick a plugin from a numbered menu
pnpm create-version

# Target a plugin directly by name
pnpm create-version <plugin-name>

# Preview without writing, committing or pushing (shorthand: -n)
pnpm create-version --dry-run

# Skip the version prompt
pnpm create-version <plugin-name> --bump minor
pnpm create-version --set 2.0.0

# Show usage (shorthand: -h)
pnpm create-version --help
```

Updates the `version` field in **every** plugin manifest (`.claude-plugin/plugin.json`, `.codex-plugin/plugin.json` and, when present, the portable root `plugin.json`) so they stay in sync. Detects changed plugin paths under `plugins/` from the current branch diff against the first available remote base (`origin/develop`, `origin/master`, or `origin/main`) plus working-tree changes and any commit made under a plugin after the last commit that changed its version (so a plugin merged into the default branch without a bump is still detected there), and auto-selects the plugin when exactly one changed, even when other files outside `plugins/` are modified. When the repository has a single plugin, it is selected without showing the menu. Changed plugins whose manifest version already differs from the merge-base with that remote base (bumped in branch commits or in the working tree) are reported as already bumped, excluded from auto-selection, and marked as `✔ bumped` in the menu, so with several changed plugins the one still pending is auto-selected. Offers a semver bump (`patch`/`minor`/`major`) or a custom exact version, and aborts if the manifests are not already on the same version. After the version is selected, commits **only** the updated `plugin.json` manifests with a descriptive message (other staged, unstaged or untracked changes are left untouched), then pushes the branch automatically (`git push -u origin HEAD` when no upstream exists). It never force-pushes and also pushes default branches (`develop`, `master`, `main`); if the push fails, the local commit is kept and the script exits with an error. `--dry-run` (`-n`) runs the same prompts and prints the planned manifest updates, commit and push without changing anything. `--bump <patch|minor|major>` or `--set <version>` (mutually exclusive) skip the version prompt; `--help` (`-h`) prints usage. Implemented in `scripts/create-version.js` (zero external deps).

Pull requests must bump every plugin they change: the `Version bump` job (`.github/workflows/version-bump.yml`) runs `pnpm check-version-bump <base>` (`scripts/check-version-bump.js`) and fails when files under `plugins/<plugin>/` changed (except inside `tests/` or `evals/` directories) and the plugin version did not go up against the merge base, or when the Claude, Codex and portable manifests disagree. Run `pnpm create-version` before opening the pull request. Both scripts, and `scripts/validate-portable-plugins.js`, share `scripts/lib/plugin-manifests.js`.

## Single source of truth

- Toda pieza de información (procedimiento, roster, config, catálogo de IDs, formato, criterio) debe vivir en **un solo archivo** bien organizado con secciones claras.
- El resto de archivos que necesiten esa información deben **referenciar** el archivo + sección, nunca copiar el contenido.
- Antes de escribir un bloque de texto en un subcommand o regla, verificar si ya existe en otro archivo de `knowledge/`. Si existe, referenciar. Si no existe y es reutilizable, crearlo en `knowledge/` y referenciar.
- Cuando se detecte información duplicada entre archivos, consolidarla en el archivo más apropiado y reemplazar las copias por referencias.

## Uso de subagentes

- No crear subagentes salvo pedido explícito del usuario.
- Para búsquedas, reviews y análisis multiarchivo, trabajar directamente en la sesión principal.

## Centralización recursiva de instrucciones

`AGENTS.md` es fuente canónica para instrucciones de agente. Regla aplica a cada `CLAUDE.md` del proyecto, tanto en raíz como en subdirectorios.

Para cada `CLAUDE.md`, usar únicamente `AGENTS.md` hermano ubicado en mismo directorio. Nunca sustituirlo por `AGENTS.md` de raíz, directorio padre u otro nivel.

Cuando usuario solicite agregar, modificar o eliminar contenido de cualquier `CLAUDE.md`:

1. Identificar directorio exacto de `CLAUDE.md` solicitado.
2. Resolver `AGENTS.md` hermano en ese directorio.
3. Aplicar cambio en `AGENTS.md`.
4. No editar directamente `CLAUDE.md`.
5. Evitar instrucciones duplicadas o contradictorias entre ambos archivos.

La referencia `@AGENTS.md` se resuelve relativa al directorio que contiene `CLAUDE.md`.

### Normalización por directorio

- Si existe solo `AGENTS.md`, crear `CLAUDE.md`. En raíz, incluir `@AGENTS.md` más instrucción de centralización; en subdirectorios, incluir únicamente `@AGENTS.md`.
- Si existe solo `CLAUDE.md`, crear `AGENTS.md` hermano, mover allí contenido de `CLAUDE.md` y omitir únicamente primera línea cuando sea exactamente `@AGENTS.md`; después reemplazar `CLAUDE.md` por proxy correspondiente a su ubicación.
- Si ambos existen y `CLAUDE.md` ya está normalizado, no modificarlo.
- Si `CLAUDE.md` contiene instrucciones adicionales ausentes en `AGENTS.md`, migrarlas a `AGENTS.md` sin perder contenido y normalizar `CLAUDE.md`.
- Si ambos archivos son contradictorios, no sobrescribir automáticamente; informar paths exactos y solicitar resolución explícita.

Aplicar búsqueda recursiva cuando se solicite normalizar proyecto completo. Preservar contenido antes de migrarlo. No seguir ni sobrescribir symlinks automáticamente; tratar symlinks, directorios, archivos ilegibles y conflictos como resolución manual. Reportar archivos creados, migrados, normalizados, omitidos y conflictos.
