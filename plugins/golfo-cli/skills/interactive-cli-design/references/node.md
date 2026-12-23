# Node

Probado en pseudoconsolas de Windows y Linux con Node 24, `@clack/prompts` 1.8 y `@inquirer/prompts` 8.7. Antes de usar otra versión, mirar su documentación.

Usar la librería de prompts que el proyecto ya tenga. Sin ninguna, `@clack/prompts` trae lista con búsqueda y multiselect con menos código; proponerla como decisión explícita.

## Parser

`parseArgs` es nativo y alcanza para flags sin subcomandos. Con `strict: true` falla ante un flag desconocido, y el mensaje trae varias líneas.

```js
import { parseArgs } from 'node:util';

const FLAG_OPTIONS = {
  help: { type: 'boolean', short: 'h' },
  version: { type: 'boolean', short: 'V' },
  'no-input': { type: 'boolean' },
  force: { type: 'boolean', short: 'f' },
  name: { type: 'string', short: 'n' },
  runtime: { type: 'string' },
  features: { type: 'string', multiple: true },
};

class UsageError extends Error {}
class CancelledError extends Error {}

function parseFlags(argv) {
  try {
    return parseArgs({ args: argv, options: FLAG_OPTIONS, strict: true }).values;
  } catch (parseError) {
    throw new UsageError(parseError.message.split('\n')[0], { cause: parseError });
  }
}
```

`multiple: true` acepta el flag repetido. Para aceptar también comas y `none`:

```js
const features = flags.features?.flatMap((value) => value.split(',')).filter((value) => value && value !== NONE_VALUE);
```

## Ayuda

Con `parseArgs`, instalá los [módulos de prompts](native-prompts.md#módulos-listos) en `prompts/`. Componé las secciones con `HelpOptions` y usá `Help` para una ayuda completa. El control mide en celdas, alinea las dos columnas y apila la descripción cuando no caben al menos 24 celdas para ella. El tema respeta `NO_COLOR` y la salida por pipe.

```js
import { createPainter, detectColorDepth } from './prompts/index.mjs';
import { Flag, HelpOptions } from './prompts/terminal-controls.mjs';
import { Inline, promptUI, Stack, Text } from './prompts/terminal-ui.mjs';

const depth = detectColorDepth(process.stdout, { toolName: 'tool' });
const ui = promptUI(createPainter(depth));
const columns = Math.max(3, Math.min(process.stdout.columns || Number(process.env.COLUMNS) || 80, 80));
const usage = Inline([Text('Uso:'), Text('tool init', { tone: 'bold' }), Flag('name', { argument: 'valor' })], { gap: 1 });
const options = HelpOptions([
  [Flag('name', { short: 'n', argument: 'valor' }), 'Nombre del proyecto. Obligatorio sin terminal.'],
  [Flag('help', { short: 'h' }), 'Muestra esta ayuda.'],
], { margin: { left: 2 } });
const section = Stack([Text('Opciones', { tone: 'strong' }), options]);
process.stdout.write(ui.text(Stack([usage, section], { gap: 1 }), columns) + '\n');
```

Con `commander` 13 o posterior, `configureHelp` acepta `styleCommandText`, `styleSubcommandText`, `styleOptionText`, `styleArgumentText` y `styleTitle`, y ya arma las dos columnas: pintar ahí con los mismos roles.

## Se puede preguntar

```js
function canPrompt(flags, env = process.env) {
  const continuousIntegration = env.CI?.toLowerCase();
  const isContinuousIntegration = continuousIntegration && continuousIntegration !== '0' && continuousIntegration !== 'false';
  return Boolean(process.stdin.isTTY && process.stderr.isTTY)
    && !flags['no-input'] && !isAgentSession(env) && !isContinuousIntegration && env.TERM !== 'dumb';
}
```

`isAgentSession` es la del kit de `vivid-visual-output` (`references/terminal.md`, «Modo agente»). Si el proyecto conserva helpers de consola propios en lugar del kit (`vivid-visual-output` reusa lo que ya existe), sumarles solo esa función con su tabla de señales. Bajo un agente no se pregunta aunque stdin y stderr sean terminales ([agent-mode.md](agent-mode.md)).

## Widgets

Las dos librerías dibujan en stdout por default. Cambiarlo en **cada** prompt: en clack va en las opciones y en Inquirer, en el segundo argumento.

| Widget | `@clack/prompts` | `@inquirer/prompts` |
|---|---|---|
| Confirm | `confirm({ message, initialValue: false, output })` | `confirm({ message, default: false }, { output })` |
| Radio | `select({ message, options, output })` | `select({ message, choices }, { output })` |
| Lista con búsqueda | `autocomplete({ message, options, maxItems, output })` | `search({ message, source }, { output })` |
| Multiselect | `multiselect({ message, options, required: false, output })` | `checkbox({ message, choices }, { output })` |
| Texto | `text({ message, validate, output })` | `input({ message, validate }, { output })` |
| Secreto | `password({ message, output })` | `password({ message, mask: true }, { output })` |

Las opciones de clack son `{ value, label }` y las de Inquirer, `{ value, name }`. En clack, `validate` devuelve el texto del error o `undefined`; en Inquirer, `true` o el texto del error.

`multiselect` de clack tiene `required` en `true` por default: sin `required: false`, la lista vacía no se puede confirmar.

## Cancelación

Clack devuelve un símbolo y no lanza nada. Chequearlo en cada respuesta:

```js
import * as prompts from '@clack/prompts';

const PROMPT_STREAM = { output: process.stderr };

function unwrap(answer) {
  if (prompts.isCancel(answer)) throw new CancelledError();
  return answer;
}

const runtime = unwrap(await prompts.select({ message: 'Runtime', options: RUNTIME_OPTIONS, ...PROMPT_STREAM }));
```

Inquirer lanza una excepción: distinguirla por nombre con `error.name === 'ExitPromptError'`.

## Punto de entrada

```js
import { createTerminalUI, Notice } from './prompts/terminal-ui.mjs';

main(process.argv.slice(2)).catch((error) => {
  const terminal = createTerminalUI();
  if (error instanceof CancelledError) {
    prompts.cancel(terminal.text(Notice('Cancelado: no se cambió nada.')), PROMPT_STREAM);
    process.exitCode = EXIT_CODE.cancelled;
    return;
  }
  const problem = Notice(error.message, { mark: TOOL_NAME + ':', tone: 'error' });
  process.stderr.write(terminal.text(problem) + '\n');
  process.exitCode = error instanceof UsageError ? EXIT_CODE.usage : EXIT_CODE.failure;
});
```

Asignar `process.exitCode` en vez de llamar a `process.exit()`, que tira los datos todavía sin escribir, en un pipe y también en una terminal. Si hay que terminar ya, usar `exitAfterOutput(código)` de `prompts/terminal-page.mjs`.

## Comando equivalente

Las comillas dependen de la plataforma: simples en POSIX, donde dejan el valor literal, y dobles en Windows, porque `cmd.exe` no entiende las simples.

```js
import { EquivalentCommand } from './prompts/terminal-controls.mjs';
import { createTerminalUI } from './prompts/terminal-ui.mjs';

const POSIX_SAFE_TOKEN = /^[\w@%+=:,./-]+$/;
const WINDOWS_SAFE_TOKEN = /^[\w@+=:,./\\-]+$/;

function quoteForShell(value) {
  if (process.platform !== 'win32') {
    return POSIX_SAFE_TOKEN.test(value) ? value : `'${value.replaceAll("'", `'\\''`)}'`;
  }
  if (WINDOWS_SAFE_TOKEN.test(value)) return value;
  // En Windows una barra solo se duplica antes de una comilla o al final del argumento.
  const escaped = value.replace(/(\\*)"/g, '$1$1\\"').replace(/(\\+)$/, '$1$1');
  return `"${escaped}"`;
}

function printEquivalentCommand(toolName, commandArguments) {
  const parts = [toolName, ...commandArguments.map(quoteForShell)];
  const repeat = EquivalentCommand(parts, {
    nerdFont: Boolean(process.stderr.isTTY) && process.env.NERD_FONT !== '0',
    multiline: Boolean(process.stderr.isTTY) && process.platform !== 'win32',
    indent: 2, margin: { top: 1 },
  });
  process.stderr.write(createTerminalUI().text(repeat, Math.max(3, process.stderr.columns || 80)) + '\n');
}
```

En Windows, las comillas dobles sirven igual en `cmd.exe` y en PowerShell para los espacios, los acentos y la comilla simple. Con `$`, acento grave, comillas dobles o un valor vacío no hay una forma única: `equivalentCommands` (en `command-line.mjs`) devuelve entonces un comando para cada shell, y el de PowerShell lleva `--%`. Mostrá uno `EquivalentCommand` por cada par, con su `title`, como hace el corredor del kit. `cmd.exe` expande `%VAR%` aun entre comillas: si el valor trae `%`, avisá que puede necesitar ajuste. Con el [perfil `equivalent`](../../../tools/cli-audit/README.md#cómo-termina-una-corrida) se prueba en los dos shells.

## Trampas

- **`argv.length === 0`** distingue la invocación sin argumentos, que abre el wizard completo.
- **`--help` junto a un flag desconocido:** con `strict: true` gana el error, pero la ayuda tiene que salir con 0. Buscá `-h` y `--help` antes de `--` y mostrá la ayuda sin parsear el resto. [`runCli`](definition.md#correr-el-cli) ya lo hace.
- **Sin dependencias:** los módulos de `scripts/prompts/node/` dan flechas, filtro, ventana, secreto y respaldo numerado sin ninguna dependencia ([native-prompts.md](native-prompts.md#uso-en-node)): usarlos en vez de bajar a `readline`, que no tiene flechas. Si igual se usa `readline`, `rl.question` escribe en la `output` que se le pase: pasarle `process.stderr`.
- **`setRawMode(false)` + `readline` + `setRawMode(true)` en Windows:** después de la pregunta stdin no entrega más teclas, aunque `isRaw` diga `true`. Si el CLI tiene teclas propias en modo crudo (un menú propio, un atajo global), las preguntas no usan `readline`: se leen con el mismo lector, sin salir del modo crudo, que es lo que hace `createPromptSession` de los módulos ([native-prompts.md](native-prompts.md#teclas-globales-una-sola-sesión-de-teclado)).
