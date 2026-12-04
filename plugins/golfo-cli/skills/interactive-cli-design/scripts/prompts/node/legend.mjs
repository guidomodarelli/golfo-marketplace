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
