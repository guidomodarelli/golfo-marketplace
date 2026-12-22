/** Rasteriza la fuente de título al tamaño disponible. No accede a la sesión ni al teclado. */
import { readFileSync } from 'node:fs';
import { createCanvas, fittingCanvas } from './effects.mjs';

const DISPLAY_FONT = JSON.parse(readFileSync(new URL('./display-font.json', import.meta.url), 'utf8'));
export const HEADER_FONTS = Object.freeze(Object.keys(DISPLAY_FONT.fonts));
export const DEFAULT_FONT = HEADER_FONTS[0];
const DISPLAY_SIZES = [
  { rows: 4, minScale: 1, maxScale: 3 },
  { rows: 7, minScale: 1.5, maxScale: 6 },
  { rows: 10, minScale: 3, maxScale: 9 },
];
export const LARGEST_SIZE = DISPLAY_SIZES.length + 1;
const DISPLAY_LIMIT = 180;
const MINIMUM_STYLED_PIXELS = 8;
const DISPLAY_MARGIN = 2;

/** Unicode intercala los bloques de seis puntos con cuatro caracteres ya existentes. */
function sextant(bits) {
  if (!bits) return ' ';
  if (bits === 21) return '▌';
  if (bits === 42) return '▐';
  if (bits === 63) return '█';
  return String.fromCodePoint(0x1fb00 + bits - 1 - Number(bits > 21) - Number(bits > 42));
}

// Sample on the terminal's 2×3 grid before applying a face. Even a two-row title keeps its dots and cuts.
function stencil(source, width, height, style) {
  const map = Array.from({ length: height }, (_, y) => {
    // Preserve the middle crossbar (E, H, hyphen) when reducing a seven-dot face to six dots.
    const center = style && height < source.length && y === height / 2;
    const row = source[center ? Math.floor(source.length / 2) : Math.floor((y + 0.5) * source.length / height)];
    if (style && width < row.length) {
      const reduced = Array(width).fill(false);
      for (let x = 0; x < row.length; x++) {
        if (row[x] === '1') reduced[Math.floor((x + 0.5) * width / row.length)] = true;
      }
      return reduced;
    }
    return Array.from({ length: width }, (_, x) => row[Math.floor((x + 0.5) * row.length / width)] === '1');
  });
  const thickness = Math.max(1, Math.floor(height / 12));
  return (x, y) => {
    const line = map[y];
    const ink = line[x];
    switch (style) {
      case 'bold': return ink || line[x - thickness];
      case 'inverse': return !ink;
      case 'dots': return ink && (x + y) % 2 === 0;
      case 'lines': return ink && y % 3 !== 1;
      case 'cut': return ink && y !== Math.floor(height / 3) && y !== Math.floor(2 * height / 3);
      case 'shadow': return ink || map[y - thickness]?.[x - thickness * 2];
      case 'outline':
        if (height < 7) return ink || ((y === 0 || y === height - 1) && line[x - 1]);
        return ink && !(line[x - 1] && line[x + 1] && map[y - 1]?.[x] && map[y + 1]?.[x]);
      default: return ink;
    }
  };
}

function rasterize(source, columns, rows, size, margin, style) {
  const lit = stencil(source, columns * 2, rows * 3, style);
  const glyphs = Array.from({ length: rows }, (_, row) => Array.from({ length: columns }, (_, column) => {
    let bits = 0;
    for (let i = 0; i < 6; i++) {
      if (lit(column * 2 + i % 2, row * 3 + Math.floor(i / 2))) bits |= 1 << i;
    }
    return sextant(bits);
  }));
  const pixels = glyphs.flatMap((line) => {
    const mask = line.map((cell) => cell !== ' ');
    return [mask, mask];
  });
  return { ...createCanvas(pixels, 0, margin, size), glyphs };
}

/** Mosaico 2×3 por celda. El motor de efectos conserva una máscara y pinta el carácter completo. */
function mosaicCanvas(name, stream, requestedSize) {
  const letters = [...name.toLowerCase()].map((letter) => DISPLAY_FONT.mosaic[letter]);
  if (!letters.length || letters.some((letter) => !letter)) return null;
  const source = letters[0].map((_, row) => letters.map((letter) => letter[row]).join('00'));
  const width = Math.min(stream.columns || 80, DISPLAY_LIMIT) - 2 * DISPLAY_MARGIN;
  for (let size = requestedSize; size > 1; size--) {
    const { rows } = DISPLAY_SIZES[size - 2];
    if (rows * 3 > stream.rows || width < rows * letters.length * 0.9) continue;
    const columns = Math.min(width, Math.ceil(source[0].length * rows / 14));
    return rasterize(source, columns, rows, size, DISPLAY_MARGIN);
  }
  return null;
}

/**
 * Escala la máscara de 5×7 antes de animarla. Deja al menos dos tercios del alto fuera del dibujo.
 * @param {string} name - Nombre o alias del comando.
 * @param {string} effect - Efecto seleccionado.
 * @param {{columns: number, rows: number}} stream - Espacio disponible para este encabezado.
 * @param {number} requestedSize - Máximo que admite el contenido de la sesión.
 * @returns {object|null} Lienzo que entra en la terminal o null si hace falta usar un alias.
 */
function originalCanvas(name, effect, stream, requestedSize) {
  const width = Math.min(stream.columns || 80, DISPLAY_LIMIT) - 2 * DISPLAY_MARGIN;
  const mosaic = mosaicCanvas(name, stream, requestedSize);
  if (mosaic) return mosaic;
  const glyphs = [...name.toLowerCase()].map((letter) => DISPLAY_FONT.compact[letter]);
  if (!glyphs.length || glyphs.some((glyph) => !glyph)) return null;
  const units = (glyphs[0][0].length + 1) * glyphs.length - 1;
  for (let size = requestedSize; size > 1; size--) {
    const { rows, minScale, maxScale } = DISPLAY_SIZES[size - 2];
    const pixelWidth = Math.min(maxScale * units, width);
    if (pixelWidth < minScale * units || rows * 3 > stream.rows) continue;
    const pixels = Array.from({ length: rows * 2 }, (_, index) => {
      const source = Math.floor(index * glyphs[0].length / (rows * 2));
      const bits = glyphs.map((glyph) => glyph[source]).join('0');
      return Array.from({ length: pixelWidth }, (_, column) => bits[Math.floor(column * units / pixelWidth)] === '1');
    });
    return createCanvas(pixels, 0, DISPLAY_MARGIN, size);
  }
  return fittingCanvas(name, effect, { terminalColumns: stream.columns, uniformSize: true, compact: true, requestedSize: 1 });
}

/**
 * Renders any face into the original title bounds. A preview cannot move the prompt or change its page size.
 * @param {string} name - Tool name or short alias.
 * @param {string} effect - Active animation.
 * @param {{columns: number, rows: number}} stream - Available area.
 * @param {number} requestedSize - Maximum title size.
 * @param {string} [font] - Face from display-font.json.
 * @returns {object|null} Effect canvas, or null if the name cannot fit.
 */
export function headerCanvas(name, effect, stream, requestedSize, font = DEFAULT_FONT) {
  const canvas = originalCanvas(name, effect, stream, requestedSize);
  if (!canvas || font === DEFAULT_FONT || !HEADER_FONTS.includes(font)) return canvas;
  const { alphabet: family, style: fullStyle = 'plain', smallStyle = fullStyle } = DISPLAY_FONT.fonts[font];
  // Una trama, un corte o una sombra necesitan más puntos de los que hay en dos filas: ahí queda la letra lisa.
  const style = canvas.pixelHeight < MINIMUM_STYLED_PIXELS ? smallStyle : fullStyle;
  const alphabet = DISPLAY_FONT[family];
  const letters = [...name.toLowerCase()].map(letter => alphabet[letter]);
  const source = letters[0].map((_, row) => letters.map(letter => letter[row]).join('0'));
  if (style === 'inverse') {
    const border = '0'.repeat(source[0].length + 2);
    source.forEach((line, index) => { source[index] = '0' + line + '0'; });
    source.unshift(border);
    source.push(border);
  }
  return rasterize(source, canvas.pixelWidth, canvas.pixelHeight / 2, canvas.size, canvas.marginColumns, style);
}
