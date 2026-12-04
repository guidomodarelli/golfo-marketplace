/**
 * Filtro y ventana de opciones: funciones puras que usan el select y el multiselect.
 *
 * @module matching
 */
import { normalizeForMatch } from './text.mjs';

/** Filas de opciones que se dibujan como máximo y como mínimo, sin contar `↑ N más` / `↓ N más`. */
export const MAXIMUM_VISIBLE_OPTIONS = 8;
export const MINIMUM_VISIBLE_OPTIONS = 3;

const NAME_PREFIX_RANK = 0;
const NAME_RANK = 1;
const DESCRIPTION_RANK = 2;

/**
 * @typedef {object} Choice
 * @property {string} value Lo que devuelve el prompt y va al comando equivalente.
 * @property {string} [label] Lo que se ve; por defecto, `value`.
 * @property {string} [description] Texto atenuado al lado. También se filtra, al final.
 * @property {string} [icon] Emoji que va delante de la etiqueta cuando el valor tiene uno obvio (una bandera
 *   para un país, `🧪` para test, `🚨` para producción). Se muestra solo si todas las opciones del grupo traen
 *   uno y hay color; si no, queda la palabra sola. No entra al filtro.
 */

/** Selector de variación U+FE0F: algunas terminales le dan un ancho distinto al emoji y desalinean la fila. */
const VARIATION_SELECTOR = /️/gu;

/**
 * Si el grupo muestra emojis: todas las opciones traen `icon` (todo o nada, así las etiquetas quedan alineadas)
 * y la salida tiene color (sin color, o con `NO_COLOR`, queda la palabra sola).
 * @param {Choice[]} choices
 * @param {boolean} colorful
 * @returns {boolean}
 */
export function choicesShowIcons(choices, colorful) {
  return colorful && choices.length > 0 && choices.every((choice) => Boolean(choice.icon && choice.icon.trim()));
}

/**
 * La etiqueta que se dibuja: `🚨 producción` si el grupo muestra emojis, si no `producción`. El emoji va junto a
 * la palabra, nunca en su lugar, y sin U+FE0F.
 * @param {Choice} choice
 * @param {boolean} showIcons Lo que devolvió {@link choicesShowIcons} para el grupo.
 * @returns {string}
 */
export function displayLabel(choice, showIcons) {
  const label = choice.label ?? choice.value;
  if (!showIcons || !choice.icon) return label;
  return `${choice.icon.replace(VARIATION_SELECTOR, '').trim()} ${label}`;
}

/**
 * Posiciones de las opciones que coinciden con lo escrito, sin mayúsculas ni acentos: primero las que empiezan
 * con lo escrito (en la etiqueta o el valor), después las que lo contienen y al final las que solo lo tienen en
 * la descripción; dentro de cada grupo, el orden original. Sin texto, todas.
 * @param {Choice[]} choices
 * @param {string} query
 * @returns {number[]}
 */
export function rankChoices(choices, query) {
  const needle = normalizeForMatch(query);
  if (!needle) return choices.map((_choice, index) => index);
  const ranked = [];
  choices.forEach((choice, index) => {
    const names = [choice.label ?? choice.value, choice.value].map(normalizeForMatch);
    if (names.some((name) => name.startsWith(needle))) ranked.push([NAME_PREFIX_RANK, index]);
    else if (names.some((name) => name.includes(needle))) ranked.push([NAME_RANK, index]);
    else if (normalizeForMatch(choice.description ?? '').includes(needle)) ranked.push([DESCRIPTION_RANK, index]);
  });
  return ranked.sort(([rankA, indexA], [rankB, indexB]) => rankA - rankB || indexA - indexB).map(([, index]) => index);
}

/**
 * Las posiciones que se dibujan: `size` filas con el resaltado en el medio, pegadas al principio o al final en
 * los bordes. `hiddenAbove` y `hiddenBelow` son los números de `↑ N más` y `↓ N más`.
 * @param {number} cursor
 * @param {number} total
 * @param {number} size
 * @returns {{ start: number, end: number, hiddenAbove: number, hiddenBelow: number }}
 */
export function visibleWindow(cursor, total, size) {
  const windowRows = Math.max(0, Math.min(size, total));
  const start = Math.max(0, Math.min(cursor - Math.floor(windowRows / 2), total - windowRows));
  const end = start + windowRows;
  return { start, end, hiddenAbove: start, hiddenBelow: total - end };
}

/**
 * Cuántas opciones entran: las filas de la terminal menos las fijas del prompt (pregunta, flechas, leyenda y lo
 * reservado arriba), como mucho `maximum`. Devuelve `0` si no entran ni `minimum` opciones (o la lista entera, si
 * es más corta): ahí la pregunta va como menú numerado, que no se redibuja y no lo rompe el scroll.
 * @param {number} terminalRows
 * @param {number} fixedRows
 * @param {{ maximum?: number, minimum?: number, total?: number }} [limits]
 * @returns {number}
 */
export function windowSize(
  terminalRows,
  fixedRows,
  { maximum = MAXIMUM_VISIBLE_OPTIONS, minimum = MINIMUM_VISIBLE_OPTIONS, total = Infinity } = {},
) {
  const available = Number.isFinite(terminalRows) ? terminalRows - fixedRows : maximum;
  if (available < Math.min(minimum, total)) return 0;
  return Math.min(maximum, available);
}
