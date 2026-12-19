/**
 * Texto visible en una terminal: quitar escapes, medir celdas, cortar sin partir un grapheme y normalizar
 * para filtrar sin mayúsculas ni acentos. Funciones puras, sin dependencias.
 *
 * @module text
 */

/** Secuencias CSI (`ESC [ … letra`) y guardar/restaurar cursor (`ESC 7` / `ESC 8`). */
const ANSI_ESCAPE_PATTERN = /\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[78]/g;
const ANSI_ESCAPE_AT_START = /^(?:\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[78])/;
const RESET = '\x1b[0m';
const ELLIPSIS = '…';
const WIDE_CODE_POINT_RANGES = [
  [0x1100, 0x115f], [0x2e80, 0x303e], [0x3041, 0x33ff], [0x3400, 0x4dbf], [0x4e00, 0x9fff], [0xa000, 0xa4cf],
  [0xac00, 0xd7a3], [0xf900, 0xfaff], [0xfe30, 0xfe4f], [0xff00, 0xff60], [0xffe0, 0xffe6], [0x20000, 0x3fffd],
];
const graphemeSegmenter = new Intl.Segmenter(undefined, { granularity: 'grapheme' });

/**
 * Quita las secuencias de color y de cursor.
 * @param {string} text
 * @returns {string}
 */
export function stripAnsi(text) {
  return String(text).replace(ANSI_ESCAPE_PATTERN, '');
}

/**
 * Texto para comparar al filtrar: sin escapes, sin acentos y en minúsculas (`México` → `mexico`).
 * @param {string} text
 * @returns {string}
 */
export function normalizeForMatch(text) {
  return stripAnsi(text).normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
}

/**
 * Celdas que ocupa un grapheme: 2 para emojis con presentación de emoji, banderas y CJK; 0 para marcas
 * sueltas; 1 para el resto.
 * @param {string} grapheme
 * @returns {number}
 */
export function graphemeWidth(grapheme) {
  if (grapheme === '' || /^[\p{M}​-‏]+$/u.test(grapheme)) return 0;
  if (/\p{Emoji_Presentation}|️|\p{Regional_Indicator}/u.test(grapheme)) return 2;
  const codePoint = grapheme.codePointAt(0);
  return WIDE_CODE_POINT_RANGES.some(([start, end]) => codePoint >= start && codePoint <= end) ? 2 : 1;
}

/**
 * Celdas visibles de un texto, sin contar los escapes.
 * @param {string} text
 * @returns {number}
 */
export function visibleWidth(text) {
  let width = 0;
  for (const { segment } of graphemeSegmenter.segment(stripAnsi(text))) width += graphemeWidth(segment);
  return width;
}

/**
 * Corta un texto, con o sin color, para que entre en `width` celdas. Los escapes se copian enteros y, si se
 * cortó un texto pintado, se cierra el color. Lo cortado termina en `…`.
 * @param {string} text
 * @param {number} width
 * @returns {string}
 */
export function truncateToWidth(text, width) {
  if (visibleWidth(text) <= width) return text;
  const limit = Math.max(0, width - 1);
  let result = '';
  let usedWidth = 0;
  let painted = false;
  let rest = String(text);
  while (rest) {
    const escape = rest.match(ANSI_ESCAPE_AT_START);
    if (escape) {
      result += escape[0];
      painted = true;
      rest = rest.slice(escape[0].length);
      continue;
    }
    const nextEscape = rest.search(/\x1b/);
    const plainPart = nextEscape === -1 ? rest : rest.slice(0, Math.max(1, nextEscape));
    for (const { segment } of graphemeSegmenter.segment(plainPart)) {
      const segmentWidth = graphemeWidth(segment);
      if (usedWidth + segmentWidth > limit) return `${result}${painted ? RESET : ''}${width > 0 ? ELLIPSIS : ''}`;
      result += segment;
      usedWidth += segmentWidth;
    }
    rest = rest.slice(plainPart.length);
  }
  return result;
}

/**
 * Unifica los saltos antes de medir las filas. Intl.Segmenter agrupa CRLF en un solo grafema.
 * @param {string} text
 * @returns {string}
 */
export function normalizeLineBreaks(text) {
  return String(text).replace(/\r\n?/g, '\n');
}

/** Ajusta por grafemas sin perder datos ni saltos explícitos. */
export function physicalLines(text, width) {
  const lines = [''];
  let used = 0;
  for (const { segment } of graphemeSegmenter.segment(normalizeLineBreaks(stripAnsi(text)))) {
    const cells = graphemeWidth(segment);
    if (segment === '\n' || (used && used + cells > width)) {
      lines.push('');
      used = 0;
    }
    if (segment !== '\n') {
      lines[lines.length - 1] += segment;
      used += cells;
    }
  }
  return lines;
}

/**
 * Ajusta por palabras sin contar escapes. Los encabezados pueden partir palabras largas por grafema.
 * @param {string} text
 * @param {number} width
 * @param {{measure?: (word: string) => number, splitLong?: boolean}} [options]
 * @returns {string[]}
 */
export function wordLines(text, width, { measure = visibleWidth, splitLong = false } = {}) {
  const lines = [];
  let current = '';
  let used = 0;
  for (const word of stripAnsi(text).trim().split(/\s+/u)) {
    const cells = measure(word);
    if (current && used + 1 + cells <= width) {
      current += ' ' + word;
      used += 1 + cells;
      continue;
    }
    if (current) lines.push(current);
    if (splitLong && cells > width) {
      const parts = physicalLines(word, width);
      current = parts.pop();
      for (const part of parts) lines.push(part);
      used = measure(current);
    } else {
      current = word;
      used = cells;
    }
  }
  lines.push(current);
  return lines;
}

/** Recorta el fondo del panel sin partir glifos que cruzan sus bordes. */
export function cellSlice(text, start, end) {
  let result = '';
  let column = 0;
  for (const { segment } of graphemeSegmenter.segment(stripAnsi(text))) {
    const following = column + graphemeWidth(segment);
    const overlap = Math.min(end, following) - Math.max(start, column);
    if (overlap > 0) result += start <= column && following <= end ? segment : ' '.repeat(overlap);
    column = following;
  }
  return result;
}
