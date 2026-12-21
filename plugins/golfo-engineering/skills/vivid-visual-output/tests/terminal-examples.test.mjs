import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { copyFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const python = process.env.LAUNCHER_PYTHON ?? process.env.EMOJI_PYTHON ?? 'python3';
const installer = fileURLToPath(new URL('../scripts/launcher/install-launcher.py', import.meta.url));
const library = '../../../tools/terminal-ui/README.md';
const launcher = '../references/launcher.md';
const terminal = '../references/terminal.md';

function examples(document, language) {
  const source = readFileSync(new URL(document, import.meta.url), 'utf8');
  return [...source.matchAll(/^```(js|python)\r?\n([\s\S]*?)^```\s*$/gm)]
    .filter(match => match[1] === language).map(match => match[2]);
}

/** Instala los módulos en un proyecto vacío y ejecuta el ejemplo exactamente como se distribuye. */
function project(context) {
  const directory = mkdtempSync(join(tmpdir(), 'ejemplos-terminal-'));
  context.after(() => rmSync(directory, { recursive: true, force: true }));
  const env = { ...process.env, HOME: directory, NO_COLOR: '1', TOOL_AGENT: '0', DEPLOY_AGENT: '0', PYTHONUTF8: '1', DEPLOY_CONFIG_DIR: directory };
  for (const runtime of ['node', 'python']) {
    const installation = spawnSync(python, [installer, runtime, directory], { env, encoding: 'utf8' });
    assert.equal(installation.status, 0, installation.stderr || installation.stdout);
  }
  for (const file of ['kit.mjs', 'kit.py', 'width-data.json']) {
    copyFileSync(new URL('../scripts/terminal/' + file, import.meta.url), join(directory, file));
  }
  return (document, language, index, args = [], status = 0) => {
    const snippet = examples(document, language)[index];
    const filename = join(directory, language === 'js' ? 'ejemplo.mjs' : 'ejemplo.py');
    writeFileSync(filename, snippet);
    const run = spawnSync(language === 'js' ? process.execPath : python, [filename, ...args],
      { cwd: directory, env, encoding: 'utf8', timeout: 10000 });
    assert.equal(run.status, status, run.error?.message ?? run.stderr);
    assert.doesNotMatch(run.stdout + run.stderr, /\x1b/);
    return { stdout: run.stdout.replaceAll('\r\n', '\n'), stderr: run.stderr.replaceAll('\r\n', '\n') };
  };
}

test('los ejemplos instalados de panel, confirmación, informe, tiempo y lanzador producen el mismo resultado', context => {
  const run = project(context);
  for (const [document, index, pattern] of [
    [library, 0, /Plan.*\n.*│ +│.*\n.*\[Enter\] \/ \[Esc\] cerrar/],
    [library, 1, /\[n\] \/ \[Enter\] no\n\n<s> \/ <Enter> sí/],
    [library, 2, /Servicio +Estado\napi +✔ hecho/],
    [library, 3, /^\[ 2 h \] \[ 15 m \]\n$/],
    [launcher, 0, /^deploy v2\.4\n$/],
    [terminal, 0, /Revisa la publicación\.[\s\S]+Destino de prueba/],
  ]) {
    const node = run(document, 'js', index);
    assert.deepEqual(run(document, 'python', index), node);
    assert.match(node.stdout + node.stderr, pattern);
    if (document !== terminal) assert.equal(node.stderr, '');
  }
});

test('el informe de servicios documentado separa tabla, JSON, errores y progreso', context => {
  const run = project(context);
  const result = run(terminal, 'js', 1);
  assert.match(result.stdout, /^Servicio +Versión +Estado +Duración/);
  assert.match(result.stderr, /5 servicios, 1 con error/);
  const machine = run(terminal, 'js', 1, ['--json']);
  assert.equal(JSON.parse(machine.stdout).length, 5);
  assert.equal(machine.stderr, '');
  const failure = run(terminal, 'js', 1, ['--fail'], 1);
  assert.equal(failure.stdout, '');
  assert.match(failure.stderr, /El registro de despliegues no respondió/);
});
