#!/usr/bin/env node
// Galería interactiva del lanzador: la persona recorre los efectos con Enter, vuelve a cualquiera desde el menú,
// marca favoritos y elige uno con «e». La elección se escribe en --output como JSON ({"effect": "..."}) para que
// el agente la deje como constante del proyecto. El wordmark se adapta al ancho de la terminal (hasta 120).
// Cuándo abrirla: references/launcher.md («Elegir el efecto: la galería»).
//
// Uso: node gallery.mjs --name <nombre> [--version <x.y.z>] [--description <texto>] [--theme <archivo>] [--output <archivo>]
// Teclas en la vista: Enter/→ siguiente · ← anterior · e elegir · f favorito · m menú · +/- tamaño · q salir
// Teclas en el menú:  ↑/↓ mover · Enter reproducir · e elegir · f favorito · v solo favoritos · Esc volver · q salir
// Exit codes: 0 eligió (o salió sin --output), 1 salió sin elegir con --output, 2 uso o terminal inválidos,
// 130 cortada con Ctrl+C.

import { Flag, Help } from './terminal-controls.mjs';
import { createTerminalUI, EmptyState, Feedback, Lines, Notice, Paragraph, Stack } from './terminal-ui.mjs';
import { exitAfterOutput, printPage } from './terminal-page.mjs';
import { launcherUI } from './launcher-ui.mjs';
import { EffectMenu, GallerySummary, Player } from './gallery-views.mjs';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';
import { parseArgs } from 'node:util';
import { EFFECTS, ESCAPE, FRAME_MS, LARGEST_SIZE, LAUNCHER_EFFECTS, RESET, canDrawWordmark, createAnimation, createTheme, fittingCanvas, headerWidth as clampHeaderWidth } from './effects.mjs';
import { createKeyboard } from './keyboard.mjs';

// Fuera de la carpeta de la skill, que puede estar instalada en una caché de solo lectura.
const FAVORITES_FILE = join(homedir(), '.cache', 'vivid-visual-output', 'launcher-favorites.json');
const plain = createTerminalUI();
const USAGE = Help('node gallery.mjs --name <nombre> [--version <x.y.z>] [--description <texto>] [--theme <archivo>] [--output <archivo>]', [
  [Flag('name'), 'nombre del script (letras, dígitos, - _ . y espacios)'],
  [Flag('version'), 'versión de la línea de meta (por defecto 1.0.0)'],
  [Flag('description'), 'qué hace el script (por defecto un texto de ejemplo)'],
  [Flag('theme'), 'JSON con los colores del proyecto (gradient, gradientFrom, gradientTo, highlight, accent, muted, ember). Sin gradient ni gradientFrom/gradientTo, el nombre va en arcoíris.'],
  [Flag('output'), 'archivo donde escribir la elección como JSON'],
  [Flag('help', { short: 'h' }), 'esta ayuda'],
], { indent: 2, intro: Paragraph('Muestra los efectos del lanzador animados sobre el nombre del script para elegir uno.', { margin: { top: 1 } }) });

/** Lee el tema del proyecto: un objeto con colores [r, g, b] (ember: tres colores; gradient: dos o más). */
function readTheme(themeFile) {
  if (!themeFile) return createTheme();
  let parsed;
  try {
    parsed = JSON.parse(readFileSync(themeFile, 'utf8'));
  } catch (readError) {
    throw new Error(`No pude leer el tema ${themeFile}: ${readError.message}`, { cause: readError });
  }
  const isRgb = (value) => Array.isArray(value) && value.length === 3 && value.every((channel) => Number.isInteger(channel) && channel >= 0 && channel <= 255);
  for (const [key, value] of Object.entries(parsed)) {
    const isRgbList = (minimum, maximum) => Array.isArray(value) && value.length >= minimum && value.length <= maximum && value.every(isRgb);
    const valid = key === 'ember' ? isRgbList(3, 3) : key === 'gradient' ? isRgbList(2, Infinity) : isRgb(value);
    if (!valid) {
      const expected = key === 'gradient' ? 'una lista de 2 o más [r, g, b]' : key === 'ember' ? 'una lista de 3 [r, g, b]' : '[r, g, b]';
      throw new Error(`El tema ${themeFile} tiene un color inválido en «${key}»: se espera ${expected} con enteros de 0 a 255.`);
    }
  }
  return createTheme(parsed);
}

async function parseOptions() {
  try {
    const { values } = parseArgs({
      options: {
        name: { type: 'string' },
        version: { type: 'string', default: '1.0.0' },
        description: { type: 'string', default: 'Qué hace el script, en una línea.' },
        theme: { type: 'string' },
        output: { type: 'string' },
        help: { type: 'boolean', short: 'h' },
      },
    });
    if (values.help) {
      printPage(USAGE, { name: 'gallery', version: values.version, description: 'Elegí el efecto del encabezado.', fixedHeader: true });
      return await exitAfterOutput(0);
    }
    if (!values.name) throw new Error('Falta --name: el nombre del script que va a mostrar el lanzador.');
    if (!canDrawWordmark(values.name)) throw new Error(`--name «${values.name}» tiene caracteres que la fuente no dibuja: usá letras, dígitos, - _ . y espacios.`);
    return { ...values, palette: readTheme(values.theme) };
  } catch (parseError) {
    process.stderr.write(plain.text(Stack([Feedback(parseError.message), USAGE], { gap: 1 })) + '\n');
    return exitAfterOutput(2);
  }
}
const options = await parseOptions();
const THEME = options.palette;
const ALTERNATE_SCREEN_ON = `${ESCAPE}?1049h`;
const ALTERNATE_SCREEN_OFF = `${ESCAPE}?1049l`;
const HIDE_CURSOR = `${ESCAPE}?25l`;
const SHOW_CURSOR = `${ESCAPE}?25h`;
const CLEAR_SCREEN = `${ESCAPE}2J${ESCAPE}H`;
const CLEAR_TO_END = `${ESCAPE}0J`;
const HOME = `${ESCAPE}H`;
const KEYS = { enter: '\r', escape: '\x1b', up: '\x1b[A', down: '\x1b[B', right: '\x1b[C', left: '\x1b[D', ctrlC: '\x03' };
const EFFECT_NAMES = LAUNCHER_EFFECTS;
const stream = process.stdout;
let keyboard = null; // la sesión de teclado; se crea al arrancar

// ── Presentación ────────────────────────────────────────────────────────────────────────────────────────────
const ui = launcherUI(THEME);
const columns = () => Math.max(1, (stream.columns || 80) - 2);

/** Ancho del encabezado: el de la terminal, con tope en 120 columnas. */
const headerWidth = () => clampHeaderWidth(stream.columns);

// ── Favoritos ───────────────────────────────────────────────────────────────────────────────────────────────
function loadFavorites() {
  if (!existsSync(FAVORITES_FILE)) return new Set();
  try {
    const saved = JSON.parse(readFileSync(FAVORITES_FILE, 'utf8'));
    return new Set((saved.favorites ?? []).filter((effectName) => EFFECTS[effectName]));
  } catch (readError) {
    const warning = Notice('No pude leer ' + FAVORITES_FILE + ' (' + readError.message + '), arranco sin favoritos.', { mark: '⚠' });
    process.stderr.write(plain.text(warning) + '\n');
    return new Set();
  }
}

function saveFavorites(favorites) {
  mkdirSync(dirname(FAVORITES_FILE), { recursive: true });
  writeFileSync(FAVORITES_FILE, `${JSON.stringify({ favorites: [...favorites] }, null, 2)}\n`);
}

// ── Estado de la galería ────────────────────────────────────────────────────────────────────────────────────
const state = {
  name: options.name,
  chosen: null,
  view: 'player', // 'player' | 'menu'
  effectIndex: 0,
  requestedSize: LARGEST_SIZE,
  favorites: loadFavorites(),
  menuCursor: 0,
  onlyFavorites: false,
  search: null,
  animation: null,
  canvas: null,
  usedSize: 1,
  startedAt: 0,
  timer: null,
};

const currentEffectName = () => EFFECT_NAMES[state.effectIndex];
const menuEntries = () => EFFECT_NAMES.filter((name) =>
  (!state.onlyFavorites || state.favorites.has(name)) && name.includes(state.search ?? ''));

function startEffect() {
  const canvas = fittingCanvas(state.name, currentEffectName(), { terminalColumns: stream.columns, requestedSize: state.requestedSize, uniformSize: true });
  state.canvas = canvas;
  state.usedSize = canvas?.size ?? 0;
  state.animation = canvas ? createAnimation(currentEffectName(), canvas, THEME) : null;
  state.startedAt = Date.now();
  stream.write(CLEAR_SCREEN);
}

function draw(component) {
  const lines = ui.render(component, columns());
  stream.write(HOME + lines.map(line => line + ESCAPE + 'K').join('\n') + CLEAR_TO_END);
}

function drawPlayer() {
  const effect = currentEffectName();
  const frame = state.animation ? Lines(state.animation.frame(Date.now() - state.startedAt))
    : EmptyState('«' + state.name + '» no entra en ' + stream.columns + ' columnas: agrandá la ventana.');
  draw(Player(frame, {
    effect, index: state.effectIndex, total: EFFECT_NAMES.length, favorite: state.favorites.has(effect),
    size: state.usedSize, requested: state.requestedSize, width: headerWidth(),
    version: options.version, description: options.description, margin: { top: 1 },
  }));
}

function drawMenu() {
  draw(EffectMenu(menuEntries(), state.menuCursor, {
    favorites: state.favorites, onlyFavorites: state.onlyFavorites, search: state.search,
    rows: (stream.rows || 24) - 1, margin: { top: 1 },
  }));
}

function render() {
  if (state.view === 'player') drawPlayer();
  else drawMenu();
}

// ── Acciones ────────────────────────────────────────────────────────────────────────────────────────────────
function toggleFavorite(effectName) {
  if (state.favorites.has(effectName)) state.favorites.delete(effectName);
  else state.favorites.add(effectName);
  saveFavorites(state.favorites);
}

function moveEffect(step) {
  state.effectIndex = (state.effectIndex + step + EFFECT_NAMES.length) % EFFECT_NAMES.length;
  startEffect();
}

function openMenu() {
  state.view = 'menu';
  state.search = null;
  const entries = menuEntries();
  state.menuCursor = Math.max(0, entries.indexOf(currentEffectName()));
  drawMenu();
}

/** Guarda la elección (si hay --output) y sale mostrando qué se eligió. */
function chooseEffect(effectName) {
  state.chosen = effectName;
  if (options.output) {
    mkdirSync(dirname(options.output), { recursive: true });
    writeFileSync(options.output, `${JSON.stringify({ effect: effectName }, null, 2)}\n`);
  }
  quit(0);
}

function handlePlayerKey(key) {
  if (key === 'e') chooseEffect(currentEffectName());
  else if (key === KEYS.enter || key === KEYS.right || key === ' ') moveEffect(1);
  else if (key === KEYS.left) moveEffect(-1);
  else if (key === 'f') toggleFavorite(currentEffectName());
  else if (key === 'm') openMenu();
  else if (key === '+' || key === '=') { state.requestedSize = Math.min(LARGEST_SIZE, state.usedSize + 1); startEffect(); }
  else if (key === '-') { state.requestedSize = Math.max(1, state.usedSize - 1); startEffect(); }
}

function handleMenuKey(key) {
  const entries = menuEntries();
  if (key === '/' && state.search === null) {
    state.search = '';
    state.menuCursor = 0;
  } else if (state.search !== null && (key === KEYS.escape || key === '\x7f' || key === '\b' || /^[a-z0-9-]$/i.test(key))) {
    if (key === KEYS.escape) state.search = null;
    else if (key === '\x7f' || key === '\b') state.search = state.search.slice(0, -1);
    else if (state.search.length < 32) state.search += key.toLowerCase();
    state.menuCursor = 0;
  } else if (key === KEYS.up && entries.length) state.menuCursor = (state.menuCursor - 1 + entries.length) % entries.length;
  else if (key === KEYS.down && entries.length) state.menuCursor = (state.menuCursor + 1) % entries.length;
  else if (key === 'e' && entries.length) { chooseEffect(entries[state.menuCursor]); return; }
  else if (key === 'f' && entries.length) toggleFavorite(entries[state.menuCursor]);
  else if (key === 'v') { state.onlyFavorites = !state.onlyFavorites; state.menuCursor = 0; }
  else if (key === KEYS.enter && entries.length) {
    state.effectIndex = EFFECT_NAMES.indexOf(entries[state.menuCursor]);
    state.view = 'player';
    startEffect();
    return;
  } else if (key === KEYS.escape) { state.view = 'player'; startEffect(); return; }
  state.menuCursor = Math.min(state.menuCursor, Math.max(0, menuEntries().length - 1));
  drawMenu();
}

// ── Terminal ────────────────────────────────────────────────────────────────────────────────────────────────
function restoreTerminal() {
  clearInterval(state.timer);
  keyboard?.stop();
  stream.write(`${RESET}${SHOW_CURSOR}${ALTERNATE_SCREEN_OFF}`);
}

function quit(exitCode = 0) {
  restoreTerminal();
  const summary = GallerySummary(state.chosen, options.output?.replace(homedir(), '~'), [...state.favorites],
    FAVORITES_FILE, { margin: { top: 1, bottom: 1 } });
  stream.write(ui.text(summary, stream.columns || 80) + '\n');
  exitAfterOutput(exitCode === 0 && options.output && !state.chosen ? 1 : exitCode);
}

if (!stream.isTTY || !process.stdin.isTTY || process.env.NO_COLOR || process.env.TERM === 'dumb'
    || ['0', 'false'].includes(process.env.FORCE_COLOR?.toLowerCase())) {
  const problem = Feedback('La galería necesita una terminal interactiva con color. Abrila en una consola con color activo.');
  process.stderr.write(plain.text(problem) + '\n');
  await exitAfterOutput(2);
}

process.on('uncaughtException', (caughtError) => {
  restoreTerminal();
  process.stderr.write(plain.text(Feedback('La galería falló: ' + (caughtError.stack ?? caughtError))) + '\n');
  exitAfterOutput(1);
});
process.on('SIGINT', () => quit(130));
process.on('SIGTERM', () => quit(143)); // sin esto, la shell quedaría en la pantalla alternativa y sin cursor
stream.on('resize', () => { if (state.view === 'player') startEffect(); else drawMenu(); });

stream.write(`${ALTERNATE_SCREEN_ON}${HIDE_CURSOR}`);
// Un solo lector: arma las flechas aunque lleguen partidas entre lecturas y entrega Ctrl+C al corte.
keyboard = createKeyboard({ onInterrupt: () => quit(130) });
keyboard.setActivePrompt({
  onKey: (key) => {
    if (key === 'q' && (state.view !== 'menu' || state.search === null)) quit(0);
    else if (state.view === 'player') handlePlayerKey(key);
    else handleMenuKey(key);
  },
});
keyboard.start();

startEffect();
state.timer = setInterval(() => { if (state.view === 'player') render(); }, FRAME_MS);
