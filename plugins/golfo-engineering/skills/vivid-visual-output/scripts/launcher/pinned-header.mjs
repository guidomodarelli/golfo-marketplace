/**
 * Encabezado fijo: el lanzador queda arriba, animado durante toda la corrida, y el resto de la salida hace scroll
 * debajo (región de scroll `ESC [ top ; bottom r`). Ctrl+E abre efectos, Ctrl+P paletas y Ctrl+F fuentes; la elección
 * queda en la configuración del usuario y la próxima corrida arranca con ella.
 *
 * El encabezado también es dueño de lo que se ve debajo: `print(text)` deja líneas fijas y `live(lines)` el bloque
 * que se redibuja (un spinner, una pregunta). Así, cuando la ventana cambia de tamaño, espera a que deje de cambiar,
 * limpia la pantalla, se vuelve a medir (también más grande) y reescribe las últimas líneas y el bloque vivo, en vez
 * de dejar los restos que la terminal reacomoda al partir o unir filas.
 *
 * El lector pertenece a la sesión. El encabezado solo consume teclas mientras hay un selector abierto.
 */

import { BACKGROUND_QUERY, reportedBackground, terminalBackground } from './header-colors.mjs';
import { CUSTOM_PALETTE, PALETTE_NAMES, PaletteEditor, paletteTheme, resolvePalette } from './header-palette.mjs';
import { isContinuousIntegration } from './terminal-env.mjs';
import { DEFAULT_FONT, HEADER_FONTS, headerCanvas, LARGEST_SIZE } from './header-canvas.mjs';
import { ChoiceNotice, FixedHeader, HeaderControls, HeaderMetadata, launcherUI, SaveWarning } from './launcher-ui.mjs';
import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';
import { DEFAULT_THEME, EFFECTS, ESCAPE, FRAME_MS, LAUNCHER_EFFECTS, createAnimation, physicalRows, visibleWidth } from './effects.mjs';
import { createPicker, HEADER_CONTROLS, HEADER_KEYS, modal } from './picker.mjs';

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
  if (!stream.isTTY || env.NO_COLOR || env.TERM === 'dumb' || isContinuousIntegration(env)) return false;
  const { CI: _inactiveCI, ...terminalEnv } = env;
  return (stream.getColorDepth?.(terminalEnv) ?? 1) >= REQUIRED_COLOR_DEPTH;
}
/** Solo rota mientras el encabezado está visible. El primer tema siempre es el del proyecto. */
export const ROTATION_MS = 12000;
const MINIMUM_CONTROL_COLUMNS = 28;
const SIDE_THRESHOLD = HEADER_CONTROLS.sideColumns;
const SIDE_WIDTH = 56;
const SIDE_GAP = 2;
/** Ancho de la línea de meta cuando el stream no informa columnas. */
const MAXIMUM_META_COLUMNS = 120;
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
 * Archivo de configuración del usuario para el efecto elegido con Ctrl+E: `%APPDATA%` en Windows,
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
export function readPreferences(configFile, onWarning = () => {}) {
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
  const { effect } = readPreferences(configFile, onWarning);
  if (effects.includes(effect)) return effect;
  if (effect !== undefined) onWarning(`${configFile} guarda un efecto que no existe («${effect}»).`);
  return null;
}

/** Guarda el efecto y lo demás que se eligió con él. */
export function saveEffect(configFile, effectName, settings = {}) {
  savePreferences(configFile, { ...settings, effect: effectName });
}

/**
 * Cambia solo `settings` y conserva lo demás. Escritura atómica (temporal + rename): una corrida cortada no deja un JSON
 * roto.
 */
export function savePreferences(configFile, settings) {
  mkdirSync(dirname(configFile), { recursive: true });
  const temporaryFile = `${configFile}.${process.pid}.tmp`;
  writeFileSync(temporaryFile, `${JSON.stringify({ ...readPreferences(configFile), ...settings }, null, 2)}\n`, { mode: 0o600 });
  renameSync(temporaryFile, configFile);
}

/**
 * Elige el efecto de la corrida: el del flag (`--launcher-effect`), si no el que guardó el usuario con Ctrl+E, y si no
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
  const effect = requested ? resolveEffect({ requested, effects: options.effects }) : options.effect;
  const header = createPinnedHeader({ ...options, projectEffect, effect, onWarning });
  keyboard.setInterceptor?.(header.handlePickerKey);
  keyboard.setStartHandler?.(header.queryBackground);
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
  minimumScrollRows = MINIMUM_SCROLL_ROWS,
  version,
  description,
  effect,
  projectEffect = 'brillo',
  font,
  palette,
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
  let background = terminalBackground(env);
  let ui = null;
  /** Los textos y las teclas del encabezado usan la misma paleta que el nombre. */
  function applyPalette({ palette: name, custom }) {
    const activeTheme = paletteTheme(name, custom, theme, background);
    ui = launcherUI(activeTheme, { measure: visibleWidth });
    return activeTheme;
  }
  const saved = readPreferences(configFile, onWarning);
  if (saved.effect !== undefined && !effects.includes(saved.effect)) onWarning(`Efecto no disponible en ${configFile}: ${saved.effect}`);
  const requested = effect ?? (effects.includes(saved.effect) ? saved.effect : projectEffect);
  const initialEffect = effects.includes(requested) ? requested : effects.includes(projectEffect) ? projectEffect : effects[0];
  if (initialEffect !== requested) onWarning('Efecto no disponible. Se usa ' + initialEffect + '.');
  const colors = resolvePalette(palette, saved, onWarning);
  const initialFont = font ?? saved.font ?? DEFAULT_FONT;
  if (!HEADER_FONTS.includes(initialFont)) onWarning('Fuente no disponible. Se usa la original.');
  const state = {
    font: HEADER_FONTS.includes(initialFont) ? initialFont : DEFAULT_FONT,
    automatic: automatic ?? (saved.mode === 'auto'), paused: false, remaining: ROTATION_MS, metadata: [], ...colors, nextRotation: 0, previous: [],
    effectName: initialEffect, pinned: false, animation: null, settled: null, rows: 0, size: null, loadedSize: null, startedAt: 0, timer: null, notice: null,
    wanted: false, lastRelayoutAt: -Infinity, resizeTimer: null, transcript: [], partialLine: '', liveLines: [], liveRows: 0,
    reservedFreeRows: 0, alternate: false, printedLines: 0, linesBeforeAlternate: 0,
  };
  applyPalette(state);

  function metadata(columns) {
    if (columns < MINIMUM_CONTROL_COLUMNS || !description) return [];
    return ui.render(HeaderMetadata(version, description), columns);
  }

  function headerLines(frame) {
    const columns = stream.columns ?? MAXIMUM_META_COLUMNS;
    const detailed = columns >= HEADER_CONTROLS.detailColumns && columns < SIDE_THRESHOLD;
    const mode = state.automatic ? 'auto' : 'manual';
    const controls = HeaderControls(HEADER_KEYS, [state.effectName, state.palette, state.font],
      { mode: detailed ? mode : null, vertical: columns < HEADER_CONTROLS.horizontalColumns, gap: 3 });
    const notice = state.notice && now() < state.notice.until ? state.notice.component : null;
    const header = FixedHeader(frame, controls, state.metadata, {
      notice, side: columns >= SIDE_THRESHOLD ? state.legendColumn : null, gap: 1, margin: { top: 1, bottom: 1 },
    });
    return ui.render(header, columns);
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
    const canvas = headerCanvas(name, effectName, area, requestedSize, state.font)
      ?? (shortName && headerCanvas(shortName, effectName, area, requestedSize, state.font));
    if (!canvas) return false;
    // Antes que los textos: la descripción lleva los colores de la paleta.
    const activeTheme = applyPalette(state);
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
    state.settled = createAnimation('quieto', canvas, activeTheme, { random });
    // Durante el arrastre no se debe iniciar ttfx por cada ancho intermedio.
    state.animation = state.resizing ? state.settled : createAnimation(effectName, canvas, activeTheme, { random });
    state.rows = headerLines(Array(canvas.cellRows).fill('')).length;
    return true;
  }

  /**
   * Le pregunta a la terminal su color de fondo. Llamarlo con el teclado en modo crudo: la respuesta llega a
   * `handlePickerKey`. Con `VIVID_BACKGROUND` no hace falta.
   */
  function queryBackground() {
    if (state.pinned && !env.VIVID_BACKGROUND) stream.write(BACKGROUND_QUERY);
  }

  function changeBackground(reported) {
    if (reported === background) return;
    background = reported;
    if (state.pinned && load(state.effectName)) relayout(false);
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
    const palette = state.palette;
    const label = { effect: state.effectName, palette, font: state.font, mode }[kind];
    const until = now() + SWITCH_NOTICE_MS;
    try {
      const writable = configFile && env.GOLFO_LAUNCHER_READ_ONLY !== '1';
      if (writable) saveEffect(configFile, state.effectName, {
        palette, font: state.font, mode, ...(state.custom && { customPalette: state.custom }),
      });
      const description = kind === 'effect' ? EFFECTS[state.effectName].description : '';
      state.notice = { component: ChoiceNotice(label, { description, saved: writable }), until };
    } catch (writeError) {
      state.notice = { component: SaveWarning(writeError.code ?? writeError.message), until };
    }
  }

  function changeVariant(step, advancePalette, rotating, direction = 1) {
    if (!state.pinned) return;
    const index = effects.indexOf(state.effectName);
    const nextName = effects[(index + step + effects.length) % effects.length];
    const previousRows = state.rows;
    const previousPalette = state.palette;
    if (advancePalette) {
      const position = PALETTE_NAMES.indexOf(previousPalette);
      state.palette = PALETTE_NAMES[(position + direction + PALETTE_NAMES.length) % PALETTE_NAMES.length];
    }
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
    state.font = original.font;
    state.palette = original.palette;
    state.custom = original.custom;
    state.effectName = original.effect;
    state.automatic = original.automatic;
    state.paused = original.paused;
    state.remaining = original.remaining;
    state.nextRotation = now() + original.remaining;
  }

  function openPicker({ kind, title }) {
    if (!state.pinned || picker) return;
    const editor = kind === 'palette' ? new PaletteEditor(theme, state.custom) : null;
    const choices = editor ? [...PALETTE_NAMES, CUSTOM_PALETTE] : kind === 'effect' ? effects : HEADER_FONTS;
    const selected = { effect: state.effectName, palette: state.palette, font: state.font }[kind];
    picker = {
      menu: createPicker(title, choices, selected, editor), kind,
      original: { palette: state.palette, custom: state.custom, font: state.font, effect: state.effectName, automatic: state.automatic, paused: state.paused,
        remaining: state.paused ? state.remaining : Math.max(0, state.nextRotation - now()) },
    };
    state.automatic = state.paused = false;
    state.notice = null;
    draw(state.animation.frame(now() - state.startedAt));
    writeLive('');
  }

  /** Intercepta solo mientras la lista está abierta. Solo Enter guarda la elección. */
  function handlePickerKey(sequence) {
    const reported = reportedBackground(sequence);
    if (reported) {
      changeBackground(reported);
      return true;
    }
    if (!picker) return false;
    const { menu, kind } = picker;
    const action = menu.input(sequence);
    if (action === 'ignore') return true;
    if (action === 'preview' && menu.selected) {
      if (kind === 'palette' && (menu.selected !== CUSTOM_PALETTE || menu.colors)) {
        state.palette = menu.selected;
        state.custom = menu.colors;
      }
      if (kind === 'font') state.font = menu.selected;
      load(kind === 'effect' ? menu.selected : state.effectName);
    } else if (action === 'cancel') {
      restorePicker();
      state.startedAt = now();
      load(state.effectName);
    } else if (action === 'confirm') {
      picker = null;
      rememberChoice(kind);
    }
    draw(state.paused ? state.settled.frame(0) : state.animation.frame(now() - state.startedAt));
    if (picker) writeLive('');
    else relayout(state.reservedFreeRows > 0);
    return true;
  }

  function overlay() {
    if (!picker || !state.pinned) return '';
    const box = modal(picker.menu, stream.columns ?? MAXIMUM_META_COLUMNS, stream.rows, state.rows,
      { chip: ui.key, muted: ui.muted, accent: ui.strong, visibleWidth, moveTo: SEQUENCES.moveTo });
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

  /**
   * Una pregunta que no entra pide `rows` filas libres: el encabezado se achica al tamaño más grande que las deja, o se
   * oculta entero. Con 0 las devuelve y vuelve a su tamaño.
   * @param {number} rows
   */
  function reserveFreeRows(rows) {
    if (rows === state.reservedFreeRows) return;
    state.reservedFreeRows = rows;
    if (state.wanted) relayout();
  }

  /** El tamaño más grande que entra a lo ancho y deja libres las filas mínimas y las reservadas; false si ninguno. */
  function loadLargestFitting() {
    const freeRows = Math.max(MINIMUM_SCROLL_ROWS, minimumScrollRows, state.reservedFreeRows);
    for (let size = LARGEST_SIZE; size >= 1; size -= 1) {
      if (!load(state.effectName, size)) return false;
      if ((stream.rows ?? 0) - state.rows >= freeRows) {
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
  handlePickerKey.surface = { live, print, reserveFreeRows, get rows() { return state.pinned ? state.rows : 0; } };
  return {
    pin,
    unpin,
    switchEffect,
    reserveFreeRows,
    handlePickerKey,
    queryBackground,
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
    get paletteName() {
      return state.palette;
    },
    get fontName() {
      return state.font;
    },
    get rows() {
      return state.rows;
    },
    /** Para registrar en la sesión de teclado: `keyboard.addShortcuts(keys, action)` por cada par. */
    shortcuts: HEADER_CONTROLS.actions.map(action => ({
      keys: [action.sequence], action: () => openPicker(action),
    })),
  };
}
