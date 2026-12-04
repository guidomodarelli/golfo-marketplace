import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { dirname, join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { EXIT_OK as BUILD_EXIT_OK, EXIT_USAGE as BUILD_EXIT_USAGE, formatCatalog, rebuildCatalog } from '../scripts/emoji/build-catalog.mjs';
import { CATALOG, decorateGroup, emojiFor, flagForCountry, flagForCountryCode } from '../scripts/emoji/catalog.mjs';
import { EXIT_FINDINGS, EXIT_OK, EXIT_USAGE, parseGroupsInput, splitLabel, verifyCatalog, verifyGroups } from '../scripts/emoji/verify.mjs';

const EMOJI_SCRIPTS = join(dirname(fileURLToPath(import.meta.url)), '..', 'scripts', 'emoji');
const VERIFY_SCRIPT = join(EMOJI_SCRIPTS, 'verify.mjs');
const BUILD_SCRIPT = join(EMOJI_SCRIPTS, 'build-catalog.mjs');

function runVerify(input) {
  return spawnSync(process.execPath, [VERIFY_SCRIPT], { input, encoding: 'utf8', env: { ...process.env, NO_COLOR: '1' } });
}

test('the catalog passes its own verifier: no U+FE0F, one grapheme, wide presentation', () => {
  assert.deepEqual(verifyCatalog(), []);
});

test('countries get their flag by Spanish or English name, with or without accents, or by ISO code', () => {
  assert.equal(flagForCountry('Argentina'), '🇦🇷');
  assert.equal(flagForCountry('Brasil'), '🇧🇷');
  assert.equal(flagForCountry('Brazil'), '🇧🇷');
  assert.equal(flagForCountry('méxico'), '🇲🇽');
  assert.equal(flagForCountry('MX'), '🇲🇽');
  assert.equal(flagForCountry('Narnia'), null);
});

test('pseudo-region codes do not turn into flags', () => {
  assert.equal(flagForCountryCode('XA'), null);
  assert.equal(flagForCountryCode('ZZ'), null);
  assert.equal(flagForCountryCode('EU'), '🇪🇺');
});

test('alias and retired region codes give the flag of the current code, and names never land on them', () => {
  assert.equal(flagForCountry('France'), '🇫🇷');
  assert.equal(flagForCountry('United Kingdom'), '🇬🇧');
  assert.equal(flagForCountry('Rusia'), '🇷🇺');
  assert.equal(flagForCountryCode('UK'), '🇬🇧');
  assert.equal(flagForCountryCode('FX'), '🇫🇷');
  // Retirados sin nombre propio en Intl: el alias se arma igual.
  assert.equal(flagForCountryCode('QU'), '🇪🇺');
  assert.equal(flagForCountryCode('CT'), '🇰🇮');
});

test('every code that gives a flag is one of the 258 RGI flags: no eurozone, Outlying Oceania or Sark', () => {
  assert.equal(flagForCountryCode('EZ'), null);
  assert.equal(flagForCountryCode('QO'), null);
  assert.equal(flagForCountryCode('CQ'), null);
  const letters = [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ'];
  const flags = new Set(letters.flatMap((first) => letters.map((second) => flagForCountryCode(first + second))).filter(Boolean));
  assert.equal(flags.size, 258);
});

test('environments: test and release take the test tube, prod takes the alarm', () => {
  assert.equal(emojiFor('test'), '🧪');
  assert.equal(emojiFor('release', { category: 'environment' }), '🧪');
  assert.equal(emojiFor('Producción'), '🚨');
  assert.equal(emojiFor('prod'), '🚨');
});

test('a bare two-letter code without a category is not read as a country', () => {
  assert.equal(emojiFor('ar'), null);
  assert.equal(emojiFor('ar', { category: 'country' }), '🇦🇷');
});

test('an unknown category fails and lists the valid ones', () => {
  assert.throws(() => emojiFor('x', { category: 'planet' }), /country, environment, os, fileType/);
});

test('decorateGroup decorates all or none, and nothing without color', () => {
  assert.deepEqual(decorateGroup(['test', 'prod']), { decorated: true, labels: ['🧪 test', '🚨 prod'] });
  assert.deepEqual(decorateGroup(['test', 'canary', 'prod']), { decorated: false, labels: ['test', 'canary', 'prod'] });
  assert.deepEqual(decorateGroup(['test', 'prod'], { color: false }).labels, ['test', 'prod']);
});

test('what decorateGroup produces passes the verifier', () => {
  const countries = decorateGroup(['Argentina', 'Brasil', 'Chile'], { category: 'country' });
  const environments = decorateGroup(['dev', 'staging', 'prod'], { category: 'environment' });
  assert.deepEqual(verifyGroups([{ name: 'países', labels: countries.labels }, { name: 'entornos', labels: environments.labels }]), []);
});

test('splitLabel separates the leading emoji from the text', () => {
  assert.deepEqual(splitLabel('🇦🇷 Argentina'), { emoji: '🇦🇷', text: 'Argentina' });
  assert.deepEqual(splitLabel('Argentina'), { emoji: null, text: 'Argentina' });
  assert.deepEqual(splitLabel('🧪 🚨 test'), { emoji: '🧪 🚨', text: 'test' });
});

test('the verifier flags each rule', () => {
  const rules = (labels, name) => verifyGroups([{ name, labels }]).map((finding) => finding.rule);
  assert.deepEqual(rules(['🧪 test', 'canary']), ['all-or-none']);
  assert.deepEqual(rules(['✅\u{FE0F} listo']), ['variation-selector']);
  assert.deepEqual(rules(['⚠\u{FE0F} aviso']), ['variation-selector', 'wide-presentation']);
  assert.deepEqual(rules(['🖼 imagen']), ['wide-presentation']);
  assert.deepEqual(rules(['🧪']), ['emoji-alone']);
  assert.deepEqual(rules(['🧪🚨 test']), ['single-grapheme']);
  assert.deepEqual(rules(['🧪 🚨 test']), ['single-grapheme']);
  assert.deepEqual(rules(['🧪 🚨']), ['single-grapheme', 'emoji-alone']);
  assert.deepEqual(rules(['🧪 —']), ['emoji-alone']);
  const inconsistent = verifyGroups([{ name: 'a', labels: ['🧪 test'] }, { name: 'b', labels: ['🚨 test'] }]);
  assert.deepEqual(inconsistent.map((finding) => [finding.rule, finding.group]), [['inconsistent-emoji', 'b']]);
});

test('parseGroupsInput accepts the object or the bare array and rejects other shapes', () => {
  assert.equal(parseGroupsInput('{"groups":[{"labels":["a"]}]}').length, 1);
  assert.equal(parseGroupsInput('[{"labels":["a"]}]').length, 1);
  assert.throws(() => parseGroupsInput('{"groups":[{"labels":[1]}]}'), /se espera/);
  assert.throws(() => parseGroupsInput('nope'), /no es JSON válido/);
});

test('CLI: exit 0 without findings, 1 with findings, 2 on invalid input, plain text without color', () => {
  const clean = runVerify('[{"labels":["🧪 test","🚨 prod"]}]');
  assert.equal(clean.status, EXIT_OK);
  assert.match(clean.stdout, /sin hallazgos/);
  assert.doesNotMatch(clean.stdout, new RegExp(String.fromCharCode(27)));

  const findings = runVerify('[{"name":"tabla","labels":["🧪 test","canary"]}]');
  assert.equal(findings.status, EXIT_FINDINGS);
  assert.match(findings.stdout, /all-or-none · tabla/);

  const invalid = runVerify('nope');
  assert.equal(invalid.status, EXIT_USAGE);
  assert.match(invalid.stderr, /no es JSON válido/);
});

test('catalog.json is up to date with Intl: build-catalog --check exits 0 and rejects unknown arguments', () => {
  const check = spawnSync(process.execPath, [BUILD_SCRIPT, '--check'], { encoding: 'utf8' });
  assert.equal(check.status, BUILD_EXIT_OK, check.stderr);
  const unknown = spawnSync(process.execPath, [BUILD_SCRIPT, '--write'], { encoding: 'utf8' });
  assert.equal(unknown.status, BUILD_EXIT_USAGE);
  assert.match(unknown.stderr, /argumento desconocido «--write»/);
});

test('rebuilding keeps the hand-edited sections and regenerates countries and aliases', () => {
  const edited = { ...CATALOG, extraCountryNames: { patria: 'AR' }, countries: {}, regionAliases: {} };
  const rebuilt = rebuildCatalog(edited);
  assert.deepEqual(rebuilt.extraCountryNames, { patria: 'AR' });
  assert.deepEqual(rebuilt.categories, CATALOG.categories);
  assert.deepEqual(rebuilt.countries, CATALOG.countries);
  assert.deepEqual(rebuilt.regionAliases, CATALOG.regionAliases);
  assert.match(formatCatalog(rebuilt), /\n {4}"AR": \["argentina"\],\n/);
});

test('catalog.json keeps the contract the other languages read: normalized names, one code per name, aliases to flags', () => {
  const normalize = (value) => value.normalize('NFD').replace(/\p{Diacritic}/gu, '').trim().toLowerCase();
  const names = Object.values(CATALOG.countries).flat();
  assert.equal(Object.keys(CATALOG.countries).length, 258);
  assert.equal(new Set(names).size, names.length, 'a name points to two countries');
  for (const name of [...names, ...Object.keys(CATALOG.extraCountryNames)]) assert.equal(normalize(name), name);
  for (const code of [...Object.values(CATALOG.regionAliases), ...Object.values(CATALOG.extraCountryNames)]) assert.ok(code in CATALOG.countries, code);
  for (const aliases of Object.values(CATALOG.categories).flatMap((emojis) => Object.values(emojis))) {
    for (const alias of aliases) assert.equal(normalize(alias), alias);
  }
});
