import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import * as kit from '../node/definition.mjs';
import { cliHelp, usageReport } from '../node/definition-help.mjs';
import { createTerminalUI } from '../node/terminal-ui.mjs';
import { build } from './definition-builders.mjs';
import { commandParts, editDistance, equivalentCommands, missingError, parseCommandLine, quoteArgument, SHELLS, suggest, UsageError, usageDocument, withDefaults } from '../node/command-line.mjs';

const sources = JSON.parse(readFileSync(new URL('definition-cases.json', import.meta.url), 'utf8'));
const publish = build(sources.publish);
const files = build(sources.files);
const related = build(sources.related);
const exclusive = build(sources.exclusive);
const definitions = { publish, files, related, exclusive };
const parse = (argv, definition = publish) => parseCommandLine(definition, argv);
const codes = argv => parse(argv).problems.map(problem => problem.code);
const complete = ['-e', 'staging', '-s', 'api,web', '--token-file', '/run/token', '-y'];

function run(request) {
  if (request.distance) return [editDistance(request.distance[0], request.distance[1]), suggest(request.distance[0], request.distance.slice(1)) ?? null];
  if (request.quote !== undefined) return SHELLS.flatMap(shell => {
    const argument = quoteArgument(request.quote, shell);
    return [argument, ...equivalentCommands(['tool', '--name', argument], shell).map(({ title, parts }) => [title, parts])];
  });
  const definition = definitions[request.cli];
  if (request.help !== undefined) return createTerminalUI().text(cliHelp(definition, request.help), request.columns);
  if (request.wait) return kit.waitNote(definition, ...request.wait);
  if (!request.argv) return kit.describeCli(definition);
  const { problems, ...parsed } = parse(request.argv, definition);
  const scope = kit.scopeOf(definition, parsed.command);
  const values = withDefaults(scope, parsed.values);
  const missing = missingError(definition, values, parsed.command, 'Sin terminal.');
  const report = missing || (problems.length ? new UsageError(problems) : null);
  return { report: report && createTerminalUI().text(usageReport(definition, report, parsed.command), 80), ...parsed, problems, complete: values, missing: missing && usageDocument(missing),
    usage: problems.length ? usageDocument(new UsageError(problems)) : null,
    parts: SHELLS.map(shell => commandParts(definition, values, { command: parsed.command, shell })) };
}

test('la definición informa juntos todos sus errores antes de ejecutar', () => {
  assert.throws(() => build(sources.invalid), error => {
    assert.ok(error instanceof kit.DefinitionError);
    const found = new Set(error.problems.map(problem => problem.rule));
    for (let index = 1; index <= 13; index += 1) assert.ok(found.has('DEF' + String(index).padStart(3, '0')), 'falta DEF' + index);
    return true;
  });
});

test('lee cortos agrupados, valores pegados, repetidos, posicionales y el separador', () => {
  assert.deepEqual(parse(['-ne', 'staging', '-sapi', '--services=web', '-r-2', '--no-cache', '--pause', '1:05']).values, {
    environment: 'staging', services: ['api', 'web'], replicas: -2, pause: { minutes: 1, seconds: 5 }, cache: false, dryRun: true });
  assert.deepEqual(parse(['--skip', 'none']).values, { skip: [] });
  assert.deepEqual(parse(['copiar', '-v', 'a.txt', '--', '-b'], files).values, { verbose: true, origen: 'a.txt', destino: '-b' });
  assert.equal(parse(['--message=--help']).help, false);
});

test('junta todos los errores, sugiere el nombre parecido y nunca acepta abreviaturas', () => {
  const { problems } = parse(['--enviroment', 'x', '--tag', '??', '--services', 'apu', '--mess', 'a', 'sobra']);
  assert.deepEqual(problems.map(problem => problem.code), ['unknown_flag', 'unknown_flag', 'unexpected_argument', 'unexpected_argument', 'unexpected_argument', 'invalid_value', 'invalid_value']);
  assert.match(problems[0].message, /¿Quisiste decir --environment\?/);
  assert.equal(problems[1].suggestion, '--message');
  assert.equal(problems[5].suggestion, 'api');
  assert.match(problems[6].message, /Usá letras/);
});

test('en Windows, un valor que PowerShell lee distinto lleva un comando para cada shell', () => {
  const commands = value => equivalentCommands(['tool', '--name', quoteArgument(value, 'windows')], 'windows').map(({ parts }) => parts.join(' '));
  for (const value of ['Ana María', "it's", 'a & b']) assert.equal(commands(value).length, 1, value);
  for (const value of ['dijo "hola"', '$HOME', 'a`b', '', 'C:\\con espacio\\']) {
    const plain = 'tool --name ' + quoteArgument(value, 'windows');
    assert.deepEqual(commands(value), [plain.replace('tool', 'tool --%'), plain], value);
  }
  assert.equal(quoteArgument('@equipo', 'windows'), '"@equipo"');
  assert.equal(equivalentCommands(['tool', "'$HOME'"], 'posix').length, 1);
});

test('la ayuda gana a cualquier error, también con --json', () => {
  for (const argv of [['--foo', '--help'], ['--environment', 'x', '-h'], ['--json=x', '--help'], ['--tag', '--help']]) {
    const parsed = parse(argv);
    assert.equal(parsed.help, true, argv.join(' '));
    assert.deepEqual(parsed.problems, []);
  }
  assert.equal(parse(['--help', '--json'], files).json, true);
  assert.equal(parse(['--json'], files).problems[0].code, 'unknown_flag');
});

test('un secreto o un dato sensible nunca aparece en un mensaje ni en el comando', () => {
  for (const argv of [['--token', 'CLAVE-1'], ['--token=CLAVE-1'], ['-tCLAVE-1'], ['-H', 'CLAVE-1'], ['--header', 'Authorization: CLAVE-1'], ['--no-existe=CLAVE-1']]) {
    const result = run({ cli: 'publish', argv });
    assert.doesNotMatch(JSON.stringify({ ...result, values: null, complete: null }), /CLAVE-1/, argv.join(' '));
  }
});

test('las relaciones se comprueban solo si hay una contradicción real', () => {
  assert.deepEqual(codes(['--yes', '--dry-run']), ['conflict']);
  assert.deepEqual(codes(['--confirm', 'api', '--environment', 'staging', '--services', 'api']), ['not_applicable']);
  assert.deepEqual(codes(['--confirm', 'api', '--services', 'api']), []);
  assert.deepEqual(codes(['--confirm', 'web', '--environment', 'produccion', '--services', 'api']), ['invalid_value']);
  assert.deepEqual(codes(['--message', 'a', '--message', 'a', '-m', 'b']), ['repeated_flag']);
});

test('valida y completa con los valores por defecto, sin importar el orden de la definición', () => {
  assert.deepEqual(run({ cli: 'related', argv: [] }).complete, { env: 'prod', output: 'prod-dir', minimum: 10 });
  assert.equal(run({ cli: 'related', argv: ['--env', 'dev'] }).complete.output, undefined);
  assert.equal(parse(['--maximum', '5'], related).problems[0].message, '--maximum: Es menor que el mínimo.');
  assert.deepEqual(parse(['--maximum', '5', '--minimum', '1'], related).problems, []);
});

test('un interruptor apagado sin valor por defecto sigue apagado en el comando equivalente', () => {
  const { complete: values, parts } = run({ cli: 'related', argv: ['--no-cache', '--reason', 'x'] });
  assert.ok(parts[0].includes('--no-cache'));
  assert.deepEqual(withDefaults(related, parse(parts[0].slice(1).flatMap(part => part.split(' ')), related).values), values);
});

test('un cero explícito excluye a lo que no puede convivir con él', () => {
  assert.equal(run({ cli: 'exclusive', argv: ['--count', '0'] }).missing, null);
  assert.equal(run({ cli: 'exclusive', argv: [] }).missing.error.message, 'Falta --file. Sin terminal.');
  assert.deepEqual(parse(['--count', '0', '--file', 'a'], exclusive).problems.map(problem => problem.code), ['conflict']);
});

test('un número por defecto cumple lo mismo que se le exige al flag', () => {
  assert.throws(() => build(sources.invalid), error => Object.entries({ decimal: '1.5', enorme: '9007199254740992', escrito: '5' }).every(([name, shown]) =>
    error.problems.some(({ rule, message }) => rule === 'DEF007' && message === '--' + name + ': el valor por defecto no es válido. «' + shown + '» no es un número entero.')));
});

test('la definición reserva el nombre que apaga cada interruptor', () => {
  assert.throws(() => build(sources.invalid), error => ['cache', 'input'].every(name =>
    error.problems.some(({ rule, message }) => rule === 'DEF001' && message.startsWith('--' + name + ': se apaga con --no-' + name))));
});

test('los faltantes salen completos y con un comando para reintentar', () => {
  const { missing } = run({ cli: 'publish', argv: ['--environment', 'produccion'] });
  assert.equal(missing.error.message, 'Faltan --services, --token-file, --confirm y --yes. Sin terminal.');
  assert.equal(missing.error.retry_command,
    'node publicar.mjs --environment produccion --services <api|web|worker> --tag latest --skip docs --token-file <ruta> --confirm <texto> --yes');
  assert.equal(run({ cli: 'files', argv: ['borrar', 'a'] }).missing.error.code, 'confirmation_required');
  assert.equal(run({ cli: 'publish', argv: complete }).missing, null);
  assert.equal(run({ cli: 'publish', argv: [...complete.slice(0, -1), '--dry-run'] }).missing, null, 'el plan no pide la confirmación que excluye');
});

test('la espera nombra el intento y el tope de la misma constante, sin inventar uno', () => {
  assert.equal(kit.waitNote(publish, 'deploy', 2), 'reintentando, 2/4 · hasta 120 s');
  assert.equal(kit.waitNote(publish, 'build', 3), 'reintentando, 3');
  assert.throws(() => kit.waitNote(publish, 'otra', 1), RangeError);
});

/** Textos hostiles: comillas, expansiones, guion inicial, saltos, comillas tipográficas y Unicode. */
const HOSTILE = ["it's", '$(rm -rf x)', '`id`', 'a b', '-x', '--yes', '%PATH%', 'c:\\dir\\', 'di "hola"', '\\"', '’;ls', 'ñandú 🧪', '*', '~', 'a\nb', '!1', 'a;b', '#x', '-5', '=x', 'x'];

const available = command => spawnSync(command, ['--version']).status === 0;
test('el comando equivalente vuelve a dar los mismos valores en bash, zsh y PowerShell', { skip: process.platform === 'win32' }, () => {
  const read = 'process.stdout.write(JSON.stringify(process.argv.slice(1)))';
  const shells = [['bash', 'posix', ['-c']], ['zsh', 'posix', ['-c']], ['pwsh', 'powershell', ['-NoProfile', '-Command']]].filter(([name]) => available(name));
  assert.ok(shells.length, 'hace falta al menos un shell');
  const definition = { ...publish, command: '"$NODE_FOR_TEST" -e "$READ_FOR_TEST" --' };
  for (const [name, shell, options] of shells) {
    for (const message of HOSTILE) {
      const values = withDefaults(publish, parse([...complete, '--message=' + message, '--no-cache', '-r', '-1']).values);
      const line = commandParts({ ...definition, command: name === 'pwsh' ? '& $env:NODE_FOR_TEST -e $env:READ_FOR_TEST --' : definition.command }, values, { shell }).join(' ');
      const result = spawnSync(name, [...options, line], { encoding: 'utf8', env: { ...process.env, NODE_FOR_TEST: process.execPath, READ_FOR_TEST: read } });
      assert.equal(result.status, 0, name + ': ' + result.stderr);
      const again = parse(JSON.parse(result.stdout));
      assert.deepEqual(again.problems, []);
      assert.deepEqual(withDefaults(publish, again.values), values, name + ' ' + message);
    }
  }
});

test('Node y Python dan los mismos bytes en la definición, los errores y los comandos', () => {
  const words = ['-e', '--environment', 'staging', 'produccion', 'stagin', '-s', '--services', 'api', 'api,web', 'none', '--tag', '??', '2.0', '-r', '7', '-7', '99', '٣', '007', '-0',
    '99999999999999999999', '--pause', '1:05', '1:99', '--skip', '--no-cache', '--cache', '--cache=1', '--token', '--token-file', '/t', '-H', 'a: b', '--confirm', '-n', '-y', '-ny', '-nz', '-',
    '--', '--help', '-V', '--no-input', '--json', '--json=1', '', '=', '--=', '---', '-é', '--é=1', 'copiar', 'borrar', 'copia', '-v', '-f', 'x\u0007y', '🧪'.repeat(70), ...HOSTILE];
  const cases = [{ cli: 'publish' }, { cli: 'files' }, { cli: 'publish', wait: ['deploy', 1] }, { cli: 'publish', wait: ['deploy', 3] }, { cli: 'publish', wait: ['build', 2] }];
  for (const quote of HOSTILE.concat('')) cases.push({ quote });
  for (const distance of [['enviroment', 'environment', 'services'], ['ab', 'ba'], ['', 'a'], ['Tga', 'tag'], ['e', 'a', 'e'], ['🧪x', 'x'], ['s', 'services'], ['se', 'services', 'serial']]) cases.push({ distance });
  for (const columns of [30, 40, 80, 120]) {
    for (const [cli, help] of [['publish', null], ['files', null], ['files', 'copiar'], ['files', 'borrar']]) cases.push({ cli, help, columns });
  }
  for (const argv of [[], ['--env', 'dev'], ['--maximum', '5'], ['--no-cache', '--reason', 'x'], ['--cache', '--reason', 'x']]) cases.push({ cli: 'related', argv });
  for (const argv of [[], ['--count', '0'], ['--count', '0', '--file', 'a'], ['--count', '2'], ['--file', 'a']]) cases.push({ cli: 'exclusive', argv });
  let seed = 90125;
  const next = limit => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) % limit;
  for (let index = 0; index < 4000; index += 1) {
    const argv = Array.from({ length: next(9) }, () => words[next(words.length)]);
    cases.push({ cli: index % 3 ? 'publish' : 'files', argv: index % 2 ? argv : [...(index % 3 ? complete : ['borrar']), ...argv] });
  }
  const driver = fileURLToPath(new URL('definition_driver.py', import.meta.url));
  const result = spawnSync(process.env.PYTHON || 'python3', [driver], { input: JSON.stringify({ definitions: sources, cases }), encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  assert.equal(result.status, 0, result.error?.message ?? result.stderr);
  const lines = result.stdout.split('\n');
  let invalid;
  try {
    build(sources.invalid);
  } catch (error) {
    invalid = JSON.stringify({ problems: error.problems, message: error.message });
  }
  assert.equal(lines.shift(), invalid);
  assert.equal(lines.length, cases.length);
  cases.forEach((request, index) => assert.equal(lines[index], JSON.stringify(run(request)), JSON.stringify(request)));
});
