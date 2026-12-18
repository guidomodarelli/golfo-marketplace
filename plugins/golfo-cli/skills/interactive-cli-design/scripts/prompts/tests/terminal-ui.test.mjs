import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import { createTerminalUI, Key, keycap, Legend, Overlay, Panel, Row, Shortcut, Stack, Text } from '../node/terminal-ui.mjs';
import { capture, Navigate, panel as renderPanel } from '../node/flow.mjs';
import { createPainter } from '../node/style.mjs';
import { cellSlice, stripAnsi, visibleWidth } from '../node/text.mjs';

const ui = createTerminalUI({ measure: visibleWidth });
const close = Shortcut(['Enter', 'Esc'], 'cerrar');
const margin = { top: 1, left: 2, right: 1, bottom: 1 };
const background = Array(9).fill('0123456789'.repeat(6));

test('cada instancia conserva su espacio y el ancho disponible determina el salto', () => {
  assert.deepEqual(ui.render(Legend([close], { margin }), 40), ['', '  [Enter] / [Esc] cerrar ', '']);
  assert.deepEqual(ui.render(close, 40), ['[Enter] / [Esc] cerrar']);
  assert.deepEqual(ui.render(Row([Key('a'), Key('b')], { gap: 1, margin: { left: 1 } }), 7), [' [a]', ' [b]']);
  assert.deepEqual(ui.render(Stack([Text('a'), Key('b')], { gap: 1 }), 7), ['a', '', '[b]']);
  assert.throws(() => ui.render(Key('a', { margin: { left: -1 } }), 40), RangeError);
});

test('los márgenes de un atajo solo ocupan el espacio pedido, igual en Python y Node', () => {
  const cases = [[{}, 50], [{ left: 0 }, 50], [{ top: 0, bottom: 0, left: 0, right: 0 }, 22], [{ left: 2 }, 50], [{ top: 1 }, 50]];
  const lines = cases.map(([spacing, width]) => ui.render(Legend([
    Shortcut('A', 'abrir'), Shortcut('B', 'volver', { margin: spacing }), Shortcut('C', 'cerrar'),
  ], { gap: 2 }), width));
  const normal = ['[A] abrir  [B] volver  [C] cerrar'];
  assert.deepEqual(lines, [
    normal, normal,
    ['[A] abrir   [C] cerrar', '[B] volver'],
    ['[A] abrir    [B] volver  [C] cerrar'],
    ['[A] abrir', '', '[B] volver', '[C] cerrar'],
  ]);
  const result = spawnSync(process.env.PYTHON || 'python3', ['-c', [
    'import json',
    'from cli_prompts.terminal_ui import Legend, Shortcut, TerminalUI',
    'cases = ' + JSON.stringify(cases),
    'def draw(spacing, width):',
    '    actions = [Shortcut("A", "abrir"), Shortcut("B", "volver", margin=spacing), Shortcut("C", "cerrar")]',
    '    return TerminalUI().render(Legend(actions, gap=2), width)',
    'print(json.dumps([draw(spacing, width) for spacing, width in cases]))',
  ].join('\n')], { cwd: new URL('../python/', import.meta.url), encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(lines, JSON.parse(result.stdout));
});

test('solo las teclas alternativas comparten una barra y cada chip mantiene su estilo', () => {
  assert.deepEqual(ui.render(Shortcut('Ctrl+K', 'volver'), 40), ['[Ctrl+K] volver']);
  assert.deepEqual(ui.render(Shortcut(['A', 'B', 'C'], 'elegir'), 40), ['[A] / [B] / [C] elegir']);
  assert.deepEqual(ui.render(Legend([close]), 20), ['[Enter]/[Esc] cerrar']);
  assert.deepEqual(ui.render(Legend([close, ['F1', 'ayuda']], { layout: 'row', gap: 2 }), 32),
    ['[Enter] / [Esc] cerrar', '[F1] ayuda']);
  const theme = createTerminalUI({ key: label => keycap(label), muted: text => '<' + text + '>' });
  assert.deepEqual(theme.render(close, 48), [keycap('Enter') + ' </> ' + keycap('Esc') + ' <cerrar>']);
});

test('la capa centrada conserva ambos extremos y al cerrar devuelve el fondo vigente', () => {
  const panel = Panel([Text('🛡️ plan'), close]);
  const viewport = { columns: 60, rows: 9 };
  const frame = Overlay(panel, viewport).compose(ui, background, cellSlice);
  assert.ok(frame[2].startsWith('012345678 ╭'));
  assert.ok(frame[2].endsWith('╮ 12345678'));
  assert.ok(frame[4].includes('[Enter] / [Esc] cerrar'));
  assert.equal(background[2], '0123456789'.repeat(6));
  const refreshed = [...background, 'nuevo'];
  assert.deepEqual(Overlay(null, viewport).compose(ui, refreshed, cellSlice), refreshed);
});

test('el panel contiene textos largos incluso con emoji y color', () => {
  const lines = ui.render(Panel([Text('🛡️'.repeat(30)), Text(keycap('Enter') + ' texto largo')]), 14);
  for (const line of lines) assert.equal(visibleWidth(line), 14);
});

test('el resumen conserva rutas completas fuera del borde cuando no caben', () => {
  const route = '/ruta/con/nombre/largo';
  const lines = ui.render(Panel([Text(route)], { title: 'Datos', overflow: 'unframed' }), 14);
  assert.deepEqual(lines, ['╭─ Datos ────╮', route, '╰────────────╯']);
});

test('Node y Python componen los mismos bytes de color, espaciado y superposición', () => {
  const theme = createTerminalUI({ measure: visibleWidth, key: label => keycap(label) });
  const panel = Panel([Text('🛡️ plan'), Legend([close], { margin })]);
  const result = spawnSync(process.env.PYTHON || 'python3', ['-c', [
    'import json',
    'from cli_prompts.terminal_ui import Legend, Shortcut, Overlay, Panel, TerminalUI, Text, keycap',
    'from cli_prompts.text import visible_width, cell_slice',
    'ui = TerminalUI(visible_width, keycap)',
    'close = Shortcut(("Enter", "Esc"), "cerrar")',
    'panel = Panel(Text("🛡️ plan"), Legend([close], margin=' + JSON.stringify(margin) + '))',
    'print(json.dumps(Overlay(panel, 60, 9).compose(ui, ["0123456789"*6]*9, cell_slice)))',
  ].join('\n')], { cwd: new URL('../python/', import.meta.url), encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(Overlay(panel, { columns: 60, rows: 9 }).compose(theme, background, cellSlice), JSON.parse(result.stdout));
});

test('la captura entrega una sola vez las respuestas vigentes al destino del llamador', async () => {
  const state = {};
  const output = [];
  const steps = ['AVD', 'Borrar', new Navigate(':atras'), 'Arrancar', 'revisión'];
  const result = await capture(state, () => {
    const answer = steps.shift();
    if (answer instanceof Navigate) throw answer;
    if (answer && answer !== 'revisión') state.pendingSummary = answer;
    return answer;
  }, text => output.push(text));
  assert.deepEqual(result, ['AVD', 'Arrancar', 'revisión']);
  assert.deepEqual(output, ['AVD\nArrancar\n']);
  assert.equal(state.history, null);
  assert.equal(state.navigable, false);
});

test('el panel conserva ambas teclas al achicarse y se ve igual en los dos lenguajes', () => {
  const widths = [15, 16, 20, 21, 24, 28, 44, 80];
  const frames = widths.map(columns => renderPanel([], 'Plan', 'GPU', 0, columns, 18, createPainter(24)).lines);
  for (const frame of frames) {
    const plain = stripAnsi(frame.join('\n'));
    for (const key of ['Enter', '/', 'Esc']) assert.ok(plain.includes(key), plain);
    assert.ok(!plain.includes('…'), plain);
  }
  const result = spawnSync(process.env.PYTHON || 'python3', ['-c', [
    'import json',
    'from cli_prompts import Painter',
    'from cli_prompts.flow import panel',
    'widths = ' + JSON.stringify(widths),
    'print(json.dumps([panel([], "Plan", "GPU", 0, width, 18, Painter(24))[0] for width in widths]))',
  ].join('\n')], { cwd: new URL('../python/', import.meta.url), encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(frames, JSON.parse(result.stdout));
});
