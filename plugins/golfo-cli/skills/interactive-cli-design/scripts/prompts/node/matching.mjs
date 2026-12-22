/**
 * Filtro y ventana de opciones: funciones puras que usan el select y el multiselect.
 *
 * @module matching
 */
import { normalizeForMatch } from './text.mjs';
import { createTerminalUI } from './terminal-ui.mjs';
import { IconLabel } from './terminal-controls.mjs';
export { visibleWindow, physicalWindow } from './terminal-controls.mjs';

const labels = createTerminalUI();

/** Filas de opciones que se dibujan como máximo y como mínimo, sin contar `↑ N más` / `↓ N más`. */
export const MAXIMUM_VISIBLE_OPTIONS = Infinity;
export const MINIMUM_VISIBLE_OPTIONS = 3;

/** Con menos opciones, los títulos de grupo ocupan más de lo que ordenan. */
export const MINIMUM_GROUPED_OPTIONS = 6;

const NAME_PREFIX_RANK = 0;
const NAME_RANK = 1;
const DESCRIPTION_RANK = 2;

/**
 * @typedef {object} Choice
 * @property {string} value Lo que devuelve el prompt y va al comando equivalente.
 * @property {string} [label] Lo que se ve; por defecto, `value`.
 * @property {string} [description] Texto atenuado al lado. También se filtra, al final.
 * @property {string} [icon] Emoji que va delante de la etiqueta cuando el valor tiene uno obvio (una bandera
 *   para un país, `🧪` para test, `🚨` para producción). Con color, una opción sin emoji usa un símbolo común.
 *   En texto plano queda solo la palabra. No entra al filtro.
 */

const DEFAULT_CHOICE_ICON = '🔹';

/**
 * Con color las opciones llevan siempre un emoji, incluso si falta alguno en el catálogo.
 * @param {Choice[]} choices
 * @param {boolean} colorful
 * @returns {boolean}
 */
export function choicesShowIcons(choices, colorful) {
  return colorful && choices.length > 0;
}

/**
 * La etiqueta que se dibuja: `🚨 producción` si el grupo muestra emojis, si no `producción`. El emoji va junto a
 * la palabra, nunca en su lugar.
 * @param {Choice} choice
 * @param {boolean} showIcons Lo que devolvió {@link choicesShowIcons} para el grupo.
 * @returns {string}
 */
export function displayLabel(choice, showIcons) {
  const label = choice.label ?? choice.value;
  if (!showIcons) return label;
  const icon = choice.icon?.trim() || DEFAULT_CHOICE_ICON;
  return labels.render(IconLabel(icon, label, { iconWidth: 2 }), 1)[0];
}

/**
 * Títulos que corresponde mostrar. Una lista corta o un solo grupo van sin títulos.
 * @param {[number, string][]} groups Posición de la primera opción de cada grupo y su título.
 * @param {number} total Cantidad de opciones propias, sin las de navegación.
 * @returns {[number, string][]}
 */
export function optionGroups(groups, total) {
  let previous = -1;
  for (const [position, title] of groups) {
    if (!Number.isInteger(position) || position <= previous || position >= total || (previous < 0 && position !== 0) || !title?.trim()) {
      throw new TypeError('select: groups lleva [posición, título], desde 0 y en orden creciente dentro de las opciones');
    }
    previous = position;
  }
  return total < MINIMUM_GROUPED_OPTIONS || groups.length < 2 ? [] : groups;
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
