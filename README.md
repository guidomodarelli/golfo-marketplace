# 🛒 Golfo Marketplace

> Multi-provider marketplace de skills y plugins para agentes AI.  
> Soporta **Claude Code**, **Codex** y **Hermes** 🤖

---

## 📁 Estructura del repositorio

```
├── .claude-plugin/
│   └── marketplace.json        # Registro de plugins para Claude Code
├── .agents/plugins/
│   └── marketplace.json        # Registro de plugins para Codex
├── .agents/skills/             # Skills locales del repo (mantenimiento), no distribuidas
├── .claude/skills/             # Symlinks a .agents/skills para Claude Code
├── plugins/
│   └── <plugin-name>/
│       ├── .claude-plugin/
│       │   └── plugin.json     # Manifiesto del plugin para Claude Code
│       ├── .codex-plugin/
│       │   └── plugin.json     # Manifiesto del plugin para Codex (si es compatible)
│       ├── plugin.json         # Manifiesto portable Agent Plugins v1 (Hermes)
│       └── skills/
│           └── <skill-name>/
│               ├── SKILL.md    # Definición del skill — requerido para cada skill
│               └── evals/
│                   └── eval-config.json
└── skill-eval-runner/          # CLI para correr evals localmente
```

### 🔀 Implementaciones por proveedor (opcional)

Cuando un plugin requiere una implementación diferente por proveedor, usá subdirectorios en lugar de un `skills/` compartido:

```
plugins/<plugin-name>/
├── claude/
│   ├── .claude-plugin/plugin.json
│   └── skills/
└── codex/
    ├── .codex-plugin/plugin.json
    └── skills/
```

Cada registro luego referencia la ruta del subdirectorio de su proveedor (ej. `./plugins/<name>/codex`).

---

## 🧩 Plugins

Cada plugin tiene un ámbito: una plataforma o una tecnología. Una skill va al plugin **exclusivo** de su ámbito, y si sirve en varios ámbitos sube al plugin **compartido** que los cubre. El nombre del plugin dice cuándo no aplica: `golfo-node-backend` no sirve para un backend en Java, ni `golfo-react` para una UI nativa de Android.

| Plugin | Ámbito | Skills |
|---|---|---|
| `golfo-kit` | Núcleo para trabajar con agentes | skill-optimizer, be-ambitious, deepen-prompt, repensar, kiss, explain-in-layers, rioplatense, cross-agent-skill-portability, windows-git-bash-agent-gotchas |
| `golfo-engineering` | Cualquier lenguaje, front, back o CLI | constants-refactor, refactor-modularize-code, simplify-code, systematic-debugging, async-operation-error-handling, error-observability-diagnostics, review-maintainability, review-performance, review-security, vivid-visual-output, undocumented-protocol-client, cross-language-parity |
| `golfo-javascript` | Solo JavaScript y TypeScript, front o back | typed-errors-refactor, enforce-jsdoc-tsdoc, test-best-practices, mock-first-testing-design, golfo-lint-adoption, golfo-npm-package-release |
| `golfo-testing` | Testing en cualquier lenguaje | test-planning, fix-tests-intelligently |
| `golfo-frontend` | Cualquier tecnología de UI (web, mobile nativo o React) | ui-ux-flow-patterns, optimistic-action-mutations, ui-simplification, widget-ui-proposals |
| `golfo-react` | Solo React, web y React Native | react-render-performance-patterns |
| `golfo-web` | Solo web, cualquier framework | measured-performance-optimization, semantic-html-a11y, mobile-first-responsive-layout, user-manual, installed-pwa-platform-quirks, device-visual-bug-repro |
| `golfo-react-web` | Solo React en la web con SSR (Next.js, Remix, SSR propio) | prevent-ssr-hydration-mismatches, refactor-ssr-data-fetching, react-data-fetching-best-practices |
| `golfo-nextjs` | Solo Next.js App Router | nextjs-route-ui-boundaries |
| `golfo-node-backend` | Solo backend en Node.js | node-runtime-debugging |
| `golfo-cli` | Solo CLIs, cualquier lenguaje | interactive-cli-design |
| `golfo-demo` | Presentaciones HTML con transiciones 3D (de cualquier tema, técnicas y de producto) y demos en vivo | demo-ux-product, demo-tech-deck, spatial-slide-deck |
| `golfo-android` | Solo apps Android | android-flow-automation, edit-android-demo-recording |
| `golfo-git` | Git con cualquier host | sibling-worktree, generate-commit-messages, fix-in-ephemeral-clone, review-fix-loop, pr-flow-graph |
| `golfo-github` | Solo GitHub | feature-branch-pr, pr-description-template, pr-inline-comment-template, stacked-pr, codex-autofix-loop, claude-autofix-loop, codex-comment-closeout, inline-thread-autofix, pr-feedback-sweep, parallel-pr-hygiene |
| `golfo-planning` | Planificación con cualquier herramienta | create-issue, improve-spec, functionality-check |
| `golfo-jira` | Solo Jira | jira-ticket |

`golfo-github` trae además un hook de Claude Code que frena las respuestas a hilos y comentarios de PR que no usan los templates de `codex-comment-closeout` o `inline-thread-autofix`. Se instala con el plugin y no necesita configuración. Qué revisa, cómo se apaga y sus límites están en [`plugins/golfo-github/hooks/README.md`](plugins/golfo-github/hooks/README.md).

### 🔗 Dependencias entre plugins

Cada plugin se instala por separado, así que una skill no enlaza archivos de otro plugin: la nombra junto con su plugin (por ejemplo, «`async-operation-error-handling` (plugin `golfo-engineering`)»). La skill que nombra skills de otros plugins los declara en `metadata.plugin-dependencies` de su `SKILL.md`, como texto separado por comas:

```yaml
metadata:
  plugin-dependencies: "golfo-engineering, golfo-nextjs"
```

Instalá también esos plugins para que la skill pueda derivar a ellos. `pnpm check-plugin-boundaries` (CI) falla si un link se sale de su plugin o si una skill nombra una skill de otro plugin sin declararlo.

### 📦 Archivos compartidos (`shared/`)

Lo que usan varios plugins vive una sola vez en `shared/`: `references/agent-capabilities.md`, `references/review-convergence.md`, `references/skill-coverage.md` y el CLI `tools/skill-coverage/` (con sus tests). `shared/shared-files.json` dice qué plugin lleva cada uno; `pnpm sync-shared-files` escribe las copias en cada plugin y `pnpm sync-shared-files --check` (CI) falla si una copia difiere. Editá solo la fuente en `shared/` y volvé a sincronizar: las copias dentro de `plugins/` no se editan a mano.

---

## 🤖 Agent Ready

El plugin `golfo-agent-ready` (la skill `agent-ready-setup` y el paquete npm `@golfo/agent-ready`) tiene su propio
repositorio: [golfo-agent-ready](https://github.com/guidomodarelli/golfo-agent-ready). Ahí están la instalación y cómo pasar desde la
versión que se publicaba acá.

---

## 📦 Instalar este marketplace

Los nombres disponibles viven en `.claude-plugin/marketplace.json` y `.agents/plugins/marketplace.json`. Instalá el marketplace y reemplazá `<plugin-name>` por el plugin elegido:

```bash
# Claude Code, desde GitHub
claude plugin marketplace add --scope user guidomodarelli/golfo-marketplace
claude plugin install --scope user <plugin-name>@golfo-marketplace

# Codex, desde la raíz de un clone local de este repo
codex plugin marketplace add "$PWD"
codex plugin add <plugin-name>@golfo-marketplace

# Hermes, desde GitHub (paquete portable Agent Plugins v1 en plugins/<plugin-name>)
hermes plugins install guidomodarelli/golfo-marketplace#plugins/<plugin-name> --enable
hermes plugins update <plugin-name>   # traer una versión nueva
```

Hermes no usa `marketplace.json`: instala el directorio del plugin como paquete portable
y toma su `plugin.json` raíz y sus `skills/`. Las skills que no cumplen las restricciones de
Agent Skills (por ejemplo, una `description` de más de 1024 caracteres) se descartan sin
error, por eso `pnpm validate-portable-plugins` las valida en la CI.

---

## 🔧 Probar plugins y skills localmente

Usá esta guía para probar cualquier skill standalone, plugin o marketplace sin
publicarlo. Definí variables según el árbol que quieras probar:

```bash
MARKETPLACE_NAME="golfo-marketplace"
PLUGIN_NAME="<plugin-name>"
SKILL_NAME="<skill-name>"
PLUGIN_SRC="$PWD/plugins/$PLUGIN_NAME"
SKILL_SRC="$PLUGIN_SRC/skills/$SKILL_NAME"
```

Para una skill standalone, reemplazá `SKILL_SRC` por:

```bash
SKILL_SRC="$PWD/skills/$SKILL_NAME"
```

### 1. Cargar una skill directamente con symlink

Este método valida `SKILL.md`, recursos bundled y ejecución de la skill. No valida
manifests ni discovery del marketplace.

```bash
ln -sfn "$SKILL_SRC" "$HOME/.claude/skills/$SKILL_NAME"   # Claude Code
ln -sfn "$SKILL_SRC" "$HOME/.codex/skills/$SKILL_NAME"    # Codex
```

Reiniciá cada cliente después de crear el symlink. Las ediciones posteriores a
`SKILL.md`, `subcommands/*`, `knowledge/*`, `assets/*` o `scripts/*` quedan
reflejadas desde el repositorio.

### 2. Cargar un plugin en una sesión de Claude Code

Este método valida el plugin Claude sin instalarlo persistentemente:

```bash
claude --plugin-dir "$PLUGIN_SRC"
```

`--plugin-dir` no valida la instalación del marketplace Codex ni el registro de
`marketplace.json`.

### 3. Probar marketplace local completo

Ejecutá estos comandos desde raíz del marketplace, no desde `PLUGIN_SRC`:

```bash
# Claude Code
claude plugin marketplace add --scope local "$PWD"
claude plugin install --scope local "$PLUGIN_NAME@$MARKETPLACE_NAME"

# Codex
codex plugin marketplace add "$PWD"
codex plugin add "$PLUGIN_NAME@$MARKETPLACE_NAME"
```

Verificá instalación y discovery:

```bash
claude plugin list
codex plugin marketplace list
codex plugin list --json
```

Para probar cambios posteriores sin publicar el marketplace, actualizá la fuente
local cuando corresponda:

```bash
claude plugin marketplace update "$MARKETPLACE_NAME"
codex plugin marketplace upgrade "$MARKETPLACE_NAME"
```

### 4. Ejecutar evals de una skill

```bash
run-evals "$SKILL_SRC"
run-evals "$SKILL_SRC" --provider codex
```

Usá `--pretty` para un reporte legible. Las evals validan comportamiento de la
skill; no reemplazan la prueba de instalación del plugin o marketplace.

### ✅ Qué valida cada método

| Método | Valida | No valida |
|---|---|---|
| Symlink en `~/.claude/skills` o `~/.codex/skills` | Carga directa y cambios live de una skill | Manifests y registro del marketplace |
| `claude --plugin-dir` | Plugin Claude en una sesión | Instalación Codex y marketplace persistente |
| Marketplace local + `plugin install` / `plugin add` | Registry, manifests, plugin y skills del provider | Publicación remota |
| `run-evals` | Contrato y comportamiento declarado de una skill | Discovery del plugin instalado |

### 🗑️ Cleanup local

```bash
# Symlinks directos
rm -f "$HOME/.claude/skills/$SKILL_NAME" "$HOME/.codex/skills/$SKILL_NAME"

# Plugins instalados
claude plugin uninstall --scope local "$PLUGIN_NAME@$MARKETPLACE_NAME"
codex plugin remove "$PLUGIN_NAME@$MARKETPLACE_NAME"

# Marketplaces configurados
claude plugin marketplace remove "$MARKETPLACE_NAME"
codex plugin marketplace remove "$MARKETPLACE_NAME"
```

Solo los comandos de cleanup modifican la configuración local de los clientes;
el repositorio no cambia.

---

## ➕ Agregar un plugin

1. 🌿 Creá una feature branch: `feature/<plugin-name>`
2. 📂 Agregá tu plugin en `plugins/<plugin-name>/` siguiendo la estructura de arriba
3. 📋 Registralo en los archivos de registro correspondientes:
   - `.claude-plugin/marketplace.json` para Claude Code
   - `.agents/plugins/marketplace.json` para Codex
4. 🔍 Abrí un PR

> 📌 Un plugin debe aparecer en al menos un registro. Un plugin solo se instala para un proveedor si está listado en el `marketplace.json` de ese proveedor.
>
> 🔒 Todos los archivos `plugin.json` dentro del mismo plugin (`.claude-plugin/plugin.json`, `.codex-plugin/plugin.json` y el `plugin.json` portable de la raíz) deben compartir la misma versión. Si cambia cualquier skill, todos los manifiestos deben hacer bump juntos.
>
> 🧳 Cada plugin necesita un `plugin.json` portable en su raíz (Agent Plugins v1: `$schema` `https://agent-plugins.org/schemas/1.0.0/plugin.schema.json`, `name` igual al directorio y solo campos del spec) para poder instalarse en Hermes. `pnpm validate-portable-plugins` lo verifica.

**Formato de commit:** `feat(marketplace): add <name>`

---

## 🔖 Bumping de versión de un plugin

Usá el script `create-version` para hacer bump a la versión de un plugin. Actualiza el campo `version` en **todos** los manifiestos (`.claude-plugin/plugin.json`, `.codex-plugin/plugin.json` y, si existe, el `plugin.json` portable de la raíz) a la vez, manteniéndolos sincronizados. `pnpm cv` es un alias corto con los mismos argumentos (`pnpm cv --dry-run`).

```bash
pnpm create-version              # auto-detecta el único plugin cambiado sin bump en la branch; si no, muestra menú
pnpm create-version golfo-kit    # apuntá a un plugin directamente por nombre
pnpm create-version --dry-run  # preview sin escribir, commitear ni pushear (shorthand: -n)
pnpm create-version golfo-kit --bump minor  # sin prompts (patch | minor | major)
pnpm create-version --set 2.0.0  # versión exacta sin prompts
pnpm create-version --help     # ayuda (shorthand: -h)
```

El script compara branch actual contra primera base remota disponible (`origin/develop`, `origin/master` u `origin/main`) y suma cambios locales y los commits hechos en cada plugin después del último cambio de su versión (así detecta un plugin mergeado a la rama default sin bump) para detectar qué plugin cambió. Si el repo tiene un solo plugin, lo selecciona sin mostrar el menú. Ignora archivos fuera de `plugins/` para esa decisión. Luego pregunta cómo establecer la nueva versión — un semver bump (`patch` / `minor` / `major`) calculado desde la versión actual, o una versión exacta personalizada — crea un commit que incluye **solo** los `plugin.json` actualizados (el resto de cambios staged, unstaged o untracked queda intacto) y hace `push` automático de la rama (con `-u origin HEAD` si todavía no tiene upstream). Nunca hace force-push y también pushea las ramas default (`develop`, `master`, `main`); si el push falla, el commit local se conserva y el script termina con error. Con `--dry-run` (o `-n`) recorre los mismos prompts y muestra qué archivos actualizaría, el commit y el push planeados, sin modificar nada. `--bump <kind>` o `--set <version>` evitan el prompt de versión (no se pueden combinar) y `--help` (`-h`) muestra el uso.

> ⚠️ Antes de escribir, valida que todos los manifiestos ya compartan la misma versión y aborta si difieren — nunca vas a hacer bump desde un estado inconsistente.

### Check de versión en la CI

El workflow `.github/workflows/version-bump.yml` corre en cada pull request el job `Version bump` (`pnpm check-version-bump <base>`). Falla si un plugin cambió respecto del merge base sin subir su versión, si los manifiestos (Claude, Codex y portable) quedaron en versiones distintas o si la versión no es `MAJOR.MINOR.PATCH`. Cuentan como cambio todos los archivos bajo `plugins/<plugin>/` salvo los que están dentro de carpetas `tests/` o `evals/`, que no cambian lo que el plugin entrega a los agentes. Un plugin nuevo pasa sin versión base. Para correrlo local: `pnpm check-version-bump` (compara contra `origin/main`).

### Validación del paquete portable (Hermes)

El shard `shell` de `Shell suites` de `.github/workflows/tests.yml` corre `pnpm validate-portable-plugins`
(`scripts/validate-portable-plugins.js`). Falla si un plugin no tiene `plugin.json` portable en su
raíz, si ese manifest no declara el schema de Agent Plugins v1, usa otro `name`, agrega campos
fuera del spec o difiere en versión del manifest de Claude, si alguna `skills/*/SKILL.md` tiene
un `name` distinto de su directorio o una `description` vacía o de más de 1024 caracteres, o si hay
un `SKILL.md` anidado dentro de una skill fuera de `assets/`, `references/`, `templates/` o
`scripts/`: Hermes recorre `skills/` recursivamente y lo instalaría como una skill aparte.

---

## 🧪 Correr tests shell localmente

Las suites shell usan [bats-core](https://github.com/bats-core/bats-core) con versión y dependencias fijadas en `pnpm-lock.yaml`. Requieren Node.js 24 (versión exacta en `.nvmrc`) y pnpm 12 (fijado en `packageManager`). `pnpm-workspace.yaml` activa `shellEmulator`, así los scripts con sintaxis POSIX (`VAR=valor comando`) corren igual en Windows.

```bash
# Instalación reproducible
pnpm install --frozen-lockfile

# Todas las suites
pnpm run test
```

`pnpm run test:shell` corre las suites bats rápidas (create-version, check-version-bump, el contrato del
eval runner, el lanzador de bats y las de otras skills). La CI usa esos mismos scripts, así que la lista de suites vive en un solo lugar: `package.json`.

Esos scripts y la CI corren bats con `scripts/run-bats.sh`, que arranca el bats de las devDependencies.
Para correr bats a mano, usá el mismo script (`bash scripts/run-bats.sh <opciones> <archivos>`) y no
`pnpm exec bats`. En Windows, el shim de pnpm arranca bats por su ruta `C:\`, y con esa ruta bats abre un
proceso por cada comando de su propia librería (#95).

`pnpm run test:review-fix-loop` corre solo la suite del helper de `review-fix-loop`, que usa
providers falsos y no llama a Claude ni a Codex reales.
`pnpm run test:sibling-worktree` corre la suite del helper de `sibling-worktree` sobre repos git
temporales.
`pnpm run test:skill-coverage` corre con `node --test` la suite del motor de cobertura incremental de
skills (`shared/tools/skill-coverage/`, la fuente que `pnpm sync-shared-files` copia a cada plugin) sobre repos git temporales; usa `@babel/parser`
de las devDependencies para el análisis por símbolos.
`pnpm run test:pr-reply-hook` corre con `node --test` la suite del hook de respuestas de PR de
`golfo-github`: ejecuta el hook como proceso, igual que Claude Code, contra los templates reales del plugin.
La [biblioteca de terminal](shared/tools/terminal-ui/README.md) tiene dos suites. `pnpm run test:vivid-launcher`
prueba el instalador, los ejemplos de la guía, el [encabezado fijo](shared/tools/cli-audit/README.md#contrato-del-encabezado-fijo), la galería, la demo y los
informes. Probá el [selector de tiempo](shared/tools/terminal-ui/README.md#selector-de-tiempo) con `pnpm demo:time`.
`pnpm run test:cli-prompts` cubre los prompts, la navegación y la ayuda. Ambas ejercitan Python y
Node en pseudoterminal y comparan bytes. Los pares cuyos nombres o carpetas difieren se declaran en `parity.json`.

Al cambiar una vista, `pnpm run check-terminal-composition` revisa los árboles sintácticos de ambos lenguajes.
Admite rutas explícitas de módulos `.mjs` y `.py`. Distingue llamadas directas al pintor (`UI001`), espaciado
manual (`UI002`), color ANSI (`UI003`) y símbolos de controles armados a mano (`UI004`). El JSON separa
`passed`, `failed` y `unchecked`. Corregí los hallazgos en el componente responsable o pasá propiedades a
la instancia. Un hallazgo o un formato sin revisar devuelve 1. Los temas, renderizadores y adaptadores de
terminal se verifican con sus pruebas de comportamiento. La suite de prompts incluye este control.
`pnpm run test:pr-flow-graph` corre con `node --test` las suites de `pr-flow-graph`: el
validador del modelo, los renderers de Mermaid y HTML, la compuerta de Lean, el contrato del CLI y la
página del grafo en un navegador real. Esta última usa `playwright-core` y su Chromium, igual que la
suite de `user-manual`, y toma ELK de la devDependency `elkjs`, sin red.
`pnpm run test:user-manual` corre con `node --test` las suites de `user-manual`: el contrato CLI de
`check-manual.mjs` y `build-manual.mjs` (sin dependencias) y la prueba de navegador de la
lectura por etapas y del adaptador de visor. Esta última usa `playwright-core` (devDependency) y
necesita su Chromium: `pnpm exec playwright-core install chromium` lo descarga, o
`PLAYWRIGHT_CHROMIUM_EXECUTABLE` apunta a un binario ya instalado. En local, sin Playwright, se marca
como omitida; en la CI (`CI` definido) es obligatoria y falla si no puede correr.
`pnpm run test:kiss` corre con `node --test` la suite del verificador de tablas de decisión de `kiss`
(`scripts/check-decision-table.mjs`): faltantes, solapamientos, equivalencia entre dos tablas y exit codes.
Sin dependencias.
`pnpm run test:ui-simplification` corre con `node --test` la suite del medidor de interacción
de `ui-simplification` (`scripts/interaction-recorder.js`) en un navegador real: clics, teclado y
rueda reales sobre páginas servidas con `page.route`, incluidas navegaciones completas. Usa
`playwright-core` y su Chromium como las dos anteriores, y se omite o falla con las mismas reglas.
Incluye la suite del contador de piezas de UI (`scripts/count-ui-pieces.mjs`) sobre repos git temporales,
que no necesita navegador, y la del componente para ordenar arrastrando (`assets/reorder.js`), que lo
empaqueta con esbuild y arrastra en Chromium.
`pnpm run test:vivid-emoji` corre con `node --test` la suite del catálogo y el verificador de emojis de
`vivid-visual-output` (`scripts/emoji/`): banderas por nombre de país, emojis de entorno, el todo o nada
por grupo, las reglas de ancho y los exit codes del CLI. Sin dependencias. También falla si
`scripts/emoji/catalog.json`, `scripts/emoji/catalog-data.sh` o `scripts/emoji/catalog_data.py` no están al día con Node: se regeneran con
`node plugins/golfo-engineering/skills/vivid-visual-output/scripts/emoji/build-catalog.mjs`. La misma corrida
compara byte a byte con Node las versiones de bash (`catalog.sh` y `verify.sh`) y de Python (`catalog.py` y `verify.py`), en `tests/emoji-parity.test.mjs`: casos fijos, fuzz con semilla fija que cambia `EMOJI_FUZZ_SEED`, UTF-8 inválido, cada modo de color y las tablas de `catalog-data.sh` en todos los code points. Saltea
la versión cuyo intérprete no está (`bash`, `python3`), salvo con `EMOJI_PORTS_REQUIRED=bash,python`, como en la CI;
`EMOJI_BASH` elige otro bash (en macOS, `EMOJI_BASH=/bin/bash` prueba el 3.2) y `EMOJI_PYTHON` otro Python.
`pnpm run test:cross-language-parity` corre con `node --test` la suite de `check-parity-diff.mjs`, el
verificador de `cross-language-parity`, sobre repos git temporales: grupos inferidos y declarados en
`parity.json`, cambios en una sola versión con y sin la suite de paridad, borrados, ports nuevos y exit codes.
`skill-eval-runner/install.sh` instala `run-evals` como symlink al script del repo o, donde no hay
symlinks reales (Git Bash en Windows), como un lanzador que lo ejecuta: nunca una copia que quede vieja.

Cada test tiene un timeout de 30 segundos: `test:shell` usa `BATS_TEST_TIMEOUT=30` y las suites
bash de `review-fix-loop` y `sibling-worktree` corren cada test bajo `timeout` (`gtimeout` en macOS).
Las suites bats corren con `LC_ALL=C.UTF-8`: el shell de `pnpm run` no pasa la configuración
regional, y sin UTF-8 bats no ejecuta los tests cuyo nombre lleva tildes.
Un test que se cuelga falla con `timeout` en vez de bloquear la corrida. Para cambiar el límite en las
suites bash, exportá `TEST_TIMEOUT_SECONDS`.

### Qué corre la CI en cada PR

El workflow [Tests](.github/workflows/tests.yml) corre completo en cada PR, en cada push a `main` y con `workflow_dispatch`.
La matriz de Linux distribuye las suites de `package.json` por duración y dependencias. Para sumar una, agregar el nombre
sin `test:` al campo `suites` de un solo shard. `pnpm run test:ci-shards` valida el reparto y la separación de los tests de emojis.
El lanzador y el catálogo de emojis se prueban por separado, también localmente.

En Linux, el grupo `emoji` compara los resultados de Bash y Python con Node. Además compila Bash 3.2.57
y repite las pruebas de Bash con esa versión, incluidos los kits de terminal de Bash y zsh. El grupo
`terminal` cubre los atajos y la pseudoterminal con `test:cli-prompts`. El control `Tests` exige Linux y Windows.

Para comprobar también la terminal nativa en una Mac, ejecutá desde la raíz del repo

```bash
KIT_BASH=/bin/bash KIT_SHELLS_REQUIRED=bash,zsh node --test plugins/golfo-engineering/skills/vivid-visual-output/tests/terminal-kit-shell.test.mjs
python3 -m unittest discover -s plugins/golfo-cli/skills/interactive-cli-design/scripts/prompts/tests \
  -p test_audit.py -k real_prompt_session -k live_checklist_and_header -k menu_key_parity -k wide_header
```

### Qué suite correr según el cambio

Durante una tarea, corré solo lo que cubre el cambio y dejá la suite completa a la CI:

| Cambio | Comando local |
|---|---|
| `review-fix-loop`, `sibling-worktree`, `create-version`, `check-version-bump`, `validate-portable-plugins` o el eval runner | Su suite (`pnpm run test:review-fix-loop`, `pnpm run test:sibling-worktree`, `bash scripts/run-bats.sh tests/create-version.bats tests/check-version-bump.bats tests/validate-portable-plugins.bats`, `bash scripts/run-bats.sh skill-eval-runner/tests/*.bats`) |
| Motor de cobertura de skills (`shared/tools/skill-coverage/**`) | `pnpm run test:skill-coverage` y `pnpm sync-shared-files` |
| Hook de respuestas de PR de `golfo-github` (`plugins/golfo-github/hooks/**`) o los templates de `codex-comment-closeout` e `inline-thread-autofix` | `pnpm run test:pr-reply-hook` |
| Respuesta dentro del comentario de PR (`plugins/golfo-github/tools/answer-in-comment/**`) o cierre de `codex-comment-closeout` (`scripts/`, `templates/`) | `bash scripts/run-bats.sh plugins/golfo-github/tools/answer-in-comment/tests/answer-in-comment.bats plugins/golfo-github/skills/codex-comment-closeout/tests/closeout.bats` |
| Lanzador o kit de terminal de `vivid-visual-output` (`plugins/golfo-engineering/skills/vivid-visual-output/scripts/launcher/**` o `scripts/terminal/**`) | `pnpm run test:vivid-launcher` |
| Un archivo de `shared/`, `shared/shared-files.json`, un link entre skills o `metadata.plugin-dependencies` | `pnpm sync-shared-files --check`, `pnpm check-plugin-boundaries` y `bash scripts/run-bats.sh tests/sync-shared-files.bats tests/check-plugin-boundaries.bats` |
| `explain-in-layers` y su ejemplo de decisión | `pnpm run test:explain-in-layers` con Chromium y las [evals de la skill](#-correr-evals-localmente) |
| `user-manual` y [Heritage Spec](plugins/golfo-web/references/DESIGN.md): navegación, `scripts/check-*`, `build-manual.mjs` o `assets/` | `pnpm run test:user-manual` (con Playwright para la suite de navegador) y, si se tocó la paleta, `bash scripts/run-bats.sh plugins/golfo-web/skills/user-manual/tests/check-design-tokens.bats` |
| `pr-flow-graph`: el modelo de flujo, `scripts/` o `assets/flow-graph-template.html` | `pnpm run test:pr-flow-graph` (con Playwright para la suite de navegador) |
| Verificador de tablas de decisión de `kiss` (`scripts/`) | `pnpm run test:kiss` |
| Medidor y contador de piezas de `ui-simplification` (`scripts/`) | `pnpm run test:ui-simplification` (con Playwright) |
| Emojis de `vivid-visual-output` (`scripts/emoji/`) | `pnpm run test:vivid-emoji` |
| Verificador de `cross-language-parity` (`scripts/check-parity-diff.mjs`) | `pnpm run test:cross-language-parity` |
| Componentes compartidos de terminal (`shared/tools/terminal-ui/`) | `pnpm run test:cli-prompts` y `pnpm run test:vivid-launcher` |
| Módulos de prompts de `interactive-cli-design` (`scripts/prompts/`) | `pnpm run test:cli-prompts` (lógica en Node y Python y escenarios en una pseudoconsola real; en Windows, los de PTY necesitan `pip install pywinpty` y si no se saltean) |
| Orquestador de `android-flow-automation` y scripts de `edit-android-demo-recording` (`plugins/golfo-android/skills/edit-android-demo-recording/scripts/`: compilador, componente del cursor, proyecto de HyperFrames, placa de título, cinta mock o E2E con el commit de la app, compresión final para GitHub, verificador, procedencia, carpeta de trabajo por etapas e instalador) | `pnpm run test:edit-android-demo-recording` (los casos con fotogramas reales necesitan `ffmpeg` y `ffprobe`, y los del commit, `git`; el render del cursor y el de la placa de título, además, `HYPERFRAMES_TEST_PROJECT` apuntando a una carpeta preparada con `ensure_tools.py --project <carpeta> --install`; sin eso se saltean) |
| `demo-tech-deck` (`plugins/golfo-demo/skills/demo-tech-deck/scripts/`: componentes, verificador `check_deck.py`, importador `import_capture.py` y ejemplo offline) | `pnpm run test:demo-tech-deck` (la CI la repite con Python 3.9, la versión mínima que promete) |
| Helper de `jira-ticket` (`scripts/jira-ticket.py`) | `pnpm run test:jira-ticket` (necesita `pytest`: `python3 -m pip install pytest`) |
| Verificador de planes de `demo-ux-product` (`plugins/golfo-demo/skills/demo-ux-product/scripts/check_demo_plan.py` o `assets/demo-plan-template.md`) | `pnpm run test:demo-ux-product` (la CI la repite con Python 3.9) |
| Biblioteca de `spatial-slide-deck` y armado compartido de las presentaciones (`plugins/golfo-demo/tools/`) | `pnpm run test:deck-stage` (la CI la repite con Python 3.9) |
| Sistema visual compartido (`plugins/golfo-demo/assets/`) y verificador `check_stage.mjs`, probados con el ejemplo de cada skill | `pnpm run test:demo-stage` (Chromium) |
| Diapositivas bilingües de `demo-ux-product` | `pnpm run test:demo-ux-product` y `pnpm run test:demo-ux-slides` (Chromium) |
| Frontmatter de una skill o `plugin.json` de un plugin | `pnpm validate-portable-plugins` |

Anteponé `LC_ALL=C.UTF-8` a cada `bats` (ver más arriba). En Windows, `bats --jobs` no funciona:
Git Bash no trae `flock` ni GNU `parallel`.

---

## 🧪 Correr evals localmente

```bash
# Configuración inicial (una sola vez)
cd skill-eval-runner && ./install.sh

# Correr evals para un skill específico (JSONL por defecto)
run-evals plugins/<plugin-name>/skills/<skill-name>

# Reporte legible con colores (opcional)
run-evals plugins/<plugin-name>/skills/<skill-name> --pretty

# Run every case N times and report flaky cases (passed some runs) apart from broken ones
run-evals plugins/<plugin-name>/skills/<skill-name> --repeat 3

# Override de proveedor (por defecto: auto-detecta Codex o Claude)
run-evals plugins/<plugin-name>/skills/<skill-name> --provider codex

# Medir la activación del description con evals/trigger-evals.json (solo Claude)
run-evals plugins/<plugin-name>/skills/<skill-name> --triggers --repeat 3

# Correr los evals de un directorio de rules (rules/*.md sin SKILL.md, por ejemplo un stack de un pack de contenido)
run-evals ../golfo-agent-profiles/stacks/nextjs

# Correr cada caso también sin la skill y calificar esa respuesta con las mismas aserciones (duplica llamadas)
run-evals plugins/<plugin-name>/skills/<skill-name> --baseline --repeat 3

# Override persistente de proveedor
export GOLFO_MARKETPLACE_EVAL_PROVIDER=codex
```

Con `--baseline`, el JSONL de cada caso suma `baseline`. Su `status` es `passed` si el caso pasa sin la skill en
todas las corridas calificadas, y entonces no discrimina: pasaría aunque la skill no aportara nada. Vale `flaky` si
pasa solo en algunas, `failed` si falla en todas, e `infrastructure` si el provider falló en todas y no hubo nada que
calificar. El resumen suma `baseline_passed` y `baseline_flaky`, y `--pretty` lista los casos que pasan sin la skill.
Solo la corrida con la skill decide si un caso pasa.

Un caso que pasa sin la skill a propósito, porque mide algo que el modelo ya hace bien por defecto, se marca como caso
de control con `"control": "<motivo>"`. El motivo no puede estar vacío. Si pasa sin la skill, no cuenta en
`baseline_passed`: suma en `baseline_control`, `baseline.control` lleva el motivo y `--pretty` lo lista aparte.

En Windows (Git Bash, MSYS2 o Cygwin), el prompt nombra la copia de la skill con su ruta de Windows
(`cygpath -m`), porque el CLI nativo del agente no abre una ruta como `/tmp/tmp.X`.

**Activación (`--triggers`):** mide si el `description` hace que el agente elija la skill.

- **Los pedidos** salen de `evals/trigger-evals.json`, con el formato de skill-creator `[{query, should_trigger}]`, o
  de un archivo pasado con `--config`.
- **Cada corrida** usa un directorio vacío con una copia del frontmatter bajo un nombre único, que es la única skill
  del proyecto. Corre con `--setting-sources project`, así que no entran las skills ni los plugins del usuario.
- **Pasa** si la primera herramienta que llama el agente elige esa copia cuando debe, y no la elige cuando no debe.
  Si la sesión no cargó la copia, la corrida no se califica.
- **El JSONL** tiene una línea `trigger` por pedido y una `trigger_summary` con `trigger_rate`, la tasa en los pedidos
  que deben activarla, y `false_trigger_rate`, la tasa en los que no.
- **Solo funciona con Claude.** No se combina con `--all` ni con `--baseline`.

**Directorios de rules:** una rule no es una skill, así que un directorio con `rules/*.md` y sin `SKILL.md` es un
destino propio. Puede ser un stack, un profile o `base/` de un pack como golfo-agent-profiles. Sus evals van al lado,
en `<dir>/evals/eval-config.json`, y el prompt le pide al agente que aplique las rules de `<dir>/rules/` que cubren el
pedido. Ese directorio no se instala como skill. La copia aislada incluye las otras carpetas del pack, sin los
`evals/` del directorio, así que una rule que nombra a otra por su archivo (por ejemplo, una de `base/rules/`) la
encuentra. Si el directorio tiene `SKILL.md`, es una skill aunque traiga `rules/`.

**Qué puede leer el agente con Claude:**

- **Con la skill:** su directorio de trabajo y la copia de la skill, sin `evals/` (`--add-dir`).
- **Sin la skill:** solo su directorio vacío.

`Read`, `Glob` y `Grep` no van en `--allowedTools`, porque ahí permiten cualquier ruta. Con esa libertad, la corrida sin
la skill leía las copias instaladas de la skill, con sus `evals/`: los cachés de plugins y el clon del marketplace
(#93). Cada lectura que Claude rechaza suma en `usage.permission_denials`, con la skill y en `baseline.usage` sin
ella. Con `--repeat`, cada elemento de `run_results` trae su propio `usage`.

Con Codex, `codex exec --sandbox read-only` puede leer todo el disco: ahí la baseline no tiene este aislamiento.
