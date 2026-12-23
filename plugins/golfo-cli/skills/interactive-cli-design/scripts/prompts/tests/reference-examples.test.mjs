import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';

const python = process.env.PYTHON || 'python3';

/** Copia los dos kits como indica la guía y ejecuta el ejemplo de la sección, con sus canales reales. */
function project(context) {
  const directory = mkdtempSync(join(tmpdir(), 'prompts-'));
  context.after(() => rmSync(directory, { recursive: true, force: true }));
  cpSync(new URL('../node/', import.meta.url), join(directory, 'prompts'), { recursive: true });
  // Otra prueba en paralelo puede estar escribiendo ahí, y la copia fallaría.
  const isSource = path => !/__pycache__/.test(path);
  cpSync(new URL('../python/cli_prompts/', import.meta.url), join(directory, 'cli_prompts'), { recursive: true, filter: isSource });
  return (guide, heading, { invoke = '', columns = 80, status = 0, only } = {}) => {
    const source = readFileSync(new URL('../../../references/' + guide + '.md', import.meta.url), 'utf8');
    const section = source.split(/^## /m).find(block => block.startsWith(heading + '\n') || block.startsWith(heading + '\r\n'));
    const [, language, snippet] = section.match(only ? new RegExp('^```(' + only + ')\\r?\\n([\\s\\S]*?)^```', 'm') : /^```(js|python)\r?\n([\s\S]*?)^```/m);
    const file = join(directory, language === 'js' ? 'ejemplo.mjs' : 'ejemplo.py');
    writeFileSync(file, snippet + '\n' + invoke);
    const check = spawnSync(process.execPath, ['scripts/check-terminal-composition.mjs', file], { encoding: 'utf8' });
    assert.equal(check.status, 0, check.stderr || check.stdout);
    const result = spawnSync(language === 'js' ? process.execPath : python, [file], {
      cwd: directory, encoding: 'utf8', timeout: 10000,
      env: { ...process.env, COLUMNS: String(columns), NO_COLOR: '1', PYTHONUTF8: '1' },
    });
    assert.equal(result.status, status, result.error?.message ?? result.stderr);
    assert.doesNotMatch(result.stdout + result.stderr, /\x1b/);
    return { out: result.stdout.replaceAll('\r\n', '\n'), error: result.stderr.replaceAll('\r\n', '\n') };
  };
}

test('la ayuda de Node alinea las opciones y conserva las descripciones a 40 columnas', context => {
  const run = project(context);
  const normal = run('node', 'Ayuda');
  assert.equal(normal.error, '');
  assert.match(normal.out, /-n, --name <valor>  Nombre del proyecto/);
  const narrow = run('node', 'Ayuda', { columns: 40 });
  assert.match(narrow.out, /-n, --name <valor>\n  Nombre del proyecto\./);
  assert.ok(narrow.out.split('\n').every(line => line.length <= 40));
  assert.equal(narrow.out.replace(/\s+/gu, ' '), normal.out.replace(/\s+/gu, ' '));
});

test('los dos comandos equivalentes dejan el título fuera del comando y stdout libre', context => {
  const run = project(context);
  const node = run('node', 'Comando equivalente', { invoke: "printEquivalentCommand('tool', ['--name', 'dos palabras']);" });
  const script = run('python', 'Comando equivalente', { invoke: "print_equivalent_command('tool', ['--name', 'dos palabras'])" });
  assert.deepEqual(script, node);
  const quoted = process.platform === 'win32' ? '"dos palabras"' : "'dos palabras'";
  assert.deepEqual(node, { out: '', error: '\n$ Para repetirlo sin preguntas:\n  tool --name ' + quoted + '\n' });
});

test('los argumentos faltantes conservan el mismo reintento en la salida plana y en el JSON', context => {
  const run = project(context);
  const report = mode => run('agent-mode', 'Errores que se corrigen en un intento', {
    status: 2,
    invoke: 'missing = [{"flag":"--scope","values":["release","prod"]},{"flag":"--status","values_command":"tool --site BR --list"}]\n' +
      'error = missing_flags_error("tool", ["--site", "BR"], missing, "crear")\n' +
      'sys.exit(report_usage_error(error, ' + mode + '))',
  });
  const plain = report('False');
  const json = report('True');
  assert.equal(plain.out, '');
  assert.equal(json.error, '');
  const data = JSON.parse(json.out);
  assert.equal(data.error.code, 'missing_flags');
  assert.equal(data.error.retry_command, 'tool --site BR --scope <release|prod> --status <status>');
  assert.equal(plain.error, 'tool: faltan --scope y --status para crear.\n  --scope   release | prod\n' +
    '  --status  ver: tool --site BR --list\nReintentá: ' + data.error.retry_command + '\n');
});

test('la definición documentada lee los flags y arma el reintento en ambos lenguajes', { skip: process.platform === 'win32' }, context => {
  const run = project(context);
  const node = run('definition', 'Ejemplo', { only: 'js' });
  assert.equal(node.out, 'api web\npublicar --environment staging --services api,web --token-file <ruta> --yes\n' +
    'publicar --environment staging --services api,web --token-file <ruta>\n');
  assert.equal(run('definition', 'Ejemplo', { only: 'python' }).out, 'publicar --environment staging --services <api|web> --token-file <ruta>\n');
});
