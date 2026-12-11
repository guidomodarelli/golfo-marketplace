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

import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';
import { parseArgs } from 'node:util';
import { EFFECTS, ESCAPE, FRAME_MS, LARGEST_SIZE, LAUNCHER_EFFECTS, RESET, canDrawWordmark, createAnimation, createTheme, fittingCanvas, foreground, headerWidth as clampHeaderWidth } from './effects.mjs';
import { createKeyboard } from './keyboard.mjs';

// Fuera de la carpeta de la skill, que puede estar instalada en una caché de solo lectura.
const FAVORITES_FILE = join(homedir(), '.cache', 'vivid-visual-output', 'launcher-favorites.json');
const USAGE = `Uso: node gallery.mjs --name <nombre> [--version <x.y.z>] [--description <texto>] [--theme <archivo>] [--output <archivo>]

Muestra los efectos del lanzador animados sobre el nombre del script para elegir uno.
  --name         nombre del script (letras, dígitos, - _ . y espacios)
  --version      versión de la línea de meta (default 1.0.0)
  --description  qué hace el script (default: un texto de ejemplo)
  --theme        JSON con los colores del proyecto (gradient, gradientFrom, gradientTo, highlight, accent, muted,
                 ember); sin gradient ni gradientFrom/gradientTo, el wordmark va en arcoíris
  --output       archivo donde escribir la elección como JSON
  -h, --help     esta ayuda
`;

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

function parseOptions() {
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
      process.stdout.write(USAGE);
      process.exit(0);
    }
    if (!values.name) throw new Error('Falta --name: el nombre del script que va a mostrar el lanzador.');
    if (!canDrawWordmark(values.name)) throw new Error(`--name «${values.name}» tiene caracteres que la fuente no dibuja: usá letras, dígitos, - _ . y espacios.`);
    return { ...values, palette: readTheme(values.theme) };
  } catch (parseError) {
    process.stderr.write(`✖ ${parseError.message}\n\n${USAGE}`);
    process.exit(2);
  }
}
const options = parseOptions();
const THEME = options.palette;
const ALTERNATE_SCREEN_ON = `${ESCAPE}?1049h`;
const ALTERNATE_SCREEN_OFF = `${ESCAPE}?1049l`;
const HIDE_CURSOR = `${ESCAPE}?25l`;
const SHOW_CURSOR = `${ESCAPE}?25h`;
const CLEAR_SCREEN = `${ESCAPE}2J${ESCAPE}H`;
const CLEAR_TO_END = `${ESCAPE}0J`;
const HOME = `${ESCAPE}H`;
const KEYS = { enter: '\r', escape: '\x1b', up: '\x1b[A', down: '\x1b[B', right: '\x1b[C', left: '\x1b[D', ctrlC: '\x03' };
const SYMBOLS = { favorite: '★', notFavorite: '☆', pointer: '❯' };

const EFFECT_NAMES = LAUNCHER_EFFECTS;
const stream = process.stdout;
let keyboard = null; // la sesión de teclado; se crea al arrancar

// ── Presentación ────────────────────────────────────────────────────────────────────────────────────────────
const paint = (rgb, text, { bold = false } = {}) => `${bold ? `${ESCAPE}1m` : ''}${foreground(rgb)}${text}${RESET}`;
const muted = (text) => paint(THEME.muted, text);
const accent = (text, options) => paint(THEME.accent, text, options);
const favoriteMark = (isFavorite) => (isFavorite ? paint([255, 205, 90], SYMBOLS.favorite) : muted(SYMBOLS.notFavorite));
const CHIP_BACKGROUND = [44, 62, 70];
/** Una tecla de la leyenda como «chip»: la tecla en negrita sobre un fondo tenue y la acción atenuada al lado. */
const keyHint = (key, label) => ({
  text: `${ESCAPE}48;2;${CHIP_BACKGROUND.join(';')}m${ESCAPE}1m${foreground(THEME.highlight)} ${key} ${RESET} ${muted(label)}`,
  width: key.length + 3 + label.length,
});

/** Arma la leyenda en renglones del ancho de la terminal, partiendo entre pares tecla+acción, nunca en medio. */
function legendLines(hints) {
  const maximumWidth = Math.max(20, (stream.columns ?? 80) - 2);
  const separator = '   ';
  const lines = [];
  let line = [];
  let lineWidth = 0;
  for (const hint of hints) {
    const addedWidth = (line.length ? separator.length : 0) + hint.width;
    if (line.length && lineWidth + addedWidth > maximumWidth) {
      lines.push(line.map((item) => item.text).join(separator));
      line = [];
      lineWidth = 0;
    }
    lineWidth += (line.length ? separator.length : 0) + hint.width;
    line.push(hint);
  }
  if (line.length) lines.push(line.map((item) => item.text).join(separator));
  return lines;
}

/** Ancho del encabezado: el de la terminal, con tope en 120 columnas. */
const headerWidth = () => clampHeaderWidth(stream.columns);

// ── Favoritos ───────────────────────────────────────────────────────────────────────────────────────────────
function loadFavorites() {
  if (!existsSync(FAVORITES_FILE)) return new Set();
  try {
    const saved = JSON.parse(readFileSync(FAVORITES_FILE, 'utf8'));
    return new Set((saved.favorites ?? []).filter((effectName) => EFFECTS[effectName]));
  } catch (readError) {
    process.stderr.write(`⚠ No pude leer ${FAVORITES_FILE} (${readError.message}); arranco sin favoritos.\n`);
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

function playerHeaderLines() {
  const effectName = currentEffectName();
  const position = muted(`[${state.effectIndex + 1}/${EFFECT_NAMES.length}]`);
  const sizeNote = state.usedSize < state.requestedSize ? muted(` (pediste ${state.requestedSize}; con ${headerWidth()} columnas no entra)`) : '';
  return [
    '',
    `${position} ${favoriteMark(state.favorites.has(effectName))} ${accent(effectName, { bold: true })} ${muted('·')} ${EFFECTS[effectName].description}`,
    `${muted(`tamaño ${state.usedSize} · ${headerWidth()} columnas de encabezado`)}${sizeNote}`,
    '',
  ];
}

function playerFooterLines() {
  return [
    '',
    ...legendLines([keyHint('Enter', 'siguiente'), keyHint('←', 'anterior'), keyHint('e', 'elegir'), keyHint('f', 'favorito'), keyHint('m', 'menú'), keyHint('+/-', 'tamaño'), keyHint('q', 'salir')]),
  ];
}

function drawPlayer() {
  const metaLine = `${accent(`v${options.version}`, { bold: true })} ${muted(`· ${options.description}`)}`;
  const frame = state.animation
    ? state.animation.frame(Date.now() - state.startedAt)
    : [muted(`«${state.name}» no entra en ${stream.columns} columnas: agrandá la ventana.`)];
  const lines = [...playerHeaderLines(), ...frame, metaLine, ...playerFooterLines()];
  stream.write(`${HOME}${lines.map((line) => `${line}${ESCAPE}K`).join('\n')}${CLEAR_TO_END}`);
}

function drawMenu() {
  const entries = menuEntries();
  const lines = ['', `${accent('Efectos del lanzador', { bold: true })} ${muted(state.onlyFavorites ? '· solo favoritos' : `· ${state.favorites.size} favoritos`)}`, ''];
  if (state.search !== null) lines[2] = `${accent('Buscar')} / ${state.search}▏ · ${entries.length} resultados`;
  if (!entries.length) lines.push(muted(state.search !== null ? '  Sin resultados. Esc limpia la búsqueda.' : '  Todavía no marcaste favoritos. Apretá v para ver todos.'));
  const capacity = Math.max(1, (stream.rows || 24) - 9);
  const start = Math.max(0, Math.min(state.menuCursor - Math.floor(capacity / 2), entries.length - capacity));
  entries.slice(start, start + capacity).forEach((effectName, offset) => {
    const index = start + offset;
    const selected = index === state.menuCursor;
    const pointer = selected ? accent(SYMBOLS.pointer, { bold: true }) : ' ';
    const label = selected ? accent(effectName.padEnd(10), { bold: true }) : effectName.padEnd(10);
    lines.push(`${pointer} ${favoriteMark(state.favorites.has(effectName))} ${label} ${muted(EFFECTS[effectName].description)}`);
  });
  if (state.search !== null) lines.push('', ...legendLines([keyHint('↑/↓', 'mover'), keyHint('Enter', 'reproducir'), keyHint('Esc', 'limpiar')]));
  else lines.push('', ...legendLines([keyHint('/', 'buscar'), keyHint('↑/↓', 'mover'), keyHint('Enter', 'reproducir'), keyHint('e', 'elegir'), keyHint('f', 'favorito'), keyHint('v', state.onlyFavorites ? 'ver todos' : 'solo favoritos'), keyHint('Esc', 'volver'), keyHint('q', 'salir')]));
  stream.write(`${HOME}${lines.map((line) => `${line}${ESCAPE}K`).join('\n')}${CLEAR_TO_END}`);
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
  const favorites = [...state.favorites];
  if (state.chosen) {
    stream.write(`\n${paint([120, 210, 140], '✔')} ${accent('Elegiste', { bold: true })} ${state.chosen} ${muted(`· ${EFFECTS[state.chosen].description}`)}\n`);
    if (options.output) stream.write(`\n💾 Elección en ${options.output.replace(homedir(), '~')}\n`);
  }
  if (favorites.length) {
    stream.write(`\n${accent('★ Tus favoritos', { bold: true })}\n${favorites.map((effectName) => `  ${favoriteMark(true)} ${effectName} ${muted(`· ${EFFECTS[effectName].description}`)}`).join('\n')}\n${muted(`Guardados en ${FAVORITES_FILE}`)}\n\n`);
  } else {
    stream.write(`\n${muted('No marcaste favoritos.')}\n\n`);
  }
  process.exit(exitCode === 0 && options.output && !state.chosen ? 1 : exitCode);
}

if (!stream.isTTY || !process.stdin.isTTY) {
  process.stderr.write('✖ La galería necesita una terminal interactiva: abrila directo en una consola, no en un pipe, en CI ni bajo un agente.\n');
  process.exit(2);
}

process.on('uncaughtException', (caughtError) => {
  restoreTerminal();
  process.stderr.write(`✖ La galería falló: ${caughtError.stack ?? caughtError}\n`);
  process.exit(1);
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
