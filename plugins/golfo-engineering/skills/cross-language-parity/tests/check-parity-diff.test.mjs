/**
 * Tests de check-parity-diff.mjs sobre repositorios git reales en un directorio temporal: el script corre como CLI,
 * igual que lo usa un agente o la CI.
 */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const SCRIPT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'scripts', 'check-parity-diff.mjs');

function createRepository(files) {
  const root = mkdtempSync(path.join(tmpdir(), 'parity-'));
  const run = (...args) => execFileSync('git', args, { cwd: root, stdio: 'pipe' });
  run('init', '-q', '-b', 'main');
  run('config', 'user.email', 'test@example.invalid');
  run('config', 'user.name', 'Test');
  run('config', 'core.autocrlf', 'false');
  writeFiles(root, files);
  run('add', '-A');
  run('commit', '-q', '-m', 'base');
  run('checkout', '-q', '-b', 'feature');
  return { root, run };
}

function writeFiles(root, files) {
  for (const [relativePath, content] of Object.entries(files)) {
    const absolute = path.join(root, relativePath);
    mkdirSync(path.dirname(absolute), { recursive: true });
    writeFileSync(absolute, content);
  }
}

function check(root, ...args) {
  const environment = { ...process.env, NO_COLOR: '1' };
  delete environment.FORCE_COLOR;
  const result = spawnSync(process.execPath, [SCRIPT, '--base', 'main', ...args], { cwd: root, encoding: 'utf8', env: environment });
  return { code: result.status, stdout: result.stdout, stderr: result.stderr };
}

function checkJson(root) {
  const result = check(root, '--json');
  return { code: result.code, report: JSON.parse(result.stdout) };
}

const PORTS = {
  'lib/catalog.mjs': 'export const value = 1;\n',
  'lib/catalog.sh': 'value=1\n',
  'lib/catalog.py': 'value = 1\n',
  'tests/emoji-parity.test.mjs': '// casos de catalog.sh y catalog.py\n',
  'tests/other-parity.test.mjs': '// casos de verify.sh\n',
};

test('sin cambios en componentes con versiones en varios lenguajes sale con 0', (context) => {
  const { root } = createRepository({ ...PORTS, 'README.md': 'hola\n' });
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'README.md': 'chau\n' });
  const { code, report } = checkJson(root);
  assert.equal(code, 0);
  assert.deepEqual(report.groups, []);
});

test('el mismo cambio en todas las versiones pasa', (context) => {
  const { root } = createRepository(PORTS);
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'lib/catalog.mjs': 'x\n', 'lib/catalog.sh': 'x\n', 'lib/catalog.py': 'x\n' });
  const { code, report } = checkJson(root);
  assert.equal(code, 0);
  assert.equal(report.groups.length, 1);
  assert.equal(report.groups[0].status, 'ok');
  assert.equal(report.groups[0].name, 'lib/catalog');
});

test('cambiar una sola versión sin tocar la suite de paridad es una brecha', (context) => {
  const { root } = createRepository(PORTS);
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'lib/catalog.sh': 'value=2\n' });
  const { code, report } = checkJson(root);
  assert.equal(code, 1);
  assert.equal(report.ok, false);
  assert.equal(report.groups[0].status, 'gap');
  assert.deepEqual(report.groups[0].changed, ['lib/catalog.sh']);
  assert.deepEqual(report.groups[0].unchanged, ['lib/catalog.mjs', 'lib/catalog.py']);
});

test('cambiar una sola versión junto con la suite de paridad queda como aviso', (context) => {
  const { root } = createRepository(PORTS);
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'lib/catalog.sh': 'value=2\n', 'tests/emoji-parity.test.mjs': '// caso nuevo de catalog.sh\n' });
  const { code, report } = checkJson(root);
  assert.equal(code, 0);
  assert.equal(report.groups[0].status, 'warn');
  assert.deepEqual(report.groups[0].tests, ['tests/emoji-parity.test.mjs']);
});

test('un test de paridad de otro componente no cubre al grupo', (context) => {
  const { root } = createRepository(PORTS);
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'lib/catalog.mjs': 'export const value = 2;\n', 'tests/other-parity.test.mjs': '// caso nuevo de verify.sh\n' });
  const { code, report } = checkJson(root);
  assert.equal(code, 1);
  assert.equal(report.groups[0].status, 'gap');
  assert.deepEqual(report.groups[0].tests, []);
});

test('una carpeta con caracteres no ASCII no esconde la brecha', (context) => {
  const { root } = createRepository({ 'catálogo/catalog.mjs': 'a\n', 'catálogo/catalog.py': 'a\n' });
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'catálogo/catalog.mjs': 'b\n' });
  const { code, report } = checkJson(root);
  assert.equal(code, 1);
  assert.deepEqual(report.groups[0].changed, ['catálogo/catalog.mjs']);
  assert.deepEqual(report.groups[0].unchanged, ['catálogo/catalog.py']);
});

test('una versión nueva al lado de un grupo declarado sin sumarla al parity.json es una brecha', (context) => {
  const manifest = JSON.stringify({ groups: [{ name: 'catalog', files: ['catalog.mjs', 'catalog.py'], tests: ['parity.test.mjs'] }] });
  const { root } = createRepository({ 'lib/parity.json': manifest, 'lib/catalog.mjs': 'a\n', 'lib/catalog.py': 'a\n', 'lib/parity.test.mjs': 'a\n' });
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'lib/catalog.ps1': 'a\n' });
  const { code, report } = checkJson(root);
  assert.equal(code, 1);
  assert.equal(report.groups[0].status, 'gap');
  assert.deepEqual(report.groups[0].unregistered, ['lib/catalog.ps1']);
});

test('sin --base usa origin/HEAD y, si no hay rama base, sale con 2 y pide --base', (context) => {
  const { root, run } = createRepository(PORTS);
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'lib/catalog.py': 'value = 2\n' });
  run('commit', '-q', '-am', 'cambio solo en Python');
  const environment = { ...process.env, NO_COLOR: '1' };
  const withoutBase = spawnSync(process.execPath, [SCRIPT, '--json'], { cwd: root, encoding: 'utf8', env: environment });
  assert.equal(withoutBase.status, 2);
  assert.match(withoutBase.stderr, /pasala con --base <ref>/);
  // Un remoto cuya rama por defecto se llama trunk: origin/HEAD apunta a ella.
  run('update-ref', 'refs/remotes/origin/trunk', 'main');
  run('symbolic-ref', 'refs/remotes/origin/HEAD', 'refs/remotes/origin/trunk');
  const withRemoteHead = spawnSync(process.execPath, [SCRIPT, '--json'], { cwd: root, encoding: 'utf8', env: environment });
  assert.equal(withRemoteHead.status, 1, withRemoteHead.stderr);
  assert.equal(JSON.parse(withRemoteHead.stdout).base, 'origin/trunk');
});

test('los commits de la rama cuentan, no solo el árbol de trabajo', (context) => {
  const { root, run } = createRepository(PORTS);
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'lib/catalog.py': 'value = 2\n' });
  run('commit', '-q', '-am', 'solo python');
  const { code, report } = checkJson(root);
  assert.equal(code, 1);
  assert.deepEqual(report.groups[0].changed, ['lib/catalog.py']);
});

test('borrar una versión sin tocar las demás ni la suite es una brecha', (context) => {
  const { root, run } = createRepository(PORTS);
  context.after(() => rmSync(root, { recursive: true, force: true }));
  run('rm', '-q', 'lib/catalog.py');
  const { code, report } = checkJson(root);
  assert.equal(code, 1);
  assert.deepEqual(report.groups[0].changed, ['lib/catalog.py']);
});

test('una versión nueva sin registrarla en la suite de paridad es una brecha', (context) => {
  const { root } = createRepository(PORTS);
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'lib/catalog.ps1': '$value = 1\n' });
  const { code, report } = checkJson(root);
  assert.equal(code, 1);
  assert.deepEqual(report.groups[0].changed, ['lib/catalog.ps1']);
});

test('dos extensiones del mismo lenguaje no forman un grupo', (context) => {
  const { root } = createRepository({ 'lib/util.js': 'a\n', 'lib/util.mjs': 'b\n' });
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'lib/util.js': 'c\n' });
  const { code, report } = checkJson(root);
  assert.equal(code, 0);
  assert.deepEqual(report.groups, []);
});

test('un grupo declarado en parity.json usa sus archivos y su suite aunque los nombres difieran', (context) => {
  const manifest = JSON.stringify({
    groups: [{ name: 'cliente http', files: ['node/client.mjs', 'py/http_client.py'], tests: ['conformance/run.mjs'] }],
  });
  const { root } = createRepository({
    'sdk/parity.json': manifest,
    'sdk/node/client.mjs': 'a\n',
    'sdk/py/http_client.py': 'a\n',
    'sdk/conformance/run.mjs': 'a\n',
    'sdk/other-parity.test.mjs': 'a\n',
  });
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'sdk/node/client.mjs': 'b\n', 'sdk/other-parity.test.mjs': 'b\n' });
  let result = checkJson(root);
  assert.equal(result.code, 1, 'un test de paridad que no es el del grupo no alcanza');
  assert.equal(result.report.groups[0].name, 'cliente http');
  assert.deepEqual(result.report.groups[0].unchanged, ['sdk/py/http_client.py']);
  writeFiles(root, { 'sdk/conformance/run.mjs': 'b\n' });
  result = checkJson(root);
  assert.equal(result.code, 0);
  assert.equal(result.report.groups[0].status, 'warn');
});

test('borrar una versión declarada y sacarla del parity.json en el mismo cambio sigue siendo una brecha', (context) => {
  const manifest = (files) => JSON.stringify({ groups: [{ name: 'cliente http', files, tests: ['conformance/run.mjs'] }] });
  const { root, run } = createRepository({
    'sdk/parity.json': manifest(['node/client.mjs', 'python/http_client.py', 'powershell/request.ps1']),
    'sdk/node/client.mjs': 'a\n',
    'sdk/python/http_client.py': 'a\n',
    'sdk/powershell/request.ps1': 'a\n',
    'sdk/conformance/run.mjs': 'a\n',
  });
  context.after(() => rmSync(root, { recursive: true, force: true }));
  run('rm', '-q', 'sdk/powershell/request.ps1');
  writeFiles(root, { 'sdk/parity.json': manifest(['node/client.mjs', 'python/http_client.py']) });
  const { code, report } = checkJson(root);
  assert.equal(code, 1);
  assert.equal(report.groups[0].status, 'gap');
  assert.deepEqual(report.groups[0].changed, ['sdk/powershell/request.ps1']);
  assert.deepEqual(report.groups[0].unchanged, ['sdk/node/client.mjs', 'sdk/python/http_client.py']);
});

test('un parity.json inválido sale con 2 y dice qué archivo falló', (context) => {
  const { root } = createRepository({ 'parity.json': '{ no es json' });
  context.after(() => rmSync(root, { recursive: true, force: true }));
  const result = check(root);
  assert.equal(result.code, 2);
  assert.match(result.stderr, /parity\.json no es JSON válido/);
});

test('una ref base inexistente o un argumento desconocido salen con 2', (context) => {
  const { root } = createRepository(PORTS);
  context.after(() => rmSync(root, { recursive: true, force: true }));
  const missingBase = spawnSync(process.execPath, [SCRIPT, '--base', 'no-existe'], { cwd: root, encoding: 'utf8' });
  assert.equal(missingBase.status, 2);
  assert.match(missingBase.stderr, /la ref base «no-existe» no existe/);
  const unknown = check(root, '--foo');
  assert.equal(unknown.code, 2);
  assert.match(unknown.stderr, /argumento desconocido «--foo»/);
});

test('el reporte en texto plano no lleva escapes ANSI y dice qué hacer con la brecha', (context) => {
  const { root } = createRepository(PORTS);
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'lib/catalog.mjs': 'export const value = 2;\n' });
  const result = check(root);
  assert.equal(result.code, 1);
  assert.doesNotMatch(result.stdout, /\u001b\[/);
  assert.match(result.stdout, /✖ lib\/catalog \(inferido\)/);
  assert.match(result.stdout, /sin cambios: lib\/catalog\.py, lib\/catalog\.sh/);
  assert.match(result.stdout, /1 brecha\(s\) de paridad/);
});

test('con FORCE_COLOR el reporte lleva color', (context) => {
  const { root } = createRepository(PORTS);
  context.after(() => rmSync(root, { recursive: true, force: true }));
  writeFiles(root, { 'lib/catalog.mjs': 'x\n', 'lib/catalog.sh': 'x\n', 'lib/catalog.py': 'x\n' });
  const environment = { ...process.env, FORCE_COLOR: '1' };
  delete environment.NO_COLOR;
  const result = spawnSync(process.execPath, [SCRIPT, '--base', 'main'], { cwd: root, encoding: 'utf8', env: environment });
  assert.equal(result.status, 0);
  assert.match(result.stdout, /\u001b\[32m✔/);
});
