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
import { createSeededRandom, createTheme, gradientColor, LAUNCHER_EFFECTS } from '../scripts/launcher/effects.mjs';
import { PaletteEditor } from '../scripts/launcher/header-palette.mjs';
import { HEADER_FONTS } from '../scripts/launcher/header-canvas.mjs';
import { MOTIONS } from '../scripts/launcher/header-motion.mjs';
import { Player, EffectMenu, GallerySummary } from '../scripts/launcher/gallery-views.mjs';
import { FixedHeader, launcherUI } from '../scripts/launcher/launcher-ui.mjs';
import { Lines, Stack } from '../scripts/launcher/terminal-ui.mjs';
import { stripAnsi } from '../scripts/launcher/terminal-text.mjs';
import { isPrintableKey, splitKeys } from '../scripts/launcher/keyboard.mjs';
import { screensaverAnimation } from '../scripts/launcher/screensaver.mjs';
import { createPinnedHeader } from '../scripts/launcher/pinned-header.mjs';

const TESTS_DIRECTORY = dirname(fileURLToPath(import.meta.url));
const PYTHON_DRIVER = join(TESTS_DIRECTORY, 'ports', 'pinned-header-driver.py');
const KEYBOARD_DRIVER = join(TESTS_DIRECTORY, 'ports', 'keyboard-driver.py');

// Entradas crudas como llegan de la terminal: teclas sueltas, pegadas, partidas a mitad de secuencia, emojis y controles.
const KEYBOARD_INPUTS = [
  '\x05\x10\x06\x01\x13', 'a', 'hola', '\x1bOQ', '\x1b[12~', '\x1b[[B', '\x1b[1;2Q', '\x1b[12;2~', '\x1bO2Q', '\x1bO', '\x1b[12', '\x1b',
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
    name: scenario.name, shortName: scenario.shortName, version: scenario.version ?? '1.0.0', description: scenario.description ?? 'Prueba.', effect: scenario.effect ?? 'brillo', stream, env: scenario.env ?? {}, now: () => time,
    minimumScrollRows: scenario.minimumScrollRows, font: scenario.font, palette: scenario.palette,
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

test('la galería mantiene los bytes al buscar, filtrar favoritos, cambiar el ancho y cerrar', () => {
  const cases = [1, 2, 22, 40, 120].flatMap(width => [
    { width, rows: 17, favorites: ['brillo', 'ola'], entries: ['brillo', 'ola'], onlyFavorites: true, search: null, chosen: 'brillo' },
    { width, rows: 10, favorites: [], entries: [], onlyFavorites: true, search: null, chosen: null },
    { width, rows: 12, favorites: ['ola'], entries: [], onlyFavorites: false, search: 'zzz', chosen: null },
    { width, rows: 16, favorites: [], entries: ['ola'], onlyFavorites: false, search: 'ola', chosen: 'ola' },
  ]);
  const result = spawnSync(PYTHON, [join(TESTS_DIRECTORY, 'ports', 'gallery-driver.py')], {
    input: JSON.stringify(cases), env: { ...process.env, PYTHONUTF8: '1' },
  });
  assert.equal(result.status, 0, result.error?.message ?? result.stderr.toString());
  const ui = launcherUI(createTheme());
  let offset = 0;
  for (const { width, rows, favorites, entries, onlyFavorites, search, chosen } of cases) {
    const header = FixedHeader(['GOLFO  '], Lines(['acciones']), [], { trim: false });
    const player = Player(header, { gap: 0, effect: 'brillo', index: 1, total: 3, favorite: favorites.includes('brillo'),
      size: width < 40 ? 1 : 2, requested: 2, width, version: '1.2', description: 'Prueba de 👋🏽' });
    const menu = EffectMenu(entries, 0, { favorites: new Set(favorites), onlyFavorites, search, rows });
    const summary = GallerySummary(chosen, 'efecto.json', favorites, 'favoritos.json', { gap: 2 });
    const expected = ui.text(Stack([player, menu, summary], { gap: 1 }), width);
    const plain = stripAnsi(expected);
    assert.match(plain, /GOLFO  \nacciones/);
    assert.equal(plain.includes('Sin resultados.'), search === 'zzz');
    assert.equal(plain.includes('Todavía no marcaste favoritos.'), onlyFavorites && !favorites.length);
    assert.equal(plain.includes('efecto.json'), Boolean(chosen));
    assert.equal(plain.includes('favoritos.json'), favorites.length > 0);
    const end = result.stdout.indexOf(0, offset);
    assert.ok(end >= offset);
    const actual = result.stdout.subarray(offset, end);
    if (!actual.equals(Buffer.from(expected))) assert.fail(firstDifference(expected, actual.toString()));
    offset = end + 1;
  }
  assert.equal(offset, result.stdout.length);
});

const SCENARIOS = [
  ...Object.keys(MOTIONS).map(effect => ({
    title: 'Patrón de luz ' + effect + ' con paleta bicolor', effect, palette: ['#18e', '#fb1679'],
    name: 'tiempo', columns: 80, rows: 26, font: 'arcade',
    steps: [['pin'], ['advance', 160], ['tick'], ['advance', 641], ['tick'], ['advance', 4350], ['tick'], ['unpin']],
  })),
  ...[32, 54, 80, 180].map(columns => ({
    title: 'Editor de colores, cancelación, vista previa y guardado a ' + columns + ' columnas',
    columns, rows: 36, name: 'hora', palette: 'aurora',
    steps: [['pin'], ['live', ['[ 2 h ] [ 15 m ]']], ['key', '\x10'], ['key', '\t'], ['key', '\x7f'],
      ['key', '\r'], ['key', '\x1b'], ['key', '\x10'], ...[...'#80C #FF66AA'].map(key => ['key', key]),
      ['resize', 76, 31], ['advance', 100], ['tick'], ['key', '\x1b[D'], ...[...'#fb4'].map(key => ['key', key]),
      ['key', '\x1b[C'], ['key', '\t'], ['key', '\r'], ['key', '\x10'], ['key', '\x1b'], ['unpin']],
  })),
  ...HEADER_FONTS.map(font => ({
    title: 'Fuente ' + font + ' con vista previa, ajuste de ancho, cancelación y confirmación', font,
    name: 'tiempo-2', shortName: 'tm', columns: 100, rows: 36,
    steps: [['pin'], ['live', ['Inicio', '[ 2 h ] [ 15 m ]']], ['key', '\x06'], ['key', '\x1b[B'],
      ['resize', 54, 28], ['advance', 100], ['tick'], ['key', '\x1b'], ['resize', 160, 40],
      ['key', '\x06'], ['key', 's'], ['key', 'e'], ['key', '\r'], ['tick'], ['unpin']],
  })),
  { title: 'Filtro vacío y restauración al cambiar el ancho, cierre y selección de paleta', name: 'me',
    columns: 104, rows: 42, description: 'Versión de 👋🏽 🇦🇷 y prueba con texto 測試',
    steps: [['pin'], ['live', ['¿Destino?', '❯ demo']], ['key', '\x05'], ['key', 'z'], ['key', 'z'],
      ['resize', 65, 29], ['advance', 100], ['tick'], ['key', '\x1b'], ['resize', 125, 45],
      ['key', '\x10'], ['key', '\x1b[B'], ['key', '\r'], ['advance', 2000], ['tick'], ['unpin']] },
  { title: 'La leyenda sigue el borde del nombre en pantalla completa', name: 'ME MANAGER', columns: 320, rows: 40,
    steps: [['pin'], ['advance', 80], ['resize', 96, 32], ['advance', 80], ['resize', 180, 40], ['unpin']] },
  { title: 'Modales con mosaico, filtro, cancelación y confirmación sin contestar la pregunta',
    name: 'ME MANAGER', columns: 100, rows: 40,
    steps: [['pin'], ['live', ['¿Qué hago? › st', '❯ start']], ['key', '\x05'], ['key', 'o'], ['key', 'l'],
      ['key', 'a'], ['key', '\x1b'], ['key', '\x10'], ['key', '\x1b[B'], ['key', '\r'], ['unpin']] },
  { title: 'Nombre completo, alias y vuelta al nombre con los controles activos', name: 'ME MANAGER', shortName: 'me',
    columns: 140, rows: 36, steps: [['pin'], ['live', ['¿Qué hago?']], ['advance', 80], ['resize', 30, 24],
      ['advance', 80], ['resize', 140, 36], ['unpin']] },
  { title: 'Descripción completa al cambiar el ancho', name: 'me', columns: 40, rows: 40,
    description: 'Prepara los servicios y publica la versión seleccionada.',
    steps: [['pin'], ['advance', 3100], ['tick'], ['resize', 80, 40], ['unpin']] },
  { title: 'reserva espacio para el menú sin inventar versión, con CI desactivada', name: 'demo',
    columns: 46, rows: 17, version: '', description: 'Elegir horario', env: { CI: 'false' }, minimumScrollRows: 14,
    steps: [['pin'], ['advance', 60], ['resize', 46, 26], ['live', ['Hora de inicio']], ['unpin']] },
  { title: 'con 256 colores se ve la pregunta aunque no se fije el encabezado', name: 'me', columns: 100, rows: 40, depth: 8, steps: [['pin'], ['live', ['¿Continuar?']], ['unpin']] },
  { title: 'Redimensiona el encabezado sin teclas de función', name: 'me', columns: 100, rows: 40,
    steps: [['pin'], ['advance', 15000], ['tick'], ['resize', 50, 40], ['unpin']] },
  { title: "sin ancho informado", name: "me", columns: null, rows: 40, steps: [["pin"], ["tick"], ["unpin"]] },
  {
    title: 'Cuadros con pregunta abierta durante varios ciclos',
    name: 'deploy', columns: 100, rows: 40,
    steps: [['pin'], ['live', ['¿Publicar?']], ...Array.from({ length: 25 }, () => [['advance', 12000], ['tick']]).flat(),
      ['advance', 12000], ['tick'], ['unpin']],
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
    title: 'Cambios de efecto programáticos y aviso temporal',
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
  for (const [title, key] of [['Efectos', '\x05'], ['Paletas', '\x10'], ['Fuentes', '\x06']]) {
    test(title + ' separa el contenido de la leyenda al repartirla en varias filas', () => {
      const scenario = { name: 'emu', columns: 44, rows: 30,
        steps: [['pin'], ['live', ['¿Qué hago?']], ['key', key], ['key', '\x1b'], ['unpin']] };
      const output = runNode(scenario);
      const python = runPython(scenario);
      if (output !== python) assert.fail(firstDifference(output, python));
      const plain = output.replace(/\x1b\[[0-9;]*m/g, '');
      const dialog = plain.slice(plain.indexOf('╭'), plain.indexOf('╯') + 1);
      assert.ok(dialog.includes(title), dialog);
      assert.match(dialog, /│ +│\x1b\[\d+;\d+H│ +↑\/↓ +mover/);
      assert.match(dialog, /Enter +elegir/);
      assert.match(dialog, /Esc +volver/);
    });
  }

  test('el editor de paleta conserva las teclas del tema al elegir un color y al achicarse', () => {
    const theme = createTheme();
    const ui = launcherUI(theme);
    const editor = new PaletteEditor(theme);
    editor.input('tab', 'aurora');
    assert.ok(ui.text(editor.content(52), 52).includes(ui.key('←/→')));
    editor.input('right');
    for (const columns of [19, 25, 52]) {
      const lines = ui.render(editor.content(columns), columns);
      assert.ok(lines.length <= 6 && lines.every(line => ui.measure(line) <= columns));
      for (const key of ['←/→', 'Tab', 'Enter', 'Esc']) {
        assert.ok(lines.some(line => line.includes(ui.key(key))), key + ' a ' + columns + ' columnas');
      }
    }
    for (const columns of [32, 100]) {
      const scenario = { name: 'hora', columns, rows: 32, palette: 'aurora',
        steps: [['pin'], ['key', '\x10'], ['key', '\t'], ['key', '\x1b[C'], ['key', '\x1b'], ['unpin']] };
      const output = runNode(scenario);
      const python = runPython(scenario);
      if (output !== python) assert.fail(firstDifference(output, python));
      const selected = output.slice(output.lastIndexOf('Personalizada'));
      assert.ok(selected.includes(ui.key('←/→')) && selected.includes(ui.key('Tab')));
    }
  });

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

test('lo que queda fuera del foco de spotlights también se lee', { skip: engine.error?.code === 'ENOENT' }, () => {
  const text = Array(7).fill('█'.repeat(85)).join('\n');
  const animation = screensaverAnimation('spotlights', text, 7, 85, () => [128, 128, 128]);
  for (let time = 0; time < 12000; time += 400) {
    const lights = animation.frame(time).flatMap((line) => [...line.matchAll(/38;2;(\d+);/g)].map((match) => Number(match[1])));
    assert.ok(lights.length > 0 && Math.min(...lights) >= 84, `Texto a oscuras en ${time} ms`);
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
    const drawingRows = [...output.slice(0, output.indexOf(' Ctrl+E ')).matchAll(/\x1b\[(\d+);1H/g)];
    const legend = Number(drawingRows.at(-1)[1]);
    assert.ok(updates.some((frame) => [...frame.matchAll(/\x1b\[(\d+);1H/g)].some((match) =>
      Number(match[1]) > 1 && Number(match[1]) < legend - 1)), `${effect} no generó movimiento`);
    const python = runPython(scenario);
    if (output !== python) assert.fail(`${effect}: ${firstDifference(output, python)}`);
  }
});
