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
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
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
 * EMOJI_BASH elige otro bash (en macOS, /bin/bash es el 3.2).
 */
const PORTS = [
  {
    name: 'bash',
    interpreter: process.env.EMOJI_BASH ?? 'bash',
    versionArguments: ['--version'],
    driver: (interpreter) => [interpreter, [join(PORTS_DIR, 'emoji-driver.sh')]],
    cli: (interpreter) => [interpreter, [join(EMOJI_SCRIPTS, 'verify.sh')]],
    extraTests: bashLocaleTest,
  },
];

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
];
const GROUP_CASES = [
  ...LABELS.map((label) => [{ name: 'uno', labels: [label] }]),
  [{ labels: ['🧪 test', 'canary'] }],
  [{ name: 'a', labels: ['🧪 test'] }, { name: 'b', labels: ['🚨 test'] }],
  [{ name: 'a', labels: ['🧪 Test'] }, { name: 'b', labels: ['🚨 TEST'] }, { labels: ['🧪 test', '🚨 prod'] }],
  [{ name: 'países', labels: ['🇦🇷 Argentina', '🇧🇷 Brasil', 'Chile'] }, { name: '', labels: [] }],
  [{ name: 'Ñ', labels: ['🧪 Ελλάδα'] }, { name: 'Ω', labels: ['🚨 ελλάδα'] }],
];
const CLI_INPUTS = [
  '[{"labels":["🧪 test","🚨 prod"]}]',
  '{"groups":[{"name":"tabla","labels":["🧪 test","canary"]}]}',
  JSON.stringify(GROUP_CASES.flat()),
  '{"groups":[{"name":"a","labels":["\\ud83e\\uddea test"]},{"name":5,"labels":[]},{"name":null,"labels":["x"]}]}',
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
  '[{"labels":["a\\u0000b"]}] ',
  '  \n [ { "labels" : [ "🧪 \\"q\\"" ] } ] \n',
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

/** Los casos como líneas del driver: campos separados por U+001F y un último campo «.». */
function driverLines() {
  const line = (...fields) => [...fields, END].join(FIELD);
  return [
    ...EMOJI_FOR_CASES.map(({ value, category }) => line('emojiFor', value, category)),
    ...FLAG_CASES.map((code) => line('flagForCountryCode', code)),
    ...DECORATE_CASES.map(({ values, category, color }) => line('decorateGroup', category, color ? '1' : '0', ...values)),
    ...LABELS.map((label) => line('splitLabel', label)),
    ...GROUP_CASES.map((groups) => line('verifyGroups', JSON.stringify(groups))),
  ];
}

function expectedResults() {
  return [
    ...EMOJI_FOR_CASES.map(nodeEmojiFor),
    ...FLAG_CASES.map(nodeFlag),
    ...DECORATE_CASES.map(nodeDecorate),
    ...LABELS.map(nodeSplit),
    ...GROUP_CASES.map(nodeVerify),
  ];
}

const describeCase = (line) => line.split(FIELD).slice(0, -1).join(' | ');

function isAvailable(port) {
  const probe = spawnSync(port.interpreter, port.versionArguments, { encoding: 'utf8' });
  return !probe.error && probe.status === 0;
}

for (const port of PORTS) {
  const available = isAvailable(port);
  const skip = !available && !REQUIRED_PORTS.has(port.name) ? `${port.interpreter} no está instalado` : false;

  describe(`versión de ${port.name}`, { skip }, () => {
    test(`${port.interpreter} está instalado (EMOJI_PORTS_REQUIRED la exige)`, () => {
      assert.ok(available, `${port.name}: no se pudo correr «${port.interpreter} ${port.versionArguments.join(' ')}».`);
    });

    test('el driver da los mismos resultados que Node en cada caso', () => {
      const lines = driverLines();
      const [command, args] = port.driver(port.interpreter);
      const run = spawnSync(command, args, { input: `${lines.join('\n')}\n`, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
      assert.equal(run.status, 0, `${port.name}: el driver salió con ${run.status}. stderr: ${run.stderr}`);
      const actual = run.stdout.replace(/\n$/, '').split('\n').map((result) => result.split(FIELD));
      const expected = expectedResults();
      assert.equal(actual.length, expected.length, `${port.name}: el driver devolvió ${actual.length} resultados para ${expected.length} casos.`);
      const mismatches = expected
        .map((result, index) => ({ caseLine: describeCase(lines[index]), expected: result, actual: actual[index] }))
        .filter(({ expected: wanted, actual: got }) => JSON.stringify(wanted) !== JSON.stringify(got));
      assert.deepEqual(mismatches.slice(0, 10), [], `${port.name}: ${mismatches.length} caso(s) distintos de Node.`);
    });

    test('el CLI sale con el mismo código y escribe lo mismo que verify.mjs', () => {
      const directory = mkdtempSync(join(tmpdir(), 'emoji-parity-'));
      try {
        const env = { ...process.env, NO_COLOR: '1' };
        const [command, args] = port.cli(port.interpreter);
        for (const input of CLI_INPUTS) {
          const node = spawnSync(process.execPath, [NODE_VERIFY], { input, encoding: 'utf8', env });
          const ported = spawnSync(command, args, { input, encoding: 'utf8', env });
          const context = `${port.name}, entrada ${JSON.stringify(input)}`;
          assert.equal(ported.status, node.status, `${context}: stderr ${ported.stderr}`);
          assert.equal(ported.stdout, node.stdout, context);
          // El mensaje de JSON inválido trae el detalle del parser de cada lenguaje: se compara hasta el paréntesis.
          assert.equal(ported.stderr.split(' (')[0], node.stderr.split(' (')[0], context);
        }
        const file = join(directory, 'grupos.json');
        writeFileSync(file, CLI_INPUTS[1]);
        const fromFile = spawnSync(command, [...args, file], { encoding: 'utf8', env });
        assert.equal(fromFile.status, 1);
        assert.equal(fromFile.stdout, spawnSync(process.execPath, [NODE_VERIFY, file], { encoding: 'utf8', env }).stdout);
        const missing = spawnSync(command, [...args, join(directory, 'no-existe.json')], { encoding: 'utf8', env });
        assert.equal(missing.status, 2);
        assert.match(missing.stderr, /^✖ /);
        const help = spawnSync(command, [...args, '--help'], { encoding: 'utf8', env });
        assert.equal(help.status, 0);
        assert.match(help.stdout, /^Uso: /);
      } finally {
        rmSync(directory, { recursive: true, force: true });
      }
    });

    port.extraTests?.(port);
  });
}
