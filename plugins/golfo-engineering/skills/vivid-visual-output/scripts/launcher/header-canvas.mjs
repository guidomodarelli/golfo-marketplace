/** Rasteriza la fuente de título al tamaño disponible. No accede a la sesión ni al teclado. */
import { readFileSync } from 'node:fs';
import { createCanvas, fittingCanvas } from './effects.mjs';

const DISPLAY_FONT = JSON.parse(readFileSync(new URL('./display-font.json', import.meta.url), 'utf8'));
const DISPLAY_SIZES = [
  { rows: 4, minScale: 1, maxScale: 3 },
  { rows: 7, minScale: 1.5, maxScale: 6 },
  { rows: 10, minScale: 3, maxScale: 9 },
];
export const LARGEST_SIZE = DISPLAY_SIZES.length + 1;
const DISPLAY_LIMIT = 180;
const DISPLAY_MARGIN = 2;

/** Unicode intercala los bloques de seis puntos con cuatro caracteres ya existentes. */
function sextant(bits) {
  if (!bits) return ' ';
  if (bits === 21) return '▌';
  if (bits === 42) return '▐';
  if (bits === 63) return '█';
  return String.fromCodePoint(0x1fb00 + bits - 1 - Number(bits > 21) - Number(bits > 42));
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
    const glyphs = Array.from({ length: rows }, (_, row) => Array.from({ length: columns }, (_, column) => {
      let bits = 0;
      for (let i = 0; i < 6; i++) {
        const y = Math.floor((row * 3 + Math.floor(i / 2) + 0.5) * source.length / (rows * 3));
        const x = Math.floor((column * 2 + i % 2 + 0.5) * source[0].length / (columns * 2));
        if (source[y][x] === '1') bits |= 1 << i;
      }
      return sextant(bits);
    }));
    const pixels = glyphs.flatMap((line) => {
      const mask = line.map((cell) => cell !== ' ');
      return [mask, mask];
    });
    return { ...createCanvas(pixels, 0, DISPLAY_MARGIN, size), glyphs };
  }
  return null;
}

/** Escala la máscara de 5×7 antes de animarla. Deja al menos dos tercios del alto fuera del dibujo. */
export function headerCanvas(name, effect, stream, requestedSize) {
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
