#!/usr/bin/env node
// Genera width-data.json: los rangos de code points que el kit de terminal (kit.mjs y kit.py) mide con 0 o con 2
// columnas, y los de las marcas que ocupan espacio (Mc, como la i de कि), que se pegan a su base sin sumar ancho.
// Node y Python leen la misma tabla, así que miden igual sin depender de la versión de Unicode de cada
// runtime (`unicodedata` de Python cambia con cada versión; Node no trae East_Asian_Width).
//
//   node build-width-data.mjs          reescribe width-data.json
//   node build-width-data.mjs --check  sale con 1 si el archivo no coincide con lo que se generaría
//
// Las propiedades salen de las expresiones regulares Unicode del Node que lo corre; la versión de Unicode queda
// anotada en el archivo. Volver a generarlo solo cuando se quiera adoptar una versión más nueva.

import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const DIRECTORY = dirname(fileURLToPath(import.meta.url));
// En el repo la tabla de acá es una copia de la de shared/: se escribe la fuente y después `pnpm sync-shared-files`.
const SHARED_FILE = join(DIRECTORY, '../../../../../../shared/tools/cli-audit/width-data.json');
const OUTPUT_FILE = existsSync(SHARED_FILE) ? SHARED_FILE : join(DIRECTORY, 'width-data.json');
const MAXIMUM_CODE_POINT = 0x10ffff;

// Anchas en la terminal aunque no sean emoji: Hangul Jamo inicial, CJK, Hangul, compatibilidad CJK, formas anchas y
// los planos ideográficos. Es la lista de East_Asian_Width W y F que dibujan las terminales comunes.
const WIDE_BLOCKS = [
  [0x1100, 0x115f], [0x2e80, 0x303e], [0x3041, 0x33ff], [0x3400, 0x4dbf], [0x4e00, 0x9fff], [0xa000, 0xa4cf],
  [0xac00, 0xd7a3], [0xf900, 0xfaff], [0xfe30, 0xfe4f], [0xff00, 0xff60], [0xffe0, 0xffe6], [0x20000, 0x2fffd],
  [0x30000, 0x3fffd],
];

/** Rangos `[desde, hasta]` de los code points que cumplen `test`, contiguos y ordenados. */
function rangesMatching(test) {
  const ranges = [];
  for (let codePoint = 0; codePoint <= MAXIMUM_CODE_POINT; codePoint += 1) {
    if (codePoint >= 0xd800 && codePoint <= 0xdfff) continue; // sustitutos: no son caracteres
    if (!test(String.fromCodePoint(codePoint))) continue;
    const last = ranges[ranges.length - 1];
    if (last && last[1] === codePoint - 1) last[1] = codePoint;
    else ranges.push([codePoint, codePoint]);
  }
  return ranges;
}

/** Une rangos solapados o contiguos. */
function mergeRanges(ranges) {
  const sorted = [...ranges].map((range) => [...range]).sort((left, right) => left[0] - right[0]);
  const merged = [];
  for (const range of sorted) {
    const last = merged[merged.length - 1];
    if (last && range[0] <= last[1] + 1) last[1] = Math.max(last[1], range[1]);
    else merged.push(range);
  }
  return merged;
}

export function buildWidthData() {
  const emojiPresentation = /\p{Emoji_Presentation}/u;
  const combining = /[\p{Mn}\p{Me}]/u;
  const spacingMark = /\p{Mc}/u;
  return {
    unicode: process.versions.unicode,
    combining: rangesMatching((character) => combining.test(character)),
    spacing: rangesMatching((character) => spacingMark.test(character)),
    wide: mergeRanges([...WIDE_BLOCKS, ...rangesMatching((character) => emojiPresentation.test(character))]),
  };
}

/** El JSON con un rango por línea, para que un cambio de versión se lea en el diff. */
export function formatWidthData(data) {
  const rangeLines = (ranges) => ranges.map((range) => `    ${JSON.stringify(range)}`).join(',\n');
  return `{\n  "unicode": ${JSON.stringify(data.unicode)},\n  "combining": [\n${rangeLines(data.combining)}\n  ],\n  "spacing": [\n${rangeLines(data.spacing)}\n  ],\n  "wide": [\n${rangeLines(data.wide)}\n  ]\n}\n`;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const text = formatWidthData(buildWidthData());
  if (process.argv.includes('--check')) {
    let current = '';
    try {
      current = readFileSync(OUTPUT_FILE, 'utf8');
    } catch (readError) {
      console.error(`build-width-data: no se pudo leer ${OUTPUT_FILE}: ${readError.message}`);
      process.exit(1);
    }
    if (current !== text) {
      console.error(`build-width-data: ${OUTPUT_FILE} no coincide con Unicode ${process.versions.unicode}; regeneralo con node build-width-data.mjs`);
      process.exit(1);
    }
    console.log(`build-width-data: ${OUTPUT_FILE} al día (Unicode ${process.versions.unicode})`);
  } else {
    writeFileSync(OUTPUT_FILE, text);
    console.log(`build-width-data: escribí ${OUTPUT_FILE} (Unicode ${process.versions.unicode})`);
  }
}
