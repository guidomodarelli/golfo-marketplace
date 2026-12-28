import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { after, test } from 'node:test';
import { fileURLToPath } from 'node:url';

const scriptsDirectory = fileURLToPath(new URL('../scripts/', import.meta.url));
const workspace = mkdtempSync(path.join(tmpdir(), 'suite-reports-'));
after(() => rmSync(workspace, { recursive: true, force: true }));

let reportCount = 0;

/** Escribe un reporte con la forma de Vitest 5: { archivo: { test: estado o [estado, duración] } } o una lista de pares. */
function writeReport(files) {
  const entries = Array.isArray(files) ? files : Object.entries(files);
  const testResults = entries.map(([name, tests]) => {
    const assertionResults = Object.entries(tests).map(([fullName, value]) => {
      const [status, duration = 1] = [value].flat();
      return { fullName, title: fullName, ancestorTitles: [], status, duration };
    });
    const total = assertionResults.reduce((sum, { duration }) => sum + duration, 0);
    return { name, startTime: 1_000, endTime: 1_000 + total, status: 'passed', assertionResults };
  });
  reportCount += 1;
  const reportPath = path.join(workspace, `report-${reportCount}.json`);
  writeFileSync(reportPath, JSON.stringify({ testResults }));
  return reportPath;
}

function runScript(script, ...args) {
  const { status, stdout, stderr } = spawnSync(process.execPath, [path.join(scriptsDirectory, script), ...args], { encoding: 'utf8' });
  return { status, stdout, stderr };
}

function compare(...args) {
  const { status, stdout, stderr } = runScript('check-suite-parity.mjs', ...args, '--json');
  assert.equal(stderr, '');
  const comparison = JSON.parse(stdout);
  return { status, comparison, rules: comparison.findings.map(({ rule, file, test: name }) => [rule, file, name].filter(Boolean)) };
}

const baseline = () => writeReport({ '/r/a.test.ts': { one: 'passed', two: 'passed' }, '/r/b.test.ts': { three: 'passed' } });

test('los mismos tests repartidos en shards pasan', () => {
  const { status, comparison } = compare(
    '--before', baseline(),
    '--after', writeReport({ '/r/b.test.ts': { three: 'passed' } }),
    '--after', writeReport({ '/r/a.test.ts': { one: 'passed', two: 'passed' } }),
  );
  assert.equal(status, 0);
  assert.deepEqual(comparison.after, { files: 2, tests: 3 });
});

test('un archivo que quedó afuera falla con SUITE001', () => {
  const { status, rules } = compare('--before', baseline(), '--after', writeReport({ '/r/b.test.ts': { three: 'passed' } }));
  assert.equal(status, 1);
  assert.deepEqual(rules, [['SUITE001', '/r/a.test.ts']]);
});

test('un archivo que corre en dos shards falla con SUITE002', () => {
  const { status, rules } = compare('--before', baseline(), '--after', baseline(), '--after', writeReport({ '/r/b.test.ts': { three: 'passed' } }));
  assert.equal(status, 1);
  assert.deepEqual(rules, [['SUITE002', '/r/b.test.ts']]);
});

test('un archivo que ya corría en dos projects no cuenta como duplicado y perder uno falla', () => {
  const run = ['/r/a.test.ts', { one: 'passed' }];
  assert.equal(compare('--before', writeReport([run, run]), '--after', writeReport([run, run])).status, 0);
  assert.deepEqual(compare('--before', writeReport([run, run]), '--after', writeReport([run])).rules, [['SUITE001', '/r/a.test.ts']]);
});

test('un archivo que falla fuera de sus tests falla con SUITE006, salvo que ya fallara antes', () => {
  const failSuite = (reportPath) => {
    const report = JSON.parse(readFileSync(reportPath, 'utf8'));
    report.testResults[0].status = 'failed';
    writeFileSync(reportPath, JSON.stringify(report));
    return reportPath;
  };
  const { status, rules } = compare('--before', baseline(), '--after', failSuite(baseline()));
  assert.equal(status, 1);
  assert.deepEqual(rules, [['SUITE006', '/r/a.test.ts']]);
  assert.equal(compare('--before', failSuite(baseline()), '--after', failSuite(baseline())).status, 0);
});

test('un test borrado, salteado o roto falla con su regla', () => {
  const before = writeReport({ '/r/a.test.ts': { gone: 'passed', skipped: 'passed', broken: 'passed' } });
  const { status, rules } = compare('--before', before, '--after', writeReport({ '/r/a.test.ts': { skipped: 'skipped', broken: 'failed' } }));
  assert.equal(status, 1);
  assert.deepEqual(rules, [
    ['SUITE003', '/r/a.test.ts', 'gone'],
    ['SUITE004', '/r/a.test.ts', 'skipped'],
    ['SUITE005', '/r/a.test.ts', 'broken'],
  ]);
});

test('lo que ya estaba salteado o roto no cuenta, y los archivos nuevos se informan sin fallar', () => {
  const before = writeReport({ '/r/a.test.ts': { skipped: 'skipped', broken: 'failed' } });
  const current = writeReport({ '/r/a.test.ts': { skipped: 'skipped', broken: 'failed' }, '/r/new.test.ts': { extra: 'passed' } });
  const { status, comparison } = compare('--before', before, '--after', current);
  assert.equal(status, 0);
  assert.deepEqual(comparison.newFiles, ['/r/new.test.ts']);
});

test('--rename y --root emparejan archivos renombrados y corridas en carpetas distintas', () => {
  const current = writeReport({ '/ci/a.node.test.ts': { one: 'passed', two: 'passed' }, '/ci/b.test.ts': { three: 'passed' } });
  const { status, comparison } = compare('--before', baseline(), '--after', current, '--root', '/r', '--root', '/ci/', '--rename', '.test.ts=.node.test.ts');
  assert.equal(status, 0);
  assert.deepEqual(comparison.newFiles, []);
});

test('la salida de texto nombra la regla, el archivo y el arreglo', () => {
  const { stdout } = runScript('check-suite-parity.mjs', '--before', baseline(), '--after', writeReport({ '/r/b.test.ts': { three: 'passed' } }));
  assert.match(stdout, /SUITE001 \/r\/a\.test\.ts\n {2}El archivo dejó de correr/);
});

test('los errores de uso y los reportes inválidos salen con 2 sin stdout', () => {
  const invalidReport = path.join(workspace, 'invalid.json');
  writeFileSync(invalidReport, '{}');
  const cases = [
    [['check-suite-parity.mjs'], /falta --before y --after/],
    [['check-suite-parity.mjs', '--unknown'], /--unknown/],
    [['check-suite-parity.mjs', '--before', baseline(), '--after', invalidReport], /falta testResults/],
    [['check-suite-parity.mjs', '--before', writeReport({}), '--after', baseline()], /ningún archivo de test/],
    [['check-suite-parity.mjs', '--before', baseline(), '--after', baseline(), '--rename', 'x'], /<antes>=<ahora>/],
    [['find-hidden-waits.mjs'], /falta al menos un reporte/],
    [['find-hidden-waits.mjs', path.join(workspace, 'missing.json')], /no se pudo leer/],
    [['find-hidden-waits.mjs', baseline(), '--top', '0'], /entero positivo/],
  ];
  for (const [args, message] of cases) {
    const { status, stdout, stderr } = runScript(...args);
    assert.equal(status, 2, args.join(' '));
    assert.equal(stdout, '');
    assert.match(stderr, message);
  }
});

test('--help documenta los dos verificadores', () => {
  for (const script of ['check-suite-parity.mjs', 'find-hidden-waits.mjs']) {
    const { status, stdout } = runScript(script, '--help');
    assert.equal(status, 0);
    assert.match(stdout, /^Uso: /);
  }
});

test('señala los tests que pasan justo después de un timeout y ordena los archivos lentos', () => {
  const report = writeReport({
    '/r/fast.test.ts': { quick: ['passed', 20], busy: ['passed', 7_000] },
    '/r/stuck.test.ts': { swallowed: ['passed', 10_040], failed: ['failed', 10_020] },
    '/r/own.test.ts': { custom: ['passed', 2_505] },
  });
  const { status, stdout } = runScript('find-hidden-waits.mjs', report, '--timeout', '2500', '--top', '2', '--json');
  const waits = JSON.parse(stdout);
  assert.equal(status, 0);
  assert.deepEqual(waits.suspects.map((suspect) => [suspect.test, suspect.timeoutMs]), [['swallowed', 10_000], ['custom', 2_500]]);
  assert.deepEqual(waits.slowestFiles.map(({ file }) => file), ['/r/stuck.test.ts', '/r/fast.test.ts']);
});
