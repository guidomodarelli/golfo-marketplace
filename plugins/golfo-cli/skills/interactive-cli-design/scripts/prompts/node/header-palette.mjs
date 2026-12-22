/** Gradient presets, custom colors and the transient Ctrl+P editor. No terminal or file writes. */
import { readFileSync } from 'node:fs';
import { gradientColor, gradientStops } from './effects.mjs';
import { readableTheme } from './header-colors.mjs';
import { Swatches } from './launcher-ui.mjs';
import { navigationKey } from './terminal-controls.mjs';
import { editedText } from './terminal-text.mjs';
import { Button, Columns, Counter, Field, Fit, Inline, Key, Layout, Legend, Shortcut, Stack, Text } from './terminal-ui.mjs';

const catalog = JSON.parse(readFileSync(new URL('./palettes.json', import.meta.url), 'utf8'));
const named = { ...JSON.parse(readFileSync(new URL('./omarchy.json', import.meta.url), 'utf8')), ...catalog.gradients };
export const CUSTOM_PALETTE = catalog.custom;
export const PALETTE_NAMES = Object.freeze([catalog.project, ...Object.keys(named)]);
const swatchCount = 6;
const toRgb = color => Array.from(Buffer.from(color.slice(1), 'hex'));
const toHex = rgb => '#' + Buffer.from(rgb).toString('hex');

/**
 * Normalizes hex stops before any preview, persistence or rendering.
 * @param {string[]} stops - A list of three- or six-digit hex colors, optionally prefixed with #.
 * @returns {string[]|null} Canonical colors or null for an incomplete or invalid palette.
 */
export function normalizePalette(stops) {
  if (!Array.isArray(stops) || stops.length < catalog.minimum || stops.length > catalog.maximum ||
      !stops.every(color => typeof color === 'string' && /^#?(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(color))) return null;
  return stops.map(color => {
    const value = color.replace(/^#/, '').toLowerCase();
    return '#' + (value.length === 3 ? value.replace(/./g, '$&$&') : value);
  });
}

/** The explicit API option overrides the preference stored by a previous run. */
export function resolvePalette(requested, saved, warn) {
  const custom = normalizePalette(saved.customPalette);
  if (requested != null && typeof requested !== 'string') {
    const colors = normalizePalette(requested);
    if (!colors) throw new RangeError('Usá de ' + catalog.minimum + ' a ' + catalog.maximum + ' colores hexadecimales en palette.');
    return { palette: CUSTOM_PALETTE, custom: colors };
  }
  const palette = requested ?? saved.palette ?? catalog.default;
  if (PALETTE_NAMES.includes(palette) || (palette === CUSTOM_PALETTE && custom)) return { palette, custom };
  warn('Paleta no disponible. Se usa ' + catalog.default + '.');
  return { palette: catalog.default, custom };
}

/**
 * El tema de una paleta, con todos sus colores legibles sobre el fondo. El acento es su color más vivo: el del proyecto
 * desentona sobre otra paleta. El efecto de brasas consume tres colores, incluso si el degradado solo tiene dos.
 */
export function paletteTheme(name, custom, project, background = 'dark') {
  if (name === catalog.project) return readableTheme(project, background);
  const gradient = (name === CUSTOM_PALETTE ? custom : named[name]).map(toRgb);
  const ember = gradient.length < 3 ? [gradient[0], gradientColor(gradient, 0.5), gradient[1]] : gradient.slice(-3);
  const vividness = color => Math.max(...color) - Math.min(...color);
  const accent = gradient.reduce((chosen, color) => (vividness(color) > vividness(chosen) ? color : chosen));
  return readableTheme({ ...project, gradient, accent, ember }, background);
}

const EDIT_KEYS = [['Enter', 'guardar'], ['Esc', 'cancelar']];
const hint = catalog.minimum + ' a ' + catalog.maximum + ' colores HEX';

/** Keeps a private, replaceable draft until the header confirms a valid selection. */
export class PaletteEditor {
  constructor(project, custom) {
    this.project = normalizePalette(gradientStops(project).map(toHex));
    this.custom = custom;
    this.draft = null;
    this.stops = null;
  }

  colors(name) {
    if (name === catalog.project) return this.project;
    return name === CUSTOM_PALETTE ? this.custom : named[name];
  }

  option(name, selected, columns) {
    const label = Button(name, { selected });
    const colors = this.colors(name);
    return colors && columns >= 34 ? Columns(label, Layout(() => Swatches(colors.map(toRgb), swatchCount)), { at: columns - swatchCount * 2 }) : label;
  }

  /** Tab clones the focused preset. A pasted # starts a fresh palette immediately. */
  input(key, selected) {
    key = navigationKey(key);
    if (this.draft === null) {
      if (key !== 'tab' && key !== '\t' && key !== '#' &&
          !(key === 'enter' && selected === CUSTOM_PALETTE && !this.custom)) return null;
      this.draft = (this.colors(selected) ?? []).join(' ');
      this.replace = true;
      this.error = '';
      if (key !== '#') return this.colorsInDraft ? 'preview' : 'redraw';
    }
    if (key === 'escape') return 'cancel';
    if (key === 'left' || key === 'right' || key === 'tab' || key === '\t') {
      const colors = this.colorsInDraft;
      if (!colors) {
        this.error = 'Revisá los colores HEX.';
        return 'redraw';
      }
      const all = this.stops && (key === 'tab' || key === '\t');
      const direction = key === 'left' ? -1 : 1;
      const current = this.stops ? this.index : direction === 1 ? -1 : 0;
      this.index = (current + direction + colors.length) % colors.length;
      this.stops = all ? null : colors;
      this.draft = all ? colors.join(' ') : colors[this.index];
      this.replace = true;
      this.error = '';
      return 'redraw';
    }
    if (key === 'enter') {
      if (this.colorsInDraft) return 'confirm';
      this.error = 'Revisá los colores HEX.';
      return 'redraw';
    }
    if (key === 'space') key = ' ';
    if (['backspace', 'deleteWord', 'clearLine'].includes(key)) this.draft = editedText(this.draft, key);
    else if ([...key].length === 1 && key >= ' ') {
      if (this.replace) this.draft = '';
      if (this.draft.length <= catalog.inputLimit) this.draft += /^[ -~]$/.test(key) ? key : '?';
    } else return 'ignore';
    this.replace = false;
    this.error = this.draft.length > catalog.inputLimit ? 'Entrada muy larga.' : '';
    return this.colorsInDraft ? 'preview' : 'redraw';
  }

  get colorsInDraft() {
    if (this.draft == null || this.draft.length > catalog.inputLimit) return null;
    if (!this.stops) return normalizePalette(this.draft.trim().split(/[, ]+/));
    const colors = [...this.stops];
    colors[this.index] = this.draft.trim();
    return normalizePalette(colors);
  }

  content(columns) {
    const colors = this.colorsInDraft;
    const field = Field(this.draft.slice(1 - columns), null, { pointer: false, placeholder: '#5cf #f7a' });
    const position = this.stops ? Counter(this.index + 1, this.stops.length, { tone: 'accent' }) : null;
    const title = Inline([Text('Personalizada', { tone: 'accent' }), position], { gap: 1 });
    const arrows = '←/→';
    const move = Shortcut(arrows, 'color');
    const edit = this.stops ? Shortcut('Tab', 'todos') : Text('Pegá HEX');
    const sample = colors && Swatches(colors.map(toRgb), swatchCount);
    const status = this.error ? Text(this.error, { tone: 'accent', clip: true }) :
      sample ? Fit([Inline([sample, move, edit], { gap: 2 }), Inline([move, edit], { gap: 1 }),
        Inline([Key(arrows), edit], { gap: 1 })]) : Text(hint);
    return Stack([title, field, status, Legend(EDIT_KEYS, { layout: 'row', gap: 1, margin: { top: 1 } })]);
  }
}
