/**
 * Encabezado fijo: el lanzador queda arriba, animado durante toda la corrida, y el resto de la salida hace scroll
 * debajo (región de scroll `ESC [ top ; bottom r`). F2 pasa al efecto siguiente y Shift+F2 al anterior; la elección
 * queda en la configuración del usuario y la próxima corrida arranca con ella.
 *
 * El encabezado también es dueño de lo que se ve debajo: `print(text)` deja líneas fijas y `live(lines)` el bloque
 * que se redibuja (un spinner, una pregunta). Así, cuando la ventana cambia de tamaño, espera a que deje de cambiar,
 * limpia la pantalla, se vuelve a medir (también más grande) y reescribe las últimas líneas y el bloque vivo, en vez
 * de dejar los restos que la terminal reacomoda al partir o unir filas.
 *
 * Cuándo usarlo y qué no hacer: references/launcher.md («Encabezado fijo y F2»).
 */

import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';
import { DEFAULT_THEME, EFFECTS, ESCAPE, FRAME_MS, LAUNCHER_EFFECTS, createCanvas, RESET, createAnimation, fittingCanvas, foreground, physicalRows, visibleWidth } from './effects.mjs';
import { createPicker, HEADER_KEYS, modal } from './picker.mjs';
import { headerLabel, CTRL_F2_KEYS, CTRL_F4_KEYS, SHIFT_F4_KEYS, F2_KEYS, F3_KEYS, F4_KEYS, F5_KEYS, SHIFT_F2_KEYS } from './keyboard.mjs';

/** Filas que tienen que quedar libres para los pasos; si no, no se fija el encabezado. */
export const MINIMUM_SCROLL_ROWS = 8;
/** Cuánto se ve el aviso del efecto elegido debajo de la leyenda. */
export const SWITCH_NOTICE_MS = 1800;
/** Profundidad de color que pide el degradé del encabezado (color de 24 bits). */
export const REQUIRED_COLOR_DEPTH = 24;

/**
 * Si la terminal admite el encabezado fijo animado: TTY, color de 24 bits y animación permitida. Sin TTY, con
 * `NO_COLOR`, `TERM=dumb`, en CI o con menos de 24 bits de color, false: va el lanzador de siempre.
 */
export function canPinHeader(stream = process.stdout, env = process.env) {
  if (!stream.isTTY || env.NO_COLOR || env.TERM === 'dumb' || env.CI) return false;
  return (stream.getColorDepth?.(env) ?? 1) >= REQUIRED_COLOR_DEPTH;
}
/** Solo rota mientras el encabezado está visible. El primer tema siempre es el del proyecto. */
export const ROTATION_MS = 12000;
const PALETTES = JSON.parse(readFileSync(new URL('./omarchy.json', import.meta.url), 'utf8'));
const DISPLAY_FONT = JSON.parse(readFileSync(new URL('./display-font.json', import.meta.url), 'utf8'));
const DISPLAY_SIZES = [
  { rows: 4, minScale: 1, maxScale: 3 },
  { rows: 7, minScale: 1.5, maxScale: 6 },
  { rows: 10, minScale: 3, maxScale: 9 },
];
const LARGEST_SIZE = DISPLAY_SIZES.length + 1;
const DISPLAY_LIMIT = 180;
const DISPLAY_MARGIN = 2;

/** Unicode intercala los bloques de seis puntos con cuatro caracteres ya existentes. */
function sextant(bits) {
  if (!bits) return ' ';
  if (bits === 21) return '▌';
  if (bits === 42) return '▐';
  if (bits === 63) return '█';
  return String.fromCodePoint(0x1fb00 + bits - 1 - Number(bits > 21) - Number(bits > 42));
}

/** Mosaico 2×3 por celda. El motor de efectos conserva una máscara y pinta el carácter completo. */
function mosaicCanvas(name, stream, requestedSize) {
  const letters = [...name.toLowerCase()].map((letter) => DISPLAY_FONT.mosaic[letter]);
  if (!letters.length || letters.some((letter) => !letter)) return null;
  const source = letters[0].map((_, row) => letters.map((letter) => letter[row]).join('00'));
  const width = Math.min(stream.columns || 80, DISPLAY_LIMIT) - 2 * DISPLAY_MARGIN;
  for (let size = requestedSize; size > 1; size--) {
    const { rows } = DISPLAY_SIZES[size - 2];
    if (rows * 3 > stream.rows || width < rows * letters.length * 0.9) continue;
    const columns = Math.min(width, Math.ceil(source[0].length * rows / 14));
    const glyphs = Array.from({ length: rows }, (_, row) => Array.from({ length: columns }, (_, column) => {
      let bits = 0;
      for (let i = 0; i < 6; i++) {
        const y = Math.floor((row * 3 + Math.floor(i / 2) + 0.5) * source.length / (rows * 3));
        const x = Math.floor((column * 2 + i % 2 + 0.5) * source[0].length / (columns * 2));
        if (source[y][x] === '1') bits |= 1 << i;
      }
      return sextant(bits);
    }));
    const pixels = glyphs.flatMap((line) => {
      const mask = line.map((cell) => cell !== ' ');
      return [mask, mask];
    });
    return { ...createCanvas(pixels, 0, DISPLAY_MARGIN, size), glyphs };
  }
  return null;
}

/** Escala la máscara de 5×7 antes de animarla. Deja al menos dos tercios del alto fuera del dibujo. */
function headerCanvas(name, effect, stream, requestedSize) {
  const width = Math.min(stream.columns || 80, DISPLAY_LIMIT) - 2 * DISPLAY_MARGIN;
  const mosaic = mosaicCanvas(name, stream, requestedSize);
  if (mosaic) return mosaic;
  const glyphs = [...name.toLowerCase()].map((letter) => DISPLAY_FONT.compact[letter]);
  if (!glyphs.length || glyphs.some((glyph) => !glyph)) return null;
  const units = (glyphs[0][0].length + 1) * glyphs.length - 1;
  for (let size = requestedSize; size > 1; size--) {
    const { rows, minScale, maxScale } = DISPLAY_SIZES[size - 2];
    const pixelWidth = Math.min(maxScale * units, width);
    if (pixelWidth < minScale * units || rows * 3 > stream.rows) continue;
    const pixels = Array.from({ length: rows * 2 }, (_, index) => {
      const source = Math.floor(index * glyphs[0].length / (rows * 2));
      const bits = glyphs.map((glyph) => glyph[source]).join('0');
      return Array.from({ length: pixelWidth }, (_, column) => bits[Math.floor(column * units / pixelWidth)] === '1');
    });
    return createCanvas(pixels, 0, DISPLAY_MARGIN, size);
  }
  return fittingCanvas(name, effect, { terminalColumns: stream.columns, uniformSize: true, compact: true, requestedSize: 1 });
}

const PALETTE_NAMES = ['proyecto', ...Object.keys(PALETTES)];
const INITIAL_PALETTE = PALETTE_NAMES.indexOf('tokyo-night');

function paletteTheme(name, project) {
  if (name === 'proyecto') return project;
  const gradient = PALETTES[name].map((hex) => hex.slice(1).match(/../g).map((channel) => parseInt(channel, 16)));
  return { ...project, gradient, ember: gradient.slice(-3) };
}

const CHIP_BACKGROUND = [44, 62, 70];
const NOTICE_MARK = '✦';
// Cuatro teclas de cuatro celdas, cuatro espacios y «auto 12s».
const MINIMUM_CONTROL_COLUMNS = 28;
const SIDE_THRESHOLD = 132;
const SIDE_WIDTH = 52;
const SIDE_GAP = 2;
const FOUR_COLUMNS = 80;
const TWO_COLUMNS = 44;
/** Ancho de la línea de meta cuando el stream no informa columnas. */
const MAXIMUM_META_COLUMNS = 120;
const WARNING_COLOR = [240, 190, 90];
/**
 * Mientras se arrastra el borde, el encabezado se redibuja entero cada RESIZE_REDRAW_MS como mucho (la terminal ya
 * partió o unió las filas viejas y lo que quedó hay que reemplazarlo enseguida), y una vez más cuando el tamaño queda
 * quieto RESIZE_SETTLE_MS, por si el último cambio llegó en medio de un redibujo.
 */
export const RESIZE_REDRAW_MS = 10;
export const RESIZE_SETTLE_MS = 70;
/** Líneas fijas que se guardan para reescribirlas después de un cambio de tamaño. */
export const TRANSCRIPT_MAXIMUM_LINES = 1000;

const SEQUENCES = {
  hideCursor: `${ESCAPE}?25l`,
  showCursor: `${ESCAPE}?25h`,
  clearLine: `${ESCAPE}2K`,
  home: `${ESCAPE}H`,
  eraseBelow: `${ESCAPE}J`,
  // Pantalla alternativa, como vim o htop: la terminal no reacomoda lo viejo al cambiar de tamaño ni lo manda al
  // historial, y al salir vuelve la pantalla de antes.
  enterAlternateScreen: `${ESCAPE}?1049h`,
  leaveAlternateScreen: `${ESCAPE}?1049l`,
  // Actualización sincronizada: la terminal que la entiende muestra el cuadro entero de una vez; las demás la ignoran.
  beginSynchronizedUpdate: `${ESCAPE}?2026h`,
  endSynchronizedUpdate: `${ESCAPE}?2026l`,
  saveCursor: '\x1b7',
  restoreCursor: '\x1b8',
  resetScrollRegion: `${ESCAPE}r`,
  scrollRegion: (top, bottom) => `${ESCAPE}${top};${bottom}r`,
  moveTo: (row, column = 1) => `${ESCAPE}${row};${column}H`,
};

/**
 * Archivo de configuración del usuario para el efecto elegido con F2: `%APPDATA%` en Windows,
 * `~/Library/Application Support` en macOS y `$XDG_CONFIG_HOME` (o `~/.config`) en Linux. `overrideDirectory`
 * (por ejemplo, de una variable de entorno del CLI) la reemplaza, y la usan los tests.
 */
export function launcherConfigFile(toolName, { overrideDirectory, platform = process.platform, env = process.env } = {}) {
  if (overrideDirectory) return join(overrideDirectory, 'launcher.json');
  const base = platform === 'win32'
    ? env.APPDATA ?? join(homedir(), 'AppData', 'Roaming')
    : platform === 'darwin'
      ? join(homedir(), 'Library', 'Application Support')
      : env.XDG_CONFIG_HOME ?? join(homedir(), '.config');
  return join(base, toolName, 'launcher.json');
}

// Admitir configuraciones anteriores que solo guardaban el efecto.
function preferences(configFile, onWarning = () => {}) {
  if (!configFile) return {};
  try {
    const saved = JSON.parse(readFileSync(configFile, 'utf8'));
    if (saved && typeof saved === 'object' && !Array.isArray(saved)) return saved;
    onWarning(`${configFile} no contiene preferencias válidas.`);
  } catch (error) {
    if (error.code !== 'ENOENT') onWarning(`No pude leer ${configFile} (${error.code ?? error.message}).`);
  }
  return {};
}

/** Devuelve solo efectos que están disponibles en esta terminal. */
export function readSavedEffect(configFile, { effects = LAUNCHER_EFFECTS, onWarning = () => {} } = {}) {
  const { effect } = preferences(configFile, onWarning);
  if (effects.includes(effect)) return effect;
  if (effect !== undefined) onWarning(`${configFile} guarda un efecto que no existe («${effect}»).`);
  return null;
}

/** Guarda el efecto con escritura atómica (temporal + rename): una corrida cortada no deja un JSON roto. */
export function saveEffect(configFile, effectName, settings = {}) {
  mkdirSync(dirname(configFile), { recursive: true });
  const temporaryFile = `${configFile}.${process.pid}.tmp`;
  writeFileSync(temporaryFile, `${JSON.stringify({ ...preferences(configFile), ...settings, effect: effectName }, null, 2)}\n`, { mode: 0o600 });
  renameSync(temporaryFile, configFile);
}

/**
 * Elige el efecto de la corrida: el del flag (`--launcher-effect`), si no el que guardó el usuario con F2, y si no
 * el del proyecto (el que se eligió en la galería).
 */
export function resolveEffect({ requested, configFile, projectEffect, effects = LAUNCHER_EFFECTS, onWarning }) {
  if (requested) {
    if (!effects.includes(requested)) {
      throw new Error(`Efecto desconocido «${requested}» en --launcher-effect. Efectos: ${effects.join(', ')}.`);
    }
    return requested;
  }
  return readSavedEffect(configFile, { effects, onWarning }) ?? projectEffect;
}

/**
 * Prepara el encabezado y registra los atajos en el lector del proyecto sin iniciar la terminal.
 * El llamador conserva el ciclo de vida del teclado y llama pin() y unpin() en try/finally.
 */
export function createLauncher({ keyboard, projectEffect = 'brillo', requested, onWarning, ...options }) {
  const effect = requested ? resolveEffect({ requested, effects: options.effects }) : undefined;
  const header = createPinnedHeader({ ...options, projectEffect, effect, onWarning });
  keyboard.setInterceptor?.(header.handlePickerKey);
  for (const { keys, action } of header.shortcuts) keyboard.addShortcuts(keys, action);
  return header;
}

/**
 * Crea el encabezado fijo. No toca el teclado: quien llama registra `header.shortcuts` en su única sesión de
 * teclado (`keyboard.mjs`) y llama a `pin()` al arrancar y a `unpin()` al terminar o en el corte.
 */
export function createPinnedHeader({
  name,
  shortName,
  version,
  description,
  effect,
  projectEffect = 'brillo',
  onWarning = () => {},
  configFile,
  theme = DEFAULT_THEME,
  automatic,
  effects = LAUNCHER_EFFECTS,
  stream = process.stdout,
  env = process.env,
  now = () => Date.now(),
  // Reemplaza a Math.random en los efectos con partículas: con createSeededRandom los cuadros se repiten (test de paridad).
  random = Math.random,
}) {
  const paint = (rgb, text, { bold = false } = {}) => `${bold ? `${ESCAPE}1m` : ''}${foreground(rgb)}${text}${RESET}`;
  const muted = (text) => paint(theme.muted, text);
  const accent = (text) => paint(theme.accent, text, { bold: true });
  const chip = (key) => `${ESCAPE}48;2;${CHIP_BACKGROUND.join(';')}m${ESCAPE}1m${foreground(theme.highlight)} ${key} ${RESET}`;

  const saved = preferences(configFile, onWarning);
  if (saved.effect !== undefined && !effects.includes(saved.effect)) onWarning(`Efecto no disponible en ${configFile}: ${saved.effect}`);
  const initialEffect = effect ?? (effects.includes(saved.effect) ? saved.effect : projectEffect);
  const palette = PALETTE_NAMES.includes(saved.palette) ? PALETTE_NAMES.indexOf(saved.palette) : INITIAL_PALETTE;
  const state = {
    automatic: automatic ?? (saved.mode === 'auto'), paused: false, remaining: ROTATION_MS, metadata: [], palette, nextRotation: 0, previous: [],
    effectName: initialEffect, pinned: false, animation: null, settled: null, rows: 0, size: null, loadedSize: null, startedAt: 0, timer: null, notice: null,
    wanted: false, lastRelayoutAt: -Infinity, resizeTimer: null, transcript: [], partialLine: '', liveLines: [], liveRows: 0,
    alternate: false, printedLines: 0, linesBeforeAlternate: 0,
  };

  /** La leyenda cambia sin mover las filas reservadas al texto ni a la pregunta. */
  function controls(columns) {
    const remaining = state.paused ? state.remaining : state.nextRotation - now();
    const seconds = Math.max(1, Math.ceil(remaining / 1000));
    const mode = state.automatic ? `auto ${seconds}s` : 'manual';
    const motion = state.paused ? 'reanudar' : 'pausar';
    const primary = [['F2', state.effectName], ['F3', mode], ['F4', PALETTE_NAMES[state.palette]], ['F5', motion]];
    const pairs = [...primary, ...HEADER_KEYS];
    const side = columns >= SIDE_THRESHOLD;
    const groups = side ? [[0, 2], [4, 6], [5, 7], [1, 3]]
      : columns >= FOUR_COLUMNS ? [[0, 1, 2, 3], [4, 5, 6, 7]]
      : columns >= TWO_COLUMNS ? [[0, 1], [2, 3], [4, 5], [6, 7]] : pairs.map((_, index) => [index]);
    const available = side ? SIDE_WIDTH - 2 : columns;
    const widths = groups[0].length === 4 ? [20, 18, 21, 18] : groups[0].map(() => 21);
    const gap = Math.max(1, Math.floor((available - widths.reduce((sum, width) => sum + width, 0)) / Math.max(1, widths.length - 1)));
    return groups.map((group) => group.map((index, position) => {
      const [key, action] = pairs[index];
      const label = index === 1 ? accent(action) : muted(action);
      const cell = chip(headerLabel(key)) + ' ' + label;
      return cell + ' '.repeat(Math.max(0, widths[position] - visibleWidth(cell)));
    }).join(' '.repeat(gap)).trimEnd());
  }

  /** Partir por palabras y, para tokens largos, por puntos de código antes del borde. */
  function metadata(columns) {
    const prefix = `v${version} · `;
    const width = columns - visibleWidth(prefix);
    if (width < 1 || columns < MINIMUM_CONTROL_COLUMNS) return [];
    const lines = [];
    let rest = [...description.trim().replace(/\s+/gu, ' ')];
    do {
      const space = rest.length > width ? rest.slice(0, width + 1).lastIndexOf(' ') : -1;
      const part = rest.splice(0, space > 0 ? space : width).join('');
      if (rest[0] === ' ') rest.shift();
      const indent = lines.length ? ' '.repeat(visibleWidth(prefix)) : `${accent(`v${version}`)} ${muted('·')} `;
      lines.push(indent + muted(part));
    } while (rest.length);
    return lines;
  }

  function headerLines(frame) {
    const columns = stream.columns ?? MAXIMUM_META_COLUMNS;
    const active = state.notice && now() < state.notice.until;
    const notice = active ? [state.notice.text, state.notice.short].find((line) => visibleWidth(line) <= columns) ?? '' : '';
    const legend = controls(columns);
    const lines = [...frame];
    if (columns >= SIDE_THRESHOLD) {
      for (const [row, text] of legend.entries()) {
        const left = lines[row] ?? '';
        lines[row] = left + ' '.repeat(Math.max(0, state.legendColumn - visibleWidth(left))) + text;
      }
    } else lines.push('', ...legend);
    return ['', ...lines, notice, '', ...state.metadata, ''].map((line) => line.replace(/ +$/, ''));
  }

  // Sobrescribir primero evita un destello incluso si la terminal ignora DEC 2026.
  function paintRow(index, line) {
    const tail = visibleWidth(line) < (stream.columns ?? MAXIMUM_META_COLUMNS) ? `${ESCAPE}K` : '';
    return `${SEQUENCES.moveTo(index + 1)}${line}${tail}`;
  }

  function draw(frame, prefix = '', setup = '') {
    const lines = headerLines(frame);
    let body = '';
    for (const [index, line] of lines.entries()) {
      if (state.previous[index] === line) continue;
      body += paintRow(index, line);
    }
    if (!body) return;
    state.previous = lines;
    stream.write(`${prefix}${SEQUENCES.beginSynchronizedUpdate}${setup}${SEQUENCES.saveCursor}${body}${SEQUENCES.restoreCursor}${SEQUENCES.endSynchronizedUpdate}`);
  }

  /**
   * Carga el efecto en el tamaño pedido, o en el más grande que entre a lo ancho. false si el nombre no entra ni en
   * tamaño 1. Cambiar de efecto conserva el tamaño; solo `relayout`, con la pantalla limpia, lo vuelve a elegir.
   */
  function load(effectName, requestedSize = state.size ?? LARGEST_SIZE) {
    const area = stream.columns >= SIDE_THRESHOLD ? { columns: stream.columns - SIDE_WIDTH, rows: stream.rows } : stream;
    const canvas = headerCanvas(name, effectName, area, requestedSize)
      ?? (shortName && headerCanvas(shortName, effectName, area, requestedSize));
    if (!canvas) return false;
    state.metadata = metadata(stream.columns ?? MAXIMUM_META_COLUMNS);
    if (!state.metadata.length) return false;
    // El borde del nombre permanece fijo aunque un cuadro del efecto tenga espacios vacíos.
    state.legendColumn = Math.max(canvas.cellColumns, canvas.marginColumns + canvas.pixelWidth + SIDE_GAP);
    state.loadedSize = canvas.size;
    if (state.pinned) state.size = canvas.size;
    // Otro tamaño del mismo efecto sigue en su momento (un redibujo por cambio de tamaño no reinicia la aparición);
    // otro efecto arranca de cero.
    if (effectName !== state.effectName || !state.animation) state.startedAt = now();
    state.effectName = effectName;
    const activeTheme = paletteTheme(PALETTE_NAMES[state.palette], theme);
    state.settled = createAnimation('quieto', canvas, activeTheme, { random });
    // Durante el arrastre no se debe iniciar ttfx por cada ancho intermedio.
    state.animation = state.resizing ? state.settled : createAnimation(effectName, canvas, activeTheme, { random });
    state.rows = headerLines(Array(canvas.cellRows).fill('')).length;
    return true;
  }

  function setScrollRegion() {
    stream.write(`${SEQUENCES.saveCursor}${SEQUENCES.scrollRegion(state.rows + 1, stream.rows)}${SEQUENCES.restoreCursor}`);
  }

  /** Un solo reloj para animar y rotar. Los cambios automáticos nunca escriben en disco. */
  function tick() {
    if (!state.pinned || state.paused) return;
    if (state.automatic && now() >= state.nextRotation) changeVariant(1, true, true);
    else draw(state.animation.frame(now() - state.startedAt));
  }

  function togglePause() {
    if (!state.pinned) return;
    state.paused = !state.paused;
    state.notice = null;
    state.startedAt = now();
    if (state.paused) state.remaining = Math.max(0, state.nextRotation - now());
    else state.nextRotation = now() + state.remaining;
    draw(state.paused ? state.settled.frame(0) : state.animation.frame(0));
  }

  function toggleMode() {
    if (!state.pinned) return;
    state.paused = false;
    state.automatic = !state.automatic;
    state.nextRotation = now() + ROTATION_MS;
    rememberChoice('mode');
    draw(state.animation.frame(now() - state.startedAt));
  }

  function switchEffect(step) {
    changeVariant(step, false, false);
  }

  /** Solo las decisiones explícitas actualizan las preferencias. */
  function rememberChoice(kind) {
    const mode = state.automatic ? 'auto' : 'manual';
    const palette = PALETTE_NAMES[state.palette];
    const label = kind === 'effect' ? state.effectName : kind === 'palette' ? palette : mode;
    const title = `${paint(theme.highlight, NOTICE_MARK)} ${accent(label)}`;
    const until = now() + SWITCH_NOTICE_MS;
    try {
      const writable = configFile && env.GOLFO_LAUNCHER_READ_ONLY !== '1';
      if (writable) saveEffect(configFile, state.effectName, { palette, mode });
      const description = kind === 'effect' ? `· ${EFFECTS[state.effectName].description}` : '';
      const detail = description + (writable ? ' · guardado' : '');
      state.notice = { text: `${title} ${muted(detail)}`, short: title, until };
    } catch (writeError) {
      const warning = `⚠ no pude guardar la elección (${writeError.code ?? writeError.message})`;
      state.notice = { text: paint(WARNING_COLOR, warning), short: paint(WARNING_COLOR, '⚠ sin guardar'), until };
    }
  }

  function changeVariant(step, advancePalette, rotating, direction = 1) {
    if (!state.pinned) return;
    const index = effects.indexOf(state.effectName);
    const nextName = effects[(index + step + effects.length) % effects.length];
    const previousRows = state.rows;
    const previousPalette = state.palette;
    if (advancePalette) state.palette = (previousPalette + direction + PALETTE_NAMES.length) % PALETTE_NAMES.length;
    if (!load(nextName)) {
      state.palette = previousPalette;
      return;
    }
    state.nextRotation = now() + ROTATION_MS;
    state.paused = false;
    state.automatic = rotating;
    state.notice = null;
    if (!rotating) rememberChoice(advancePalette ? 'palette' : 'effect');
    if (state.rows !== previousRows) setScrollRegion();
    draw(state.animation.frame(now() - state.startedAt));
  }

  // ── Lo que se ve debajo: líneas fijas y el bloque vivo ─────────────────────────────────────────────────────
  const eraseLive = () => (state.liveRows > 1 ? `\r${ESCAPE}${state.liveRows - 1}A${ESCAPE}0J` : `\r${ESCAPE}0J`);

  let picker = null;

  function restorePicker() {
    const { original } = picker;
    picker = null;
    state.palette = original.palette;
    state.effectName = original.effect;
    state.automatic = original.automatic;
    state.paused = original.paused;
    state.remaining = original.remaining;
    state.nextRotation = now() + original.remaining;
  }

  function openPicker(palette) {
    if (!state.pinned || picker) return;
    const choices = palette ? PALETTE_NAMES : effects;
    const selected = palette ? choices[state.palette] : state.effectName;
    picker = {
      menu: createPicker(palette ? 'Paletas' : 'Efectos', choices, selected), palette,
      original: { palette: state.palette, effect: state.effectName, automatic: state.automatic, paused: state.paused,
        remaining: state.paused ? state.remaining : Math.max(0, state.nextRotation - now()) },
    };
    state.automatic = state.paused = false;
    state.notice = null;
    draw(state.animation.frame(now() - state.startedAt));
    writeLive('');
  }

  /** Intercepta solo mientras la lista está abierta. Confirmar es la única operación que guarda el efecto. */
  function handlePickerKey(sequence) {
    if (!picker) return false;
    const { menu, palette } = picker;
    const action = menu.input(sequence);
    if (action === 'ignore') return true;
    if (action === 'preview' && menu.selected) {
      if (palette) state.palette = PALETTE_NAMES.indexOf(menu.selected);
      load(palette ? state.effectName : menu.selected);
    } else if (action === 'cancel') {
      restorePicker();
      state.startedAt = now();
      load(state.effectName);
    } else if (action === 'confirm') {
      picker = null;
      rememberChoice(palette ? 'palette' : 'effect');
    }
    draw(state.paused ? state.settled.frame(0) : state.animation.frame(now() - state.startedAt));
    if (picker) writeLive('');
    else relayout(false);
    return true;
  }

  function overlay() {
    if (!picker || !state.pinned) return '';
    const box = modal(picker.menu, stream.columns ?? MAXIMUM_META_COLUMNS, stream.rows, state.rows,
      { chip, muted, accent, visibleWidth, moveTo: SEQUENCES.moveTo });
    return SEQUENCES.saveCursor + box + SEQUENCES.restoreCursor;
  }

  function drawLive(lines = state.liveLines) {
    state.liveRows = lines.length ? physicalRows(lines, stream.columns) : 0;
    return lines.join('\n');
  }

  function remember(text) {
    const pieces = `${state.partialLine}${text}`.split('\n');
    state.partialLine = pieces.pop();
    state.transcript.push(...pieces);
    state.printedLines += pieces.length;
    if (state.transcript.length > TRANSCRIPT_MAXIMUM_LINES) state.transcript.splice(0, state.transcript.length - TRANSCRIPT_MAXIMUM_LINES);
  }

  function writeLive(text) {
    if (!state.alternate && (!stream.isTTY || env.NO_COLOR || env.TERM === 'dumb')) {
      if (text) stream.write(text);
      return;
    }
    const body = `${eraseLive()}${text}${drawLive()}${overlay()}`;
    stream.write(state.alternate ? `${SEQUENCES.beginSynchronizedUpdate}${body}${SEQUENCES.endSynchronizedUpdate}` : body);
  }

  /**
   * Deja texto fijo debajo del encabezado (líneas completas, terminadas en `\n`) y vuelve a dibujar el bloque vivo
   * debajo. Es lo que se reescribe si la ventana cambia de tamaño.
   */
  function print(text) {
    remember(text);
    writeLive(text);
  }

  /** Reemplaza el bloque que se redibuja en su lugar (un spinner, una pregunta); `live([])` lo borra. */
  function live(lines, render) {
    state.renderLive = render;
    state.liveLines = [...lines];
    writeLive('');
  }

  /** Las últimas líneas fijas que entran en `availableRows` filas, para reescribirlas en una pantalla limpia. */
  function transcriptTail(availableRows) {
    const tail = [];
    let usedRows = state.partialLine ? physicalRows([state.partialLine], stream.columns) : 0;
    for (let index = state.transcript.length - 1; index >= 0; index -= 1) {
      const lineRows = physicalRows([state.transcript[index]], stream.columns);
      if (usedRows + lineRows > availableRows) break;
      usedRows += lineRows;
      tail.unshift(state.transcript[index]);
    }
    return tail;
  }

  /** El tamaño más grande que entra a lo ancho y deja MINIMUM_SCROLL_ROWS filas libres; false si ninguno. */
  function loadLargestFitting() {
    for (let size = LARGEST_SIZE; size >= 1; size -= 1) {
      if (!load(state.effectName, size)) return false;
      if ((stream.rows ?? 0) - state.rows >= MINIMUM_SCROLL_ROWS) {
        state.size = state.loadedSize;
        return true;
      }
      if (state.loadedSize < size) size = state.loadedSize;
    }
    return false;
  }

  /**
   * Con la ventana ya quieta: limpia la pantalla, vuelve a medir el encabezado y reescribe debajo las últimas líneas
   * fijas y el bloque vivo. Si el encabezado ya no entra, se suelta y queda solo lo de debajo.
   */
  function startAnimation() {
    state.pinned = true;
    clearInterval(state.timer);
    state.nextRotation = now() + ROTATION_MS;
    state.timer = setInterval(tick, FRAME_MS);
  }

  function pauseAnimation() {
    state.pinned = false;
    clearInterval(state.timer);
    state.notice = null;
  }

  /**
   * Con la ventana ya quieta: limpia la pantalla, vuelve a medir el encabezado y reescribe debajo las últimas líneas
   * fijas y el bloque vivo. Si el encabezado no entra, queda en pausa (solo lo de debajo, sin región de scroll) y
   * vuelve en el próximo cambio de tamaño que le deje lugar.
   */
  function enterAlternateScreen() {
    if (state.alternate) return '';
    state.alternate = true;
    state.linesBeforeAlternate = state.printedLines;
    return SEQUENCES.enterAlternateScreen;
  }

  /**
   * Vuelve a la pantalla normal y deja ahí lo que se escribió mientras estaba la alternativa: el encabezado quieto,
   * las líneas fijas y la línea a medias, para que el historial de la terminal conserve la corrida.
   */
  function leaveAlternateScreen() {
    if (!state.alternate) return '';
    state.alternate = false;
    const pending = Math.min(state.printedLines - state.linesBeforeAlternate, state.transcript.length);
    // El encabezado va solo si entra a lo ancho de la ventana de ahora: si no, solo las líneas.
    const header = load(state.effectName) ? headerLines(state.settled.frame(0)) : [];
    const lines = [...header, ...state.transcript.slice(state.transcript.length - pending)];
    return `${SEQUENCES.leaveAlternateScreen}${lines.map((line) => `${line}\n`).join('')}${state.partialLine}`;
  }

  /**
   * Redibuja todo en una sola escritura: el encabezado al tamaño más grande que entra, debajo las últimas líneas
   * fijas y el bloque vivo. No borra la pantalla entera (en Windows, `ESC[2J` pasa por ConPTY y se ve en blanco en
   * medio del arrastre): las filas del encabezado se sobrescriben y al final se borra lo que sobra. Si el
   * encabezado no entra, queda en pausa (solo lo de debajo, sin región de scroll) y vuelve en el próximo cambio de
   * tamaño que le deje lugar.
   */
  function relayout(measure = true) {
    state.lastRelayoutAt = now();
    state.previous = [];
    const fits = measure ? loadLargestFitting() : state.pinned;
    // Si el encabezado nunca apareció y sigue sin entrar, la pantalla normal queda como está: el script escribe ahí
    // sin redibujo, y `unpin()` no tiene nada que devolver (ni el cursor).
    if (!fits && !state.alternate) return;
    if (fits && !state.pinned) startAnimation();
    if (!fits && picker) restorePicker();
    if (!fits && state.pinned) pauseAnimation();
    const row = (line) => `${SEQUENCES.clearLine}${line}`;
    let output = `${SEQUENCES.beginSynchronizedUpdate}${fits ? enterAlternateScreen() : ''}`;
    output += `${SEQUENCES.resetScrollRegion}${SEQUENCES.hideCursor}${SEQUENCES.home}`;
    if (fits) {
      state.previous = headerLines(state.paused ? state.settled.frame(0) : state.animation.frame(now() - state.startedAt));
      output += state.previous.map((line, index) => paintRow(index, line)).join('');
      output += `${SEQUENCES.scrollRegion(state.rows + 1, stream.rows)}${SEQUENCES.moveTo(state.rows + 1)}`;
    }
    if (state.renderLive) state.liveLines = state.renderLive();
    const visible = state.liveLines;
    const liveRows = visible.length ? physicalRows(visible, stream.columns) : 0;
    const tail = transcriptTail(Math.max(0, (stream.rows ?? 0) - (fits ? state.rows : 0) - liveRows - 1));
    output += tail.map((line) => `${row(line)}\n`).join('') + row(state.partialLine);
    const live = visible.length ? `${SEQUENCES.clearLine}${drawLive().split('\n').join(`\n${SEQUENCES.clearLine}`)}` : drawLive();
    stream.write(`${output}${live}${SEQUENCES.eraseBelow}${overlay()}${SEQUENCES.endSynchronizedUpdate}`);
  }

  function onResize() {
    if (!state.wanted) return;
    // La terminal ya reacomodó lo dibujado al nuevo ancho (parte o une filas): se reemplaza enseguida, sin esperar a
    // que termine el arrastre, y una vez más al final.
    state.resizing = true;
    if (now() - state.lastRelayoutAt >= RESIZE_REDRAW_MS) relayout();
    else if (!state.pendingResize) {
      state.pendingResize = setTimeout(() => {
        state.pendingResize = null;
        if (state.wanted) relayout();
      }, RESIZE_REDRAW_MS);
    }
    clearTimeout(state.resizeTimer);
    state.resizeTimer = setTimeout(() => {
      state.resizing = false;
      if (state.wanted) relayout();
    }, RESIZE_SETTLE_MS);
  }

  /**
   * Limpia la pantalla, fija el encabezado y empieza a animarlo. Devuelve false (sin tocar la terminal) si la
   * terminal no lo admite (`canPinHeader`) o si ahora no hay lugar: un nombre que no entra o menos de
   * MINIMUM_SCROLL_ROWS filas libres debajo. Sin lugar sigue atento al tamaño de la ventana y aparece solo cuando
   * entra; hasta `unpin()`.
   */
  function pin() {
    if (state.pinned) return true;
    if (!canPinHeader(stream, env)) return false;
    if (!state.wanted) {
      state.wanted = true;
      stream.on?.('resize', onResize);
    }
    if (!loadLargestFitting()) return false;
    state.previous = [];
    state.size = state.loadedSize;
    const setup = `${SEQUENCES.hideCursor}${SEQUENCES.scrollRegion(state.rows + 1, stream.rows)}${SEQUENCES.moveTo(state.rows + 1)}`;
    startAnimation();
    draw(state.animation.frame(0), enterAlternateScreen(), setup);
    return true;
  }

  /**
   * Suelta el encabezado para siempre: deja el degradé quieto, devuelve el scroll normal y el cursor, y deja de mirar
   * el tamaño de la ventana. Se puede llamar varias veces.
   */
  function unpin({ redraw = true } = {}) {
    if (picker) restorePicker();
    const wasPinned = state.pinned;
    state.wanted = false;
    stream.off?.('resize', onResize);
    clearTimeout(state.resizeTimer);
    clearTimeout(state.pendingResize);
    state.pendingResize = null;
    state.resizing = false;
    if (wasPinned) {
      pauseAnimation();
      if (redraw && !state.alternate) draw(state.settled.frame(0));
    }
    if (!wasPinned && !state.alternate) return;
    const reset = `${SEQUENCES.saveCursor}${SEQUENCES.resetScrollRegion}${SEQUENCES.restoreCursor}`;
    stream.write(`${state.alternate ? SEQUENCES.resetScrollRegion : reset}${leaveAlternateScreen()}${SEQUENCES.showCursor}`);
  }

  // El lector de prompts puede compartir la superficie sin importar este módulo.
  handlePickerKey.surface = { live, print };
  return {
    pin,
    unpin,
    switchEffect,
    handlePickerKey,
    tick,
    print,
    live,
    /** Escribe tal cual, sin guardarlo: no se reescribe después de un cambio de tamaño. */
    write: (text) => stream.write(text),
    get pinned() {
      return state.pinned;
    },
    get effectName() {
      return state.effectName;
    },
    get rows() {
      return state.rows;
    },
    /** Para registrar en la sesión de teclado: `keyboard.addShortcuts(keys, action)` por cada par. */
    shortcuts: [
      { keys: F5_KEYS, action: togglePause },
      { keys: F3_KEYS, action: toggleMode },
      { keys: CTRL_F2_KEYS, action: () => openPicker(false) },
      { keys: CTRL_F4_KEYS, action: () => openPicker(true) },
      { keys: SHIFT_F4_KEYS, action: () => changeVariant(0, true, false, -1) },
      { keys: F4_KEYS, action: () => changeVariant(0, true, false) },
      { keys: F2_KEYS, action: () => switchEffect(1) },
      { keys: SHIFT_F2_KEYS, action: () => switchEffect(-1) },
    ],
  };
}
