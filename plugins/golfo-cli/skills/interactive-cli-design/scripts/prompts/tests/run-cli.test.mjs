/** Contrato de proceso de los dos ejemplos: stdout, stderr y exit code, sin terminal. */
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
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

/** Un CLI que ya creó algo y después espera, falla con motivo o falla sin prever, según `--how`. */
const interrupted = {
  node: ['node', ['--input-type=module', '-e', `
import { choice, CliError, defineCli, runCli } from './node/index.mjs';
const cli = defineCli({ name: 'publicar', version: '1.0.0', description: 'Publica.', json: true, params: { how: choice(['wait', 'fail', 'crash', 'early'], { description: 'Cómo termina', required: true }) } });
process.exitCode = await runCli(cli, { argv: process.argv.slice(1), async run({ values, progress }) {
  if (values.how !== 'early') { progress.done.push('release-42'); progress.resumeCommand = 'publicar --resume release-42'; }
  if (values.how === 'fail') throw new CliError('upload_failed', 'No pude subirlo.', { exitCode: 3 });
  if (values.how === 'crash') throw new Error('inesperado');
  process.stderr.write('esperando\\n');
  await new Promise(resolve => setTimeout(resolve, 20000));
} });`, '--']],
  python: [process.env.PYTHON || 'python3', ['-c', `
import sys, time
sys.path.insert(0, 'python')
from cli_prompts import CliError, choice, define_cli, run_cli
cli = define_cli(name='publicar', version='1.0.0', description='Publica.', json=True, params={'how': choice(['wait', 'fail', 'crash', 'early'], description='Cómo termina', required=True)})
def run(context):
    how = context.values['how']
    if how != 'early':
        context.progress.done.append('release-42')
        context.progress.resume_command = 'publicar --resume release-42'
    if how == 'fail': raise CliError('upload_failed', 'No pude subirlo.', exit_code=3)
    if how == 'crash': raise ValueError('inesperado')
    print('esperando', file=sys.stderr, flush=True)
    time.sleep(20)
sys.exit(run_cli(cli, run))`]],
};
const DONE = { done: ['release-42'], resume_command: 'publicar --resume release-42' };

/** Corre sin terminal y, si se pide, manda la señal cuando `run` ya empezó. */
function finish([program, options], argv, signal) {
  return new Promise((resolve, reject) => {
    const child = spawn(program, [...options, ...argv], { cwd: directory, env, stdio: ['ignore', 'pipe', 'pipe'] });
    const result = { stdout: '', stderr: '' };
    let sent = false;
    child.stdout.on('data', chunk => { result.stdout += chunk; });
    child.stderr.on('data', chunk => {
      result.stderr += chunk;
      if (signal && !sent && result.stderr.includes('esperando')) sent = child.kill(signal);
    });
    child.on('error', reject);
    child.on('close', status => resolve({ ...result, status }));
  });
}

for (const [name, program] of Object.entries(interrupted)) {
  test('cancelar sin terminal deja un solo documento con lo hecho en ' + name, { skip: process.platform === 'win32' }, async () => {
    for (const [signal, status] of [['SIGTERM', 143], ['SIGINT', 130]]) {
      const cancelled = await finish(program, ['--how', 'wait', '--json'], signal);
      assert.equal(cancelled.status, status, cancelled.stderr);
      assert.deepEqual(JSON.parse(cancelled.stdout), { ok: false, error: { code: 'cancelled', message: 'Cancelado: lo que ya se hizo queda hecho.' }, ...DONE });
      const human = await finish(program, ['--how', 'wait', '--no-input'], signal);
      assert.equal(human.status, status);
      assert.equal(human.stdout, '');
      assert.match(human.stderr, /queda hecho\.\n\s+Ya quedó hecho: release-42\n\s+Para seguir: publicar --resume release-42/);
    }
    const early = JSON.parse((await finish(program, ['--how', 'early', '--json'], 'SIGTERM')).stdout);
    assert.deepEqual([early.error.message, early.done], ['Cancelado: no se cambió nada.', []]);
  });

  test('un fallo después de actuar cuenta lo hecho y cómo seguir en ' + name, async () => {
    const human = await finish(program, ['--how', 'fail']);
    assert.equal(human.status, 3);
    assert.match(human.stderr, /error: No pude subirlo\.\n\s+Ya quedó hecho: release-42\n\s+Para seguir: publicar --resume release-42/);
    assert.deepEqual(JSON.parse((await finish(program, ['--how', 'fail', '--json'])).stdout), { ok: false, error: { code: 'upload_failed', message: 'No pude subirlo.' }, ...DONE });
    const crash = await finish(program, ['--how', 'crash', '--json']);
    assert.equal(crash.status, 1);
    assert.equal(JSON.parse(crash.stdout).error.code, 'unexpected');
    assert.match((await finish(program, ['--how', 'crash'])).stderr, /Ya quedó hecho: release-42/);
    const { error_codes: codes } = JSON.parse((await finish(program, ['--help', '--json'])).stdout);
    assert.ok(codes.includes('cancelled') && codes.includes('unexpected'));
  });
}
