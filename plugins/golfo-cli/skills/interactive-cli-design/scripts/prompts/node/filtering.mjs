/**
 * Búsqueda por relevancia del select, el multiselect y el armador de la ayuda: qué coincide, en qué orden, qué letras se
 * marcan y qué se sugiere ante un error de tipeo. Funciones puras. Todo cambio va también en `cli_prompts/filtering.py`,
 * con su caso en `tests/filtering-parity.test.mjs`.
 *
 * @module filtering
 */
import { normalizeForMatch, stripAnsi } from './text.mjs';

/** Niveles de coincidencia, del mejor al peor. */
const AT_WORD_START = 0;
const INSIDE_WORD = 1;
const WORD_INITIALS = 2;
const BY_TERMS = 3;
const IN_DESCRIPTION = 4;
const WITH_TYPOS = 5;
/** Dentro de un término: contiguo al inicio de una palabra, contiguo en otro lugar o con las letras sueltas. */
const SCATTERED = 2;
export const SUGGESTIONS_TITLE = '¿Quisiste decir?';
export const MAXIMUM_SUGGESTIONS = 3;
/** Largo mínimo del término y errores que se le perdonan. Con tres letras, `des` sugeriría «estado». */
const TYPO_LIMITS = [[6, 2], [4, 1]];
/** Los primeros criterios de `rank` miden la coincidencia. Las opciones recientes desempatan antes que el resto. */
const QUALITY_CRITERIA = 6;
const RANK_LENGTH = 10;

/**
 * @typedef {object} FilterMatch
 * @property {number[]} rank Nivel, errores de tipeo, términos fuera de orden, nivel de los términos, bloques, dispersión,
 *   posición, palabras a medias, acentos o mayúsculas distintos y largo. Menor primero.
 * @property {Set<number>} characters Posiciones visibles que coinciden, en caracteres completos.
 */

/**
 * @typedef {object} FilteredChoices
 * @property {number[]} indexes Las opciones a mostrar, en orden. Las primeras `matches` coinciden y el resto son sugerencias.
 * @property {number} matches
 * @property {[number, string][]} groups Pares de posición y título.
 * @property {[number, string][]} subgroups
 * @property {Map<number, Set<number>>} characters Lo que se marca en cada opción, por índice.
 */

const isWordCharacter = character => /[\p{L}\p{N}]/u.test(character);
const sum = values => values.reduce((total, value) => total + value, 0);

function compareRanks(first, second) {
  const index = first.findIndex((value, position) => value !== second[position]);
  return index < 0 ? 0 : first[index] - second[index];
}

/** El de menor preferencia y, a igualdad, el primero. */
const best = (items, preference) => items.reduce((chosen, item) =>
  compareRanks(preference(item), preference(chosen)) < 0 ? item : chosen);

/** El texto normalizado y de qué carácter visible sale cada letra. */
class Label {
  constructor(label) {
    this.visible = Array.from(stripAnsi(label));
    this.text = [];
    this.origins = [];
    for (const [index, character] of this.visible.entries()) {
      for (const letter of normalizeForMatch(character)) {
        this.text.push(letter);
        this.origins.push(index);
      }
    }
  }

  startsWord(index) {
    return index === 0 || !isWordCharacter(this.text[index - 1]);
  }

  endsWord(index) {
    return index + 1 === this.text.length || !isWordCharacter(this.text[index + 1]);
  }

  /** Caracteres visibles de esas letras, con los acentos sueltos que las siguen para no partir un grafema. */
  characters(positions) {
    const shown = new Set(positions.map(position => this.origins[position]));
    for (const index of [...shown]) {
      for (let following = index + 1; /^\p{M}$/u.test(this.visible[following] ?? ''); following += 1) shown.add(following);
    }
    return shown;
  }

  /** Si lo escrito tiene otros acentos o mayúsculas que la etiqueta. */
  differs(positions, typed) {
    const shown = [...this.characters(positions)].sort((first, second) => first - second).map(index => this.visible[index]).join('');
    return Number(shown.normalize('NFC') !== typed.normalize('NFC'));
  }
}

function candidate(tier, positions) {
  const first = positions[0];
  const last = positions.at(-1);
  const blocks = positions.filter((position, index) => index === 0 || position !== positions[index - 1] + 1).length;
  return { tier, positions, first, last, blocks, gaps: last - first + 1 - positions.length };
}

/** Una coincidencia por cada aparición de la primera letra, con las siguientes en orden. */
function candidates(label, term) {
  const letters = Array.from(term);
  const found = [];
  for (const [start, letter] of label.text.entries()) {
    if (letter !== letters[0]) continue;
    if (letters.every((expected, offset) => label.text[start + offset] === expected)) {
      found.push(candidate(label.startsWord(start) ? AT_WORD_START : INSIDE_WORD, letters.map((_, offset) => start + offset)));
      continue;
    }
    const positions = [start];
    for (const expected of letters.slice(1)) {
      const following = label.text.indexOf(expected, positions.at(-1) + 1);
      if (following < 0) break;
      positions.push(following);
    }
    if (positions.length === letters.length) found.push(candidate(SCATTERED, positions));
  }
  return found;
}

/** Cada palabra escrita con su versión normalizada. */
const termsOf = query => query.trim().split(/\s+/u).map(typed => ({ typed, term: normalizeForMatch(typed) })).filter(({ term }) => term);

function contiguousMatch(label, terms) {
  const found = ['', ' '].flatMap(separator => candidates(label, terms.map(({ term }) => term).join(separator))
    .filter(({ tier }) => tier !== SCATTERED)
    .map(item => ({ ...item, typed: terms.map(({ typed }) => typed).join(separator) })));
  if (!found.length) return null;
  const { tier, first, last, positions, typed } = best(found, item => [item.tier, item.first]);
  return {
    rank: [tier, 0, 0, 0, 1, 0, first, Number(!label.endsWord(last)), label.differs(positions, typed), label.text.length],
    characters: label.characters(positions),
  };
}

function initialsMatch(label, terms) {
  const letters = Array.from(terms.map(({ term }) => term).join(''));
  const positions = [];
  for (const [index, letter] of label.text.entries()) {
    if (positions.length < letters.length && letter === letters[positions.length] && label.startsWord(index)) positions.push(index);
  }
  if (letters.length < 2 || positions.length < letters.length) return null;
  const { blocks, gaps, first } = candidate(WORD_INITIALS, positions);
  const typed = terms.map(item => item.typed).join('');
  return {
    rank: [WORD_INITIALS, 0, 0, 0, blocks, gaps, first, 1, label.differs(positions, typed), label.text.length],
    characters: label.characters(positions),
  };
}

function termsMatch(label, terms) {
  const chosen = [];
  for (const { term } of terms) {
    const previous = chosen.at(-1);
    const found = candidates(label, term);
    if (!found.length) return null;
    chosen.push(best(found, ({ tier, blocks, gaps, first, last }) => {
      if (!previous) return [0, tier, blocks, gaps, first];
      const distance = Math.max(0, first - previous.last - 1, previous.first - last - 1);
      return [Number(first <= previous.last), tier, blocks, gaps + distance, first];
    }));
  }
  const disorder = chosen.filter((item, index) => index > 0 && item.first <= chosen[index - 1].last).length;
  const placed = [...chosen].sort((first, second) => first.first - second.first);
  const spread = sum(chosen.map(({ gaps }) => gaps))
    + sum(placed.slice(1).map((item, index) => Math.max(0, item.first - placed[index].last - 1)));
  return {
    rank: [BY_TERMS, 0, disorder, sum(chosen.map(({ tier }) => tier)), sum(chosen.map(({ blocks }) => blocks)), spread, placed[0].first,
      chosen.filter(({ tier, last }) => tier === SCATTERED || !label.endsWord(last)).length,
      sum(chosen.map(({ positions }, index) => label.differs(positions, terms[index].typed))), label.text.length],
    characters: label.characters(chosen.flatMap(({ positions }) => positions)),
  };
}

/**
 * Cómo coincide una etiqueta con lo escrito, sin mayúsculas ni acentos, o `null`. De mejor a peor: todo junto al inicio
 * de una palabra, todo junto en otro lugar, las iniciales de las palabras (`vdr` es «Ver documentación del recurso») y
 * cada término por su lado, en cualquier orden, entero o con sus letras en orden.
 * @param {string} label
 * @param {string} query
 * @returns {FilterMatch | null}
 */
export function filterMatch(label, query) {
  const terms = termsOf(query);
  if (!terms.length) return { rank: Array(RANK_LENGTH).fill(0), characters: new Set() };
  const normalized = new Label(label);
  return contiguousMatch(normalized, terms) ?? initialsMatch(normalized, terms) ?? termsMatch(normalized, terms);
}

/** La distancia de edición de `first` a cada principio de `second`, desde el vacío hasta entero. */
function prefixDistances(first, second) {
  let before = [];
  let previous = [];
  let row = Array.from({ length: second.length + 1 }, (_, index) => index);
  for (let i = 1; i <= first.length; i += 1) {
    [before, previous, row] = [previous, row, [i]];
    for (let j = 1; j <= second.length; j += 1) {
      row[j] = Math.min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + Number(first[i - 1] !== second[j - 1]));
      if (i > 1 && j > 1 && first[i - 1] === second[j - 2] && first[i - 2] === second[j - 1]) row[j] = Math.min(row[j], before[j - 2] + 1);
    }
  }
  return row;
}

/**
 * Damerau-Levenshtein con transposiciones contiguas: una letra de más, de menos, cambiada o invertida con su vecina
 * cuenta 1.
 * @param {string} first
 * @param {string} second
 * @returns {number}
 */
export const editDistance = (first, second) => prefixDistances(Array.from(first), Array.from(second)).at(-1);

/** El principio de palabra más parecido a un término, o `null` si queda lejos. */
function closestPrefix(label, term) {
  const letters = Array.from(term);
  const allowed = TYPO_LIMITS.find(([length]) => letters.length >= length)?.[1];
  if (!allowed) return null;
  const options = [];
  for (const [start, letter] of label.text.entries()) {
    if (!label.startsWord(start) || !isWordCharacter(letter)) continue;
    let end = start;
    while (!label.endsWord(end)) end += 1;
    const prefix = label.text.slice(start, Math.min(end + 1, start + letters.length + allowed));
    for (const [size, errors] of prefixDistances(letters, prefix).entries()) {
      if (errors <= allowed) options.push([errors, start, Math.abs(size - letters.length), size]);
    }
  }
  if (!options.length) return null;
  const [errors, start, , size] = best(options, option => option);
  return { errors, positions: Array.from({ length: size }, (_, offset) => start + offset) };
}

/**
 * Cómo se parece una etiqueta que no coincide a lo escrito, o `null`. Cada término tiene que coincidir o quedar a pocos
 * errores de tipeo del principio de una palabra.
 * @param {string} label
 * @param {string} query
 * @returns {FilterMatch | null}
 */
export function suggestionMatch(label, query) {
  const normalized = new Label(label);
  let errors = 0;
  const positions = [];
  for (const { term } of termsOf(query)) {
    const found = candidates(normalized, term);
    const closest = found.length ? { errors: 0, positions: best(found, ({ tier, blocks, gaps, first }) => [tier, blocks, gaps, first]).positions }
      : closestPrefix(normalized, term);
    if (!closest) return null;
    errors += closest.errors;
    positions.push(...closest.positions);
  }
  if (!errors) return null;
  return {
    rank: [WITH_TYPOS, errors, 0, 0, 0, 0, Math.min(...positions), 0, 0, normalized.text.length],
    characters: normalized.characters(positions),
  };
}

const shownLabel = choice => choice.label ?? choice.value;

/** La mejor coincidencia de la etiqueta o del valor y, si no hay, cada término en cualquiera de los textos. */
function choiceMatch(choice, query) {
  const label = filterMatch(shownLabel(choice), query);
  // Un valor con las letras sueltas (un id, un hash) coincidiría con casi todo sin que se vea por qué.
  const value = choice.value !== shownLabel(choice) ? filterMatch(choice.value, query) : null;
  if (value && value.rank[0] <= INSIDE_WORD && (!label || compareRanks(value.rank, label.rank) < 0)) {
    return { rank: value.rank, characters: label?.characters ?? new Set() };
  }
  if (label) return label;
  const everything = normalizeForMatch([shownLabel(choice), choice.value, choice.description ?? ''].join(' '));
  if (!termsOf(query).every(({ term }) => everything.includes(term))) return null;
  return { rank: [IN_DESCRIPTION, ...Array(RANK_LENGTH - 1).fill(0)], characters: new Set() };
}

/**
 * Las opciones que corresponde mostrar. Con texto, van por relevancia, cada una debajo de su grupo y su subgrupo, y
 * los dos niveles, por su mejor coincidencia. Al final van hasta tres sugerencias por errores de tipeo, con su propio título.
 * @param {import('./matching.mjs').Choice[]} choices
 * @param {string} query
 * @param {{ groups?: [number, string][], subgroups?: [number, string][], recent?: string[], suggestionsTitle?: string }} [options] `recent` son valores
 *   elegidos antes, del más nuevo al más viejo: desempatan entre coincidencias iguales.
 * @returns {FilteredChoices}
 */
export function filterChoices(choices, query, { groups = [], subgroups = [], recent = [], suggestionsTitle = SUGGESTIONS_TITLE } = {}) {
  if (!termsOf(query).length) {
    return { indexes: choices.map((_, index) => index), matches: choices.length, groups: [...groups], subgroups: [...subgroups], characters: new Map() };
  }
  const matches = [];
  const suggestions = [];
  for (const [index, choice] of choices.entries()) {
    const match = choiceMatch(choice, query);
    if (match) {
      const position = recent.indexOf(choice.value);
      const recency = position < 0 ? recent.length : position;
      const order = [...match.rank.slice(0, QUALITY_CRITERIA), recency, ...match.rank.slice(QUALITY_CRITERIA), index];
      matches.push({ index, order, characters: match.characters });
      continue;
    }
    const suggestion = suggestionMatch(shownLabel(choice), query);
    if (suggestion) suggestions.push({ index, order: [...suggestion.rank, index], characters: suggestion.characters });
  }
  const byOrder = (first, second) => compareRanks(first.order, second.order);
  const byGroup = new Map();
  for (const match of matches.sort(byOrder)) {
    const [start, group] = groups.filter(([position]) => position <= match.index).at(-1) ?? [null, null];
    const [substart, subgroup] = subgroups.filter(([position]) => position <= match.index && position >= (start ?? 0)).at(-1) ?? [null, null];
    if (!byGroup.has(start)) byGroup.set(start, { group, bySubgroup: new Map() });
    const { bySubgroup } = byGroup.get(start);
    if (!bySubgroup.has(substart)) bySubgroup.set(substart, { subgroup, members: [] });
    bySubgroup.get(substart).members.push(match);
  }
  const shown = [];
  const titles = [];
  const subtitles = [];
  for (const { group, bySubgroup } of byGroup.values()) {
    if (group !== null) titles.push([shown.length, group]);
    // Las opciones sueltas van primero: debajo de un subgrupo parecerían suyas.
    const sections = [...bySubgroup.values()].sort((first, second) => Number(first.subgroup !== null) - Number(second.subgroup !== null));
    for (const { subgroup, members } of sections) {
      if (subgroup !== null) subtitles.push([shown.length, subgroup]);
      shown.push(...members);
    }
  }
  const closest = suggestions.sort(byOrder).slice(0, MAXIMUM_SUGGESTIONS);
  if (closest.length) titles.push([shown.length, suggestionsTitle]);
  const all = [...shown, ...closest];
  return {
    indexes: all.map(({ index }) => index), matches: shown.length, groups: titles, subgroups: subtitles,
    characters: new Map(all.map(({ index, characters }) => [index, characters])),
  };
}

/**
 * Solo las posiciones de las opciones que coinciden, de la más relevante a la menos. Sin texto, todas en su orden.
 * @param {import('./matching.mjs').Choice[]} choices
 * @param {string} query
 * @returns {number[]}
 */
export function rankChoices(choices, query) {
  const { indexes, matches } = filterChoices(choices, query);
  return indexes.slice(0, matches);
}
