import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { COMMAND_ROW, CommandBuilder } from '../node/command-builder.mjs';
import { quoteArgument, SHELLS, splitCommand, UsageError } from '../node/command-line.mjs';
import { splitKeys } from '../node/keys.mjs';
import { createTerminalUI } from '../node/terminal-ui.mjs';
import { build } from './definition-builders.mjs';

const { invalid: _invalid, ...sources } = JSON.parse(readFileSync(new URL('definition-cases.json', import.meta.url), 'utf8'));
const definitions = Object.fromEntries(Object.entries(sources).map(([name, source]) => [name, build(source)]));
const ui = createTerminalUI();
/** Respuestas que daría cada control al editar un flag. */
const answers = {
  environment: ['staging', 'produccion', 'desarrollo'], services: [['api'], ['web', 'worker']], tag: ['beta', '2.0'], message: ["it's", 'hola mundo', '-x'],
  replicas: [3, -1], pause: [{ minutes: 1, seconds: 5 }], skip: [[], ['tests']], token: ['/run/token'], confirm: ['api', 'web'],
  origen: ['a b.txt'], destino: ['-c'], ruta: ['x'],
};
const press = (builder, ...keys) => keys.map(sequence => builder.handleKey(splitKeys(sequence, { flush: true }).keys[0])).at(-1);
const text = (builder, columns = 90, rows = 40) => ui.text(builder.view({ ui, columns, rows }), columns);
const DOWN = '\x1b[B';
const ESCAPE = '\x1b';

function replay(builder, { steps, columns, rows }) {
  const frames = [];
  for (const { load, key, command, answer } of steps) {
    if (load !== undefined) {
      try {
        frames.push(builder.load(load).map(problem => problem.message));
      } catch (error) {
        if (!(error instanceof UsageError)) throw error;
        frames.push(error.message);
      }
    } else {
      const result = press(builder, key);
      if (result?.action === 'edit') {
        if (result.item === COMMAND_ROW) builder.setCommand(command);
        else builder.setValue(result.item.key, answers[result.item.key][answer % answers[result.item.key].length]);
      }
      frames.push(result?.action ?? null);
    }
    frames.push(text(builder, columns, rows));
  }
  return [frames, builder.parts('powershell'), builder.dryRunParts()];
}

test('apila los flags, marca lo que falta y explica lo incompatible sin dejar sumarlo', () => {
  const builder = new CommandBuilder(definitions.publish, { shell: 'posix' });
  assert.match(text(builder), /0 flags · faltan 3/);
  assert.equal(press(builder, ' ').item.key, 'environment');
  builder.setValue('environment', 'staging');
  builder.setValue('services', ['api', 'web']);
  builder.setValue('yes', true);
  assert.match(text(builder), /3 flags · falta 1/);
  assert.match(text(builder), /node publicar\.mjs --environment staging --services api,web --yes/);
  press(builder, '/', 'd', 'r', 'y', '\r', ' ');
  assert.equal(builder.values.dryRun, undefined);
  assert.match(text(builder), /✖ --dry-run no va con --yes\./);
  assert.match(text(builder), /--confirm|--dry-run/);
  assert.deepEqual(builder.dryRunParts().slice(-1), ['--dry-run'], 'el ensayo reemplaza lo que excluye');
  assert.equal(builder.values.yes, true, 'copiar el ensayo no cambia lo armado');
});

test('la búsqueda encuentra un interruptor por el nombre que se ve', () => {
  const builder = new CommandBuilder(definitions.publish, { shell: 'posix' });
  press(builder, '/', ...'no-cache', '\r', ' ');
  assert.equal(builder.values.cache, false);
  assert.match(text(builder), /1 flag\b/);
});

test('cambiar un dato quita lo que dependía de él y deshacer lo recupera', () => {
  const builder = new CommandBuilder(definitions.publish, { shell: 'posix' });
  builder.setValue('environment', 'produccion');
  builder.setValue('services', ['api']);
  builder.setValue('confirm', 'web');
  assert.match(text(builder), /--confirm: Escribí el primer servicio/);
  builder.setValue('environment', 'staging');
  assert.equal(builder.values.confirm, undefined);
  press(builder, 'u');
  assert.deepEqual(builder.values, { environment: 'produccion', services: ['api'], confirm: 'web' });
});

test('un comando pegado se edita y conserva lo que se entendió', () => {
  const builder = new CommandBuilder(definitions.publish, { shell: 'posix' });
  const problems = builder.load("node publicar.mjs --environment staging \\\n  --message 'it'\\''s' --tga beta --help");
  assert.deepEqual(problems.map(problem => problem.code), ['unknown_flag', 'unexpected_argument']);
  assert.deepEqual(builder.values, { environment: 'staging', message: "it's" });
  assert.throws(() => builder.load("publicar --message 'abierto"), /Falta cerrar una comilla/);
  assert.deepEqual(builder.values, { environment: 'staging', message: "it's" });
});

test('separa lo que cada shell cita, también con barras antes de una comilla', () => {
  for (const value of ['C:\\my dir\\', 'C:\\a b\\\\', 'dijo "hola"', 'barra \\"', '\\\\servidor\\a b', "it's"]) {
    for (const shell of SHELLS) assert.deepEqual(splitCommand('demo --ruta ' + quoteArgument(value, shell) + ' fin', shell), ['demo', '--ruta', value, 'fin'], shell);
  }
  // En PowerShell la barra no escapa nada.
  assert.deepEqual(splitCommand('demo "C:\\my dir\\" fin', 'powershell'), ['demo', 'C:\\my dir\\', 'fin']);
});

test('un subcomando sin flags ya se puede copiar', () => {
  const builder = new CommandBuilder(definitions.files, { shell: 'posix' });
  assert.equal(press(builder, 'c'), undefined);
  assert.doesNotMatch(text(builder), /\[C\] copiar/);
  builder.setCommand('borrar');
  assert.equal(press(builder, 'c').action, 'copy');
  assert.match(text(builder), /\[C\] copiar/);
});

test('un dato sensible deja su lugar y nunca un valor', () => {
  const builder = new CommandBuilder(definitions.publish, { shell: 'posix' });
  press(builder, '/', 'h', 'e', 'a', 'd', '\r', ' ');
  assert.match(builder.parts().join(' '), /--header <texto>$/);
});

test('los subcomandos cambian los flags y descartan los que no comparten', () => {
  const builder = new CommandBuilder(definitions.files, { shell: 'posix' });
  assert.equal(press(builder, '\r').item, COMMAND_ROW);
  builder.setCommand('borrar');
  builder.setValue('ruta', 'x');
  builder.setCommand('copiar');
  assert.deepEqual(builder.values, {});
  assert.match(text(builder), /archivos copiar/);
  assert.equal(press(builder, ESCAPE).action, 'exit');
});

test('Node y Python dibujan los mismos bytes con las mismas teclas', () => {
  const keys = [DOWN, DOWN, DOWN, '\x1b[A', '\x1b[6~', '\x1b[5~', '\x1b[H', '\x1b[F', ' ', ' ', ' ', '\r', '\r', 'u', '/', 'e', 's', 'ñ', '\x7f', '\x15', ESCAPE, 'c', 'm', 'C', '\t'];
  const loads = ['node publicar.mjs -e staging -s api', "x --message 'a b' --yes --dry-run", 'archivos copiar "a b" c', "'", '', '--environment produccion --confirm web --services api'];
  let seed = 4711;
  const next = limit => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) % limit;
  const cases = [];
  for (let index = 0; index < 60; index += 1) {
    cases.push({ cli: index % 2 ? 'publish' : 'files', columns: [30, 50, 80, 120][next(4)], rows: [6, 12, 20, 40][next(4)],
      steps: Array.from({ length: 25 }, () => next(12) ? { key: keys[next(keys.length)], command: ['copiar', 'borrar'][next(2)], answer: next(6) } : { load: loads[next(loads.length)] }) });
  }
  const pieces = ["'", '"', '\\', '\\"', "''", '`\n', '\\\n', ' ', 'a', '$x', 'ñ', '\t', '\n', '--x=1'];
  for (let index = 0; index < 600; index += 1) cases.push({ shell: SHELLS[index % 3], split: Array.from({ length: next(9) }, () => pieces[next(pieces.length)]).join('') });
  const driver = fileURLToPath(new URL('builder_driver.py', import.meta.url));
  const result = spawnSync(process.env.PYTHON || 'python3', [driver], { input: JSON.stringify({ definitions: sources, answers, cases }), encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  assert.equal(result.status, 0, result.error?.message ?? result.stderr);
  const lines = result.stdout.split('\n');
  assert.equal(lines.length, cases.length);
  cases.forEach((request, index) => {
    let expected;
    if (request.split === undefined) expected = replay(new CommandBuilder(definitions[request.cli], { shell: 'posix' }), request);
    else {
      try {
        expected = splitCommand(request.split, request.shell);
      } catch (error) {
        expected = error.message;
      }
    }
    assert.deepEqual(JSON.parse(lines[index]), JSON.parse(JSON.stringify(expected)), JSON.stringify(request).slice(0, 400));
  });
});
