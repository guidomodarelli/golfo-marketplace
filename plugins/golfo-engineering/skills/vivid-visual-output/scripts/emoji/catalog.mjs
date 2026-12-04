/**
 * Catálogo de emojis por valor: el emoji que cualquiera asocia a un valor concreto (un país, un entorno, un sistema
 * operativo, un tipo de archivo), para ponerlo delante de la palabra en opciones fijas, filas de tabla y resúmenes.
 * Las reglas de cuándo usarlos viven en references/terminal.md («Emojis»); este módulo las aplica:
 *
 * - `emojiFor(value)` busca el emoji de un valor, o null si no tiene uno obvio.
 * - `decorateGroup(values)` decora un grupo entero o ninguno: si a un valor le falta, ninguno lleva.
 * - Sin color (`color: false`), no decora: queda la palabra.
 *
 * Sin dependencias: solo Node 18+ (`Intl.DisplayNames` para los nombres de países).
 */

/** Las categorías del catálogo. Cada una mapea alias normalizados (sin acentos, en minúsculas) a un emoji. */
export const EMOJI_CATEGORIES = Object.freeze({
  environment: {
    '🧪': ['test', 'tests', 'testing', 'qa', 'staging', 'stage', 'sandbox', 'release', 'rc', 'preprod', 'pre-prod', 'uat', 'pruebas', 'prueba'],
    '🚨': ['prod', 'production', 'produccion', 'live'],
    '💻': ['dev', 'development', 'desarrollo', 'local'],
  },
  os: {
    '🍎': ['macos', 'mac', 'osx', 'darwin'],
    '🐧': ['linux', 'ubuntu', 'debian', 'fedora', 'arch'],
    '🪟': ['windows', 'win32', 'win'],
    '📱': ['android', 'ios', 'ipados', 'mobile', 'movil'],
  },
  fileType: {
    '📄': ['document', 'documento', 'doc', 'docx', 'pdf', 'txt', 'md', 'markdown'],
    '🎨': ['image', 'imagen', 'png', 'jpg', 'jpeg', 'gif', 'webp', 'svg'],
    '🎬': ['video', 'mp4', 'mov', 'webm'],
    '🎵': ['audio', 'mp3', 'wav', 'ogg', 'flac'],
    '📦': ['archive', 'zip', 'tar', 'tgz', 'gz', 'package', 'paquete'],
    '📊': ['spreadsheet', 'planilla', 'xlsx', 'csv'],
  },
});

/** Sin acentos, en minúsculas y sin espacios de más: «Producción » → «produccion». */
export function normalizeValue(value) {
  return String(value).normalize('NFD').replace(/\p{Diacritic}/gu, '').trim().toLowerCase();
}

const ALIAS_TO_EMOJI = new Map();
for (const [category, emojis] of Object.entries(EMOJI_CATEGORIES)) {
  for (const [emoji, aliases] of Object.entries(emojis)) {
    for (const alias of aliases) ALIAS_TO_EMOJI.set(`${category}:${alias}`, emoji);
  }
}

const REGIONAL_INDICATOR_A = 0x1f1e6;

/** Bandera de un código ISO 3166-1 alfa-2 (`AR` → 🇦🇷; un alias como `UK` da la del vigente), o null si no es un país con bandera. */
export function flagForCountryCode(code) {
  const trimmed = String(code).trim().toUpperCase();
  if (!/^[A-Z]{2}$/.test(trimmed)) return null;
  const upper = canonicalRegion(trimmed); // `UK` → `GB`: la bandera de un alias no existe
  if (!COUNTRY_CODES.has(upper)) return null;
  return String.fromCodePoint(...[...upper].map((letter) => REGIONAL_INDICATOR_A + letter.charCodeAt(0) - 65));
}

// Nombres de países en español e inglés, sacados de Intl.DisplayNames para no mantener una lista a mano.
// Códigos que Intl nombra pero no tienen bandera: pseudolocales de prueba, «región desconocida», la eurozona,
// «Oceanía lejana» y Sark. No están entre las 258 banderas RGI de Unicode, así que se dibujan como dos letras sueltas.
const PSEUDO_REGION_CODES = new Set(['XA', 'XB', 'ZZ', 'EZ', 'QO', 'CQ']);

/** El código canónico de una región: los alias y los códigos retirados (`UK`, `FX`, `SU`) pasan al vigente. */
function canonicalRegion(code) {
  try {
    return new Intl.Locale(`und-${code}`).region ?? code;
  } catch {
    return code;
  }
}
const COUNTRY_CODES = new Set();
const COUNTRY_NAME_TO_CODE = new Map();
(function buildCountryIndex() {
  const names = ['es', 'en'].map((locale) => new Intl.DisplayNames([locale], { type: 'region', fallback: 'none' }));
  for (let first = 65; first <= 90; first += 1) {
    for (let second = 65; second <= 90; second += 1) {
      const code = String.fromCharCode(first, second);
      const localized = names.map((displayNames) => displayNames.of(code)).filter(Boolean);
      // Sin nombre, o con el código como nombre, no es una región real (o es un código reservado como XA).
      if (PSEUDO_REGION_CODES.has(code) || localized.length === 0 || localized.every((name) => name === code)) continue;
      // Un alias (`UK`, `FX`) se llama igual que su código vigente y pisaría su nombre con una bandera que no
      // existe (🇺🇰 en vez de 🇬🇧): el vigente ya aparece por su cuenta.
      if (canonicalRegion(code) !== code) continue;
      COUNTRY_CODES.add(code);
      for (const name of localized) COUNTRY_NAME_TO_CODE.set(normalizeValue(name), code);
    }
  }
  // Nombres de uso común que Intl escribe distinto.
  const commonNames = { brasil: 'BR', 'estados unidos de america': 'US', usa: 'US', eeuu: 'US', 'reino unido': 'GB', uk: 'GB', inglaterra: 'GB' };
  for (const [name, code] of Object.entries(commonNames)) COUNTRY_NAME_TO_CODE.set(name, code);
})();

/** Bandera de un país por nombre (en español o inglés) o por código ISO: «Brasil», «Argentina», «MX». */
export function flagForCountry(value) {
  const normalized = normalizeValue(value);
  const code = COUNTRY_NAME_TO_CODE.get(normalized) ?? (normalized.length === 2 ? normalized.toUpperCase() : null);
  return code ? flagForCountryCode(code) : null;
}

/**
 * El emoji de un valor, o null si no tiene uno obvio. Con `category` busca solo en esa categoría (`'country'` o
 * una de EMOJI_CATEGORIES); sin ella, prueba todas y devuelve null si el valor es ambiguo entre categorías.
 */
export function emojiFor(value, { category } = {}) {
  const normalized = normalizeValue(value);
  if (category === 'country') return flagForCountry(value);
  if (category) {
    if (!(category in EMOJI_CATEGORIES)) throw new Error(`emoji/catalog:emojiFor: categoría desconocida «${category}». Categorías: country, ${Object.keys(EMOJI_CATEGORIES).join(', ')}.`);
    return ALIAS_TO_EMOJI.get(`${category}:${normalized}`) ?? null;
  }
  const matches = new Set(Object.keys(EMOJI_CATEGORIES).map((name) => ALIAS_TO_EMOJI.get(`${name}:${normalized}`)).filter(Boolean));
  if (matches.size === 1) return [...matches][0];
  if (matches.size > 1) return null; // ambiguo: el mismo valor significa cosas distintas según la categoría
  return normalized.length > 2 ? flagForCountry(value) : null; // un código de 2 letras suelto no se toma como país
}

/**
 * Decora un grupo de valores (las opciones de un menú, una columna de tabla): todos con su emoji o ninguno.
 * Devuelve `{ decorated, labels }`; cada label es `«emoji palabra»` o la palabra sola. `label(value)` arma la palabra
 * (por defecto, el valor). Sin color, no decora.
 */
export function decorateGroup(values, { category, color = true, label = (value) => String(value) } = {}) {
  const emojis = values.map((value) => emojiFor(value, { category }));
  const decorated = color && values.length > 0 && emojis.every(Boolean);
  return { decorated, labels: values.map((value, index) => (decorated ? `${emojis[index]} ${label(value)}` : label(value))) };
}
