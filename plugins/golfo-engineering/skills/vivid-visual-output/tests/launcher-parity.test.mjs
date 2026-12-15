// Paridad del encabezado fijo entre Node (pinned-header.mjs) y Python (pinned_header.py): los mismos pasos, sobre una
// terminal falsa con reloj falso, tienen que escribir exactamente los mismos bytes. También el teclado (keyboard.mjs y
// keyboard.py): la misma entrada cruda se parte en las mismas teclas.
//
// LAUNCHER_PYTHON elige otro Python (la CI prueba el 3.9); si no, EMOJI_PYTHON y después python3.

import { describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { spawnSync } from 'node:child_process';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createSeededRandom, gradientColor, LAUNCHER_EFFECTS } from '../scripts/launcher/effects.mjs';
import { isPrintableKey, splitKeys } from '../scripts/launcher/keyboard.mjs';
import { screensaverAnimation } from '../scripts/launcher/screensaver.mjs';
import { createPinnedHeader } from '../scripts/launcher/pinned-header.mjs';

const TESTS_DIRECTORY = dirname(fileURLToPath(import.meta.url));
const PYTHON_DRIVER = join(TESTS_DIRECTORY, 'ports', 'pinned-header-driver.py');
const KEYBOARD_DRIVER = join(TESTS_DIRECTORY, 'ports', 'keyboard-driver.py');

// Entradas crudas como llegan de la terminal: teclas sueltas, pegadas, partidas a mitad de secuencia, emojis y controles.
const KEYBOARD_INPUTS = [
  'a', 'hola', '\x1bOQ', '\x1b[12~', '\x1b[[B', '\x1b[1;2Q', '\x1b[12;2~', '\x1bO2Q', '\x1bO', '\x1b[12', '\x1b',
  '\x1b[A\x1b[Bx', '\r', '\n', '\x03', '\x7f', '\x1bx', 'ñandú', '🧪✔', 'a\x1bOQb\x1b[1', '',
];
const PYTHON = process.env.LAUNCHER_PYTHON ?? process.env.EMOJI_PYTHON ?? 'python3';

/** Aplica los pasos en Node, igual que el driver de Python, y devuelve lo escrito. */
function runNode(scenario) {
  let time = scenario.start ?? 1000;
  const stream = Object.assign(new EventEmitter(), {
    columns: scenario.columns, rows: scenario.rows, isTTY: true, getColorDepth: () => scenario.depth ?? 24, output: '',
    write(text) { this.output += text; return true; },
  });
  const header = createPinnedHeader({
    name: scenario.name, shortName: scenario.shortName, version: '1.0.0', description: scenario.description ?? 'Prueba.', effect: scenario.effect ?? 'brillo', stream, env: {}, now: () => time,
    random: createSeededRandom(scenario.seed ?? 7),
  });
  try {
    for (const [command, ...values] of scenario.steps) {
      if (command === 'pin') header.pin();
      else if (command === 'advance') time += values[0];
      else if (command === 'print') header.print(values[0]);
      else if (command === 'live') header.live(values[0]);
      else if (command === 'resize') { [stream.columns, stream.rows] = values; stream.emit('resize'); }
      else if (command === 'tick') header.tick();
      else if (command === 'key') {
        if (!header.handlePickerKey(values[0])) header.shortcuts.find(({ keys }) => keys.includes(values[0])).action();
      }
      else if (command === 'switch') header.switchEffect(values[0]);
      else if (command === 'unpin') header.unpin();
      else throw new Error(`launcher-parity: paso desconocido ${command}`);
    }
  } finally {
    header.unpin(); // apaga los timers del redibujo final
  }
  return stream.output;
}

function runPython(scenario) {
  const result = spawnSync(PYTHON, [PYTHON_DRIVER], { input: JSON.stringify(scenario), encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  assert.equal(result.status, 0, `${PYTHON} ${PYTHON_DRIVER} falló: ${result.error?.message ?? result.stderr}`);
  return result.stdout;
}

/** El primer byte distinto, con contexto, para que un fallo diga dónde se separan. */
function firstDifference(expected, actual) {
  let index = 0;
  while (index < expected.length && expected[index] === actual[index]) index += 1;
  const context = (text) => JSON.stringify(text.slice(Math.max(0, index - 40), index + 40));
  return `difieren en el carácter ${index}\n  node:   ${context(expected)}\n  python: ${context(actual)}`;
}

const SCENARIOS = [
  { title: 'La leyenda sigue el borde del nombre en pantalla completa', name: 'ME MANAGER', columns: 320, rows: 40,
    steps: [['pin'], ['advance', 80], ['resize', 96, 32], ['advance', 80], ['resize', 180, 40], ['unpin']] },
  { title: 'Modales con mosaico, filtro, cancelación y confirmación sin contestar la pregunta',
    name: 'ME MANAGER', columns: 100, rows: 40,
    steps: [['pin'], ['live', ['¿Qué hago? › st', '❯ start']], ['key', '\x1b[1;5Q'], ['key', 'o'], ['key', 'l'],
      ['key', 'a'], ['key', '\x1b'], ['key', '\x1b[1;5S'], ['key', '\x1b[B'], ['key', '\r'], ['key', '\x1b[1;2S'], ['unpin']] },
  { title: 'Nombre completo, alias y vuelta al nombre con los controles activos', name: 'ME MANAGER', shortName: 'me',
    columns: 140, rows: 36, steps: [['pin'], ['live', ['¿Qué hago?']], ['advance', 80], ['resize', 30, 24],
      ['key', '\x1b[15~'], ['advance', 80], ['resize', 140, 36], ['key', '\x1b[15~'], ['unpin']] },
  { title: 'Descripción completa y cuenta regresiva al cambiar el ancho', name: 'me', columns: 40, rows: 40,
    description: 'Prepara los servicios y publica la versión seleccionada.',
    steps: [['pin'], ['key', '\x1bOR'], ['advance', 3100], ['tick'], ['resize', 80, 40], ['unpin']] },
  { title: 'con 256 colores se ve la pregunta aunque no se fije el encabezado', name: 'me', columns: 100, rows: 40, depth: 8, steps: [['pin'], ['live', ['¿Continuar?']], ['unpin']] },
  { title: 'F5 detiene movimiento y rotación incluso al redimensionar', name: 'me', columns: 100, rows: 40,
    steps: [['pin'], ['key', '\x1bOR'], ['key', '\x1b[15~'], ['advance', 15000], ['tick'], ['resize', 50, 40], ['key', '\x1b[15~'], ['unpin']] },
  { title: "sin ancho informado", name: "me", columns: null, rows: 40, steps: [["pin"], ["tick"], ["unpin"]] },
  {
    title: 'F3 rota todas las paletas con una pregunta abierta, F4 vuelve a manual',
    name: 'deploy', columns: 100, rows: 40,
    steps: [['pin'], ['live', ['¿Publicar?']], ['key', '\x1bOR'],
      ...Array.from({ length: 25 }, () => [['advance', 12000], ['tick']]).flat(),
      ['key', '\x1bOS'], ['advance', 12000], ['tick'], ['unpin']],
  },
  {
    title: 'fija, escribe, pregunta y suelta',
    name: 'release-status', columns: 100, rows: 40,
    steps: [['pin'], ['advance', 40], ['print', '✔ [1/2] Compilar\n✔ [2/2] Probar\n'], ['live', ['? ¿Publico?', 's sí']], ['live', []], ['print', 'fin\n'], ['unpin']],
  },
  {
    title: 'se redimensiona: crece, se queda sin lugar a lo ancho y a lo alto, y vuelve',
    name: 'release-status', columns: 100, rows: 40,
    steps: [
      ['pin'], ['advance', 40], ['print', '✔ [1/2] Compilar\n'], ['live', ['? ¿Publico?', 's sí']],
      ['advance', 60], ['resize', 140, 40], ['advance', 60], ['resize', 30, 40], ['advance', 60], ['resize', 100, 9],
      ['advance', 60], ['resize', 100, 40], ['live', []], ['print', 'fin\n'], ['unpin'],
    ],
  },
  {
    title: 'arranca sin lugar y aparece cuando la ventana crece',
    name: 'deploy', columns: 100, rows: 10,
    steps: [['pin'], ['print', '(ventana chica)\n'], ['advance', 60], ['resize', 100, 40], ['print', 'listo\n'], ['unpin']],
  },
  {
    title: 'arranca sin lugar y la ventana cambia sin que entre: no toca la terminal',
    name: 'deploy', columns: 100, rows: 10,
    steps: [['pin'], ['print', 'línea\n'], ['advance', 60], ['resize', 90, 10], ['advance', 60], ['resize', 80, 9], ['unpin']],
  },
  {
    title: 'F2 y Shift+F2 cambian el efecto y lo avisan en la meta',
    name: 'release-status', columns: 110, rows: 40,
    steps: [['pin'], ['switch', 1], ['advance', 500], ['switch', -1], ['advance', 4000], ['print', 'ok\n'], ['unpin']],
  },
];

describe('paridad del teclado Node ↔ Python', () => {
  test('splitKeys e isPrintableKey parten y clasifican igual cada entrada', () => {
    const expected = KEYBOARD_INPUTS.map((input) => {
      const { keys, rest } = splitKeys(input);
      return { keys, rest, printable: keys.map(isPrintableKey) };
    });
    const result = spawnSync(PYTHON, [KEYBOARD_DRIVER], { input: JSON.stringify(KEYBOARD_INPUTS), encoding: 'utf8' });
    assert.equal(result.status, 0, `${PYTHON} ${KEYBOARD_DRIVER} falló: ${result.error?.message ?? result.stderr}`);
    assert.deepEqual(JSON.parse(result.stdout), expected);
  });
});

describe('paridad del encabezado fijo Node ↔ Python', () => {
  for (const scenario of SCENARIOS) {
    test(scenario.title, () => {
      const nodeOutput = runNode(scenario);
      if (scenario.name === 'ME MANAGER') assert.match(nodeOutput, /[\u{1fb00}-\u{1fb3b}]/u);
      if (scenario.depth === 8) assert.match(nodeOutput, /¿Continuar/);
      const pythonOutput = runPython(scenario);
      assert.ok(nodeOutput.length > 0, 'Node escribió algo');
      if (nodeOutput !== pythonOutput) assert.fail(firstDifference(nodeOutput, pythonOutput));
    });
  }
});

const engine = spawnSync('ttfx', ['--help'], { encoding: 'utf8' });
test('el color cruza filas y columnas en diagonal, independientemente del movimiento', { skip: engine.error?.code === 'ENOENT' }, () => {
  const rows = 7;
  const columns = 85;
  const text = Array(rows).fill('█'.repeat(columns)).join('\n');
  for (const effect of ['highlight', 'synthgrid']) {
    const animation = screensaverAnimation(effect, text, rows, columns, (ratio) => gradientColor([[255, 0, 0], [0, 0, 255]], ratio));
    // Excluir la grilla y los destellos. Solo el texto rojo → azul tiene el canal verde en cero.
    let colors;
    for (let time = 0; time < 12000; time += 40) {
      const frame = animation.frame(time);
      if (!frame) continue;
      const sample = frame.map((line) => [...line.matchAll(/38;2;(\d+);0;\d+m/g)].map((match) => Number(match[1])));
      if (sample.every((line) => line.length === columns)) {
        colors = sample;
        break;
      }
    }
    assert.ok(colors, `No apareció el texto completo de ${effect}`);
    assert.deepEqual([colors[0][0], colors[0].at(-1), colors.at(-1)[0], colors.at(-1).at(-1)], [255, 128, 128, 0], effect);
  }
});

test('el catálogo completo de ttfx anima el mismo nombre en los dos lenguajes', { skip: engine.error?.code === 'ENOENT' }, () => {
  assert.equal(engine.status, 0);
  const names = [...engine.stdout.matchAll(/^  ([a-z]+) +/gm)].map((match) => match[1]).filter((name) => name !== 'help');
  assert.ok(names.includes('matrix') && names.includes('thunderstorm'));
  for (const effect of LAUNCHER_EFFECTS) {
    const scenario = { name: 'EMULADOR', effect, columns: 100, rows: 40,
      steps: [['pin'], ['advance', 440], ['tick'], ['advance', 1520], ['tick'], ['advance', 4000], ['tick'],
        ...Array.from({ length: 6 }, () => [['advance', 40], ['tick']]).flat(), ['unpin']] };
    const output = runNode(scenario);
    // Solo cuentan escrituras sobre el nombre. El contador de F3 puede cambiar en el mismo cuadro.
    const updates = output.split('\x1b[?2026h').slice(2);
    const drawingRows = [...output.slice(0, output.indexOf(process.platform === 'darwin' ? ' ⌃N ' : ' F2 ')).matchAll(/\x1b\[(\d+);1H/g)];
    const legend = Number(drawingRows.at(-1)[1]);
    assert.ok(updates.some((frame) => [...frame.matchAll(/\x1b\[(\d+);1H/g)].some((match) =>
      Number(match[1]) > 1 && Number(match[1]) < legend - 1)), `${effect} no generó movimiento`);
    const python = runPython(scenario);
    if (output !== python) assert.fail(`${effect}: ${firstDifference(output, python)}`);
  }
});

test('macOS comparte etiquetas y bytes de Control sin capturar las letras', () => {
  const launcher = join(TESTS_DIRECTORY, '../scripts/launcher');
  const actions = ['F2', 'F3', 'F4', 'F5', 'Shift+F2', 'Ctrl+F2', 'Shift+F4', 'Ctrl+F4'];
  const node = spawnSync(process.execPath, ['--input-type=module', '-e', `
    Object.defineProperty(process, 'platform', { value: 'darwin' });
    const keyboard = await import('./keyboard.mjs');
    const result = JSON.parse(process.argv[1]).map(key => [
      keyboard.headerLabel(key), keyboard[key.toUpperCase().replace('+', '_') + '_KEYS'],
    ]);
    console.log(JSON.stringify(result));
  `, JSON.stringify(actions)], { cwd: launcher, encoding: 'utf8' });
  const python = spawnSync(PYTHON, ['-c', `
import json, sys
sys.platform = "darwin"
import keyboard
print(json.dumps([[keyboard.header_label(key), getattr(keyboard, key.upper().replace("+", "_") + "_KEYS")]
                  for key in json.loads(sys.argv[1])], ensure_ascii=False, separators=(",", ":")))
  `, JSON.stringify(actions)], { cwd: launcher, encoding: 'utf8' });
  assert.equal(node.status, 0, node.stderr);
  assert.equal(python.status, 0, python.stderr);
  assert.equal(node.stdout.trim(), python.stdout.trim());
  const result = JSON.parse(node.stdout);
  assert.deepEqual(result.map(([label]) => label), [...'NTFRPEBG'].map(letter => '⌃' + letter));
  for (const [label, sequences] of result) {
    assert.deepEqual(sequences.filter(sequence => !sequence.startsWith('\x1b')),
      [String.fromCharCode(label.charCodeAt(1) & 31)]);
  }
});
