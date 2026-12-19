import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { copyFileSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import * as kit from '../scripts/terminal/kit.mjs';
import { createReportUI, DangerBanner, Definitions, LaunchBanner, Status, Summary, Table } from '../scripts/launcher/terminal-reports.mjs';
import { Detail, Key, Layout, Legend, Notice, Stack, Text } from '../scripts/launcher/terminal-ui.mjs';

const python = process.env.LAUNCHER_PYTHON ?? process.env.EMOJI_PYTHON ?? 'python3';
const driver = fileURLToPath(new URL('./ports/reports-driver.py', import.meta.url));
const local = { ...kit.THEME, spinnerFrames: '🌕🌑', statuses: {
  ...kit.THEME.statuses, done: { glyph: '✓', word: 'listo' },
} };
const url = 'https://ejemplo.test/publicaciones/453/confirmar';
const rows = [
  { name: 'Córdoba', status: 'done', number: 2 },
  { name: '東京 👋🏽', status: 'warning', number: 19 },
];

function themedSummary() {
  const fields = [Key('Esc'), Text('Listo', { tone: 'done' }), Status('done')];
  const summary = Summary('', fields, { framed: false, palette: local, theme: { tones: { done: text => '+ ' + text } } });
  return Stack([Stack([Key('F1'), summary], { theme: { key: label => '<' + label + '>' } }), ...fields]);
}

function services(stacked) {
  return Table([
    { title: 'Servicio', read: () => Stack([Text('api'), Text('worker'), Text('東京')]) },
    { title: 'Estado', read: () => Stack([Text('listo'), Text('en cola')], { gap: 1 }) },
    { title: 'N', read: () => '12\r\n3', alignRight: true },
  ], [{}], { stacked });
}

function render({ depth, width, agent, stacked }) {
  const output = kit.outputFor({ isTTY: true, columns: width }, depth, agent);
  const ui = createReportUI(kit, output);
  const columns = [
    { title: 'Nombre', read: row => row.name },
    { title: 'Estado', read: row => Status(row.status), colorOf: row => row.status },
    { title: 'Total', read: row => row.number, alignRight: true },
  ];
  const title = Detail([Notice('Resultado', { mark: '✔' }), Text('Centro')]);
  const fields = Definitions([['Región', '🇦🇷'], ['Ruta', url], ['Estado', Status('done')]]);
  const view = Stack([
    themedSummary(), LaunchBanner('demo', '1.7', 'Publicar una versión para el equipo'),
    Summary(title, [fields], { palette: local, margin: { left: 1 } }),
    Summary('', [Layout((_ui, inner) => Text(inner))], { framed: false }),
    Table(columns, rows, { palette: local, stacked }), services(stacked),
    Status('done'), Status('warning', 'atención', { compact: true }),
    kit.Task('Descargar', { frame: 3, note: '1 de 2', elapsed: '1 s', palette: local }),
    kit.Task('Descargar', { state: 'note', margin: { left: 2 } }),
    kit.Task('Aplicar', { elapsed: '2 s', state: 'done' }), kit.Task('Revertir', { state: 'error' }),
    DangerBanner('prod', 'Requiere confirmación'), Legend([[['Enter', 'Esc'], 'cerrar']]),
  ], { gap: 1 });
  return ui.text(view, width);
}

test('una paleta local respeta los estilos del árbol y de cada instancia sin afectar a los hermanos', () => {
  const ui = createReportUI(kit, kit.outputFor({ isTTY: true, columns: 80 }, 1));
  assert.deepEqual(ui.render(themedSummary(), 80), ['<F1>', '<Esc>', '+ Listo', '✓ listo', '[Esc]', 'Listo', '✔ hecho']);
});

test('las teclas usan el mismo formato en texto plano, color indexado y RGB', () => {
  for (const depth of [1, 4, 8, 24]) {
    const output = kit.outputFor({ isTTY: true, columns: 80 }, depth);
    const ui = createReportUI(kit, output, { keyColor: [20, 35, 70] });
    const label = ui.text(Key('Esc'));
    if (depth === 1) assert.equal(label, '[Esc]');
    else if (depth === 24) assert.match(label, /\x1b\[38;2;20;35;70m Esc \x1b\[0m/);
    else assert.equal(label, kit.paint(output, 'accent', ' Esc ', { bold: true }));
  }
});

test('las filas físicas de una celda se alinean incluso con blancos, CRLF y doble ancho', () => {
  const ui = createReportUI(kit, kit.outputFor({ isTTY: true, columns: 80 }, 1));
  const aligned = ['Servicio  Estado    N', 'api       listo    12', 'worker              3', '東京      en cola'];
  assert.deepEqual(ui.render(services(false), 21), aligned);
  assert.deepEqual(ui.render(services(false), 80), aligned);
  const stacked = ['api', 'worker', '東京', '  Estado: listo', '  ', '  en cola', '  N: 12', '  3'];
  assert.deepEqual(ui.render(services(true), 80), stacked);
  assert.deepEqual(ui.render(services(false), 16), stacked);
});

test('las tablas componen cada celda una sola vez y se adaptan al próximo ancho', () => {
  const stream = { columns: 65, isTTY: true };
  const ui = createReportUI(kit, kit.outputFor(stream, 1));
  let reads = 0;
  const table = Table([{ title: 'Nombre', read: row => row.name }, {
    title: 'Estado', read(row) { reads++; return Status(row.status); },
  }], rows);
  assert.match(ui.text(table), /^Nombre +Estado/);
  assert.equal(reads, 2);
  stream.columns = 13;
  assert.match(ui.text(table), /^Córdoba\n  Estado:/);
  assert.equal(reads, 4);
});

test('informes y tareas conservan los bytes en ambos lenguajes, con y sin color y en modo agente', () => {
  const cases = [];
  for (const width of [15, 25, 40, 80, 130]) {
    for (const depth of [1, 4, 8, 24]) {
      for (const stacked of [false, true]) cases.push({ width, depth, stacked, agent: false, rows, url });
    }
    cases.push({ width, depth: 1, stacked: false, agent: true, rows, url });
  }
  const result = spawnSync(python, [driver], { input: JSON.stringify(cases), maxBuffer: 8 * 1024 * 1024, env: { ...process.env, PYTHONUTF8: '1' } });
  assert.equal(result.status, 0, result.error?.message ?? result.stderr.toString());
  let offset = 0;
  for (const request of cases) {
    const expected = render(request);
    const text = kit.stripAnsi(expected);
    assert.ok(text.includes(url));
    assert.match(text, /\n✔ hecho\n/);
    assert.equal(text.match(/✓[\s│]+listo/g)?.length, 3, 'ambos resúmenes y la tabla usan la paleta local');
    assert.ok(text.includes('🌑'));
    if (request.depth === 1) assert.equal(expected, text);
    if (request.agent) assert.ok(text.includes('Aplicar… ok') && text.includes('Revertir… error'));
    const end = result.stdout.indexOf(0, offset);
    assert.ok(end >= offset);
    const actual = result.stdout.subarray(offset, end);
    if (!actual.equals(Buffer.from(expected))) assert.equal(actual.toString(), expected, JSON.stringify(request));
    offset = end + 1;
  }
  assert.equal(result.stdout.length, offset);
});

test('el kit autónomo renderiza con su propio tema sin instalar los controles del lanzador', context => {
  const directory = mkdtempSync(join(tmpdir(), 'kit-'));
  context.after(() => rmSync(directory, { recursive: true, force: true }));
  for (const name of ['kit.mjs', 'kit.py', 'width-data.json']) {
    copyFileSync(new URL('../scripts/terminal/' + name, import.meta.url), join(directory, name));
  }
  const commands = [
    [python, '-c', 'import kit,sys\nout=kit.output_for(sys.stdout,1,theme=dict(kit.THEME,spinner_frames="🌕🌑"))\nout.write(kit.render_task(out,kit.Task("Compilar",frame=1)))'],
    [process.execPath, '--input-type=module', '-e', "import * as kit from './kit.mjs'; const out=kit.outputFor(process.stdout,1,false,{theme:{...kit.THEME,spinnerFrames:'🌕🌑'}}); process.stdout.write(kit.renderTask(out,kit.Task('Compilar',{frame:1})));"],
  ];
  for (const [runtime, ...args] of commands) {
    const result = spawnSync(runtime, args, { cwd: directory, encoding: 'utf8', env: { ...process.env, PYTHONUTF8: '1' } });
    assert.equal(result.status, 0, result.stderr);
    assert.equal(result.stdout, '🌑 Compilar');
  }
});
