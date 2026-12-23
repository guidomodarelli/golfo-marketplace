// Tests del lanzador de vivid-visual-output: tamaños, efectos, sesión de teclado, encabezado fijo y galería.
// Corren con `pnpm run test:vivid-launcher` (node --test), sin dependencias.

import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { EventEmitter } from 'node:events';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, describe, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { EFFECTS, LAUNCHER_EFFECTS, MAXIMUM_HEADER_COLUMNS, canDrawWordmark, createAnimation, fittingCanvas, physicalRows } from '../scripts/launcher/effects.mjs';
import { stripAnsi } from '../scripts/launcher/terminal-text.mjs';
import { MOTIONS } from '../scripts/launcher/header-motion.mjs';
import { PALETTE_NAMES, normalizePalette, paletteTheme } from '../scripts/launcher/header-palette.mjs';
import { HEADER_FONTS, headerCanvas } from '../scripts/launcher/header-canvas.mjs';
import { createKeyboard, splitKeys } from '../scripts/launcher/keyboard.mjs';
import { ROTATION_MS, MINIMUM_SCROLL_ROWS, RESIZE_REDRAW_MS, RESIZE_SETTLE_MS, canPinHeader, createPinnedHeader, launcherConfigFile, readSavedEffect, resolveEffect, saveEffect } from '../scripts/launcher/pinned-header.mjs';

const ESC = String.fromCharCode(27);
const GALLERY = fileURLToPath(new URL('../scripts/launcher/gallery.mjs', import.meta.url));
const temporaryDirectories = [];
const temporaryDirectory = () => {
  const directory = mkdtempSync(join(tmpdir(), 'vivid-launcher-'));
  temporaryDirectories.push(directory);
  return directory;
};
after(() => {
  for (const directory of temporaryDirectories) rmSync(directory, { recursive: true, force: true });
});
const visibleWidth = (line) => [...line.replace(new RegExp(`${ESC}\\[[0-9;]*m`, 'g'), '')].length;

describe('tamaño y ancho del wordmark', () => {
  test('usa el tamaño más grande que entra, con tope de 120 columnas', () => {
    const wide = fittingCanvas('release-status', 'brillo', { terminalColumns: 200 });
    assert.ok(wide.size >= 2);
    assert.ok(wide.cellColumns <= MAXIMUM_HEADER_COLUMNS);
  });

  test('debajo de 80 columnas queda en 2 filas (tamaño 1)', () => {
    const narrow = fittingCanvas('release-status', 'brillo', { terminalColumns: 79 });
    assert.equal(narrow.size, 1);
    assert.equal(narrow.cellRows, 2);
  });

  test('si el margen de partículas no entra, lo saca antes de rendirse', () => {
    const canvas = fittingCanvas('release-status', 'estrellas', { terminalColumns: 58 });
    assert.equal(canvas.size, 1);
    assert.ok(canvas.cellColumns <= 58);
  });

  test('las fuentes dibujan letras diferentes en una caja estable para cada ancho', () => {
    assert.deepEqual(HEADER_FONTS.slice(0, 4), ['original', 'serif', 'digital', 'arcade']);
    assert.ok(HEADER_FONTS.length >= 26);
    for (const columns of [36, 54, 80, 140]) {
      const bounds = new Set();
      const titles = new Set();
      for (const font of HEADER_FONTS) {
        const canvas = headerCanvas('tiempo-9', 'brillo', { rows: 30, columns }, 4, font);
        const title = createAnimation('quieto', canvas).frame(0).map(stripAnsi).join('\n');
        assert.ok(canvas.cellColumns <= columns && title.trim());
        bounds.add([canvas.cellRows, canvas.cellColumns].join('x'));
        titles.add(title);
      }
      assert.equal(bounds.size, 1);
      // En dos filas no se distingue una trama ni una sombra: queda la letra lisa de su alfabeto.
      if (columns >= 80) assert.equal(titles.size, HEADER_FONTS.length);
      else assert.ok(titles.size >= 11);
    }
  });

  test('cada letra, número y signo se distingue del fondo en el tamaño más chico', () => {
    for (const font of HEADER_FONTS) {
      for (const letter of 'abcdefghijklmnopqrstuvwxyz0123456789-_.') {
        const canvas = headerCanvas(letter, 'brillo', { columns: 80, rows: 20 }, 1, font);
        const title = createAnimation('quieto', canvas).frame(0).map(stripAnsi).join('').trim();
        assert.ok(title, font + ' omitió el carácter ' + letter);
      }
    }
  });

  test('compact deja el lanzador de arranque en 2 filas con cualquier efecto', () => {
    for (const effectName of LAUNCHER_EFFECTS) {
      const canvas = fittingCanvas('release-status', effectName, { terminalColumns: 80, requestedSize: 1, compact: true });
      assert.equal(canvas.cellRows, 2, effectName);
      assert.equal(createAnimation(effectName, canvas).frame(400).length, 2, effectName);
    }
  });

  test('physicalRows cuenta las filas que ocupa una línea partida, sin contar los escapes', () => {
    const legend = `${ESC}[1m F2 ${ESC}[0m ${'x'.repeat(50)}`;
    assert.equal(physicalRows(['corta', legend], 40), 3);
    assert.equal(physicalRows(['', 'a'.repeat(40)], 40), 2);
  });

  test('devuelve null si ni el tamaño 1 entra, para caer a la línea de texto', () => {
    assert.equal(fittingCanvas('release-status', 'brillo', { terminalColumns: 30 }), null);
  });

  test('solo dibuja nombres con caracteres de la fuente', () => {
    assert.equal(canDrawWordmark('release-status v2.0'), true);
    assert.equal(canDrawWordmark('deploy/prod'), false);
    assert.equal(canDrawWordmark(''), false);
  });
});

describe('efectos', () => {
  test('ofrece los siete favoritos, en orden, y todos existen', () => {
    assert.deepEqual(LAUNCHER_EFFECTS.slice(0, 7), ['chispas', 'brasas', 'estrellas', 'aparicion', 'escaner', 'ola', 'brillo']);
    for (const effectName of LAUNCHER_EFFECTS) assert.ok(EFFECTS[effectName].description);
  });

  test('con tamaño uniforme, todos los efectos ocupan el mismo lienzo y el wordmark no se mueve', () => {
    for (const terminalColumns of [60, 100, 140]) {
      const shapes = new Set();
      const wordmarkColumns = new Set();
      for (const effectName of LAUNCHER_EFFECTS) {
        const canvas = fittingCanvas('release-status', effectName, { terminalColumns, uniformSize: true });
        shapes.add(`${canvas.cellRows}x${canvas.cellColumns}`);
        wordmarkColumns.add(canvas.marginColumns);
        const animation = createAnimation(effectName, canvas);
        for (const time of [0, 400, 1600, 5000]) {
          const frame = animation.frame(time);
          assert.equal(frame.length, canvas.cellRows, `${effectName} a los ${time} ms`);
          for (const line of frame) assert.ok(visibleWidth(line) <= terminalColumns, `${effectName} a los ${time} ms mide ${visibleWidth(line)}`);
        }
      }
      assert.equal(shapes.size, 1, `${terminalColumns} columnas: ${[...shapes].join(', ')}`);
      assert.equal(wordmarkColumns.size, 1, `${terminalColumns} columnas: el wordmark empieza en columnas distintas`);
    }
  });

  test('cada patrón tiene movimiento propio y respeta los límites de la paleta', () => {
    const titles = new Set();
    for (const name of Object.keys(MOTIONS)) {
      assert.ok(LAUNCHER_EFFECTS.includes(name));
      const canvas = headerCanvas('tiempo', name, { columns: 90, rows: 32 }, 3, 'arcade');
      const animation = createAnimation(name, canvas);
      const frames = [0, 450, 1750].map(time => animation.frame(time).join('\n'));
      assert.equal(new Set(frames).size, frames.length, name);
      assert.doesNotMatch(frames.join(''), /undefined|NaN/);
      titles.add(frames[1]);
    }
    assert.equal(titles.size, Object.keys(MOTIONS).length);
  });

  test('un efecto desconocido falla con un mensaje que lista los válidos', () => {
    const canvas = fittingCanvas('x', 'brillo', { terminalColumns: 80 });
    assert.throws(() => createAnimation('arcoiris', canvas), /desconocido «arcoiris».*chispas/);
  });
});

describe('sesión de teclado', () => {
  test('separa varias teclas de una misma lectura', () => {
    assert.deepEqual(splitKeys(`${ESC}[B\r`).keys, [`${ESC}[B`, '\r']);
    assert.deepEqual(splitKeys('ab😀').keys, ['a', 'b', '😀']);
  });

  test('guarda el principio de una secuencia partida y la completa con la lectura siguiente', () => {
    const received = [];
    const keyboard = createKeyboard({ input: { isTTY: false } });
    const F2_KEYS = ['\x1bOQ', '\x1b[12~', '\x1b[[B'];
    keyboard.addShortcuts(F2_KEYS, (key) => received.push(['F2', key]));
    keyboard.setActivePrompt({ onKey: (key) => received.push(['prompt', key]) });
    for (const variant of F2_KEYS) {
      keyboard.feed(variant.slice(0, 2));
      keyboard.feed(variant.slice(2));
    }
    keyboard.feed(`${ESC}[1;2Q`);
    assert.deepEqual(received, [...F2_KEYS.map((key) => ['F2', key]), ['prompt', `${ESC}[1;2Q`]]);
  });

  test('un Esc solo llega a la pregunta después del timeout', async () => {
    const received = [];
    const keyboard = createKeyboard({ input: { isTTY: false }, escapeTimeoutMs: 5 });
    keyboard.setActivePrompt({ onKey: (key) => received.push(key) });
    keyboard.feed(ESC);
    assert.deepEqual(received, []);
    await new Promise((resolve) => setTimeout(resolve, 30));
    assert.deepEqual(received, [ESC]);
  });

  test('Ctrl+C va al corte aunque haya una pregunta abierta', () => {
    let interrupted = false;
    const keyboard = createKeyboard({ input: { isTTY: false }, onInterrupt: () => { interrupted = true; } });
    keyboard.setActivePrompt({ onKey: () => assert.fail('Ctrl+C no tiene que llegar a la pregunta') });
    keyboard.feed('\x03');
    assert.equal(interrupted, true);
  });

  test('sin TTY no entra en modo crudo', () => {
    assert.equal(createKeyboard({ input: { isTTY: false } }).start(), false);
  });
});

describe('efecto guardado', () => {
  test('la carpeta de configuración sigue la convención de cada sistema', () => {
    assert.match(launcherConfigFile('tool', { platform: 'win32', env: { APPDATA: 'C:\\Roaming' } }), /Roaming[\\/]tool[\\/]launcher\.json$/);
    assert.match(launcherConfigFile('tool', { platform: 'linux', env: { XDG_CONFIG_HOME: '/xdg' } }), /xdg[\\/]tool[\\/]launcher\.json$/);
    assert.match(launcherConfigFile('tool', { platform: 'darwin', env: {} }), /Application Support[\\/]tool[\\/]launcher\.json$/);
    assert.equal(launcherConfigFile('tool', { overrideDirectory: '/override' }), join('/override', 'launcher.json'));
  });

  test('guarda y vuelve a leer el efecto', () => {
    const configFile = join(temporaryDirectory(), 'nested', 'launcher.json');
    saveEffect(configFile, 'ola');
    assert.equal(readSavedEffect(configFile), 'ola');
  });

  test('un archivo roto o con un efecto que no existe avisa y cae al del proyecto', () => {
    const configFile = join(temporaryDirectory(), 'launcher.json');
    const warnings = [];
    writeFileSync(configFile, '{roto');
    assert.equal(resolveEffect({ configFile, projectEffect: 'brasas', onWarning: (message) => warnings.push(message) }), 'brasas');
    writeFileSync(configFile, JSON.stringify({ effect: 'arcoiris' }));
    assert.equal(resolveEffect({ configFile, projectEffect: 'brasas', onWarning: (message) => warnings.push(message) }), 'brasas');
    assert.equal(warnings.length, 2);
    assert.match(warnings[1], /arcoiris/);
  });

  test('el flag gana sobre lo guardado y valida el nombre', () => {
    const configFile = join(temporaryDirectory(), 'launcher.json');
    saveEffect(configFile, 'ola');
    assert.equal(resolveEffect({ requested: 'escaner', configFile, projectEffect: 'brasas' }), 'escaner');
    assert.equal(resolveEffect({ configFile, projectEffect: 'brasas' }), 'ola');
    assert.throws(() => resolveEffect({ requested: 'inexistente', configFile, projectEffect: 'brasas' }), /--launcher-effect/);
  });
});

describe('encabezado fijo', () => {
  /** Terminal falsa: guarda lo escrito y emite `resize`. */
  function fakeTerminal(columns, rows) {
    const terminal = new EventEmitter();
    Object.assign(terminal, { columns, rows, isTTY: true, getColorDepth: () => 24, output: '', write: (text) => { terminal.output += text; } });
    return terminal;
  }
  // env vacío: fuera de CI y con color, aunque los tests corran en la CI.
  const makeHeader = (stream, options = {}) => createPinnedHeader({ name: 'release-status', version: '1.0.0', description: 'Prueba.', effect: 'brillo', stream, env: {}, ...options });

  test('las paletas tienen colores distinguibles y completan las tres fases de brasas', () => {
    const gradients = new Set();
    for (const name of PALETTE_NAMES.filter(name => name !== 'proyecto')) {
      const { gradient, ember } = paletteTheme(name, null, {});
      assert.equal(ember.length, 3, name);
      for (const rgb of gradient) {
        assert.equal(rgb.length, 3, name);
        assert.ok(rgb.every(channel => Number.isInteger(channel) && channel >= 0 && channel <= 255));
      }
      gradients.add(JSON.stringify(gradient));
    }
    assert.equal(gradients.size, PALETTE_NAMES.length - 1);
    assert.ok(gradients.size >= 100);
  });

  test('normaliza el color corto, conserva el orden y rechaza una paleta incompleta o mal formada', () => {
    assert.deepEqual(normalizePalette(['#aBc', '123456']), ['#aabbcc', '#123456']);
    assert.deepEqual(normalizePalette(Array(8).fill('#abc')), Array(8).fill('#aabbcc'));
    for (const invalid of [[], ['#fff'], ['00aa', 'fad'], ['123', '#ggg'], ['abc', 1], Array(9).fill('#111')]) {
      assert.throws(() => makeHeader(fakeTerminal(90, 30), { palette: invalid }), /colores hexadecimales/);
    }
  });

  test('la configuración explícita gana y la vista previa nunca escribe antes de Enter', () => {
    const configFile = join(temporaryDirectory(), 'launcher.json');
    saveEffect(configFile, 'ola', { palette: 'nord', font: 'serif' });
    const original = readFileSync(configFile, 'utf8');
    const stream = fakeTerminal(96, 32);
    const header = makeHeader(stream, { configFile, palette: 'aurora', font: 'deco' });
    try {
      assert.ok(header.pin());
      assert.equal(header.paletteName, 'aurora');
      assert.equal(header.fontName, 'deco');
      header.shortcuts[1].action();
      for (const key of '#123,#F90') header.handlePickerKey(key);
      assert.equal(header.paletteName, 'personalizada');
      assert.equal(readFileSync(configFile, 'utf8'), original);
      header.handlePickerKey('\x1b');
      assert.equal(header.paletteName, 'aurora');
      assert.equal(readFileSync(configFile, 'utf8'), original);
      header.shortcuts[1].action();
      for (const key of '\t#123 #f90\r') header.handlePickerKey(key);
      assert.deepEqual(JSON.parse(readFileSync(configFile, 'utf8')).customPalette, ['#112233', '#ff9900']);
    } finally {
      header.unpin();
    }
  });

  test('una fuente retirada vuelve a original sin cambiar el efecto ni la paleta', () => {
    const configFile = join(temporaryDirectory(), 'launcher.json');
    for (const font of ['cursiva', 'imprenta', 'veloz', 'retro', 'futura', 'revista']) {
      assert.ok(!HEADER_FONTS.includes(font));
      saveEffect(configFile, 'espiral', { font, palette: 'personalizada', customPalette: ['#5cf', '#0fd'] });
      const header = createPinnedHeader({ name: 'tiempo', version: '1.0.0', description: 'Elegí la hora.',
        stream: fakeTerminal(96, 32), env: {}, configFile });
      assert.equal(header.fontName, 'original');
      assert.equal(header.effectName, 'espiral');
      assert.equal(header.paletteName, 'personalizada');
    }
  });

  test('las preferencias ilegibles vuelven a una paleta y fuente disponibles sin romper el título', () => {
    const configFile = join(temporaryDirectory(), 'launcher.json');
    saveEffect(configFile, 'ola', { palette: 'personalizada', customPalette: ['#aab', 'mal'], font: 'otra' });
    const warnings = [];
    const header = makeHeader(fakeTerminal(96, 32), { configFile, onWarning: message => warnings.push(message) });
    assert.equal(header.paletteName, 'tokyo-night');
    assert.equal(header.fontName, 'original');
    assert.equal(warnings.length, 2);
  });

  test('omite cuadros idénticos, sincroniza los cambios y rota sin guardar ni pisar el prompt', () => {
    const stream = fakeTerminal(100, 40);
    const configFile = join(temporaryDirectory(), 'launcher.json');
    saveEffect(configFile, 'brillo');
    let time = 0;
    const header = makeHeader(stream, { configFile, automatic: true, now: () => time, effects: LAUNCHER_EFFECTS.slice(0, 7) });
    try {
      header.pin();
      assert.match(stream.output, /auto/);
      assert.match(stream.output, /tokyo-night/);
      header.live(['¿Confirmás?']);
      stream.output = '';
      header.tick();
      assert.equal(stream.output, '');
      time = ROTATION_MS - 1;
      header.tick();
      assert.equal(header.effectName, 'brillo');
      time++;
      header.tick();
      assert.equal(header.effectName, 'chispas');
      assert.match(stream.output, /vantablack/);
      assert.equal(JSON.parse(readFileSync(configFile, 'utf8')).effect, 'brillo');
      assert.ok(stream.output.startsWith(`${ESC}[?2026h`) && stream.output.endsWith(`${ESC}[?2026l`));
      assert.doesNotMatch(stream.output, /\x1b\[2[JK]|Confirmás/);
      header.shortcuts[1].action();
      header.handlePickerKey('\x1b[B');
      header.handlePickerKey('\r');
      assert.match(stream.output, /manual/);
      assert.equal(JSON.parse(readFileSync(configFile, 'utf8')).mode, 'manual');
    } finally {
      header.unpin();
    }
  });

  test('fija la región de scroll debajo del encabezado y la devuelve al soltarlo', () => {
    const stream = fakeTerminal(100, 40);
    const header = makeHeader(stream);
    assert.equal(header.pin(), true);
    assert.ok(stream.output.startsWith(`${ESC}[?1049h`), 'entra a la pantalla alternativa');
    assert.ok(stream.output.includes(`${ESC}[${header.rows + 1};40r`));
    header.print('✔ Compilar\n');
    const before = stream.output.length;
    header.unpin();
    const exit = stream.output.slice(before);
    assert.ok(exit.startsWith(`${ESC}[r${ESC}[?1049l`), 'devuelve el scroll y vuelve a la pantalla normal');
    assert.ok(exit.endsWith(`${ESC}[?25h`));
    assert.ok(plain(exit).includes('✔ Compilar\n'), 'deja en la pantalla normal lo que se escribió');
    assert.equal(header.pinned, false);
  });

  test('sin encabezado fijo no toca la pantalla alternativa al soltarlo', () => {
    const stream = fakeTerminal(100, 10);
    const header = makeHeader(stream);
    header.pin();
    header.unpin();
    assert.equal(stream.output, '');
  });

  test('no se fija si no quedan filas para los pasos', () => {
    const stream = fakeTerminal(100, 10);
    const header = makeHeader(stream);
    assert.equal(header.pin(), false);
    assert.equal(stream.output, '');
    assert.ok(MINIMUM_SCROLL_ROWS > 0);
  });

  test('Los cambios programáticos recorren los efectos en círculo, guardan y no cambian el alto', () => {
    const stream = fakeTerminal(110, 40);
    const configFile = join(temporaryDirectory(), 'launcher.json');
    const header = makeHeader(stream, { configFile, effects: LAUNCHER_EFFECTS.slice(0, 7) });
    header.pin();
    const rows = header.rows;
    assert.deepEqual(header.shortcuts.map(({ keys }) => keys), [['\x05'], ['\x10'], ['\x06']]);
    const nextAction = () => header.switchEffect(1);
    const previousAction = () => header.switchEffect(-1);
    nextAction();
    assert.equal(header.effectName, 'chispas'); // brillo es el último: vuelve al primero
    previousAction();
    previousAction();
    assert.equal(header.effectName, 'ola');
    assert.equal(header.rows, rows);
    assert.equal(JSON.parse(readFileSync(configFile, 'utf8')).effect, 'ola');
    header.unpin();
  });

  test('no se fija sin TTY, con NO_COLOR, TERM=dumb, en CI o sin color de 24 bits', () => {
    for (const env of [{ NO_COLOR: '1' }, { TERM: 'dumb' }, { CI: 'true' }]) {
      const stream = fakeTerminal(100, 40);
      assert.equal(makeHeader(stream, { env }).pin(), false, JSON.stringify(env));
      assert.equal(stream.output, '');
    }
    const paletteOnly = Object.assign(fakeTerminal(100, 40), { getColorDepth: () => 8 });
    assert.equal(makeHeader(paletteOnly).pin(), false);
    assert.equal(canPinHeader(Object.assign(fakeTerminal(100, 40), { isTTY: false }), {}), false);
    assert.equal(canPinHeader(fakeTerminal(100, 40), {}), true);
  });

  test('en una ventana angosta, la descripción completa sigue debajo de los controles', () => {
    const stream = fakeTerminal(60, 40);
    const header = makeHeader(stream, { effects: ['brillo', 'chispas'], description: 'Publica los servicios del monorepo en el entorno elegido.' });
    try {
      assert.equal(header.pin(), true);
      header.switchEffect(1);
      // Cada fila del encabezado empieza con un salto de cursor; sin los escapes, ninguna puede pasar de 60.
      const rowJump = new RegExp(`${ESC}\\[\\d+;1H`, 'g');
      const anyEscape = new RegExp(`${ESC}(\\[[0-9;?]*[A-Za-z]|[78])`, 'g');
      const rows = stream.output.replace(rowJump, '\n').replace(anyEscape, '').split('\n');
      const legend = rows.findIndex((row) => /Ctrl\+E/.test(row));
      assert.ok(legend > 0);
      assert.equal(rows[legend - 1], '');
      const lastKeyRow = rows.findIndex((row) => row.includes('Ctrl+F'));
      assert.ok(lastKeyRow === legend);
      assert.deepEqual(rows.slice(lastKeyRow + 1, lastKeyRow + 2), ['']);
      assert.ok(rows.includes('✦ chispas'));
      assert.equal(rows.slice(lastKeyRow + 2, lastKeyRow + 4).map((row) => row.trim()).join(' '),
        'v1.0.0 · Publica los servicios del monorepo en el entorno elegido.');
      for (const row of rows) assert.ok([...row].length <= 60, `mide ${[...row].length}: ${JSON.stringify(row)}`);
    } finally {
      header.unpin();
    }
  });

  /** Reloj falso: cada cambio de tamaño llega RESIZE_REDRAW_MS después del anterior, así se redibuja enseguida. */
  function fakeClock() {
    let time = 0;
    return { now: () => time, advance: (milliseconds) => { time += milliseconds; } };
  }
  const plain = (text) => text.replace(new RegExp(`${ESC}(\[[0-9;?]*[A-Za-z]|[78])`, 'g'), '');

  test('al ensanchar, la leyenda se mueve al costado y deja más filas para la pregunta', () => {
    const clock = fakeClock();
    const stream = fakeTerminal(79, 40);
    const header = makeHeader(stream, { name: 'deploy', now: clock.now });
    try {
      assert.equal(header.pin(), true);
      const smallRows = header.rows;
      header.print('✔ [1/2] Compilar\n✔ [2/2] Probar\n');
      header.live(['? ¿Publico?', 's sí']);
      const before = stream.output.length;
      clock.advance(RESIZE_REDRAW_MS);
      stream.columns = 140;
      stream.emit('resize');
      const redraw = stream.output.slice(before);
      assert.ok(header.rows < smallRows, `${header.rows} filas, antes ${smallRows}`);
      assert.ok(!redraw.includes(`${ESC}[2J`), 'no borra la pantalla entera');
      assert.ok(redraw.startsWith(`${ESC}[?2026h`) && redraw.endsWith(`${ESC}[J${ESC}[?2026l`), 'un solo cuadro sincronizado que borra lo que sobra');
      assert.ok(redraw.includes(`${ESC}[${header.rows + 1};40r`), 'movió la región de scroll');
      const visible = plain(redraw);
      const order = ['Compilar', 'Probar', '¿Publico?', 's sí'].map((text) => visible.lastIndexOf(text));
      assert.deepEqual([...order].sort((first, second) => first - second), order, `orden: ${order}`);
      assert.ok(order.every((index) => index >= 0));
    } finally {
      header.unpin();
    }
  });

  test('sin lugar queda en pausa, sigue atento a la ventana y vuelve cuando entra; unpin lo suelta para siempre', () => {
    const clock = fakeClock();
    const stream = fakeTerminal(100, 40);
    const header = makeHeader(stream, { now: clock.now });
    try {
      header.pin();
      header.live(['? ¿Publico?']);
      clock.advance(RESIZE_REDRAW_MS);
      stream.rows = 9;
      stream.emit('resize');
      assert.equal(header.pinned, false);
      assert.ok(plain(stream.output).endsWith('? ¿Publico?'), 'la pregunta sigue a la vista');
      clock.advance(RESIZE_REDRAW_MS);
      stream.rows = 40;
      stream.emit('resize');
      assert.equal(header.pinned, true);
      header.unpin();
      clock.advance(RESIZE_REDRAW_MS);
      stream.emit('resize');
      assert.equal(header.pinned, false);
    } finally {
      header.unpin();
    }
  });

  test('si al arrancar no hay lugar, aparece solo cuando la ventana crece', () => {
    const clock = fakeClock();
    const stream = fakeTerminal(100, 10);
    const header = makeHeader(stream, { now: clock.now });
    try {
      assert.equal(header.pin(), false);
      clock.advance(RESIZE_REDRAW_MS);
      stream.rows = 40;
      stream.emit('resize');
      assert.equal(header.pinned, true);
    } finally {
      header.unpin();
    }
  });

  test('si al arrancar no hay lugar y la ventana cambia sin que entre, no toca la terminal ni esconde el cursor', () => {
    const clock = fakeClock();
    const stream = fakeTerminal(100, 10);
    const header = makeHeader(stream, { now: clock.now });
    try {
      assert.equal(header.pin(), false);
      header.print('línea\n');
      const before = stream.output;
      clock.advance(RESIZE_REDRAW_MS);
      stream.columns = 90;
      stream.emit('resize');
      clock.advance(RESIZE_SETTLE_MS);
      header.unpin();
      assert.equal(stream.output, before, 'sin redibujo, sin ocultar el cursor y sin nada que devolver al soltar');
      assert.ok(!stream.output.includes(`${ESC}[?25l`));
    } finally {
      header.unpin();
    }
  });

  test('el bloque vivo se redibuja en su lugar: sube las filas físicas que ocupaba', () => {
    const stream = fakeTerminal(20, 40);
    const header = makeHeader(stream);
    header.live(['x'.repeat(30), 'leyenda']); // 2 + 1 filas físicas a 20 columnas
    const before = stream.output.length;
    header.live(['listo']);
    assert.equal(stream.output.slice(before), `\r${ESC}[2A${ESC}[0Jlisto`);
  });

  test('si al achicar ni el tamaño 1 entra, queda en pausa sin redibujar el lienzo ancho', () => {
    const stream = fakeTerminal(120, 40);
    const header = makeHeader(stream);
    assert.equal(header.pin(), true);
    const before = stream.output.length;
    stream.columns = 30;
    stream.emit('resize');
    assert.equal(header.pinned, false);
    header.unpin();
    const rowJump = new RegExp(`${ESC}\\[\\d+;1H`, 'g');
    const anyEscape = new RegExp(`${ESC}(\\[[0-9;?]*[A-Za-z]|[78])`, 'g');
    const rows = stream.output.slice(before).replace(rowJump, '\n').replace(anyEscape, '').split('\n');
    for (const row of rows) assert.ok([...row].length <= 30, `mide ${[...row].length}`);
  });

});

describe('galería', () => {
  const runGallery = (...args) => spawnSync(process.execPath, [GALLERY, ...args], { encoding: 'utf8' });

  test('--help sale con 0', () => {
    const result = runGallery('--help');
    assert.equal(result.status, 0);
    assert.match(result.stdout, /--name/);
  });

  test('sin --name sale con 2 y explica qué falta', () => {
    const result = runGallery();
    assert.equal(result.status, 2);
    assert.match(result.stderr, /Falta --name/);
  });

  test('un tema con un color inválido sale con 2', () => {
    const themeFile = join(temporaryDirectory(), 'theme.json');
    writeFileSync(themeFile, JSON.stringify({ accent: [300, 0, 0] }));
    const result = runGallery('--name', 'deploy', '--theme', themeFile);
    assert.equal(result.status, 2);
    assert.match(result.stderr, /accent/);
  });

  test('sin terminal interactiva sale con 2', () => {
    const result = runGallery('--name', 'deploy');
    assert.equal(result.status, 2);
    assert.match(result.stderr, /terminal interactiva/);
  });
});

describe('las demos ante una señal de verdad', () => {
  const SIGNAL_DRIVER = fileURLToPath(new URL('./ports/signal-pty-driver.py', import.meta.url));
  const PYTHON = process.env.LAUNCHER_PYTHON ?? process.env.EMOJI_PYTHON ?? 'python3';
  const demos = [
    ['Node', [process.execPath, fileURLToPath(new URL('../scripts/launcher/demo.mjs', import.meta.url))]],
    ['Python', [PYTHON, fileURLToPath(new URL('../scripts/launcher/demo.py', import.meta.url))]],
  ];
  // Un SIGINT o SIGTERM que manda el proceso padre no pasa por el teclado: la demo tiene que sacar la terminal del modo
  // crudo y devolver el cursor igual. Necesita una pseudoconsola real (pty de POSIX).
  for (const [language, command] of demos) {
    for (const [signalName, exitCode] of [['SIGINT', 130], ['SIGTERM', 143]]) {
      test(`${language}: con ${signalName} sale con ${exitCode}, en modo con eco y con el cursor visible`, { skip: process.platform === 'win32' && 'necesita pty de POSIX' }, () => {
        const result = spawnSync(PYTHON, [SIGNAL_DRIVER, signalName, '¿En qué entorno', ...command], { encoding: 'utf8', timeout: 60000 });
        assert.equal(result.status, 0, result.stderr);
        assert.deepEqual(JSON.parse(result.stdout), { reached: true, status: exitCode, echo: true, canonical: true, cursorVisible: true });
      });
    }
  }
});

describe('una terminal que no recibe todo de una', () => {
  const PYTHON = process.env.LAUNCHER_PYTHON ?? process.env.EMOJI_PYTHON ?? 'python3';
  const portFile = (name) => fileURLToPath(new URL('./ports/' + name, import.meta.url));
  const script = (name) => fileURLToPath(new URL('../scripts/' + name + '.mjs', import.meta.url));
  const run = (...command) => {
    const result = spawnSync(PYTHON, [portFile('slow-reader-pty-driver.py'), process.execPath, '--import', portFile('slow-terminal.mjs'), ...command],
      { encoding: 'utf8', timeout: 60000 });
    assert.equal(result.status, 0, result.stderr);
    return JSON.parse(result.stdout);
  };
  const skip = process.platform === 'win32' && 'necesita pty de POSIX';
  for (const [name, lastOption] of [['launcher/gallery', '--output'], ['launcher/demo', '--fast'], ['terminal/showcase', '--help']]) {
    test(`${name}: la ayuda sale entera y devuelve el cursor`, { skip }, () => {
      const { status, output } = run(script(name), '--help');
      assert.equal(status, 0);
      assert.ok(stripAnsi(output).includes(lastOption), 'falta el final de la ayuda');
      assert.ok(output.lastIndexOf(`${ESC}[?25h`) > output.lastIndexOf(`${ESC}[?25l`), 'el cursor quedó oculto');
    });
  }

  test('el primer código de salida manda y no se pierde nada de lo escrito', { skip }, () => {
    const page = new URL('../scripts/launcher/terminal-page.mjs', import.meta.url);
    const { status, output } = run('--input-type=module', '-e', `import { exitAfterOutput } from ${JSON.stringify(page.href)};
      process.stdout.write('x'.repeat(40000) + 'FIN');
      exitAfterOutput(130);
      exitAfterOutput(0);`);
    assert.equal(status, 130);
    assert.ok(output.endsWith('FIN'));
  });
});

describe('instalador del lanzador', () => {
  const python = process.env.LAUNCHER_PYTHON ?? process.env.EMOJI_PYTHON ?? 'python3';
  const installer = fileURLToPath(new URL('../scripts/launcher/install-launcher.py', import.meta.url));
  for (const runtime of ['node', 'python']) {
    test(`${runtime}: instala, conecta los atajos, respeta conflictos y admite simulación`, () => {
      const directory = temporaryDirectory();
      const install = (...flags) => spawnSync(python, [installer, runtime, directory, ...flags], { encoding: 'utf8' });
      const plan = JSON.parse(install('--dry-run').stdout);
      assert.ok(plan.missing.includes('omarchy.json'));
      assert.deepEqual(JSON.parse(install().stdout).created, plan.missing);
      assert.deepEqual(JSON.parse(install().stdout).created, []);
      const example = runtime === 'node'
        ? [process.execPath, '--input-type=module', '-e', `
          import { createLauncher } from './pinned-header.mjs';
          import { createKeyboard } from './keyboard.mjs';
          import { createLiveSession } from './live-session.mjs';
          import { createTerminalUI, Step } from './terminal-ui.mjs';
          const keyboard = createKeyboard({ onInterrupt() {} });
          const header = createLauncher({ keyboard, name: 'demo', version: '1', description: 'Prueba',
            effect: 'espiral', font: 'arcade', palette: ['#5cf', '#0fd', '#fb7185'] });
          console.log(header.effectName, header.fontName, header.paletteName);
          const session = createLiveSession({ header, keyboard, ui: createTerminalUI(), columns: () => 55 });
          session.live(Step(1, 2, 'espera', { frame: 0 }));
          session.print(Step(1, 2, 'Listo', { plain: true }));
          header.unpin();`]
        : [python, '-c', `from pinned_header import create_launcher
from keyboard import create_keyboard
from live_session import LiveSession
from terminal_ui import Step, TerminalUI
keyboard = create_keyboard(on_interrupt=lambda: None)
header = create_launcher(keyboard, 'demo', '1', 'Prueba', effect='espiral', font='arcade', palette=['#5cf', '#0fd', '#fb7185'])
print(header.effect_name, header.font_name, header.palette_name)
session = LiveSession(header, keyboard, TerminalUI(), lambda: 55)
session.live(Step(1, 2, 'espera', frame=0))
session.print(Step(1, 2, 'Listo', plain=True))
header.unpin()`];
      const result = spawnSync(example[0], example.slice(1), { cwd: directory, encoding: 'utf8' });
      assert.equal(result.status, 0, result.stderr);
      assert.equal(result.stdout.trim().replaceAll('\r\n', '\n'), 'espiral arcade personalizada\n[1/2] Listo… ok');
      const catalog = join(directory, 'omarchy.json');
      writeFileSync(catalog, 'personalizado');
      const conflict = install();
      assert.equal(conflict.status, 1);
      assert.deepEqual(JSON.parse(conflict.stdout).conflicts, ['omarchy.json']);
      assert.equal(readFileSync(catalog, 'utf8'), 'personalizado');
    });
  }
});
