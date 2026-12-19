// Paridad del kit de terminal entre Node (scripts/terminal/kit.mjs) y Python (scripts/terminal/kit.py): los mismos
// casos tienen que dar exactamente el mismo resultado, byte a byte, en los dos lenguajes. Cubre el ancho visible (emoji,
// CJK, banderas, keycaps, marcas combinantes), el ajuste de texto, el color en cada profundidad, las tablas (también
// apiladas, con su divisoria y la sangría de los campos), el recuadro, el cartel de entorno peligroso, el lanzador y los
// cuadros del brillo, la detección de color y de agente, y lo que escriben los pasos con y sin animación.
//
// LAUNCHER_PYTHON elige otro Python (la CI prueba el 3.9); si no, EMOJI_PYTHON y después python3.

import { before, describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { dirname, join } from 'node:path';
import { WriteStream } from 'node:tty';
import { fileURLToPath } from 'node:url';
import * as kit from '../scripts/terminal/kit.mjs';

const TESTS_DIRECTORY = dirname(fileURLToPath(import.meta.url));
const PYTHON_DRIVER = join(TESTS_DIRECTORY, 'ports', 'terminal-kit-driver.py');
const PYTHON = process.env.LAUNCHER_PYTHON ?? process.env.EMOJI_PYTHON ?? 'python3';

const PLAIN = { depth: 1, isTTY: false };
const COLOR_4 = { depth: 4, isTTY: true, columns: 80, rows: 24 };
const COLOR_8 = { depth: 8, isTTY: true, columns: 80, rows: 24 };
const COLOR_24 = { depth: 24, isTTY: true, columns: 80, rows: 24 };
const NARROW_24 = { depth: 24, isTTY: true, columns: 40, rows: 24 };
const NARROW_PLAIN = { depth: 1, isTTY: true, columns: 40, rows: 24 };
const AGENT = { depth: 1, isTTY: true, columns: 80, rows: 24, isAgent: true };

const SAMPLES = [
  'hola', 'ñandú', '漢字テスト', '🇦🇷 y 🇧🇷', '1️⃣2️⃣', '👩‍💻 trabaja', '👍🏽', 'é con marca', '✔ hecho', 'ⓘ texto',
  '\x1b[1;36mpintado\x1b[0m', '', 'a  b', '한국어',
  // Sílabas coreanas descompuestas en jamo (L+V+T, L+V y precompuesta LV + T): cada una es un solo carácter de ancho 2.
  '한글', '하 각',
  // Marcas vocálicas que ocupan espacio (Mc): la i de कि va pegada a su base.
  'किताब', 'हिंदी',
  // Hipervínculos OSC 8, cerrados con ST y con BEL: miden lo que su texto.
  '\x1b]8;;https://example.com\x1b\\docs\x1b]8;;\x1b\\', '\x1b]8;;https://example.com\x07ver la guía\x1b]8;;\x07 ✔',
];

const SERVICE_COLUMNS = [
  { title: 'Servicio', key: 'name' },
  { title: 'Estado', key: 'status', colorKey: 'color' },
  { title: 'Ruta', key: 'url' },
  { title: 'Tiempo', key: 'time', alignRight: true },
];
const SERVICE_ROWS = [
  { name: 'api', status: '✔ hecho', color: 'done', url: 'https://ejemplo.com/servicios/api/gateway', time: '00:03' },
  { name: 'web 🌐', status: '! aviso', color: 'warning', url: 'corta', time: '01:12' },
  { name: 'cola de trabajos con nombre largo', status: '✖ error', color: 'error', url: 'https://ejemplo.com/c', time: '10:00' },
];

/** Los casos: cada uno se corre igual con kit.mjs y con el driver de Python. */
const CASES = [
  ...SAMPLES.flatMap((text) => [
    { name: `visibleWidth ${JSON.stringify(text)}`, call: 'visibleWidth', args: [text] },
    { name: `graphemes ${JSON.stringify(text)}`, call: 'graphemes', args: [text] },
    { name: `sliceVisible 3 ${JSON.stringify(text)}`, call: 'sliceVisible', args: [text, 3] },
    { name: `truncateVisible 5 ${JSON.stringify(text)}`, call: 'truncateVisible', args: [text, 5] },
    { name: `padVisible 12 ${JSON.stringify(text)}`, call: 'padVisible', args: [text, 12, false] },
    { name: `padVisible derecha 12 ${JSON.stringify(text)}`, call: 'padVisible', args: [text, 12, true] },
  ]),
  { name: 'stripAnsi', call: 'stripAnsi', args: ['\x1b[1;38;2;1;2;3mhola\x1b[0m \x1b[?25l'] },
  { name: 'sliceVisible corta texto pintado y cierra el color', call: 'sliceVisible', args: ['\x1b[32mverde largo\x1b[0m', 5] },
  { name: 'wrapText con palabra más ancha que la línea', call: 'wrapText', args: ['ver https://ejemplo.com/una/ruta/larga y seguir', 12] },
  { name: 'wrapText vacío', call: 'wrapText', args: ['', 10] },
  { name: 'wrapText CJK', call: 'wrapText', args: ['漢字 テスト 한국어 texto mezclado', 8] },
  { name: 'wrapText con espacios dobles', call: 'wrapText', args: ['a  b   c', 3] },
  ...[PLAIN, COLOR_4, COLOR_8, COLOR_24].flatMap((output) => [
    { name: `paint ${output.depth}`, call: 'paint', output, args: ['warning', 'aviso', false] },
    { name: `paint negrita ${output.depth}`, call: 'paint', output, args: ['accent', 'acento', true] },
    { name: `paintBold ${output.depth}`, call: 'paintBold', output, args: ['fuerte'] },
    { name: `paintGradient ${output.depth}`, call: 'paintGradient', output, args: ['Mi herramienta 🇧🇷'] },
    { name: `optionLabel ${output.depth}`, call: 'optionLabel', output, args: ['🚨', 'PROD'] },
  ]),
  { name: 'paintGradient de un grapheme', call: 'paintGradient', output: COLOR_24, args: ['x'] },
  { name: 'optionLabel bajo un agente', call: 'optionLabel', output: { ...AGENT, depth: 24 }, args: ['🚨', 'PROD'] },
  ...['done', 'skipped', 'changed', 'warning', 'error'].map((status) => ({ name: `statusLabel ${status}`, call: 'statusLabel', args: [status] })),
  { name: 'fitColumnWidths con empate', call: 'fitColumnWidths', args: [[20, 20, 5], [4, 6, 5], 30] },
  { name: 'fitColumnWidths que no alcanza', call: 'fitColumnWidths', args: [[20, 20], [15, 15], 20] },
  ...[COLOR_24, COLOR_4, PLAIN, NARROW_24, NARROW_PLAIN, { depth: 8, isTTY: true, columns: 60, rows: 24 }, { depth: 1, isTTY: true, columns: 25, rows: 24 }].map((output) => ({
    name: `renderTable ${output.depth} bits, ${output.columns ?? 'sin TTY'} columnas`,
    call: 'renderTable',
    output,
    args: [SERVICE_COLUMNS, SERVICE_ROWS],
  })),
  { name: 'renderTable apilada con un dato que no entra ni partido', call: 'renderTable', output: NARROW_PLAIN, args: [
    [{ title: 'Servicio', key: 'name' }, { title: 'Ruta', key: 'url' }],
    [{ name: 'api', url: 'https://ejemplo.com/servicios/api/gateway' }, { name: 'web', url: 'corta' }],
  ] },
  ...[PLAIN, COLOR_24, { depth: 1, isTTY: true, columns: 15 }].map(output => ({
    name: 'renderTable con saltos de línea y celdas vacías a ' + (output.columns ?? 80) + ' columnas, color ' + output.depth,
    call: 'renderTable', output,
    args: [[{ title: 'Servicio', key: 'name' }, { title: 'Estado', key: 'status' }],
      [{ name: 'api\nworker\n東京', status: 'listo\r\n\r\nen cola' }, { name: 'web', status: 'ok' }]],
  })),
  { name: 'renderTable sin filas', call: 'renderTable', output: COLOR_24, args: [SERVICE_COLUMNS, []] },
  ...[COLOR_24, PLAIN, NARROW_24, { depth: 4, isTTY: true, columns: 12, rows: 24 }].map((output) => ({
    name: `renderBox ${output.depth} bits, ${output.columns ?? 'sin TTY'} columnas`,
    call: 'renderBox',
    output,
    args: ['Resumen de la corrida', ['3 pasos hechos, 1 aviso', 'Detalle en https://ejemplo.com/reportes/2026/12/corrida-larga', '漢字 y 🇦🇷']],
  })),
  { name: 'bigText PROD', call: 'bigText', args: ['PROD'] },
  { name: 'bigText con letra faltante', call: 'bigText', args: ['QA'] },
  ...[COLOR_24, PLAIN, NARROW_24, { depth: 4, isTTY: true, columns: 20, rows: 24 }].map((output) => ({
    name: `renderDangerBanner ${output.depth} bits, ${output.columns ?? 'sin TTY'} columnas`,
    call: 'renderDangerBanner',
    output,
    args: ['prod', 'vas a tocar datos reales de clientes'],
  })),
  { name: 'renderDangerBanner sin letras grandes', call: 'renderDangerBanner', output: COLOR_24, args: ['staging', 'entorno compartido'] },
  { name: 'wordmarkRows', call: 'wordmarkRows', args: ['Deploy-2.0_x'] },
  { name: 'wordmarkRows con carácter fuera de la fuente', call: 'wordmarkRows', args: ['ñ'] },
  ...[COLOR_24, COLOR_8, PLAIN, NARROW_24, { depth: 24, isTTY: true, columns: 20, rows: 24 }].map((output) => ({
    name: `renderLauncher ${output.depth} bits, ${output.columns ?? 'sin TTY'} columnas`,
    call: 'renderLauncher',
    output,
    args: [{ name: 'deploy', version: '2.4.0', description: 'Publica la app en el entorno elegido y verifica que responda.' }],
  })),
  { name: 'renderLauncher con nombre fuera de la fuente', call: 'renderLauncher', output: COLOR_24, args: [{ name: 'añil', version: '1.0.0', description: 'Prueba.' }] },
  { name: 'shimmerCycle', call: 'shimmerCycle', output: COLOR_24, args: [kit.wordmarkRows('deploy')] },
  ...[0, 999, 1000, 59999, 61000, 3600000].map((elapsed) => ({ name: `formatElapsed ${elapsed}`, call: 'formatElapsed', args: [elapsed] })),
  ...[
    {}, { CLAUDECODE: '1' }, { CLAUDECODE: '0' }, { AI_AGENT: 'x' }, { HERMES_AGENT: 'TRUE' }, { HERMES_AGENT: 'yes' },
    { CODEX_THREAD_ID: ' ' }, { TOOL_AGENT: 'false', CLAUDECODE: '1' }, { TOOL_AGENT: '1' },
  ].map((env) => ({ name: `isAgentSession ${JSON.stringify(env)}`, call: 'isAgentSession', args: [env] })),
  ...[
    [{ isTTY: false }, {}], [{ isTTY: false }, { FORCE_COLOR: '3' }], [{ isTTY: false }, { FORCE_COLOR: 'true' }],
    ...['0', 'false', 'False', '', 'true'].map((CI) => [{ isTTY: true }, { CI, TERM: 'xterm-256color' }]),
    [{ isTTY: true }, { NO_COLOR: '1' }], [{ isTTY: true }, { TERM: 'dumb' }], [{ isTTY: true }, { CI: 'true' }],
    [{ isTTY: true }, { CI: 'true', FORCE_COLOR: '2' }], [{ isTTY: true }, { FORCE_COLOR: '0' }],
    [{ isTTY: true }, { CLAUDECODE: '1', FORCE_COLOR: '3' }], [{ isTTY: false }, { CI: '0', FORCE_COLOR: '1' }],
  ].map(([stream, env]) => ({ name: `detectColorDepth ${JSON.stringify(stream)} ${JSON.stringify(env)}`, call: 'detectColorDepth', args: [stream, env] })),
  // La detección de una terminal real: Node usa `getColorDepth` de tty y Python la porta, señal por señal.
  ...[
    {}, { COLORTERM: 'truecolor' }, { COLORTERM: '24bit' }, { COLORTERM: 'yes' }, { TERM: 'screen-256color', TMUX: '/tmp/x' },
    { TERM: 'xterm-kitty' }, { TERM: 'xterm-256color' }, { TERM: 'xterm' }, { TERM: 'screen' }, { TERM: 'linux' },
    { TERM: 'rxvt-unicode-24bit' }, { TERM: 'xterm-truecolor' }, { TERM: 'mosh' }, { TERM: 'putty' }, { TERM: 'weird' },
    { TERM_PROGRAM: 'iTerm.app' }, { TERM_PROGRAM: 'iTerm.app', TERM_PROGRAM_VERSION: '3.5.0' },
    { TERM_PROGRAM: 'iTerm.app', TERM_PROGRAM_VERSION: '2.9' }, { TERM_PROGRAM: 'Apple_Terminal' }, { TERM_PROGRAM: 'HyperTerm' },
    { CI: 'true' }, { CI: 'true', GITHUB_ACTIONS: 'true' }, { CI: '', GITLAB_CI: '1' }, { CI: '1', CI_NAME: 'codeship' },
    { TF_BUILD: 'True', AGENT_NAME: 'x' }, { TEAMCITY_VERSION: '9.1.2' }, { TEAMCITY_VERSION: '8.0' },
    { FORCE_COLOR: '' }, { FORCE_COLOR: '2' }, { FORCE_COLOR: '3' }, { FORCE_COLOR: 'no' }, { NO_COLOR: '1', TERM: 'xterm-kitty' },
    { NO_COLOR: '', TERM: 'xterm-kitty' }, { NODE_DISABLE_COLORS: '1' }, { TERM: 'dumb', COLORTERM: 'truecolor' },
  ].map((env) => ({ name: `terminalColorDepth ${JSON.stringify(env)}`, call: 'terminalColorDepth', args: [env] })),
  ...[PLAIN, COLOR_24, NARROW_24, { depth: 24, isTTY: true, rows: 24 }, { depth: 1, isTTY: true, columns: 200, rows: 24 }].map((output) => ({
    name: `outputWidths ${JSON.stringify(output)}`, call: 'outputWidths', output,
  })),
  ...[
    ['animado, ok', COLOR_24, ['Compilar', 3500, false, '']],
    ['animado, error', COLOR_4, ['Compilar', 1200, true, '']],
    ['sin animación, ok con nota', NARROW_PLAIN, ['Subir artefactos', 65000, false, 'reintentando, 2/3']],
    ['sin TTY, error', PLAIN, ['Migrar', 10, true, '']],
    ['agente, ok', AGENT, ['Compilar', 3500, false, 'nota que no se muestra']],
    ['agente, error', AGENT, ['Compilar', 0, true, '']],
    ['animado con etiqueta más ancha que la terminal', { depth: 8, isTTY: true, columns: 20, rows: 24 }, ['Una etiqueta muy larga que no entra', 0, false, '']],
  ].map(([label, output, args]) => ({ name: `runStep ${label}`, call: 'runStep', output, args })),
];

function fakeStream(spec) {
  return {
    isTTY: Boolean(spec.isTTY),
    getColorDepth: WriteStream.prototype.getColorDepth,
    columns: spec.columns,
    rows: spec.rows,
    text: '',
    write(text) {
      this.text += text;
      return true;
    },
  };
}

const makeOutput = (spec) => kit.outputFor(fakeStream(spec), spec.depth ?? 1, spec.isAgent ?? false);

function makeColumns(specs) {
  return specs.map(({ title, key, colorKey, alignRight }) => ({
    title,
    read: (row) => row[key],
    ...(colorKey ? { colorOf: (row) => row[colorKey] } : {}),
    ...(alignRight ? { alignRight: true } : {}),
  }));
}

async function runStepCase(output, label, advanceMs, fail, note) {
  let current = 0;
  let result;
  try {
    result = await kit.runStep(output, label, async (spinner) => {
      if (note) spinner.setNote(note);
      current += advanceMs;
      if (fail) throw new Error('falló el paso');
      return 'listo';
    }, { now: () => current });
  } catch {
    result = 'error';
  }
  return { result, written: output.stream.text };
}

/** Corre un caso con kit.mjs, igual que el driver de Python. */
async function runNode({ call, output: outputSpec, args = [] }) {
  const output = outputSpec ? makeOutput(outputSpec) : null;
  switch (call) {
    case 'visibleWidth': return kit.visibleWidth(...args);
    case 'graphemes': return kit.graphemes(...args);
    case 'wrapText': return kit.wrapText(...args);
    case 'sliceVisible': return kit.sliceVisible(...args);
    case 'truncateVisible': return kit.truncateVisible(...args);
    case 'padVisible': return kit.padVisible(args[0], args[1], { alignRight: args[2] });
    case 'stripAnsi': return kit.stripAnsi(...args);
    case 'paint': return kit.paint(output, args[0], args[1], { bold: args[2] });
    case 'paintBold': return kit.paintBold(output, ...args);
    case 'paintGradient': return kit.paintGradient(output, ...args);
    case 'statusLabel': return kit.statusLabel(...args);
    case 'optionLabel': return kit.optionLabel(output, ...args);
    case 'fitColumnWidths': return kit.fitColumnWidths(...args);
    case 'renderTable': return kit.renderTable(output, makeColumns(args[0]), args[1]);
    case 'renderBox': return kit.renderBox(output, ...args);
    case 'bigText': return kit.bigText(...args);
    case 'renderDangerBanner': return kit.renderDangerBanner(output, ...args);
    case 'wordmarkRows': return kit.wordmarkRows(...args);
    case 'renderLauncher': return kit.renderLauncher(output, args[0]);
    case 'shimmerCycle': return kit.shimmerCycle(output, ...args);
    case 'formatElapsed': return kit.formatElapsed(...args);
    case 'isAgentSession': return kit.isAgentSession(...args);
    case 'detectColorDepth': return kit.detectColorDepth(fakeStream(args[0]), args[1]);
    case 'terminalColorDepth': return WriteStream.prototype.getColorDepth(args[0]);
    case 'outputWidths':
      return { width: output.width === Infinity ? null : output.width, layoutWidth: output.layoutWidth, canAnimate: output.canAnimate };
    case 'runStep': return runStepCase(output, ...args);
    default: throw new Error(`terminal-kit-parity: llamada desconocida ${call}`);
  }
}

describe('kit de terminal: Node y Python dan lo mismo', () => {
  let pythonResults;

  before(() => {
    const result = spawnSync(PYTHON, [PYTHON_DRIVER], { input: JSON.stringify(CASES), encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
    assert.equal(result.status, 0, `${PYTHON} ${PYTHON_DRIVER} falló: ${result.error?.message ?? result.stderr}`);
    pythonResults = JSON.parse(result.stdout);
    assert.equal(pythonResults.length, CASES.length, 'el driver de Python devolvió otra cantidad de resultados');
  });

  CASES.forEach((testCase, index) => {
    test(testCase.name, async () => {
      // JSON ida y vuelta: Python no distingue undefined de null ni arreglos de tuplas.
      const nodeResult = JSON.parse(JSON.stringify(await runNode(testCase)));
      assert.deepEqual(pythonResults[index], nodeResult);
    });
  });
});
