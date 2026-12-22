/**
 * Opciones, emojis y grupos: funciones puras que usan el select y el multiselect.
 *
 * @module matching
 */
import { stripAnsi } from './text.mjs';
import { createTerminalUI } from './terminal-ui.mjs';
import { IconLabel } from './terminal-controls.mjs';
export { MINIMUM_VISIBLE_OPTIONS, physicalWindow, visibleWindow, windowSize } from './terminal-controls.mjs';

const labels = createTerminalUI();

/** Filas de opciones que se dibujan como máximo, sin contar `↑ N más` / `↓ N más`. */
export const MAXIMUM_VISIBLE_OPTIONS = Infinity;

/** Con menos opciones, los títulos de grupo ocupan más de lo que ordenan. */
export const MINIMUM_GROUPED_OPTIONS = 6;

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
 * Títulos de segundo nivel. Un subgrupo termina donde empieza otro o cambia el grupo, y puede haber opciones sueltas antes
 * del primero.
 * @param {[number, string][]} subgroups Posición de la primera opción de cada subgrupo y su título.
 * @param {number} total
 * @returns {[number, string][]}
 */
export function optionSubgroups(subgroups, total) {
  let previous = -1;
  for (const [position, title] of subgroups) {
    if (!Number.isInteger(position) || position <= previous || position >= total || !title?.trim()) {
      throw new TypeError('select: subgroups lleva [posición, título], en orden creciente dentro de las opciones');
    }
    previous = position;
  }
  return total < MINIMUM_GROUPED_OPTIONS ? [] : subgroups;
}

/**
 * Las posiciones que coinciden en la etiqueta, corridas por el emoji que va delante al dibujarla.
 * @param {string} display Lo que devolvió {@link displayLabel}.
 * @param {Choice} choice
 * @param {Set<number>} [characters]
 * @returns {Set<number>}
 */
export function shownCharacters(display, choice, characters = new Set()) {
  const length = text => Array.from(stripAnsi(text)).length;
  const offset = length(display) - length(choice.label ?? choice.value);
  return new Set([...characters].map(position => position + offset));
}
