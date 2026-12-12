#!/usr/bin/env node
/**
 * Ejemplo completo para copiar: encabezado fijo animado, F2 / Shift+F2 para cambiar el efecto en cualquier
 * momento (también mientras se responde una pregunta) y pasos con spinner que hacen scroll debajo. Las preguntas
 * se dibujan con la misma sesión de teclado, sin `readline`.
 *
 * Uso: node demo.mjs [--name <nombre>] [--launcher-effect <efecto>] [--auto | --manual] [--fast]
 *   --fast   pasos de 150 ms (para probarlo en una pseudoconsola)
 * Variable: VIVID_LAUNCHER_CONFIG_DIR reemplaza la carpeta donde se guarda el efecto elegido con F2.
 */

import { parseArgs } from 'node:util';
import { ESCAPE, LAUNCHER_EFFECTS, RESET, canDrawWordmark, createTheme, foreground } from './effects.mjs';
import { ENTER_KEYS, createKeyboard } from './keyboard.mjs';
import { createLauncher, launcherConfigFile } from './pinned-header.mjs';

// ── Constantes del proyecto (las del CLI que lo copia) ──────────────────────────────────────────────────────
const TOOL_NAME = 'release-status';
const TOOL_VERSION = '2.3.0';
const TOOL_DESCRIPTION = 'Publica los servicios del monorepo.';
const PROJECT_LAUNCHER_EFFECT = 'brillo';
const THEME = createTheme(); // reemplazar por los colores del proyecto
const PRODUCTION_CONFIRMATION = 'PROD!';
const ENVIRONMENTS = [
  { value: 'test', label: '🧪 test', detail: 'entorno de pruebas' },
  { value: 'release', label: '📦 release', detail: 'candidato a publicar' },
  { value: 'prod', label: '🚨 prod', detail: 'clientes reales' },
];
const ARROW_UP = '\x1b[A';
const ARROW_DOWN = '\x1b[B';
const SPINNER_FRAMES = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏';
const SPINNER_INTERVAL_MS = 80;
const COLORS = { success: [120, 210, 140], chip: [44, 62, 70] };

const stream = process.stdout;
const paint = (rgb, text, { bold = false } = {}) => `${bold ? `${ESCAPE}1m` : ''}${foreground(rgb)}${text}${RESET}`;
const muted = (text) => paint(THEME.muted, text);
const accent = (text) => paint(THEME.accent, text, { bold: true });
const chip = (key) => `${ESCAPE}48;2;${COLORS.chip.join(';')}m${ESCAPE}1m${foreground(THEME.highlight)} ${key} ${RESET}`;
const sleep = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

const USAGE = `Uso: node demo.mjs [--name <nombre>] [--launcher-effect <efecto>] [--auto | --manual] [--fast]
  --name <nombre>             nombre del wordmark (default: ${TOOL_NAME})
  --launcher-effect <efecto>  efecto del encabezado: ${LAUNCHER_EFFECTS.join(', ')}
  --auto                      rota efectos y paletas (F3 modo, F2 efecto, F4 paleta, F5 pausa)
  --manual                    arranca sin rotación (predeterminado)
  --fast                      pasos de 150 ms (para probarlo en una pseudoconsola)
  -h, --help                  muestra esta ayuda
Variable: VIVID_LAUNCHER_CONFIG_DIR reemplaza la carpeta donde se guarda el efecto elegido con F2.
`;

function parseOptions() {
  try {
    const { values } = parseArgs({ options: { name: { type: 'string', default: TOOL_NAME }, 'launcher-effect': { type: 'string' }, auto: { type: 'boolean' }, manual: { type: 'boolean' }, fast: { type: 'boolean' }, help: { type: 'boolean', short: 'h' } } });
    if (values.help) {
      process.stdout.write(USAGE);
      process.exit(0);
    }
    if (values.manual && values.auto) throw new Error('Elegí --auto o --manual.');
    if (!canDrawWordmark(values.name)) throw new Error(`--name «${values.name}» tiene caracteres que la fuente no dibuja.`);
    return values;
  } catch (parseError) {
    process.stderr.write(`✖ ${parseError.message}\n`);
    process.exit(2);
  }
}

const options = parseOptions();
const configFile = launcherConfigFile(options.name, { overrideDirectory: process.env.VIVID_LAUNCHER_CONFIG_DIR });
const keyboard = createKeyboard({ onInterrupt: interrupt });
let header;
try {
  header = createLauncher({ keyboard, name: options.name, version: TOOL_VERSION, description: TOOL_DESCRIPTION,
    theme: THEME, automatic: options.manual ? false : options.auto, stream, requested: options['launcher-effect'], configFile, projectEffect: PROJECT_LAUNCHER_EFFECT, onWarning: (message) => process.stderr.write(`⚠ ${message}\n`) });
} catch (effectError) {
  process.stderr.write(`✖ ${effectError.message}\n`);
  process.exit(2);
}

function restoreTerminal() {
  keyboard.stop();
  header.unpin();
  stream.write(`${RESET}${ESCAPE}?25h`);
}

function interrupt() {
  restoreTerminal();
  stream.write(`\n${muted('Interrumpido.')}\n`);
  process.exit(130);
}

// ── Preguntas con la misma sesión de teclado ────────────────────────────────────────────────────────────────
// F2 se anuncia en la leyenda superior, debajo de la animación.
const legend = (pairs) => pairs.map(([key, label]) => `${chip(key)} ${muted(label)}`).join('   ');
const answered = (question, answer) => `${paint(COLORS.success, '✓')} ${question} ${muted('›')} ${accent(answer)}`;

/**
 * `render()` da las líneas de la pregunta y `onKey(key, finish)` la actualiza; `finish` deja una línea resumida. La
 * pregunta es el bloque vivo del encabezado (`header.live`): se redibuja en su lugar y, si la ventana cambia de
 * tamaño, el encabezado la vuelve a dibujar entera.
 */
function ask({ render, onKey }) {
  return new Promise((resolve) => {
    const draw = (lines) => header.live(lines);
    const finish = (value, summary) => {
      keyboard.setActivePrompt(null);
      header.live([]);
      header.print(`${summary}\n\n`);
      resolve(value);
    };
    let answeredAlready = false;
    const finishOnce = (value, summary) => {
      answeredAlready = true;
      finish(value, summary);
    };
    keyboard.setActivePrompt({
      onKey: (key) => {
        onKey(key, finishOnce);
        if (!answeredAlready) draw(render());
      },
    });
    draw(render());
  });
}

function select(question, choices) {
  const width = Math.max(...choices.map((choice) => [...choice.label].length));
  let cursor = 0;
  return ask({
    render: () => [
      `${accent('?')} ${question}`,
      ...choices.map((choice, index) => {
        const gap = ' '.repeat(width - [...choice.label].length + 2);
        const label = index === cursor ? `${accent('❯')} ${accent(choice.label)}` : `  ${choice.label}`;
        return label + gap + muted(choice.detail);
      }),
      '',
      legend([['↑/↓', 'mover'], ['Enter', 'elegir']]),
    ],
    onKey: (key, finish) => {
      if (key === ARROW_UP) cursor = (cursor - 1 + choices.length) % choices.length;
      else if (key === ARROW_DOWN) cursor = (cursor + 1) % choices.length;
      else if (ENTER_KEYS.includes(key)) finish(choices[cursor].value, answered(question, choices[cursor].label));
    },
  });
}

function confirmProduction() {
  const question = '🚨 Producción · Confirmación obligatoria';
  let value = '';
  let error = '';
  return ask({
    render: () => [accent(question), '  ' + '•'.repeat(value.length), muted(error), legend([['Enter', 'confirmar'], ['Esc', 'vaciar']])],
    onKey: (key, finish) => {
      error = '';
      if (ENTER_KEYS.includes(key)) {
        if (value === PRODUCTION_CONFIRMATION) return finish(true, answered(question, '••••••'));
        value = '';
        error = 'La confirmación no coincide.';
      } else if (key === '\x1b') value = '';
      else if (key === '\x7f' || key === '\b') value = value.slice(0, -1);
      else if ([...key].length === 1) value += key;
    },
  });
}

function confirm(question) {
  return ask({
    render: () => [`${accent('?')} ${question} ${muted('[S/n]')}`, '', legend([['s', 'sí'], ['n', 'no']])],
    onKey: (key, finish) => {
      if (key.toLowerCase() === 's' || ENTER_KEYS.includes(key)) finish(true, answered(question, 'sí'));
      else if (key.toLowerCase() === 'n') finish(false, answered(question, 'no'));
    },
  });
}

// ── Pasos ───────────────────────────────────────────────────────────────────────────────────────────────────
async function runStep(index, total, title, durationMs) {
  const counter = accent(`[${index}/${total}]`);
  const startedAt = Date.now();
  let frame = 0;
  const elapsed = () => muted(`${((Date.now() - startedAt) / 1000).toFixed(1)} s`);
  // El spinner es el bloque vivo; al terminar, el paso queda como línea fija.
  const spinner = setInterval(() => {
    header.live([`${accent(SPINNER_FRAMES[frame % SPINNER_FRAMES.length])} ${counter} ${title} ${elapsed()}`]);
    frame += 1;
  }, SPINNER_INTERVAL_MS);
  await sleep(durationMs);
  clearInterval(spinner);
  header.live([]);
  header.print(`${paint(COLORS.success, '✔')} ${counter} ${title} ${elapsed()}\n`);
}

async function main() {
  if (!stream.isTTY || !process.stdin.isTTY || process.env.NO_COLOR || process.env.TERM === 'dumb') {
    process.stderr.write(`${options.name} v${TOOL_VERSION}\n${TOOL_DESCRIPTION}\n`);
    process.stderr.write('Sin terminal interactiva con color: el encabezado no se fija, no se anima ni escucha F2.\n');
    return 0;
  }
  if (!header.pin()) header.print(`\n${muted(`(ventana de ${stream.rows} filas: el encabezado no se fija)`)}\n\n`);
  keyboard.start();
  const stepMs = options.fast ? 150 : 2000;
  const environment = await select('¿En qué entorno publico?', ENVIRONMENTS);
  if (environment === 'prod') await confirmProduction();
  await runStep(1, 3, 'Compilar paquetes', stepMs);
  await runStep(2, 3, 'Correr tests', stepMs);
  if (!(await confirm(`¿Publico en ${environment}?`))) {
    restoreTerminal();
    stream.write(`${muted('↷ Cancelado antes de publicar.')}\n`);
    return 1;
  }
  await runStep(3, 3, `Publicar en ${environment}`, stepMs);
  restoreTerminal();
  stream.write(`\n${paint(COLORS.success, '✔')} ${accent('Listo')} ${muted(`· encabezado «${header.effectName}» · efectos: ${LAUNCHER_EFFECTS.join(', ')}`)}\n`);
  return 0;
}

process.on('uncaughtException', (caughtError) => {
  restoreTerminal();
  process.stderr.write(`✖ demo.mjs falló: ${caughtError.stack ?? caughtError}\n`);
  process.exit(1);
});

// Un SIGTERM o un SIGINT de verdad (del proceso padre o de `kill`; el Ctrl+C del teclado llega como tecla) no pasan
// por el teclado ni por las excepciones: sin esto, la shell quedaría en modo crudo, con la región de scroll fija y el
// cursor oculto.
for (const [signalName, exitCode] of [['SIGTERM', 143], ['SIGINT', 130]]) {
  process.on(signalName, () => {
    restoreTerminal();
    process.exit(exitCode);
  });
}

process.exit(await main());
