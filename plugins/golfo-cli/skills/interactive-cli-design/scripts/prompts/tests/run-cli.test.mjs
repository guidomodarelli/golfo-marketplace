/** Contrato de proceso de los dos ejemplos: stdout, stderr y exit code, sin terminal. */
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const directory = fileURLToPath(new URL('..', import.meta.url));
const programs = { node: ['node', 'node/example.mjs'], python: [process.env.PYTHON || 'python3', 'python/example.py'] };
const env = { ...process.env, PROMPTS_DEMO_STEP_MS: '1' };
for (const name of ['CI', 'FORCE_COLOR', 'AI_AGENT', 'CLAUDECODE', 'CODEX_SESSION_ID', 'CODEX_THREAD_ID', 'CODEX_CI', 'HERMES_AGENT']) delete env[name];

/** Corre los dos y exige el mismo resultado, salvo el nombre del programa y la duración de cada paso. */
function run(argv, status) {
  const [node, python] = Object.values(programs).map(([program, script]) => {
    const result = spawnSync(program, [script, ...argv], { cwd: directory, env, encoding: 'utf8', input: '' });
    assert.equal(result.status, status, result.stderr);
    const stable = text => text.replaceAll('\r\n', '\n').replace(/(?:node|python) example\.(?:mjs|py)/g, 'demo').replace(/\d+\.\d+s/g, '0.0s');
    return { stdout: stable(result.stdout), stderr: stable(result.stderr) };
  });
  // El nombre del programa cambia el corte de los renglones: la paridad exacta está en definition-parity.
  const flat = result => JSON.stringify(result).replace(/(?:\\n| )+/g, ' ');
  assert.equal(flat(python), flat(node));
  return node;
}

const flags = tokenPath => ['--environment', 'staging', '--services', 'api,web', '--tag', 'beta', '--message', "it's", '--token-file', tokenPath, '--yes'];

test('el ejecutor da el mismo contrato en Node y Python', context => {
  const folder = mkdtempSync(join(tmpdir(), 'run-cli-'));
  context.after(() => rmSync(folder, { recursive: true, force: true }));
  const token = join(folder, 'token');
  writeFileSync(token, 'abcd1234\n');

  const human = run(flags(token), 0);
  assert.equal(human.stdout, 'environment=staging services=api,web tag=beta accent=turquesa\n');
  assert.doesNotMatch(human.stderr, /Para repetirlo/, 'sin preguntas no hace falta el comando equivalente');

  const document = JSON.parse(run([...flags(token), '--json'], 0).stdout);
  assert.equal(document.ok, true);
  assert.deepEqual(document.data.services, ['api', 'web']);
  assert.match(document.equivalent_command, /^demo --environment staging --services api,web --tag beta --message/);

  const missing = JSON.parse(run(['--json', '--environment', 'produccion', '--no-input'], 2).stdout);
  assert.deepEqual(missing.error.missing.map(item => item.flag), ['--services', '--tag', '--message', '--token-file', '--confirm', '--yes']);

  const invalid = run(['--enviroment', 'staging', '--tag', '??'], 2);
  assert.equal(invalid.stdout, '');
  assert.match(invalid.stderr, /No existe --enviroment\. ¿Quisiste decir --environment\?/);
  assert.match(invalid.stderr, /--tag: La etiqueta lleva/);

  assert.match(run(['--no-existe', '--help'], 0).stdout, /^Uso|\nUso: demo/);
  assert.equal(JSON.parse(run(['--help', '--json'], 0).stdout).name, 'prompts-demo');
  assert.equal(run(['--version'], 0).stdout, '1.2.0\n');

  writeFileSync(token, 'r9V');
  const short = run(flags(token), 2);
  assert.match(short.stderr, /--token-file: Es demasiado corto/);
  assert.doesNotMatch(short.stderr, /r9V|Subir imágenes/);
});
