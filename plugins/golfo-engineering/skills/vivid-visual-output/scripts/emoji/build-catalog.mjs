#!/usr/bin/env node
/**
 * Regenera la parte generada de catalog.json: los nombres de cada país con bandera (`countries`) y los códigos de
 * región viejos o alias que apuntan a uno vigente (`regionAliases`) y los rangos Unicode que usan los verificadores
 * (`unicodeRanges`). Los saca de `Intl` y de las regex Unicode de Node una sola vez, así las versiones de PowerShell,
 * Python y bash leen los mismos datos sin depender de un `Intl` propio.
 *
 * Lo que se edita a mano vive en el mismo JSON y este script lo conserva tal cual: `categories`,
 * `extraCountryNames` y `nonFlagRegionCodes`.
 *
 * También genera catalog-data.sh, los mismos datos como funciones `case` y arrays de bash, con las tablas Unicode que
 * bash no trae (minúsculas, diacríticos, letras y espacios): así catalog.sh y verify.sh corren en Bash 3.2 o más nuevo
 * sin leer JSON ni depender del locale. Y catalog_data.py, las mismas tablas para catalog.py y verify.py: Python trae
 * `unicodedata` y `str.lower()`, pero con la versión de Unicode de cada Python, que no siempre es la del ICU de Node.
 *
 * Uso: node build-catalog.mjs           reescribe catalog.json, catalog-data.sh y catalog_data.py
 *      node build-catalog.mjs --check   sale con 1 si alguno no está al día (para la CI)
 */
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export const CATALOG_FILE = fileURLToPath(new URL('./catalog.json', import.meta.url));
export const BASH_DATA_FILE = fileURLToPath(new URL('./catalog-data.sh', import.meta.url));
export const PYTHON_DATA_FILE = fileURLToPath(new URL('./catalog_data.py', import.meta.url));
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

const LAST_CODE_POINT = 0x10ffff;
const GRAPHEME_SEGMENTER = new Intl.Segmenter('en', { granularity: 'grapheme' });

/** Cantidad de graphemes de TEXT según Intl.Segmenter. */
function graphemeCount(text) {
  return [...GRAPHEME_SEGMENTER.segment(text)].length;
}

/** Un objeto con `test(character)` como el de una regex, para usar una clase de Intl.Segmenter como patrón. */
function segmenterClass(predicate) {
  return { test: predicate };
}
const SURROGATES = [0xd800, 0xdfff];
/** Propiedades Unicode que .NET, bash y Python no exponen: los verificadores de esos lenguajes las leen del JSON. */
const UNICODE_PROPERTY_PATTERNS = {
  // Se dibuja como emoji (ancho 2) sin U+FE0F: la regla `wide-presentation` del verificador.
  emojiPresentation: /^\p{Emoji_Presentation}$/u,
  // Cuenta como emoji al separar el prefijo de una etiqueta: pictográficos e indicadores regionales (banderas).
  pictographic: /^(?:\p{Extended_Pictographic}|\p{Regional_Indicator})$/u,
  // Final_Sigma de toLowerCase(): «Σ» pasa a «ς» si antes hay una letra con caso y después no, saltando los
  // Case_Ignorable. .NET no lo aplica y bash pasa a minúsculas de a un code point.
  cased: /^\p{Cased}$/u,
  caseIgnorable: /^\p{Case_Ignorable}$/u,
  // Clases de Grapheme_Cluster_Break que las regex de JavaScript no exponen: salen de Intl.Segmenter, así cada versión
  // corta los graphemes igual que Node. Control corta antes y después (GB4, GB5); SpacingMark se junta con lo anterior
  // (GB9a) y Prepend con lo que sigue (GB9b).
  graphemeControl: segmenterClass((character) => graphemeCount(`a${character}\u0301`) === 3),
  spacingMark: segmenterClass((character) => graphemeCount(`a${character}`) === 1 && !/^(?:\p{Grapheme_Extend}|\p{Emoji_Modifier}|\u200d)$/u.test(character)),
  prepend: segmenterClass((character) => graphemeCount(`${character}a`) === 1),
};

/** Los rangos de code points que cumplen el patrón, en hexadecimal: `"1F300-1F5FF"`, o `"231A"` si es uno solo. */
export function codePointRanges(pattern) {
  const hex = (codePoint) => codePoint.toString(16).toUpperCase().padStart(4, '0');
  const ranges = [];
  let start = -1;
  const close = (end) => {
    if (start >= 0) ranges.push(start === end ? hex(start) : `${hex(start)}-${hex(end)}`);
    start = -1;
  };
  for (let codePoint = 0; codePoint <= LAST_CODE_POINT; codePoint += 1) {
    if (codePoint >= SURROGATES[0] && codePoint <= SURROGATES[1]) {
      close(codePoint - 1);
      continue;
    }
    const matches = pattern.test(String.fromCodePoint(codePoint));
    if (matches && start < 0) start = codePoint;
    if (!matches) close(codePoint - 1);
  }
  close(LAST_CODE_POINT);
  return ranges;
}

/** `unicodeRanges` del catálogo: cada propiedad con sus rangos, sacados de las regex Unicode de Node. */
export function buildUnicodeRanges() {
  return Object.fromEntries(Object.entries(UNICODE_PROPERTY_PATTERNS).map(([name, pattern]) => [name, codePointRanges(pattern)]));
}

/** JSON con 2 espacios, pero cada lista de textos en una sola línea para que un país ocupe una línea. */
export function formatCatalog(catalog) {
  return `${JSON.stringify(catalog, null, 2).replace(/\[\n\s+("(?:[^"\\]|\\.)*"(?:,\n\s+"(?:[^"\\]|\\.)*")*)\n\s+\]/g, (match, items) => `[${items.split(/,\n\s+/).join(', ')}]`)}\n`;
}

/** El catálogo completo: lo editado a mano tal cual, con la parte generada al día. */
export function rebuildCatalog(current) {
  return { ...current, ...buildGeneratedSections(current.nonFlagRegionCodes ?? []), unicodeRanges: buildUnicodeRanges() };
}

/**
 * Tablas Unicode de catalog-data.sh y catalog_data.py: bash no tiene clases de caracteres que no dependan del locale y
 * las de Python siguen su propia versión de Unicode. Cada una es la misma regex que usan catalog.mjs y verify.mjs, así
 * las otras versiones deciden igual que la de Node.
 */
const TABLE_RANGE_PATTERNS = {
  PRESENTATION: UNICODE_PROPERTY_PATTERNS.emojiPresentation,
  PICTOGRAPHIC: UNICODE_PROPERTY_PATTERNS.pictographic,
  // Grapheme_Cluster_Break=Extend: marcas combinantes, selectores de variación, etiquetas y tonos de piel.
  EXTEND: /^(?:\p{Grapheme_Extend}|\p{Emoji_Modifier})$/u,
  WORD: /^[\p{L}\p{N}]$/u,
  WHITESPACE: /^\s$/u,
  DIACRITIC: /^\p{Diacritic}$/u,
  CASED: UNICODE_PROPERTY_PATTERNS.cased,
  CASE_IGNORABLE: UNICODE_PROPERTY_PATTERNS.caseIgnorable,
  CONTROL: UNICODE_PROPERTY_PATTERNS.graphemeControl,
  SPACING_MARK: UNICODE_PROPERTY_PATTERNS.spacingMark,
  PREPEND: UNICODE_PROPERTY_PATTERNS.prepend,
};
// Sílabas hangul precompuestas: su NFD (jamos) lo calculan catalog.sh y catalog.py con la fórmula de Unicode, sin tabla.
const HANGUL_SYLLABLES = [0xac00, 0xd7a3];

function forEachCodePoint(callback) {
  for (let codePoint = 0; codePoint <= LAST_CODE_POINT; codePoint += 1) {
    if (codePoint < SURROGATES[0] || codePoint > SURROGATES[1]) callback(codePoint, String.fromCodePoint(codePoint));
  }
}

/** Un texto entre comillas simples de bash: `it's` → `'it'\''s'`. */
function bashQuote(text) {
  return `'${String(text).replaceAll("'", "'\\''")}'`;
}

/** Una función `case` que deja en REPLY el valor de la clave, o sale con 1 si no la tiene. Agrupa las claves por valor. */
function bashCaseFunction(name, comment, entries) {
  const keysByValue = new Map();
  for (const [key, value] of entries) keysByValue.set(value, [...(keysByValue.get(value) ?? []), key]);
  const branches = [...keysByValue].map(([value, keys]) => `    ${keys.map(bashQuote).join('|')}) REPLY=${bashQuote(value)} ;;`);
  return [`# ${comment}`, `${name}() {`, '  case $1 in', ...branches, '    *) return 1 ;;', '  esac', '}'].join('\n');
}

/** Rangos de code points que cumplen el patrón, en dos arrays de decimales ordenados (inicios y finales). */
function rangeBounds(pattern) {
  const starts = [];
  const ends = [];
  let start = -1;
  forEachCodePoint((codePoint, character) => {
    const matches = pattern.test(character);
    if (matches && start < 0) start = codePoint;
    if (matches && (codePoint === LAST_CODE_POINT || codePoint === SURROGATES[0] - 1)) {
      starts.push(start);
      ends.push(codePoint);
      start = -1;
    } else if (!matches && start >= 0) {
      starts.push(start);
      ends.push(codePoint - 1);
      start = -1;
    }
  });
  return { starts, ends };
}

/** Los rangos del patrón como dos arrays de bash (inicios y finales), para su búsqueda binaria. */
function bashRangeArrays(name, pattern) {
  const { starts, ends } = rangeBounds(pattern);
  const wrap = (values) => values.join(' ').replace(/(.{1,110})(?: |$)/g, '$1\n  ').trimEnd();
  return `EMOJI_${name}_STARTS=(\n  ${wrap(starts)}\n)\nEMOJI_${name}_ENDS=(\n  ${wrap(ends)}\n)`;
}

/**
 * Lo que necesitan las versiones sin `Intl` para buscar un valor: alias, nombres de países y las tablas de mayúsculas,
 * minúsculas y NFD sin diacríticos, con cada code point en decimal.
 */
function lookupTables(catalog) {
  const categories = Object.keys(catalog.categories);
  const aliases = categories.flatMap((category) =>
    Object.entries(catalog.categories[category]).flatMap(([emoji, names]) => names.map((alias) => [`${category}:${alias}`, emoji])),
  );
  const countryNames = new Map([
    ...Object.entries(catalog.countries).flatMap(([code, names]) => names.map((name) => [name, code])),
    ...Object.entries(catalog.extraCountryNames),
  ]);
  // Va tabulado todo code point cuyo NFD sin diacríticos y en minúsculas no sale de quitarlo si es diacrítico o de
  // pasarlo a minúsculas: letras precompuestas de cualquier alfabeto (á → a, Ά → α, Å → å) y equivalentes canónicos.
  const fold = [];
  forEachCodePoint((codePoint, character) => {
    if (codePoint >= HANGUL_SYLLABLES[0] && codePoint <= HANGUL_SYLLABLES[1]) return;
    const folded = character.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();
    const fallback = TABLE_RANGE_PATTERNS.DIACRITIC.test(character) ? '' : character.toLowerCase();
    if (folded !== fallback) fold.push([String(codePoint), folded]);
  });
  const lower = [];
  const upperAscii = [];
  forEachCodePoint((codePoint, character) => {
    const lowered = character.toLowerCase();
    if (lowered !== character) lower.push([String(codePoint), lowered]);
    const uppered = character.toUpperCase();
    if (codePoint > 0x7f && /^[A-Z]+$/.test(uppered)) upperAscii.push([String(codePoint), uppered]);
  });
  return { categories, aliases, countryNames, fold, lower, upperAscii };
}

/** catalog-data.sh: los datos de catalog.json y las tablas Unicode, listos para `source` desde Bash 3.2 o más nuevo. */
export function formatBashData(catalog) {
  const { categories, aliases, countryNames, fold, lower, upperAscii } = lookupTables(catalog);
  const catalogEntries = categories.flatMap((category) => Object.keys(catalog.categories[category]).flatMap((emoji) => [category, emoji]));
  return `${[
    `# Generado por build-catalog.mjs desde catalog.json y las tablas Unicode de Node: no editar a mano.`,
    `# Lo cargan catalog.sh y verify.sh. Bash 3.2 o más nuevo: sin arrays asociativos, todo en funciones case y arrays.`,
    '# shellcheck disable=SC2034',
    '',
    `EMOJI_CATEGORY_NAMES=(${categories.map(bashQuote).join(' ')})`,
    '# Pares categoría y emoji, en el orden de catalog.json: verify.sh revisa cada emoji del catálogo.',
    `EMOJI_CATALOG_ENTRIES=(\n  ${catalogEntries.map(bashQuote).join(' ')}\n)`,
    '',
    bashCaseFunction('_emoji_alias', '"categoría:alias normalizado" -> emoji.', aliases),
    '',
    bashCaseFunction('_emoji_country_code_for_name', 'Nombre de país normalizado (español, inglés o de uso común) -> código ISO.', countryNames),
    '',
    bashCaseFunction('_emoji_region_alias', 'Código de región viejo o alias -> código vigente con bandera.', Object.entries(catalog.regionAliases)),
    '',
    '# Sale con 0 si el código ISO tiene bandera RGI.',
    `_emoji_is_country_code() {\n  case $1 in\n    ${Object.keys(catalog.countries).join('|')}) return 0 ;;\n  esac\n  return 1\n}`,
    '',
    bashCaseFunction('_emoji_fold_code_point', 'Code point decimal -> NFD sin diacríticos y en minúsculas, cuando no sale de las otras tablas.', fold),
    '',
    bashCaseFunction('_emoji_lower_code_point', 'Code point decimal -> su minúscula (toLowerCase).', lower),
    '',
    bashCaseFunction('_emoji_upper_ascii_code_point', 'Code point decimal no ASCII cuya mayúscula son letras ASCII (ı -> I, ﬆ -> ST).', upperAscii),
    '',
    ...Object.entries(TABLE_RANGE_PATTERNS).flatMap(([name, pattern]) => [bashRangeArrays(name, pattern), '']),
  ].join('\n').trimEnd()}\n`;
}

/**
 * Un literal de Python con el mismo valor: el string de JSON.stringify lo es (escapa los controles con \n, \t o \u00XX
 * y deja tal cual el resto, también los caracteres fuera del BMP), salvo «\u2028» y «\u2029», que JSON deja crudos y
 * un editor puede tomar como fin de línea.
 */
function pythonString(text) {
  return JSON.stringify(String(text)).replace(/[\u2028\u2029]/g, (character) => `\\u${character.codePointAt(0).toString(16)}`);
}

/** Una lista de literales de Python, de a varios por línea: `[\n    a, b,\n    c,\n]`. */
function pythonList(items, opening = '[', closing = ']') {
  if (items.length === 0) return `${opening}${closing}`;
  const lines = [];
  let line = '';
  for (const item of items) {
    const piece = `${item},`;
    if (line && line.length + 1 + piece.length > 112) {
      lines.push(line);
      line = piece;
    } else line = line ? `${line} ${piece}` : piece;
  }
  lines.push(line);
  return `${opening}\n${lines.map((text) => `    ${text}`).join('\n')}\n${closing}`;
}

/** Un dict de Python con claves en el orden de ENTRIES ([clave, valor] ya convertidos a literal). */
function pythonDict(entries) {
  return pythonList(entries.map(([key, value]) => `${key}: ${value}`), '{', '}');
}

/** catalog_data.py: los datos de catalog.json y las tablas Unicode como constantes de Python 3.9 o más nuevo. */
export function formatPythonData(catalog) {
  const { categories, aliases, countryNames, fold, lower, upperAscii } = lookupTables(catalog);
  const catalogEntries = categories.flatMap((category) => Object.keys(catalog.categories[category]).map((emoji) => `(${pythonString(category)}, ${pythonString(emoji)})`));
  const codePointMap = (entries) => pythonDict(entries.map(([codePoint, value]) => [codePoint, pythonString(value)]));
  const textMap = (entries) => pythonDict([...entries].map(([key, value]) => [pythonString(key), pythonString(value)]));
  const ranges = Object.entries(TABLE_RANGE_PATTERNS).map(([name, pattern]) => {
    const { starts, ends } = rangeBounds(pattern);
    return `${name}_STARTS = ${pythonList(starts, '(', ')')}\n${name}_ENDS = ${pythonList(ends, '(', ')')}`;
  });
  return `${[
    '"""Generado por build-catalog.mjs desde catalog.json y las tablas Unicode de Node: no editar a mano.',
    '',
    'Lo cargan catalog.py y verify.py. Las tablas reemplazan a unicodedata y str.lower(), que siguen la versión de Unicode',
    'de cada Python: con estas, todas deciden igual que Node.',
    '"""',
    '',
    `CATEGORY_NAMES = ${pythonList(categories.map(pythonString), '(', ')')}`,
    '',
    '# Pares categoría y emoji, en el orden de catalog.json: verify.py revisa cada emoji del catálogo.',
    `CATALOG_ENTRIES = ${pythonList(catalogEntries, '(', ')')}`,
    '',
    '# "categoría:alias normalizado" -> emoji.',
    `ALIASES = ${textMap(aliases)}`,
    '',
    '# Nombre de país normalizado (español, inglés o de uso común) -> código ISO.',
    `COUNTRY_CODE_FOR_NAME = ${textMap(countryNames)}`,
    '',
    '# Código de región viejo o alias -> código vigente con bandera.',
    `REGION_ALIASES = ${textMap(Object.entries(catalog.regionAliases))}`,
    '',
    '# Códigos ISO con bandera RGI.',
    `COUNTRY_CODES = frozenset(${pythonList(Object.keys(catalog.countries).map(pythonString), '(', ')')})`,
    '',
    '# Code point -> NFD sin diacríticos y en minúsculas, cuando no sale de las otras tablas.',
    `FOLD = ${codePointMap(fold)}`,
    '',
    '# Code point -> su minúscula (toLowerCase).',
    `LOWER = ${codePointMap(lower)}`,
    '',
    '# Code point no ASCII cuya mayúscula son letras ASCII (ı -> I, ﬆ -> ST).',
    `UPPER_ASCII = ${codePointMap(upperAscii)}`,
    '',
    '# Rangos de cada propiedad Unicode: inicios y finales ordenados, para la búsqueda binaria.',
    ...ranges.flatMap((block) => [block, '']),
  ].join('\n').trimEnd()}\n`;
}

function main(argv) {
  const unknown = argv.filter((argument) => argument !== '--check');
  if (unknown.length > 0) {
    process.stderr.write(`✖ build-catalog: argumento desconocido «${unknown[0]}». Uso: node build-catalog.mjs [--check]\n`);
    return EXIT_USAGE;
  }
  const catalog = rebuildCatalog(JSON.parse(readFileSync(CATALOG_FILE, 'utf8')));
  const outputs = [
    [CATALOG_FILE, formatCatalog(catalog)],
    [BASH_DATA_FILE, formatBashData(catalog)],
    [PYTHON_DATA_FILE, formatPythonData(catalog)],
  ];
  if (argv.includes('--check')) {
    const outdated = outputs.filter(([file, expected]) => !existsSync(file) || readFileSync(file, 'utf8') !== expected).map(([file]) => file);
    if (outdated.length === 0) return EXIT_OK;
    process.stderr.write(`✖ build-catalog: ${outdated.join(' y ')} no está al día con Node ${process.version}. Correr node build-catalog.mjs.\n`);
    return EXIT_OUTDATED;
  }
  for (const [file, expected] of outputs) {
    writeFileSync(file, expected);
    process.stdout.write(`✔ build-catalog: ${file} al día.\n`);
  }
  return EXIT_OK;
}

if (process.argv[1] && resolve(fileURLToPath(import.meta.url)) === resolve(process.argv[1])) {
  process.exitCode = main(process.argv.slice(2));
}
