/**
 * Paridad de las versiones del catálogo y el verificador de emojis en otros lenguajes contra la de Node, que es la
 * referencia: los mismos casos pasan por el driver de cada versión (tests/ports/) y por su CLI, y cada resultado tiene
 * que ser el que da Node.
 *
 * Una versión cuyo intérprete no está instalado se saltea, salvo que esté en EMOJI_PORTS_REQUIRED (separadas por
 * coma): la CI la exige donde la instala, así una versión que falta no pasa en silencio.
 */
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, dirname, extname, join } from 'node:path';
import { describe, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { CATALOG, decorateGroup, emojiFor, flagForCountryCode } from '../scripts/emoji/catalog.mjs';
import { splitLabel, verifyGroups } from '../scripts/emoji/verify.mjs';

const SKILL_DIR = join(dirname(fileURLToPath(import.meta.url)), '..');
const EMOJI_SCRIPTS = join(SKILL_DIR, 'scripts', 'emoji');
const PORTS_DIR = join(SKILL_DIR, 'tests', 'ports');
const NODE_VERIFY = join(EMOJI_SCRIPTS, 'verify.mjs');
const FIELD = '\u001f';
const RECORD = '\u001e';
const END = '.';
const REQUIRED_PORTS = new Set((process.env.EMOJI_PORTS_REQUIRED ?? '').split(',').map((name) => name.trim()).filter(Boolean));

/**
 * Las versiones en otros lenguajes. `driver` corre los casos de una vez; `cli` es el comando del verificador.
 * EMOJI_BASH elige otro bash (en macOS, /bin/bash es el 3.2) y EMOJI_PYTHON otro Python (la CI prueba el 3.9).
 */
const PORTS = [
  {
    name: 'bash',
    interpreter: process.env.EMOJI_BASH ?? 'bash',
    versionArguments: ['--version'],
    driver: (interpreter) => [interpreter, [join(PORTS_DIR, 'emoji-driver.sh')]],
    cli: (interpreter) => [interpreter, [join(EMOJI_SCRIPTS, 'verify.sh')]],
    helpCommand: 'bash verify.sh',
    extraTests: (port) => {
      bashLocaleTest(port);
      bashErrexitTest(port);
      bashFirstUseTest(port);
      bashStreamInputTest(port);
    },
  },
  {
    name: 'python',
    interpreter: process.env.EMOJI_PYTHON ?? 'python3',
    versionArguments: ['--version'],
    driver: (interpreter) => [interpreter, [join(PORTS_DIR, 'emoji-driver.py')]],
    cli: (interpreter) => [interpreter, [join(EMOJI_SCRIPTS, 'verify.py')]],
    helpCommand: 'python3 verify.py',
    extraTests: (port) => {
      pythonDataTest(port);
      pythonIsolatedModeTest(port);
    },
  },
];

// Las tablas Unicode de catalog-data.sh y catalog_data.py, en el orden de build-catalog.mjs.
const TABLE_NAMES = ['PRESENTATION', 'PICTOGRAPHIC', 'EXTEND', 'WORD', 'WHITESPACE', 'DIACRITIC', 'CASED', 'CASE_IGNORABLE', 'CONTROL', 'SPACING_MARK', 'PREPEND'];

/**
 * catalog_data.py y catalog-data.sh salen de las mismas tablas de build-catalog.mjs: los rangos y los mapas de Python son
 * los de bash, que la prueba exhaustiva de abajo compara con Node en cada code point.
 */
function pythonDataTest(port) {
  test('catalog_data.py tiene las mismas tablas que catalog-data.sh', () => {
    const script = [
      'import json, sys',
      'sys.path.insert(0, sys.argv[1])',
      'import catalog_data as data',
      `names = ${JSON.stringify(TABLE_NAMES)}`,
      'ranges = {name: [list(getattr(data, name + "_STARTS")), list(getattr(data, name + "_ENDS"))] for name in names}',
      'maps = {"fold": data.FOLD, "lower": data.LOWER, "upper": data.UPPER_ASCII}',
      'sys.stdout.buffer.write(json.dumps({"ranges": ranges, "maps": {key: {str(k): v for k, v in value.items()} for key, value in maps.items()},'
        + ' "aliases": data.ALIASES, "names": data.COUNTRY_CODE_FOR_NAME, "regions": data.REGION_ALIASES,'
        + ' "codes": sorted(data.COUNTRY_CODES), "entries": data.CATALOG_ENTRIES}, ensure_ascii=False).encode("utf-8"))',
    ].join('\n');
    const run = spawnSync(port.interpreter, ['-c', script, EMOJI_SCRIPTS], { maxBuffer: 64 * 1024 * 1024 });
    assert.equal(run.status, 0, String(run.stderr));
    const python = JSON.parse(run.stdout.toString('utf8'));
    for (const name of TABLE_NAMES) assert.deepEqual(python.ranges[name], [bashArray(name, 'STARTS'), bashArray(name, 'ENDS')], name);
    for (const [key, functionName] of Object.entries({ fold: '_emoji_fold_code_point', lower: '_emoji_lower_code_point', upper: '_emoji_upper_ascii_code_point' })) {
      assert.deepEqual(python.maps[key], Object.fromEntries(bashCaseMap(functionName)), key);
    }
    assert.deepEqual(python.aliases, Object.fromEntries(bashCaseMap('_emoji_alias')));
    assert.deepEqual(python.names, Object.fromEntries(bashCaseMap('_emoji_country_code_for_name')));
    assert.deepEqual(python.regions, CATALOG.regionAliases);
    assert.deepEqual(python.codes, Object.keys(CATALOG.countries).sort());
    assert.deepEqual(python.entries, Object.entries(CATALOG.categories).flatMap(([category, emojis]) => Object.keys(emojis).map((emoji) => [category, emoji])));
  });
}

/** Con `python -I` el directorio del script no entra a sys.path: verify.py lo suma igual y encuentra catalog.py. */
function pythonIsolatedModeTest(port) {
  test('el CLI de Python corre también en modo aislado (python -I)', () => {
    const env = { NO_COLOR: '1' };
    assertSameBytes(port, runBytes(process.execPath, [NODE_VERIFY], CLI_INPUTS[0], env), runBytes(port.interpreter, ['-I', join(EMOJI_SCRIPTS, 'verify.py')], CLI_INPUTS[0], env), `${port.name}: python -I`);
  });
}

/**
 * catalog.sh decodifica con LC_ALL=C solo como local de cada función: después de usarlo, el script que lo cargó sigue
 * con su locale UTF-8 (en Bash 3.2 también). Se prueba con el primer locale UTF-8 que tenga la máquina.
 */
function bashLocaleTest(port) {
  test('cargar catalog.sh y usarlo no cambia el locale de quien lo carga', (context) => {
    const countCharacters = 'text=ñ; printf %s "${#text}"';
    const locale = ['C.UTF-8', 'en_US.UTF-8', 'C.utf8'].find((name) =>
      spawnSync(port.interpreter, ['-c', countCharacters], { encoding: 'utf8', env: { ...process.env, LC_ALL: name } }).stdout === '1');
    if (!locale) {
      context.skip('la máquina no tiene un locale UTF-8');
      return;
    }
    const script = `. "$1"; emoji_for prod; emoji_for Argentina country; ${countCharacters}; printf ' %s' "$LC_ALL"`;
    const run = spawnSync(port.interpreter, ['-c', script, 'bash', join(EMOJI_SCRIPTS, 'catalog.sh')], { encoding: 'utf8', env: { ...process.env, LC_ALL: locale } });
    assert.equal(run.stdout, `1 ${locale}`, run.stderr);
  });
}

/**
 * La secuencia documentada (source verify.sh, emoji_add_group, emoji_verify_groups) anda con `set -u` sin llamar antes
 * a emoji_reset_findings: los arrays de hallazgos existen desde que se carga.
 */
function bashFirstUseTest(port) {
  test('verify.sh deja listos los arrays de hallazgos al cargarse, también con set -u', () => {
    const script = '. "$1"; set -u; emoji_add_group entornos "🧪 test" "🚨 prod"; emoji_verify_groups; printf %s "${#EMOJI_FINDING_RULES[@]}"';
    const run = spawnSync(port.interpreter, ['-c', script, 'bash', join(EMOJI_SCRIPTS, 'verify.sh')], { encoding: 'utf8' });
    assert.equal(run.status, 0, run.stderr);
    assert.equal(run.stdout, '0');
  });
}

/**
 * Un archivo que no se puede releer, como el pipe de una process substitution, se lee una sola vez: la salida es la
 * misma que la de verify.mjs con ese contenido en un archivo común.
 */
function bashStreamInputTest(port) {
  test('el CLI de bash lee la entrada de una process substitution igual que de un archivo', () => {
    const directory = mkdtempSync(join(tmpdir(), 'emoji-parity-'));
    try {
      for (const input of [CLI_INPUTS[0], CLI_INPUTS[1]]) {
        const file = join(directory, 'grupos.json');
        writeFileSync(file, input);
        const script = '"$3" "$1" <(cat -- "$2")';
        const streamed = runBytes(port.interpreter, ['-c', script, 'bash', join(EMOJI_SCRIPTS, 'verify.sh'), file, port.interpreter], undefined, { NO_COLOR: '1' });
        assertSameBytes(port, runBytes(process.execPath, [NODE_VERIFY, file], undefined, { NO_COLOR: '1' }), streamed, `${port.name}: process substitution`);
      }
    } finally {
      rmSync(directory, { recursive: true, force: true });
    }
  });
}

/**
 * Un script con `set -euo pipefail` puede cargar catalog.sh y verify.sh y usar su API: un valor sin emoji o un grupo
 * sin decorar se informan por las variables, sin cortar a quien llama.
 */
function bashErrexitTest(port) {
  test('la API de bash no corta a quien la usa con set -euo pipefail', () => {
    const script = [
      'set -euo pipefail',
      '. "$1"',
      'emoji_decorate_group --category environment test foo',
      'printf "%s|" "$EMOJI_DECORATED" "${EMOJI_LABELS[@]}"',
      'emoji_decorate_group -- test canary prod',
      'printf "%s|" "$EMOJI_DECORATED" "${EMOJI_LABELS[@]}"',
      'emoji_decorate_group --category country Argentina Brasil',
      'printf "%s|" "$EMOJI_DECORATED" "${EMOJI_LABELS[@]}"',
      // Un texto vacío deja arrays vacíos: con set -u, Bash 3.2 no deja expandirlos sin protegerlos.
      'emoji_normalize ""',
      'emoji_split_label "" || true',
      'emoji_normalize "  ΟΣ Producción "',
      'printf "%s|" "$REPLY"',
      'emoji_split_label "🧪 test"',
      'printf "%s|%s|" "$EMOJI_SPLIT_EMOJI" "$EMOJI_SPLIT_TEXT"',
      'emoji_reset_groups',
      'emoji_add_group uno "🧪 test" "🚨 prod"',
      'emoji_add_group países "🇦🇷 Argentina" "🇧🇷 Brasil"',
      'emoji_add_group varios "👨‍👩‍👧 familia" "1️⃣ uno" "🧪ा marca"',
      'emoji_reset_findings',
      // Con hallazgos sale con 1, como documenta: quien usa set -e lo captura igual que cualquier fallo esperado.
      'status=0; emoji_verify_groups || status=$?',
      'printf "%s|%s" "${#EMOJI_FINDING_RULES[@]}" "$status"',
    ].join('\n');
    const run = spawnSync(port.interpreter, ['-c', script, 'bash', join(EMOJI_SCRIPTS, 'verify.sh')], { encoding: 'utf8' });
    assert.equal(run.status, 0, run.stderr);
    assert.equal(run.stdout, 'false|test|foo|false|test|canary|prod|true|🇦🇷 Argentina|🇧🇷 Brasil|ος produccion|🧪|test|1|1');
  });

  test('emoji_decorate_group sale con 2 si a --category o --label-function les falta el valor, sin colgarse', () => {
    for (const option of ['--category', '--label-function']) {
      const run = spawnSync(port.interpreter, ['-c', `. "$1"; emoji_decorate_group ${option}; printf %s "$?"`, 'bash', join(EMOJI_SCRIPTS, 'catalog.sh')], { encoding: 'utf8', timeout: 10000 });
      assert.equal(run.stdout, '2', `${option}: ${run.stderr}`);
      assert.equal(run.stderr, `✖ emoji/catalog.sh:emoji_decorate_group: a ${option} le falta el valor.\n`);
    }
  });
}

const LETTERS = [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ'];
const TWO_LETTER_CODES = LETTERS.flatMap((first) => LETTERS.map((second) => first + second));
const CATEGORY_NAMES = Object.keys(CATALOG.categories);
const ALIASES = CATEGORY_NAMES.flatMap((category) => Object.values(CATALOG.categories[category]).flat().map((alias) => ({ alias, category })));
const COUNTRY_NAMES = [...Object.values(CATALOG.countries).flat(), ...Object.keys(CATALOG.extraCountryNames)];
// Valores que tocan cada regla de la normalización: acentos, mayúsculas, espacios, letras cuya mayúscula es ASCII,
// otros alfabetos, emojis sueltos, ambigüedad entre categorías y códigos de dos letras.
const TRICKY_VALUES = [
  '', '   ', 'ar', 'AR', ' mx ', 'Méxicó', 'PRODUCCIÓN', '  Producción  ', 'ıt', 'ﬆ', 'ß', 'Ελλάδα', 'Россия', '日本',
  '🧪', 'test 🧪', 'São Tomé y Príncipe', 'côte d’ivoire', 'U.K.', 'UK', 'eeuu', 'E.E.U.U.', 'release', 'Mac', 'ios',
  'ˆar', 'ár', 'Mé́xico', ' chile ', 'MÜNCHEN', 'Åland', 'Curaçao', 'İtalya', 'zz', 'planilla',
  // Σ final de toLowerCase(): con letra antes y sin letra después, también con diacríticos o apóstrofos en el medio.
  'ΟΣ', 'Σ', 'ΑΣΑ', 'ΑΣ\u0301', "ΑΣ'Β", 'Α\u0301Σ', 'ΑΣ.',
  // Equivalentes canónicos fuera de los bloques latinos (signo de ángstrom, griego con tono) y sílabas hangul.
  '\u212bland Islands', 'Ἀθήνα', 'ΆΣ', '대한민국', '한국', 'Ω\u0301',
];

const EMOJI_FOR_CASES = [
  ...ALIASES.flatMap(({ alias, category }) => [
    { value: alias, category: '' },
    { value: alias.toUpperCase(), category },
    { value: ` ${alias} `, category: 'country' },
  ]),
  ...COUNTRY_NAMES.flatMap((name) => [{ value: name, category: '' }, { value: name.toUpperCase(), category: 'country' }]),
  ...TRICKY_VALUES.flatMap((value) => ['', 'country', ...CATEGORY_NAMES].map((category) => ({ value, category }))),
  { value: 'x', category: 'planet' },
];
const FLAG_CASES = [...TWO_LETTER_CODES, ...TWO_LETTER_CODES.map((code) => code.toLowerCase()), ' ar ', 'ıt', 'ﬆ', 'ß', 'A', 'ABC', '', 'A1'];
const DECORATE_CASES = [
  { values: ['test', 'prod'], category: '', color: true },
  { values: ['test', 'canary', 'prod'], category: '', color: true },
  { values: ['test', 'prod'], category: '', color: false },
  { values: ['Argentina', 'Brasil', 'Chile'], category: 'country', color: true },
  { values: ['dev', 'staging', 'prod'], category: 'environment', color: true },
  { values: ['macOS', 'Linux', 'Windows'], category: 'os', color: true },
  { values: ['pdf', 'png', 'zip'], category: 'fileType', color: true },
  { values: ['Uruguay', 'Narnia'], category: 'country', color: true },
];
const LABELS = [
  '🇦🇷 Argentina', 'Argentina', '🧪 🚨 test', '🧪🚨 test', '  🧪   test  ', '✅\u{FE0F} listo', '⚠ aviso', '⚠\u{FE0F} aviso',
  '🖼 imagen', '🧪', '🧪 —', '👨‍👩‍👧 familia', '👍🏽 ok', '🏳️‍🌈 orgullo', '🏴\u{E0067}\u{E0062}\u{E0065}\u{E006E}\u{E0067}\u{E007F} Inglaterra',
  '🇦🇷🇧🇷 dos', '🇦 suelto', '1️⃣ uno', '© copyright', 'a🧪 b', '🧪 ✓', '🧪 Ñandú', '🧪 ٣', '', ' ', '🧪\ttab', '🚨 PROD',
  // El ZWJ junta el pictográfico que sigue solo si antes hubo otro pictográfico (con Extend en el medio): regla GB11.
  'a\u200d🧪 b', '\u200d🧪 b', '🧪\u0301\u200d🚨 x', '🧪\ufe0f\u200d🚨 x', '🧪 \u200d🚨 x', '✓\u200d🧪 x',
  // SpacingMark (GB9a) se junta con el emoji, Prepend (GB9b) con lo que sigue, y un control corta antes y después.
  '🧪ा test', '🧪\u0903 test', '\u0600🧪 test', '\u0d4e🧪 test', '\u0600 🧪 test', '🧪\u2028\u0301 test', '🧪\u200b\u0301 test',
  '\u0600\u0085🧪 test', '🧪\u0085ा test',
];
const GROUP_CASES = [
  ...LABELS.map((label) => [{ name: 'uno', labels: [label] }]),
  [{ labels: ['🧪 test', 'canary'] }],
  [{ name: 'a', labels: ['🧪 test'] }, { name: 'b', labels: ['🚨 test'] }],
  [{ name: 'a', labels: ['🧪 Test'] }, { name: 'b', labels: ['🚨 TEST'] }, { labels: ['🧪 test', '🚨 prod'] }],
  [{ name: 'países', labels: ['🇦🇷 Argentina', '🇧🇷 Brasil', 'Chile'] }, { name: '', labels: [] }],
  [{ name: 'Ñ', labels: ['🧪 Ελλάδα'] }, { name: 'Ω', labels: ['🚨 ελλάδα'] }],
  // La comparación entre grupos pasa el texto entero a minúsculas: «ΟΣ» es «ος», no «οσ».
  [{ name: 'a', labels: ['🧪 ΟΣ'] }, { name: 'b', labels: ['🚨 ος'] }, { name: 'c', labels: ['🚨 οσ'] }],
  [{ name: 'a', labels: ["🧪 ΑΣ'Β"] }, { name: 'b', labels: ["🚨 ασ'β"] }, { name: 'c', labels: ['🧪 ΑΣ ΒΣ'] }, { name: 'd', labels: ['🚨 ας βς'] }],
  // Con la SpacingMark, el emoji de «🧪ा test» es «🧪ा»: distinto del de «🧪 test».
  [{ labels: ['🧪ा test', '🧪 test'] }],
  [{ labels: ['\u0600🧪 test', '🧪 test'] }],
];

// --- Fuzz: casos al azar con semilla fija, así una falla se reproduce igual en cada corrida y en cada máquina. ---

/** PRNG mulberry32: determinista y sin dependencias. */
function seededRandom(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}

const FUZZ_SEED = Number(process.env.EMOJI_FUZZ_SEED ?? 20261204);
// Piezas que tocan cada rama: ASCII, espacios de JavaScript, letras con y sin precomponer, marcas combinantes, otros
// alfabetos, letras astrales, emojis con y sin Emoji_Presentation, FE0F, ZWJ, tonos de piel, indicadores regionales,
// etiquetas, keycaps, puntuación y caracteres de control. Sin U+001E, U+001F ni saltos de línea, que usa el protocolo.
const FUZZ_PIECES = [
  'a', 'Z', 'test', 'prod', 'ar', 'MX', '7', ' ', '  ', '\t', '\u00a0', '\u2003', '\u3000', '\ufeff', '\u2028',
  'é', 'É', 'e\u0301', 'ñ', 'Ç', 'İ', 'ı', 'ß', 'ﬆ', 'Ø', 'ǅ', '\u0301', '\u0308', 'ˆ', '`', '^', 'Ω', 'ά', 'Σ', 'Ж',
  'ج', '٣', '日', '한', '𝐀', '𐐀', '🧪', '🚨', '💻', '🍎', '🪟', '⚠', '✅', '©', '↔', '🖼', '\ufe0f', '\u200d', '\u200c',
  '🏽', '🏻', '👍', '👨', '👩', '👧', '🏳', '🌈', '🇦', '🇷', '🇧', '🇿', '🏴', '\u{e0067}', '\u{e0062}', '\u{e007f}',
  '1\ufe0f\u20e3', '#', '*', '—', '✓', '.', ',', '"', '\\', "'", '\u0007', '\u007f', '\ufffd',
  'ा', '\u0903', '\u0600', '\u0d4e', '\u0085', '\u200b', '\u1100', '\u1161',
];
const pickPieces = (random, maximum) => {
  const count = 1 + Math.floor(random() * maximum);
  return Array.from({ length: count }, () => FUZZ_PIECES[Math.floor(random() * FUZZ_PIECES.length)]).join('');
};
const fuzzRandom = seededRandom(FUZZ_SEED);
const FUZZ_LABELS = Array.from({ length: 400 }, () => pickPieces(fuzzRandom, 6));
const FUZZ_VALUES = Array.from({ length: 300 }, () => ({ value: pickPieces(fuzzRandom, 4), category: ['', 'country', ...CATEGORY_NAMES][Math.floor(fuzzRandom() * 5)] }));
const FUZZ_GROUPS = Array.from({ length: 80 }, () =>
  Array.from({ length: 1 + Math.floor(fuzzRandom() * 3) }, (unused, index) => ({
    ...(fuzzRandom() < 0.8 ? { name: `g${index}` } : {}),
    labels: Array.from({ length: Math.floor(fuzzRandom() * 4) }, () => (fuzzRandom() < 0.5 ? `${pickPieces(fuzzRandom, 2)} ${['test', 'Test', 'prod', 'ok'][Math.floor(fuzzRandom() * 4)]}` : pickPieces(fuzzRandom, 5))),
  })),
);

// Bordes de UTF-8: el último y el primer code point de cada largo de secuencia (1 a 4 bytes) y el último de Unicode.
const UTF8_BOUNDARIES = [0x7f, 0x80, 0x7ff, 0x800, 0xd7ff, 0xe000, 0xfffd, 0xffff, 0x10000, 0x1f1e6, 0x10ffff];
const CODE_POINT_CASES = [...UTF8_BOUNDARIES.map((codePoint) => String.fromCodePoint(codePoint)), UTF8_BOUNDARIES.map((codePoint) => String.fromCodePoint(codePoint)).join(''), ...FUZZ_LABELS.slice(0, 50)];

// Secuencias UTF-8 inválidas: cada una tiene que dar los mismos U+FFFD que el decodificador WHATWG de Node.
const INVALID_UTF8_SEQUENCES = [
  [0xf0, 0x9f, 0x87], [0xc0, 0x80], [0xc1, 0xbf], [0xe0, 0x80, 0x80], [0xed, 0xa0, 0x80], [0xf4, 0x90, 0x80, 0x80],
  [0xf5, 0x80], [0xff], [0x80], [0xbf, 0xbf], [0xe2, 0x82], [0xe2, 0x28, 0xa1], [0xf0, 0x28, 0x8c, 0xbc], [0xc3],
];
const RAW_INVALID_UTF8_INPUT = Buffer.concat([
  Buffer.from('[{"name":"crudo","labels":['),
  ...INVALID_UTF8_SEQUENCES.flatMap((bytes, index) => [Buffer.from(`${index ? ',' : ''}"🧪 x`), Buffer.from(bytes), Buffer.from(` ${index}"`)]),
  Buffer.from(']}]'),
]);

const CLI_INPUTS = [
  '[{"labels":["🧪 test","🚨 prod"]}]',
  '{"groups":[{"name":"tabla","labels":["🧪 test","canary"]}]}',
  JSON.stringify(GROUP_CASES.flat()),
  JSON.stringify(FUZZ_GROUPS.flat()),
  '{"groups":[{"name":"a","labels":["\\ud83e\\uddea test"]},{"name":5,"labels":[]},{"name":null,"labels":["x"]}]}',
  // Un nombre que es un número se muestra como String(número) de JavaScript: forma corta, exponente fuera de
  // [1e-7, 1e21), redondeo a double, Infinity fuera de rango y -0 como 0. Los cuatro últimos son bordes del decimal
  // más corto: el redondeo de %e no vuelve al double pero el decimal vecino sí (2^-24), y empates entre dos decimales
  // que vuelven, donde gana el de última cifra par.
  `[${['1e5', '5.0', '-0', '1E+2', '0.00000015', '0.0000015', '1e21', '123456789012345678901', '9007199254740993', '1e400',
    '-1e400', '1e-400', '5e-324', '-12.5e-3', '1e0000000000005', '0.30000000000000004', '5.960464477539063e-8',
    '2.98023223876953125e-8', '744004570473257.25', '744004570473257.75']
    .map((name) => `{"name":${name},"labels":["🧪 a","b"]}`).join(',')}]`,
  // Surrogates sueltos en escapes: cada uno queda como U+FFFD y el escape que sigue se procesa igual.
  '[{"labels":["🧪 \\ud800\\u0061","🧪 \\ud800\\ud83e\\uddea x","🧪 \\udc00\\ud800 y","🧪 \\ud800\\ud800\\udc00 z","🧪 \\ud800"]}]',
  '[]',
  '{"groups":[]}',
  'nope',
  '',
  '[',
  '{"groups":[{"labels":[1]}]}',
  '{"groups":{}}',
  '{}',
  '"texto"',
  '[{"labels":["a"]}] sobra',
  '[{"labels":["a"],"labels":3}]',
  '[[]]',
  '[{"name":"x"}]',
  '{"groups":[{"labels":["a"]}],"groups":[{"labels":["🧪 b","c"]}]}',
  '  \n [ { "labels" : [ "🧪 \\"q\\"" ] } ] \n',
  '[{"labels":["\\u00e9\\u0301 \\ud83c\\udde6\\ud83c\\uddf7 x"]}]',
  '[{"labels":["a"]},]',
  '[{"labels":["a"]}]\u0000',
  '[01]',
  '[1e5, -0.5, true, false, null, {"x": [1, {"y": "z"}]}]',
  // Bytes crudos: UTF-8 inválido (truncado, overlong, surrogate, más allá de U+10FFFF, continuación suelta) y BOM.
  RAW_INVALID_UTF8_INPUT,
  Buffer.concat([Buffer.from([0xef, 0xbb, 0xbf]), Buffer.from('[{"labels":["🧪 test"]}]')]),
];
// Cada modo de color que decide el CLI: sin TTY y sin pedido, NO_COLOR, FORCE_COLOR y TERM=dumb.
const COLOR_ENVIRONMENTS = [
  { NO_COLOR: '1' },
  { FORCE_COLOR: '1' },
  { FORCE_COLOR: '0' },
  { FORCE_COLOR: '1', NO_COLOR: '1' },
  { FORCE_COLOR: '1', TERM: 'dumb' },
  {},
];

const nodeEmojiFor = ({ value, category }) => {
  try {
    const emoji = emojiFor(value, { category: category || undefined });
    return emoji ? ['ok', emoji] : ['none'];
  } catch {
    return ['error'];
  }
};
const nodeFlag = (code) => {
  const flag = flagForCountryCode(code);
  return flag ? ['ok', flag] : ['none'];
};
const nodeDecorate = ({ values, category, color }) => {
  const { decorated, labels } = decorateGroup(values, { category: category || undefined, color });
  return [decorated ? 'decorated' : 'plain', ...labels];
};
const nodeSplit = (label) => {
  const { emoji, text } = splitLabel(label);
  return emoji ? ['ok', emoji, text] : ['none', text];
};
const nodeVerify = (groups) => ['findings', ...verifyGroups(groups).map(({ rule, group, label, detail }) => [rule, group, label, detail].join(RECORD))];
// Un string de JavaScript con un surrogate suelto sale por stdout como U+FFFD: así lo escribe Node y así lo leen las otras versiones.
const nodeCodePoints = (text) => [[...text.toWellFormed()].map((character) => character.codePointAt(0).toString(16).toUpperCase()).join(' ')];

/**
 * Cada caso del protocolo de los drivers (tests/ports/): la línea que recibe el driver, con los campos separados por
 * U+001F y un último campo «.», y el resultado que da Node, que es el esperado byte a byte.
 */
function parityCases() {
  const line = (...fields) => [...fields, END].join(FIELD);
  return [
    ...[...EMOJI_FOR_CASES, ...FUZZ_VALUES].map((testCase) => [line('emojiFor', testCase.value, testCase.category), nodeEmojiFor(testCase)]),
    ...FLAG_CASES.map((code) => [line('flagForCountryCode', code), nodeFlag(code)]),
    ...DECORATE_CASES.map((testCase) => [line('decorateGroup', testCase.category, testCase.color ? '1' : '0', ...testCase.values), nodeDecorate(testCase)]),
    ...[...LABELS, ...FUZZ_LABELS].map((label) => [line('splitLabel', label), nodeSplit(label)]),
    ...[...GROUP_CASES, ...FUZZ_GROUPS].map((groups) => [line('verifyGroups', JSON.stringify(groups)), nodeVerify(groups)]),
    ...CODE_POINT_CASES.map((text) => [line('codePoints', text), nodeCodePoints(text)]),
    ...UTF8_BOUNDARIES.map((codePoint) => [line('encode', codePoint.toString(16).toUpperCase()), [String.fromCodePoint(codePoint)]]),
  ];
}

const describeCase = (line) => JSON.stringify(line.split(FIELD).slice(0, -1));

function isAvailable(port) {
  const probe = spawnSync(port.interpreter, port.versionArguments, { encoding: 'utf8' });
  return !probe.error && probe.status === 0;
}

/** Corre el CLI con bytes de entrada y devuelve los bytes de salida, sin decodificar. */
function runBytes(command, args, input, env) {
  const bytes = input === undefined || Buffer.isBuffer(input) ? input : Buffer.from(input, 'utf8');
  return spawnSync(command, args, { input: bytes, env: { ...process.env, ...env, NO_COLOR: env.NO_COLOR ?? '', FORCE_COLOR: env.FORCE_COLOR ?? '', TERM: env.TERM ?? 'xterm-256color' } });
}

function assertSameBytes(port, node, ported, context) {
  assert.equal(ported.status, node.status, `${context}: código de salida. stderr: ${ported.stderr}`);
  assert.equal(ported.stdout.toString('hex'), node.stdout.toString('hex'), `${context}: stdout distinto.\nNode: ${node.stdout}\n${port.name}: ${ported.stdout}`);
  assert.equal(ported.stderr.toString('hex'), node.stderr.toString('hex'), `${context}: stderr distinto.\nNode: ${node.stderr}\n${port.name}: ${ported.stderr}`);
}

for (const port of PORTS) {
  const available = isAvailable(port);
  const skip = !available && !REQUIRED_PORTS.has(port.name) ? `${port.interpreter} no está instalado` : false;

  describe(`versión de ${port.name}`, { skip }, () => {
    test(`${port.interpreter} está instalado (EMOJI_PORTS_REQUIRED la exige)`, () => {
      assert.ok(available, `${port.name}: no se pudo correr «${port.interpreter} ${port.versionArguments.join(' ')}».`);
    });

    test(`el driver da byte a byte lo mismo que Node en cada caso, con fuzz de semilla ${FUZZ_SEED}`, () => {
      const cases = parityCases();
      const [command, args] = port.driver(port.interpreter);
      const run = spawnSync(command, args, { input: Buffer.from(`${cases.map(([line]) => line).join('\n')}\n`, 'utf8'), maxBuffer: 64 * 1024 * 1024 });
      assert.equal(run.status, 0, `${port.name}: el driver salió con ${run.status}. stderr: ${run.stderr}`);
      const actual = run.stdout.toString('utf8').replace(/\n$/, '').split('\n');
      assert.equal(actual.length, cases.length, `${port.name}: el driver devolvió ${actual.length} resultados para ${cases.length} casos.`);
      const mismatches = cases
        .map(([line, expected], index) => ({ input: describeCase(line), expected: expected.join(FIELD), actual: actual[index] }))
        .filter(({ expected, actual: got }) => Buffer.compare(Buffer.from(expected, 'utf8'), Buffer.from(got, 'utf8')) !== 0);
      assert.deepEqual(mismatches.slice(0, 10), [], `${port.name}: ${mismatches.length} de ${cases.length} caso(s) distintos de Node (EMOJI_FUZZ_SEED=${FUZZ_SEED}).`);
    });

    test('el CLI escribe los mismos bytes que verify.mjs, con el mismo código de salida, en cada modo de color', () => {
      const [command, args] = port.cli(port.interpreter);
      for (const env of COLOR_ENVIRONMENTS) {
        for (const input of CLI_INPUTS) {
          const context = `${port.name}, entorno ${JSON.stringify(env)}, entrada ${JSON.stringify(String(input).slice(0, 80))}`;
          assertSameBytes(port, runBytes(process.execPath, [NODE_VERIFY], input, env), runBytes(command, args, input, env), context);
        }
      }
    });

    test('el driver decodifica cada secuencia UTF-8 inválida con los mismos U+FFFD que Node (WHATWG)', () => {
      const [command, args] = port.driver(port.interpreter);
      const lines = INVALID_UTF8_SEQUENCES.map((bytes) => Buffer.concat([Buffer.from(`codePoints${FIELD}a`), Buffer.from(bytes), Buffer.from(`b${FIELD}${END}\n`)]));
      const run = spawnSync(command, args, { input: Buffer.concat(lines) });
      assert.equal(run.status, 0, String(run.stderr));
      const decoder = new TextDecoder('utf-8');
      const expected = INVALID_UTF8_SEQUENCES.map((bytes) => nodeCodePoints(decoder.decode(Buffer.from([0x61, ...bytes, 0x62])))[0]);
      assert.deepEqual(run.stdout.toString('utf8').replace(/\n$/, '').split('\n'), expected);
    });

    test('el CLI lee un archivo, informa el que no puede leer y muestra la ayuda igual que verify.mjs', () => {
      const directory = mkdtempSync(join(tmpdir(), 'emoji-parity-'));
      try {
        const [command, args] = port.cli(port.interpreter);
        const file = join(directory, 'grupos.json');
        writeFileSync(file, CLI_INPUTS[1]);
        for (const env of [{ NO_COLOR: '1' }, { FORCE_COLOR: '1' }]) {
          assertSameBytes(port, runBytes(process.execPath, [NODE_VERIFY, file], undefined, env), runBytes(command, [...args, file], undefined, env), `${port.name}: archivo`);
          const missing = join(directory, 'no-existe.json');
          assertSameBytes(port, runBytes(process.execPath, [NODE_VERIFY, missing], undefined, env), runBytes(command, [...args, missing], undefined, env), `${port.name}: archivo que no existe`);
        }
        // La ayuda nombra el comando de cada lenguaje: fuera de eso, es la misma.
        const nodeHelp = runBytes(process.execPath, [NODE_VERIFY, '--help'], undefined, {});
        const portedHelp = runBytes(command, [...args, '--help'], undefined, {});
        assert.equal(portedHelp.status, nodeHelp.status);
        assert.equal(portedHelp.stdout.toString('utf8').replace(port.helpCommand, 'node verify.mjs'), nodeHelp.stdout.toString('utf8'));
      } finally {
        rmSync(directory, { recursive: true, force: true });
      }
    });

    port.extraTests?.(port);
  });
}

// --- Cada lenguaje con archivos en scripts/emoji/ tiene su versión en PORTS: no hay versión sin prueba de paridad. ---

const LANGUAGE_BY_EXTENSION = { '.sh': 'bash', '.ps1': 'powershell', '.py': 'python' };

test('cada lenguaje con archivos en scripts/emoji/ está en PORTS, con su driver en tests/ports/', () => {
  const languages = new Set(readdirSync(EMOJI_SCRIPTS).map((file) => LANGUAGE_BY_EXTENSION[extname(file)]).filter(Boolean));
  const registered = new Set(PORTS.map((port) => port.name));
  for (const language of languages) assert.ok(registered.has(language), `scripts/emoji/ tiene archivos de ${language} pero PORTS no tiene su versión: sumarla con su driver.`);
  for (const port of PORTS) {
    const [, [driver]] = port.driver(port.interpreter);
    assert.ok(readdirSync(PORTS_DIR).includes(basename(driver)), `${port.name}: falta su driver en tests/ports/.`);
  }
});

// --- Prueba exhaustiva de las tablas de catalog-data.sh: cada code point de Unicode, contra las regex de Node. ---

const BASH_DATA = readFileSync(join(EMOJI_SCRIPTS, 'catalog-data.sh'), 'utf8');
const LAST_CODE_POINT = 0x10ffff;
const isSurrogate = (codePoint) => codePoint >= 0xd800 && codePoint <= 0xdfff;

/** Los decimales de un array de catalog-data.sh: `EMOJI_<NAME>_<SUFFIX>=(...)`. */
function bashArray(name, suffix) {
  return BASH_DATA.match(new RegExp(`^EMOJI_${name}_${suffix}=\\(([^)]*)\\)`, 'm'))[1].trim().split(/\s+/).map(Number);
}

/** Los rangos de un array de catalog-data.sh, como función de pertenencia. */
function bashRanges(name) {
  const starts = bashArray(name, 'STARTS');
  const ends = bashArray(name, 'ENDS');
  assert.equal(starts.length, ends.length, `${name}: inicios y finales de distinto largo`);
  starts.forEach((start, index) => {
    assert.ok(start <= ends[index], `${name}: rango invertido en ${index}`);
    if (index > 0) assert.ok(start > ends[index - 1] + 1, `${name}: rangos superpuestos o contiguos sin unir en ${index}`);
  });
  return (codePoint) => {
    let low = 0;
    let high = starts.length - 1;
    while (low <= high) {
      const middle = (low + high) >> 1;
      if (codePoint < starts[middle]) high = middle - 1;
      else if (codePoint > ends[middle]) low = middle + 1;
      else return true;
    }
    return false;
  };
}

/** Las ramas de una función case de catalog-data.sh, como mapa clave -> valor. */
function bashCaseMap(name) {
  const body = BASH_DATA.match(new RegExp(`^${name}\\(\\) \\{\\n  case \\$1 in\\n([\\s\\S]*?)\\n    \\*\\) return 1 ;;`, 'm'))[1];
  const unquote = (text) => text.replace(/^'|'$/g, '').replaceAll("'\\''", "'");
  const map = new Map();
  for (const branch of body.split('\n')) {
    const [, keys, value] = branch.match(/^ {4}(.*)\) REPLY=('(?:[^']|'\\'')*') ;;$/);
    for (const key of keys.match(/'(?:[^']|'\\'')*'/g)) map.set(unquote(key), unquote(value));
  }
  return map;
}

const GRAPHEME_SEGMENTER = new Intl.Segmenter('en', { granularity: 'grapheme' });
const graphemeCount = (value) => [...GRAPHEME_SEGMENTER.segment(value)].length;

describe('tablas de catalog-data.sh (prueba exhaustiva contra Node)', () => {
  const sweep = (check) => {
    const wrong = [];
    for (let codePoint = 0; codePoint <= LAST_CODE_POINT && wrong.length < 5; codePoint += 1) {
      if (!isSurrogate(codePoint) && !check(codePoint, String.fromCodePoint(codePoint))) wrong.push(codePoint.toString(16).toUpperCase());
    }
    return wrong;
  };
  const ORACLES = {
    PRESENTATION: /^\p{Emoji_Presentation}$/u,
    PICTOGRAPHIC: /^(?:\p{Extended_Pictographic}|\p{Regional_Indicator})$/u,
    EXTEND: /^(?:\p{Grapheme_Extend}|\p{Emoji_Modifier})$/u,
    WORD: /^[\p{L}\p{N}]$/u,
    WHITESPACE: /^\s$/u,
    DIACRITIC: /^\p{Diacritic}$/u,
    CASED: /^\p{Cased}$/u,
    CASE_IGNORABLE: /^\p{Case_Ignorable}$/u,
    CONTROL: { test: (character) => graphemeCount(`a${character}\u0301`) === 3, toString: () => 'Intl.Segmenter (Control)' },
    SPACING_MARK: { test: (character) => graphemeCount(`a${character}`) === 1 && !/^(?:\p{Grapheme_Extend}|\p{Emoji_Modifier}|\u200d)$/u.test(character), toString: () => 'Intl.Segmenter (SpacingMark)' },
    PREPEND: { test: (character) => graphemeCount(`${character}a`) === 1, toString: () => 'Intl.Segmenter (Prepend)' },
  };
  for (const [name, oracle] of Object.entries(ORACLES)) {
    test(`EMOJI_${name}: los 1.112.064 code points coinciden con ${oracle}`, () => {
      const inRanges = bashRanges(name);
      assert.deepEqual(sweep((codePoint, character) => inRanges(codePoint) === oracle.test(character)), []);
    });
  }

  test('_emoji_lower_code_point es toLowerCase() en cada code point', () => {
    const lower = bashCaseMap('_emoji_lower_code_point');
    assert.deepEqual(sweep((codePoint, character) => (lower.get(String(codePoint)) ?? character) === character.toLowerCase()), []);
  });

  test('_emoji_upper_ascii_code_point tiene cada code point no ASCII cuya mayúscula son letras ASCII', () => {
    const upper = bashCaseMap('_emoji_upper_ascii_code_point');
    assert.deepEqual(sweep((codePoint, character) => {
      const uppered = character.toUpperCase();
      const expected = codePoint > 0x7f && /^[A-Z]+$/.test(uppered) ? uppered : undefined;
      return upper.get(String(codePoint)) === expected;
    }), []);
  });

  test('_emoji_fold_code_point, los jamos hangul, los diacríticos y las minúsculas reproducen la normalización de catalog.mjs en cada code point', () => {
    const fold = bashCaseMap('_emoji_fold_code_point');
    const lower = bashCaseMap('_emoji_lower_code_point');
    const isDiacritic = bashRanges('DIACRITIC');
    // La fórmula de _emoji_hangul_jamos (Unicode, sección 3.12), escrita aparte para no confiar en el NFD de Node.
    const hangul = (codePoint) => {
      const index = codePoint - 0xac00;
      return String.fromCodePoint(0x1100 + Math.floor(index / 588), 0x1161 + Math.floor((index % 588) / 28), ...(index % 28 ? [0x11a7 + (index % 28)] : []));
    };
    const bashFold = (codePoint, character) => (codePoint >= 0xac00 && codePoint <= 0xd7a3 ? hangul(codePoint)
      : fold.get(String(codePoint)) ?? (isDiacritic(codePoint) ? '' : lower.get(String(codePoint)) ?? character));
    assert.deepEqual(sweep((codePoint, character) => bashFold(codePoint, character) === character.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase()), []);
  });

  test('los alias, los nombres de países, los códigos y los alias de región son los de catalog.json', () => {
    const aliases = bashCaseMap('_emoji_alias');
    for (const [category, emojis] of Object.entries(CATALOG.categories)) {
      for (const [emoji, names] of Object.entries(emojis)) for (const name of names) assert.equal(aliases.get(`${category}:${name}`), emoji, `${category}:${name}`);
    }
    assert.equal(aliases.size, Object.values(CATALOG.categories).flatMap((emojis) => Object.values(emojis).flat()).length);
    const names = bashCaseMap('_emoji_country_code_for_name');
    for (const [code, countryNames] of Object.entries(CATALOG.countries)) for (const name of countryNames) assert.equal(names.get(name), CATALOG.extraCountryNames[name] ?? code, name);
    for (const [name, code] of Object.entries(CATALOG.extraCountryNames)) assert.equal(names.get(name), code, name);
    assert.deepEqual(Object.fromEntries(bashCaseMap('_emoji_region_alias')), CATALOG.regionAliases);
    const codes = BASH_DATA.match(/^_emoji_is_country_code\(\) \{\n {2}case \$1 in\n {4}([A-Z|]+)\) return 0 ;;/m)[1].split('|');
    assert.deepEqual(codes, Object.keys(CATALOG.countries));
  });
});
