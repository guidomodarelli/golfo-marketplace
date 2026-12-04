#!/usr/bin/env node
/**
 * Regenera la parte generada de catalog.json: los nombres de cada país con bandera (`countries`) y los códigos de
 * región viejos o alias que apuntan a uno vigente (`regionAliases`). Los saca de `Intl` de Node una sola vez: así
 * catalog.mjs no depende de `Intl` al cargar, y un script de otro lenguaje copia sus constantes de un JSON legible.
 *
 * Lo que se edita a mano vive en el mismo JSON y este script lo conserva tal cual: `categories`,
 * `extraCountryNames` y `nonFlagRegionCodes`.
 *
 * Uso: node build-catalog.mjs           reescribe catalog.json
 *      node build-catalog.mjs --check   sale con 1 si catalog.json no está al día (para la CI)
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export const CATALOG_FILE = fileURLToPath(new URL('./catalog.json', import.meta.url));
export const EXIT_OK = 0;
export const EXIT_OUTDATED = 1;
export const EXIT_USAGE = 2;

const COUNTRY_NAME_LOCALES = ['es', 'en'];
const LETTERS = [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ'];

/** La misma normalización que documenta catalog.json: NFD sin diacríticos, sin espacios de más y en minúsculas. */
export function normalizeValue(value) {
  return String(value).normalize('NFD').replace(/\p{Diacritic}/gu, '').trim().toLowerCase();
}

/** El código vigente de una región según CLDR: `UK` → `GB`, `FX` → `FR`; el mismo código si ya es el vigente. */
function canonicalRegion(code) {
  try {
    return new Intl.Locale(`und-${code}`).region ?? code;
  } catch {
    return code;
  }
}

/**
 * Arma `countries` y `regionAliases` a partir de Intl. Un código entra a `countries` si Intl le da un nombre real, es
 * su propia forma canónica y no está en `nonFlagRegionCodes`; un alias entra a `regionAliases` si su vigente tiene
 * bandera, tenga o no nombre propio.
 * @param {string[]} nonFlagRegionCodes Códigos que Intl nombra pero no tienen bandera RGI.
 */
export function buildGeneratedSections(nonFlagRegionCodes) {
  const excluded = new Set(nonFlagRegionCodes);
  const displayNames = COUNTRY_NAME_LOCALES.map((locale) => new Intl.DisplayNames([locale], { type: 'region', fallback: 'none' }));
  const countries = {};
  const aliases = {};
  for (const code of LETTERS.flatMap((first) => LETTERS.map((second) => first + second))) {
    if (excluded.has(code)) continue;
    // El alias va antes que el nombre: códigos retirados como `QU` (→ EU) o `FQ` no tienen nombre en Intl.
    const canonical = canonicalRegion(code);
    if (canonical !== code) {
      aliases[code] = canonical;
      continue;
    }
    const localized = displayNames.map((names) => names.of(code)).filter((name) => name && name !== code);
    if (localized.length > 0) countries[code] = [...new Set(localized.map(normalizeValue))];
  }
  const regionAliases = Object.fromEntries(Object.entries(aliases).filter(([, canonical]) => canonical in countries));
  return { countries, regionAliases };
}

/** JSON con 2 espacios, pero cada lista de textos en una sola línea para que un país ocupe una línea. */
export function formatCatalog(catalog) {
  return `${JSON.stringify(catalog, null, 2).replace(/\[\n\s+("(?:[^"\\]|\\.)*"(?:,\n\s+"(?:[^"\\]|\\.)*")*)\n\s+\]/g, (match, items) => `[${items.split(/,\n\s+/).join(', ')}]`)}\n`;
}

/** El catálogo completo: lo editado a mano tal cual, con la parte generada al día. */
export function rebuildCatalog(current) {
  return { ...current, ...buildGeneratedSections(current.nonFlagRegionCodes ?? []) };
}

function main(argv) {
  const unknown = argv.filter((argument) => argument !== '--check');
  if (unknown.length > 0) {
    process.stderr.write(`✖ build-catalog: argumento desconocido «${unknown[0]}». Uso: node build-catalog.mjs [--check]\n`);
    return EXIT_USAGE;
  }
  const currentText = readFileSync(CATALOG_FILE, 'utf8');
  const expectedText = formatCatalog(rebuildCatalog(JSON.parse(currentText)));
  if (argv.includes('--check')) {
    if (currentText === expectedText) return EXIT_OK;
    process.stderr.write(`✖ build-catalog: ${CATALOG_FILE} no está al día con Intl de Node ${process.version}. Correr node build-catalog.mjs.\n`);
    return EXIT_OUTDATED;
  }
  writeFileSync(CATALOG_FILE, expectedText);
  process.stdout.write(`✔ build-catalog: ${CATALOG_FILE} al día.\n`);
  return EXIT_OK;
}

if (process.argv[1] && resolve(fileURLToPath(import.meta.url)) === resolve(process.argv[1])) {
  process.exitCode = main(process.argv.slice(2));
}
