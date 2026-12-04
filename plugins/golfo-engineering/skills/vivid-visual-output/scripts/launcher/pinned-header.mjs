/**
 * Encabezado fijo: el lanzador queda arriba, animado durante toda la corrida, y el resto de la salida hace scroll
 * debajo (región de scroll `ESC [ top ; bottom r`). F2 pasa al efecto siguiente y Shift+F2 al anterior; la elección
 * queda en la configuración del usuario y la próxima corrida arranca con ella.
 *
 * Cuándo usarlo y qué no hacer: references/launcher.md («Encabezado fijo y F2»).
 */

import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';
import { DEFAULT_THEME, EFFECTS, ESCAPE, FRAME_MS, LARGEST_SIZE, LAUNCHER_EFFECTS, RESET, createAnimation, fittingCanvas, foreground } from './effects.mjs';
import { F2_KEYS, SHIFT_F2_KEYS } from './keyboard.mjs';

/** Filas que tienen que quedar libres para los pasos; si no, no se fija el encabezado. */
export const MINIMUM_SCROLL_ROWS = 8;
/** Cuánto se ve el aviso del efecto elegido en la línea de meta. */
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
const CHIP_BACKGROUND = [44, 62, 70];
const NOTICE_MARK = '✦';
/** Ancho de la línea de meta cuando el stream no informa columnas. */
const MAXIMUM_META_COLUMNS = 120;
const WARNING_COLOR = [240, 190, 90];

const SEQUENCES = {
  hideCursor: `${ESCAPE}?25l`,
  showCursor: `${ESCAPE}?25h`,
  clearScreen: `${ESCAPE}2J${ESCAPE}H`,
  clearLine: `${ESCAPE}2K`,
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

/** El efecto guardado, o null si no hay, no se puede leer o no es uno de `effects`. `onWarning` recibe el aviso. */
export function readSavedEffect(configFile, { effects = LAUNCHER_EFFECTS, onWarning = () => {} } = {}) {
  let text;
  try {
    text = readFileSync(configFile, 'utf8');
  } catch (readError) {
    if (readError.code !== 'ENOENT') onWarning(`No pude leer ${configFile} (${readError.code ?? readError.message}); uso el efecto del proyecto.`);
    return null;
  }
  try {
    const saved = JSON.parse(text).effect;
    if (effects.includes(saved)) return saved;
    onWarning(`${configFile} guarda un efecto que no existe («${saved}»); uso el efecto del proyecto.`);
  } catch (parseError) {
    onWarning(`${configFile} no es JSON válido (${parseError.message}); uso el efecto del proyecto.`);
  }
  return null;
}

/** Guarda el efecto con escritura atómica (temporal + rename): una corrida cortada no deja un JSON roto. */
export function saveEffect(configFile, effectName) {
  mkdirSync(dirname(configFile), { recursive: true });
  const temporaryFile = `${configFile}.${process.pid}.tmp`;
  writeFileSync(temporaryFile, `${JSON.stringify({ effect: effectName }, null, 2)}\n`, { mode: 0o600 });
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
 * Crea el encabezado fijo. No toca el teclado: quien llama registra `header.shortcuts` en su única sesión de
 * teclado (`keyboard.mjs`) y llama a `pin()` al arrancar y a `unpin()` al terminar o en el corte.
 */
export function createPinnedHeader({
  name,
  version,
  description,
  effect,
  configFile,
  theme = DEFAULT_THEME,
  effects = LAUNCHER_EFFECTS,
  stream = process.stdout,
  env = process.env,
  now = () => Date.now(),
}) {
  const paint = (rgb, text, { bold = false } = {}) => `${bold ? `${ESCAPE}1m` : ''}${foreground(rgb)}${text}${RESET}`;
  const muted = (text) => paint(theme.muted, text);
  const accent = (text) => paint(theme.accent, text, { bold: true });
  const chip = (key) => `${ESCAPE}48;2;${CHIP_BACKGROUND.join(';')}m${ESCAPE}1m${foreground(theme.highlight)} ${key} ${RESET}`;

  const state = { effectName: effect, pinned: false, animation: null, settled: null, rows: 0, size: null, loadedSize: null, startedAt: 0, timer: null, notice: null };

  /**
   * La línea de meta, en una sola fila física: con el aviso o el chip de F2 si entran, sin la descripción si hace
   * falta, y si ni así entra, solo la versión. Si ocupara más de una fila, la terminal la partiría y la fila de más
   * caería en la región de scroll, donde cada cuadro pisaría la pregunta o el paso de abajo.
   */
  function metaLine() {
    const notice = state.notice && now() < state.notice.until ? state.notice : null;
    const suffix = notice ?? { plain: ' F2  cambia el encabezado', text: `${chip('F2')} ${muted('cambia el encabezado')}` };
    const versionPart = { plain: `v${version}`, text: accent(`v${version}`) };
    const descriptionPart = { plain: ` · ${description}`, text: ` ${muted(`· ${description}`)}` };
    const suffixPart = { plain: `   ${suffix.plain}`, text: `   ${suffix.text}` };
    const candidates = [[versionPart, descriptionPart, suffixPart], [versionPart, suffixPart], [versionPart, descriptionPart], [versionPart]];
    const plainWidth = (parts) => parts.reduce((total, part) => total + [...part.plain].length, 0);
    const columns = stream.columns ?? MAXIMUM_META_COLUMNS;
    const fitting = candidates.find((parts) => plainWidth(parts) <= columns) ?? [versionPart];
    return fitting.map((part) => part.text).join('');
  }

  const headerLines = (frame) => ['', ...frame, metaLine(), ''];

  function draw(frame) {
    const body = headerLines(frame).map((line, index) => `${SEQUENCES.moveTo(index + 1)}${SEQUENCES.clearLine}${line}`).join('');
    stream.write(`${SEQUENCES.saveCursor}${body}${SEQUENCES.restoreCursor}`);
  }

  /**
   * Carga el efecto. false si el nombre no entra ni en tamaño 1. Una vez fijado, el tamaño nunca crece (al agrandar
   * la ventana): un encabezado más alto pisaría la pregunta o el paso que ya están dibujados debajo.
   */
  function load(effectName) {
    const requestedSize = state.size ?? LARGEST_SIZE;
    const canvas = fittingCanvas(name, effectName, { terminalColumns: stream.columns, uniformRows: true, requestedSize });
    if (!canvas) return false;
    state.loadedSize = canvas.size;
    if (state.pinned) state.size = canvas.size;
    state.effectName = effectName;
    state.animation = createAnimation(effectName, canvas, theme);
    state.settled = createAnimation('quieto', canvas, theme);
    state.startedAt = now();
    state.rows = headerLines(state.settled.frame(0)).length;
    return true;
  }

  function setScrollRegion() {
    stream.write(`${SEQUENCES.saveCursor}${SEQUENCES.scrollRegion(state.rows + 1, stream.rows)}${SEQUENCES.restoreCursor}`);
  }

  function switchEffect(step) {
    if (!state.pinned) return;
    const index = effects.indexOf(state.effectName);
    const nextName = effects[(index + step + effects.length) % effects.length];
    const previousRows = state.rows;
    if (!load(nextName)) return;
    try {
      if (configFile) saveEffect(configFile, nextName);
      const detail = `· ${EFFECTS[nextName].description} · guardado`;
      state.notice = { plain: `${NOTICE_MARK} ${nextName} ${detail}`, text: `${paint(theme.highlight, NOTICE_MARK)} ${accent(nextName)} ${muted(detail)}`, until: now() + SWITCH_NOTICE_MS };
    } catch (writeError) {
      const warning = `⚠ no pude guardar la elección (${writeError.code ?? writeError.message})`;
      state.notice = { plain: warning, text: paint(WARNING_COLOR, warning), until: now() + SWITCH_NOTICE_MS };
    }
    if (state.rows !== previousRows) setScrollRegion();
    draw(state.animation.frame(0));
  }

  function onResize() {
    if (!state.pinned) return;
    // Si ni el tamaño 1 entra, el lienzo cargado es el del ancho anterior: dibujarlo partiría sus filas sobre lo de
    // abajo, así que se suelta sin redibujar el encabezado.
    const fits = load(state.effectName);
    if (!fits || (stream.rows ?? 0) - state.rows < MINIMUM_SCROLL_ROWS) {
      unpin({ redraw: fits });
      return;
    }
    setScrollRegion();
  }

  /**
   * Limpia la pantalla, fija el encabezado y empieza a animarlo. Devuelve false (sin tocar la terminal) si la
   * terminal no lo admite (`canPinHeader`) o si no hay lugar: un nombre que no entra o menos de MINIMUM_SCROLL_ROWS
   * filas libres debajo.
   */
  function pin() {
    if (state.pinned) return true;
    if (!canPinHeader(stream, env)) return false;
    if (!load(state.effectName)) return false;
    if ((stream.rows ?? 0) - state.rows < MINIMUM_SCROLL_ROWS) return false;
    stream.write(`${SEQUENCES.clearScreen}${SEQUENCES.hideCursor}`);
    stream.write(`${SEQUENCES.scrollRegion(state.rows + 1, stream.rows)}${SEQUENCES.moveTo(state.rows + 1)}`);
    state.pinned = true;
    state.size = state.loadedSize;
    draw(state.animation.frame(0));
    state.timer = setInterval(() => draw(state.animation.frame(now() - state.startedAt)), FRAME_MS);
    stream.on?.('resize', onResize);
    return true;
  }

  /** Deja el degradé quieto, devuelve el scroll normal y el cursor. Se puede llamar varias veces. */
  function unpin({ redraw = true } = {}) {
    if (!state.pinned) return;
    state.pinned = false;
    clearInterval(state.timer);
    stream.off?.('resize', onResize);
    state.notice = null;
    if (redraw) draw(state.settled.frame(0));
    stream.write(`${SEQUENCES.saveCursor}${SEQUENCES.resetScrollRegion}${SEQUENCES.restoreCursor}${SEQUENCES.showCursor}`);
  }

  return {
    pin,
    unpin,
    switchEffect,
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
      { keys: F2_KEYS, action: () => switchEffect(1) },
      { keys: SHIFT_F2_KEYS, action: () => switchEffect(-1) },
    ],
    /** El par de la leyenda de cada pregunta mientras el encabezado está fijo. */
    legendHint: ['F2', 'encabezado'],
  };
}
