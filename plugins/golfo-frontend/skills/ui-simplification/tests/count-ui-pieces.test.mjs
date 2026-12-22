import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { countPieces } from '../scripts/count-ui-pieces.mjs';

const SCRIPT = fileURLToPath(new URL('../scripts/count-ui-pieces.mjs', import.meta.url));
const RENAME_MODAL = `export const Rename = () => <Dialog><DialogTitle>Renombrar</DialogTitle>
  <input /><Button>Cancelar</Button><Button>Guardar</Button></Dialog>;`;
const INLINE_NAME = 'export const Rename = () => <input />;';

/** Repo temporal con `files` commiteados en `base`. */
function repository(context, files) {
  const cwd = mkdtempSync(join(tmpdir(), 'count-ui-pieces-'));
  context.after(() => rmSync(cwd, { recursive: true, force: true }));
  const git = (...args) => {
    const result = spawnSync('git', ['-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', '-c', 'commit.gpgsign=false', ...args], { cwd, encoding: 'utf8' });
    assert.equal(result.status, 0, result.stderr);
  };
  const write = (file, content) => {
    mkdirSync(dirname(join(cwd, file)), { recursive: true });
    writeFileSync(join(cwd, file), content);
  };
  for (const [file, content] of Object.entries(files)) write(file, content);
  git('init', '-q');
  git('add', '.');
  git('commit', '-qm', 'base');
  git('branch', 'base');
  const run = (args = ['--base', 'base'], directory = '.') => {
    const { status, stdout, stderr } = spawnSync(process.execPath, [SCRIPT, ...args], { cwd: join(cwd, directory), encoding: 'utf8' });
    return { status, stderr, report: stdout ? JSON.parse(stdout) : null };
  };
  return { cwd, write, run };
}

const ruleIds = (rules) => rules.map(({ id }) => id);

test('cuenta cada pieza una vez y no sus partes, los comentarios ni los genéricos', () => {
  assert.deepEqual(countPieces(RENAME_MODAL), { modals: 1, popovers: 0, buttons: 2, fields: 1 });
  assert.deepEqual(countPieces('<Dialog.Root><Dialog.Content><Popover /></Dialog.Content></Dialog.Root>'), { modals: 1, popovers: 1, buttons: 0, fields: 0 });
  assert.deepEqual(countPieces('const ref = useRef<Button>(null); // <Dialog>\n/* <button> */ <!-- <input> -->'), { modals: 0, popovers: 0, buttons: 0, fields: 0 });
  assert.deepEqual(countPieces('<el-dialog><text-field /></el-dialog>'), { modals: 1, popovers: 0, buttons: 0, fields: 1 });
});

test('pasa al reemplazar un modal por edición en el lugar', (context) => {
  const { write, run } = repository(context, { 'src/rename.tsx': RENAME_MODAL });
  write('src/rename.tsx', INLINE_NAME);
  const { status, report } = run();
  assert.equal(status, 0);
  assert.deepEqual(ruleIds(report.passed), ['KIS001', 'KIS002']);
  assert.deepEqual([report.before.modals, report.after.modals], [1, 0]);
});

test('falla con un modal en un archivo nuevo sin trackear y sugiere un arreglo', (context) => {
  const { write, run } = repository(context, { 'src/name.tsx': INLINE_NAME });
  write('src/rename.tsx', RENAME_MODAL);
  const { status, report } = run();
  assert.equal(status, 1);
  assert.deepEqual(ruleIds(report.failed), ['KIS001', 'KIS002']);
  assert.ok(report.failed.every(({ fix }) => fix));
});

test('un archivo movido no suma piezas y funciona desde un subdirectorio', (context) => {
  const { cwd, run } = repository(context, { 'src/rename.tsx': RENAME_MODAL });
  renameSync(join(cwd, 'src/rename.tsx'), join(cwd, 'src/rename-project.tsx'));
  const { status, report } = run(['--base', 'base'], 'src');
  assert.equal(status, 0);
  assert.deepEqual(report.after, report.before);
});

test('sin rutas cuenta los archivos nuevos de todo el repo desde un subdirectorio', (context) => {
  const { write, run } = repository(context, { 'src/name.tsx': INLINE_NAME });
  write('src/name.tsx', '<span />');
  write('rename.tsx', RENAME_MODAL);
  const { status, report } = run(['--base', 'base'], 'src');
  assert.equal(status, 1);
  assert.deepEqual(report.files, ['rename.tsx', 'src/name.tsx']);
  assert.deepEqual(run(['--base', 'base', '.'], 'src').report.files, ['src/name.tsx']);
});

test('limita por ruta, ignora tests y lista lo que no revisa', (context) => {
  const { write, run } = repository(context, { 'src/name.tsx': INLINE_NAME });
  write('src/name.tsx', '<span />');
  write('src/name.test.tsx', RENAME_MODAL);
  write('src/name.css', 'a {}');
  write('other/rename.tsx', RENAME_MODAL);
  const { status, report } = run(['--base', 'base', 'src']);
  assert.equal(status, 0);
  assert.deepEqual(report.files, ['src/name.tsx']);
  assert.deepEqual(report.unchecked, ['src/name.css']);
});

test('sale con 2 si no puede comparar', (context) => {
  const { run } = repository(context, { 'src/name.tsx': INLINE_NAME });
  assert.equal(run().status, 2);
  for (const args of [['--base', 'no-existe'], ['--base'], ['--otra']]) {
    const { status, stderr } = run(args);
    assert.equal(status, 2);
    assert.match(stderr, /^count-ui-pieces: /);
  }
});
