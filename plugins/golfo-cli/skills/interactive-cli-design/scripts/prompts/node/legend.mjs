/**
 * Leyenda de teclas de un prompt: qué pares lleva según el widget y su estado, y cómo se parte en renglones sin
 * cortar un par. Cómo se ve cada chip lo decide quien pinta (`vivid-visual-output`, «Leyenda de teclas»).
 *
 * @module legend
 */
import { createTerminalUI, Legend } from './terminal-ui.mjs';
import { visibleWidth } from './text.mjs';

/** Pares [tecla, acción] de la leyenda. */
export const LEGEND_PAIRS = Object.freeze({
  move: ['↑/↓', 'mover'],
  mark: ['Espacio', 'marcar'],
  choose: ['Enter', 'elegir'],
  confirm: ['Enter', 'confirmar'],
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
    if (filterable) pairs.push(...(query ? [LEGEND_PAIRS.erase, LEGEND_PAIRS.clear] : []));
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
  return pairs.length ? shortcutColumns(pairs, columns, paintKey, paintMuted) : [];
}

/** Conserva la API de los kits anteriores. */
export function shortcutColumns(pairs, columns, paintKey, paintMuted) {
  return createTerminalUI({ measure: visibleWidth, key: paintKey, muted: paintMuted })
    .render(Legend(pairs, { gap: 3 }), Math.max(1, columns - 1));
}
