/**
 * Leyenda de teclas de un prompt: qué pares lleva según el widget y su estado, y cómo se parte en renglones sin
 * cortar un par. Cómo se ve cada chip lo decide quien pinta (`vivid-visual-output`, «Leyenda de teclas»).
 *
 * @module legend
 */
import { visibleWidth } from './text.mjs';

/** Pares [tecla, acción] de la leyenda. */
export const LEGEND_PAIRS = Object.freeze({
  move: ['↑/↓', 'mover'],
  mark: ['Espacio', 'marcar'],
  choose: ['Enter', 'elegir'],
  confirm: ['Enter', 'confirmar'],
  type: ['escribí', 'filtrar'],
  erase: ['Backspace', 'borrar'],
  clear: ['Esc', 'limpiar'],
  empty: ['Esc', 'vaciar'],
  back: ['Esc', 'volver a la lista'],
  yes: ['s', 'sí'],
  no: ['n', 'no'],
});
export const LEGEND_SEPARATOR = ' · ';

/**
 * @typedef {object} LegendState
 * @property {'select' | 'multiselect' | 'text' | 'confirm' | 'other'} kind Widget abierto.
 * @property {boolean} [filterable] Si la lista filtra al escribir.
 * @property {string} [query] Filtro escrito, en un select o un multiselect.
 * @property {string} [value] Lo escrito, en un input.
 * @property {boolean} [defaultYes] Default de un confirm.
 * @property {Array<[string, string]>} [shortcuts] Atajos globales que valen también acá (`['F2', 'acento']`).
 */

/**
 * Pares que valen ahora: solo las teclas del widget y del estado actual, y al final los atajos globales.
 * @param {LegendState} state
 * @returns {Array<[string, string]>}
 */
export function legendPairs({ kind, filterable = true, query = '', value = '', defaultYes = false, shortcuts = [] }) {
  const pairs = [];
  if (kind === 'confirm') {
    pairs.push(LEGEND_PAIRS.yes, LEGEND_PAIRS.no, ['Enter', defaultYes ? 'sí' : 'no']);
  } else if (kind === 'text' || kind === 'other') {
    pairs.push(LEGEND_PAIRS.confirm);
    if (value) pairs.push(LEGEND_PAIRS.erase, LEGEND_PAIRS.empty);
    else if (kind === 'other') pairs.push(LEGEND_PAIRS.back);
  } else {
    pairs.push(LEGEND_PAIRS.move);
    if (kind === 'multiselect') pairs.push(LEGEND_PAIRS.mark);
    pairs.push(kind === 'multiselect' ? LEGEND_PAIRS.confirm : LEGEND_PAIRS.choose);
    if (filterable) pairs.push(...(query ? [LEGEND_PAIRS.erase, LEGEND_PAIRS.clear] : [LEGEND_PAIRS.type]));
  }
  return [...pairs, ...shortcuts];
}

/**
 * Parte la leyenda en renglones de `columns - 1` celdas como máximo; un par nunca se corta y un renglón nuevo no
 * empieza con el separador.
 * @param {Array<[string, string]>} pairs
 * @param {number} columns
 * @param {{ paintKey?: (key: string) => string, paintMuted?: (text: string) => string }} [painters]
 * @returns {string[]}
 */
export function layoutLegend(pairs, columns, { paintKey = (key) => `[${key}]`, paintMuted = (text) => text } = {}) {
  if (pairs.length >= 6) return shortcutColumns(pairs, columns, paintKey, paintMuted);
  const maximumWidth = Math.max(1, columns - 1);
  const separatorWidth = visibleWidth(LEGEND_SEPARATOR);
  const lines = [];
  let current = '';
  let currentWidth = 0;
  for (const [key, action] of pairs) {
    const piece = `${paintKey(key)} ${paintMuted(action)}`;
    const pieceWidth = visibleWidth(piece);
    if (current && currentWidth + separatorWidth + pieceWidth > maximumWidth) {
      lines.push(current);
      current = '';
      currentWidth = 0;
    }
    if (current) {
      current += paintMuted(LEGEND_SEPARATOR);
      currentWidth += separatorWidth;
    }
    current += piece;
    currentWidth += pieceWidth;
  }
  if (current) lines.push(current);
  return lines;
}

const SHORTCUT_GAP = 3;
const MAX_SHORTCUT_COLUMNS = 4;

/** Leyendas extensas en columnas verticales. Alinea el final de cada tecla y el comienzo de la acción. */
export function shortcutColumns(pairs, columns, paintKey, paintMuted) {
  const entries = pairs.map(([key, label]) => [paintKey(key), paintMuted(label)]);
  for (let count = Math.min(MAX_SHORTCUT_COLUMNS, entries.length); count > 0; count--) {
    const height = Math.floor(entries.length / count);
    const extra = entries.length % count;
    let start = 0;
    const blocks = Array.from({ length: count }, (_, index) => {
      const end = start + height + Number(index < extra);
      const group = entries.slice(start, end);
      start = end;
      const keyWidth = Math.max(...group.map(([key]) => visibleWidth(key)));
      const lines = group.map(([key, label]) => ' '.repeat(keyWidth - visibleWidth(key)) + key + ' ' + label);
      return { lines, width: Math.max(...lines.map(visibleWidth)) };
    });
    const used = blocks.reduce((sum, block) => sum + block.width, 0) + SHORTCUT_GAP * (count - 1);
    if (used < columns || count === 1) {
      return Array.from({ length: height + Number(extra > 0) }, (_, row) => blocks
        .filter(({ lines }) => row < lines.length)
        .map(({ lines, width }) => lines[row] + ' '.repeat(width - visibleWidth(lines[row])))
        .join(' '.repeat(SHORTCUT_GAP)).trimEnd());
    }
  }
  return [];
}
