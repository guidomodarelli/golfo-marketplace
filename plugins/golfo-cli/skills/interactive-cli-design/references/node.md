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

Con `parseArgs` la ayuda se escribe a mano. Este helper arma cada sección en dos columnas, distinguiendo cada papel con una paleta chica (títulos en acento y negrita, comandos en negrita, flags en acento, valores atenuados), y la apila si la terminal es angosta. `styleText` con `stream` omite los escapes cuando stdout no es una terminal o hay `NO_COLOR`; necesita Node 22.13 o posterior. Mide con `.length`: alcanza para nombres ASCII y descripciones en español, no para emojis ni texto de doble ancho.

```js
import { styleText } from 'node:util';

// El carácter del proyecto: reemplazar estos valores, solo muestran la forma. Un acento más negrita y atenuación: ningún papel se confunde con otro.
const HELP_ACCENT = 'green';
const HELP_STYLES = { title: ['bold', HELP_ACCENT], command: 'bold', flag: HELP_ACCENT, value: 'dim' };
const HELP_INDENT = 2;
const HELP_GAP = 2;
const MIN_DESCRIPTION_COLUMNS = 24;
const MAXIMUM_HELP_COLUMNS = 80; // la tabla nunca es más ancha, aunque la terminal sí lo sea

const paint = (role, text) => styleText(HELP_STYLES[role], text, { stream: process.stdout });
const terminalColumns = () =>
  Math.min(process.stdout.columns || Number(process.env.COLUMNS) || MAXIMUM_HELP_COLUMNS, MAXIMUM_HELP_COLUMNS);

function wrapWords(text, width) {
  const lines = [];
  let line = '';
  for (const word of text.split(' ')) {
    if (line && line.length + 1 + word.length > width) {
      lines.push(line);
      line = word;
    } else {
      line = line ? `${line} ${word}` : word;
    }
  }
  return [...lines, line];
}

/** Una sección de dos columnas. term: [[rol | null, texto], ...]; el rol pinta cada parte del nombre. */
function renderHelpSection(title, rows, columns = terminalColumns()) {
  const terms = rows.map(({ term, description }) => ({
    plain: term.map(([, text]) => text).join(''),
    painted: term.map(([role, text]) => (role ? paint(role, text) : text)).join(''),
    description,
  }));
  const nameWidth = Math.max(...terms.map(({ plain }) => plain.length));
  const descriptionColumn = HELP_INDENT + nameWidth + HELP_GAP;
  const descriptionWidth = columns - 1 - descriptionColumn;
  const indent = ' '.repeat(HELP_INDENT);
  const lines = [paint('title', title)];
  for (const { plain, painted, description } of terms) {
    if (descriptionWidth < MIN_DESCRIPTION_COLUMNS) {
      lines.push(indent + painted, ...wrapWords(description, columns - 1 - 2 * HELP_INDENT).map((line) => indent + indent + line));
      continue;
    }
    const [first, ...rest] = wrapWords(description, descriptionWidth);
    lines.push(`${indent}${painted}${' '.repeat(descriptionColumn - HELP_INDENT - plain.length)}${first}`);
    lines.push(...rest.map((line) => ' '.repeat(descriptionColumn) + line));
  }
  return lines.join('\n');
}

renderHelpSection('Opciones', [
  { term: [['flag', '-n, --name'], [null, ' '], ['value', '<valor>']], description: 'Nombre del proyecto. Obligatorio sin terminal.' },
  { term: [['flag', '-h, --help']], description: 'Muestra esta ayuda.' },
]);
```

La línea de uso y los ejemplos se pintan con el mismo `paint`: `${paint('command', 'tool init')} ${paint('flag', '--name')} ${paint('value', '<valor>')}`.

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
main(process.argv.slice(2)).catch((error) => {
  if (error instanceof CancelledError) {
    prompts.cancel('Cancelado: no se cambió nada.', PROMPT_STREAM);
    process.exitCode = EXIT_CODE.cancelled;
  } else if (error instanceof UsageError) {
    process.stderr.write(`${TOOL_NAME}: ${error.message}\n`);
    process.exitCode = EXIT_CODE.usage;
  } else {
    process.stderr.write(`${TOOL_NAME}: ${error.message}\n`);
    process.exitCode = EXIT_CODE.failure;
  }
});
```

Asignar `process.exitCode` en vez de llamar a `process.exit()`, que puede cortar datos todavía sin escribir en un pipe.

## Comando equivalente

Las comillas dependen de la plataforma: simples en POSIX, donde dejan el valor literal, y dobles en Windows, porque `cmd.exe` no entiende las simples.

```js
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

const TERMINAL_ICON = '\u{F120}'; // nf-fa-terminal
const TERMINAL_ICON_FALLBACK = '$';
const COMMAND_INDENT = '  ';

/** Al final de una corrida con preguntas: el ícono va en el título y el comando solo, para copiarlo. */
function printEquivalentCommand(toolName, commandArguments) {
  const usesNerdFont = Boolean(process.stderr.isTTY) && process.env.NERD_FONT !== '0';
  const icon = usesNerdFont ? TERMINAL_ICON : TERMINAL_ICON_FALLBACK;
  const command = [toolName, ...commandArguments.map(quoteForShell)].join(' ');
  process.stderr.write(`\n${icon} Para repetirlo sin preguntas:\n${COMMAND_INDENT}${command}\n`);
}
```

En Windows no hay una forma de citar que sirva igual en `cmd.exe` y en PowerShell cuando el valor trae `%`, `$`, acento grave o comillas dobles: `cmd.exe` expande `%VAR%` aun entre comillas, y PowerShell, `$var`. Si el valor trae alguno, avisar junto al comando que puede necesitar ajuste según el shell. Una ruta que termina en barra llega a PowerShell con una barra de más, que Windows tolera.

## Trampas

- **`argv.length === 0`** distingue la invocación sin argumentos, que abre el wizard completo.
- **`--help` junto a un flag desconocido:** con `strict: true` gana el error. Es aceptable, porque el usuario igual recibe a qué flag apuntar.
- **Sin dependencias:** los módulos de `scripts/prompts/node/` dan flechas, filtro, ventana, secreto y respaldo numerado sin ninguna dependencia ([native-prompts.md](native-prompts.md#uso-en-node)): copiarlos en vez de bajar a `readline`, que no tiene flechas. Si igual se usa `readline`, `rl.question` escribe en la `output` que se le pase: pasarle `process.stderr`.
- **`setRawMode(false)` + `readline` + `setRawMode(true)` en Windows:** después de la pregunta stdin no entrega más teclas, aunque `isRaw` diga `true`. Si el CLI tiene teclas propias en modo crudo (un menú propio, un atajo global), las preguntas no usan `readline`: se leen con el mismo lector, sin salir del modo crudo, que es lo que hace `createPromptSession` de los módulos ([native-prompts.md](native-prompts.md#teclas-globales-una-sola-sesión-de-teclado)).
