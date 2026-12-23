#!/usr/bin/env node
/**
 * Ejemplo completo para copiar: encabezado fijo animado, selectores de efectos, paletas y fuentes en cualquier
 * momento (también mientras se responde una pregunta) y pasos con spinner que hacen scroll debajo. Las preguntas
 * se dibujan con la misma sesión de teclado, sin `readline`.
 *
 * Uso: node demo.mjs [--name <nombre>] [--launcher-effect <efecto>] [--auto | --manual] [--fast] [--time]
 *   --fast   pasos de 150 ms (para probarlo en una pseudoconsola)
 * Variable: VIVID_LAUNCHER_CONFIG_DIR reemplaza la carpeta donde se guardan las preferencias del encabezado.
 */

import { Answer, AppTitle, createTerminalUI, Detail, Feedback, Legend, Notice, Paragraph, ResultTitle, Stack, Text } from './terminal-ui.mjs';
import { Flag, Help, TextPrompt } from './terminal-controls.mjs';
import { launcherUI } from './launcher-ui.mjs';
import { isAgentSession, isContinuousIntegration } from './terminal-env.mjs';
import { createLiveSession, exitAfterOutput, printPage } from './live-session.mjs';
import { parseArgs } from 'node:util';
import { ESCAPE, LAUNCHER_EFFECTS, RESET, canDrawWordmark, createTheme } from './effects.mjs';
import { ENTER_KEYS, createKeyboard } from './keyboard.mjs';
import { createLauncher, launcherConfigFile } from './pinned-header.mjs';

// ── Constantes del proyecto (las del CLI que lo copia) ──────────────────────────────────────────────────────
const TOOL_NAME = 'release-status';
const TOOL_VERSION = '2.4.0';
const TOOL_DESCRIPTION = 'Publica los servicios del monorepo.';
const PROJECT_LAUNCHER_EFFECT = 'brillo';
const THEME = createTheme(); // reemplazar por los colores del proyecto
const PRODUCTION_CONFIRMATION = 'PROD!';
const ENVIRONMENTS = [
  { value: 'test', icon: '🧪', label: 'test', description: 'entorno de pruebas' },
  { value: 'release', icon: '📦', label: 'release', description: 'candidato a publicar' },
  { value: 'prod', icon: '🚨', label: 'prod', description: 'clientes reales' },
];
const SPINNER_INTERVAL_MS = 80;
const ANSWER_PROPS = { mark: '✓', margin: { bottom: 1 } };
const stream = process.stdout;
const ui = launcherUI(THEME);
const plain = createTerminalUI();

function report(problem, warning = false) {
  const component = warning ? Notice(problem, { mark: '⚠' }) : Feedback(problem);
  process.stderr.write(plain.text(component) + '\n');
}

const USAGE = Help('node demo.mjs [--name <nombre>] [--launcher-effect <efecto>] [--auto | --manual] [--fast] [--time]', [
  [Flag('name', { argument: 'nombre' }), 'nombre del encabezado (por defecto ' + TOOL_NAME + ')'],
  [Flag('launcher-effect', { argument: 'efecto' }), 'efecto del encabezado: ' + LAUNCHER_EFFECTS.join(', ')],
  [Flag('auto'), 'rota efectos y paletas'],
  [Flag('manual'), 'arranca sin rotación (predeterminado)'],
  [Flag('time'), 'prueba los selectores de hora y pausa'],
  [Flag('fast'), 'pasos de 150 ms (para probarlo en una pseudoconsola)'],
  [Flag('help', { short: 'h' }), 'muestra esta ayuda'],
], { indent: 2, footer: Paragraph('VIVID_LAUNCHER_CONFIG_DIR reemplaza la carpeta donde se guardan las preferencias del encabezado.') });

async function parseOptions() {
  try {
    const { values } = parseArgs({ options: { name: { type: 'string', default: TOOL_NAME }, 'launcher-effect': { type: 'string' }, auto: { type: 'boolean' }, manual: { type: 'boolean' }, fast: { type: 'boolean' }, time: { type: 'boolean' }, help: { type: 'boolean', short: 'h' } } });
    if (values.help) {
      printPage(USAGE, { name: TOOL_NAME, version: TOOL_VERSION, description: TOOL_DESCRIPTION, theme: THEME, fixedHeader: true });
      return await exitAfterOutput(0);
    }
    if (values.manual && values.auto) throw new Error('Elegí --auto o --manual.');
    if (!canDrawWordmark(values.name)) throw new Error(`--name «${values.name}» tiene caracteres que la fuente no dibuja.`);
    return values;
  } catch (parseError) {
    report(parseError.message);
    return exitAfterOutput(2);
  }
}

const options = await parseOptions();
const description = options.time ? 'Elegí la hora de inicio y la duración de la pausa.' : TOOL_DESCRIPTION;
const configFile = launcherConfigFile(options.name, { overrideDirectory: process.env.VIVID_LAUNCHER_CONFIG_DIR });
const keyboard = createKeyboard({ onInterrupt: interrupt });
let header;
try {
  header = createLauncher({ keyboard, name: options.name, version: TOOL_VERSION, description,
    theme: THEME, automatic: options.manual ? false : options.auto, stream, requested: options['launcher-effect'], configFile, projectEffect: PROJECT_LAUNCHER_EFFECT, onWarning: message => report(message, true) });
} catch (effectError) {
  report(effectError.message);
  await exitAfterOutput(2);
}

function restoreTerminal() {
  keyboard.stop();
  header.unpin();
  stream.write(`${RESET}${ESCAPE}?25h`);
}

function interrupt() {
  restoreTerminal();
  stream.write(ui.text(Notice('Interrumpido.', { margin: { top: 1 } })) + '\n');
  exitAfterOutput(130);
}

const session = createLiveSession({ header, keyboard, ui, columns: () => stream.columns || 80 });

function confirmProduction() {
  const question = '🚨 Producción · Confirmación obligatoria';
  let value = '';
  let error = '';
  return session.ask({
    render() {
      const legend = Legend([['Enter', 'confirmar'], ['Esc', 'vaciar']], { layout: 'row', gap: 3 });
      return TextPrompt(question, value, legend, { masked: true, problem: error, indent: 2 });
    },
    onKey: (key, finish) => {
      error = '';
      if (ENTER_KEYS.includes(key)) {
        if (value === PRODUCTION_CONFIRMATION) return finish(true, Answer(question, '••••••', null, ANSWER_PROPS));
        value = '';
        error = 'La confirmación no coincide.';
      } else if (key === '\x1b') value = '';
      else if (key === '\x7f' || key === '\b') value = [...value].slice(0, -1).join('');
      else if ([...key].length === 1) value += key;
    },
  });
}

async function main() {
  const agent = isAgentSession(TOOL_NAME);
  if (agent || isContinuousIntegration(process.env) || !stream.isTTY || !process.stdin.isTTY || process.env.NO_COLOR || process.env.TERM === 'dumb'
      || ['0', 'false'].includes(process.env.FORCE_COLOR?.toLowerCase())) {
    const fallback = Stack([agent ? null : AppTitle(options.name, TOOL_VERSION), Text(description),
      Notice('El encabezado queda en texto plano. Los atajos requieren una terminal interactiva con color.')]);
    process.stderr.write(plain.text(fallback) + '\n');
    return 0;
  }
  if (!header.pin()) session.print(Notice('(ventana de ' + stream.rows + ' filas: el encabezado no se fija)',
    { margin: { top: 1, bottom: 1 } }));
  keyboard.start();
  if (options.time) {
    await session.time({ message: 'Hora de inicio', initial: { hours: 2, minutes: 15 }, answerProps: ANSWER_PROPS });
    await session.time({ message: 'Duración de la pausa', initial: { minutes: 15, seconds: 30 }, answerProps: ANSWER_PROPS });
    restoreTerminal();
    return 0;
  }
  const stepMs = options.fast ? 150 : 2000;
  const environment = await session.select('¿En qué entorno publico?', ENVIRONMENTS, { answerProps: ANSWER_PROPS });
  if (environment === 'prod') await confirmProduction();
  await session.step(1, 3, 'Compilar paquetes', stepMs, { intervalMs: SPINNER_INTERVAL_MS });
  await session.step(2, 3, 'Correr tests', stepMs, { intervalMs: SPINNER_INTERVAL_MS });
  if (!(await session.confirm('¿Publico en ' + environment + '?', { answerProps: ANSWER_PROPS }))) {
    restoreTerminal();
    stream.write(ui.text(Notice('Cancelado antes de publicar.', { mark: '↷' })) + '\n');
    return 1;
  }
  await session.step(3, 3, `Publicar en ${environment}`, stepMs, { intervalMs: SPINNER_INTERVAL_MS });
  restoreTerminal();
  const result = ResultTitle('Listo');
  const summary = Detail([result, Notice('encabezado «' + header.effectName + '»'),
    Notice('efectos: ' + LAUNCHER_EFFECTS.join(', '))], { margin: { top: 1 } });
  stream.write(ui.text(summary) + '\n');
  return 0;
}

process.on('uncaughtException', (caughtError) => {
  restoreTerminal();
  report('demo.mjs falló: ' + (caughtError.stack ?? caughtError));
  exitAfterOutput(1);
});

// Un SIGTERM o un SIGINT de verdad (del proceso padre o de `kill`; el Ctrl+C del teclado llega como tecla) no pasan
// por el teclado ni por las excepciones: sin esto, la shell quedaría en modo crudo, con la región de scroll fija y el
// cursor oculto.
for (const [signalName, exitCode] of [['SIGTERM', 143], ['SIGINT', 130]]) {
  process.on(signalName, () => {
    restoreTerminal();
    exitAfterOutput(exitCode);
  });
}

await exitAfterOutput(await main());
