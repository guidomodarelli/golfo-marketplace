import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { createPainter } from '../node/style.mjs';
import { Answer, AppTitle, BriefTitle, Button, Checkbox, Columns, Command, CountLabel, Counter, createTerminalUI, Detail, EmptyState, Favorite, Feedback, Key, Layout, Legend,
  Lines, Metadata, Notice, Option, Paragraph, Progress, promptUI, Question, ResultTitle, Search, Shortcut, Spinner, Stack, Step, StepDetails, Text, Wrap } from '../node/terminal-ui.mjs';
import { Checklist, CloseLegend, ConfirmButtons, ConfirmLegend, detailPanel, EquivalentCommand, Filter, FilterSelect, Flag, Help, History, IconLabel,
  InlineQuestion, InputGuide, InputLabel, ListHeading, menuPage, More, NumberedList, PromptFooter, selectionPage, TextPrompt } from '../node/terminal-controls.mjs';
import { physicalLines, visibleWidth } from '../node/terminal-text.mjs';

const driver = fileURLToPath(new URL('terminal_ui_driver.py', import.meta.url));

function draw({ width, rows, word, focus, depth }) {
  const ui = promptUI(createPainter(depth));
  const title = ListHeading('Lugar', { marked: '1 marcada', query: word });
  const footer = PromptFooter([['↑/↓', 'mover'], ['Enter', 'elegir']], { gap: 2, margin: { top: 1 } });
  const options = Array.from({ length: 8 }, (_, index) => ({
    label: word + index, checked: index === 1, description: 'dato de prueba', before: Number(index === 2),
  }));
  const items = options.map((item, index) => Option(item.label, { focused: index === focus,
    leading: Favorite(index === 1), description: item.description }));
  const empty = EmptyState('Sin resultados');
  const page = selectionPage(ui, width, rows, { heading: title, items, cursor: focus, legend: footer, indent: 2 });
  const menu = menuPage(ui, width, rows, {
    heading: Search(word, { label: 'Buscar', count: Counter(8, 16) }), items: focus ? items : [], cursor: focus,
    legend: footer, empty, reserve: 9,
  });
  const dialog = detailPanel(ui, ui.render(menu.content, width), {
    title: word, body: ('Destino ' + word + (focus % 2 ? '\r\n' : '\n')).repeat(14), offset: focus * 3, columns: width, rows,
  });
  const localized = Shortcut(['Enter', 'Esc'], 'cerrar', { theme: { key: label => '<' + label + '>', muted: String } });
  return [
    Help('demo', [[Flag('help', { short: 'h' }), 'muestra ayuda sin iniciar sesión'],
      [Flag('name', { argument: 'nombre' }), word]], { indent: 2 }),
    Stack([
      Notice('listo', { mark: '✔', gap: 2 }), AppTitle('demo', 1, { gap: 0 }), ResultTitle('ok', { gap: 2 }),
      Detail([Text('a'), Text('b')], { gap: 0 }), IconLabel('+', 'api', { gap: 2 }),
      ConfirmButtons(true, { gap: 1 }), Filter(word, { gap: 0 }), Flag('perfil', { argument: 'id', gap: 3 }),
      Option('api', { focused: true, gap: 3 }), Question('¿Cuál?', null, { gap: 0 }), Answer('País', word, null, { gap: 2 }),
      Feedback('fallo', null, { gap: 2 }), TextPrompt('Clave', '', footer, { error: Text('falta') }),
      Progress('subir', { indicator: Text('+'), gap: 3 }), Step(1, 3, 'subir', { plain: true, gap: 2 }),
      Step(1, 3, 'subir', { counter: Text('hoy'), indicator: Text('>'), gap: 0 }),
      More(4, { tone: 'done' }), Favorite(true, { tone: 'strong' }), Button('api', { selected: true, tone: 'done' }),
      Checkbox(true, null, { tone: 'muted' }), Checkbox(false, null, { tone: 'strong' }),
    ]),
    CountLabel(focus, 'lugar', 'lugares'), AppTitle(word, '1'), BriefTitle(word, '1', 'Publica servicios en el entorno elegido.'), ResultTitle('Listo'),
    Legend([localized, Shortcut('F1', 'ayuda')], { gap: 2 }), CloseLegend({ paged: true }), Key('Enter'),
    Columns(IconLabel(word, 'demo'), Counter(1, 8), { at: 10 }),
    Layout((_ui, inner) => Text(inner), { margin: { top: 1, left: 2, right: 1 } }),
    Wrap(Text(word.repeat(10))), Text(word.repeat(20), { clip: true, margin: { left: 1 } }),
    Metadata('1.2', word + ' versión de prueba ' + word),
    Metadata('1', '\x1b[1mtexto\x1b[0m  ' + word.repeat(15) + '\x1b[0m'), ConfirmButtons(Boolean(focus)),
    ConfirmLegend(Boolean(focus), { gap: 2 }), TextPrompt('Clave', 'secreto', footer, { masked: true, problem: 'Repetí' }),
    TextPrompt('¿Con qué etiqueta?', '', footer, { hint: 'por ejemplo, 2.3 · Enter usa ' + word }),
    InputLabel('Valor'), InputLabel('¿Cuál?'), InputGuide(['m:s', '', ':menu']), InlineQuestion('Buscar', '', footer, { placeholder: word }),
    FilterSelect('País', options, focus, footer, { query: word, total: 10, limit: 4, placeholder: '', empty }),
    Checklist('Elegí', options.slice(0, 3), 1, footer), NumberedList(options.slice(0, 3), { indent: 2 }), menu.content,
    History(['Inicio', word, 'Destino'], page.content, rows), Text([page.size, Number(page.fits), menu.size, dialog.start].join(' ')),
    Text('a\r\n\r\nb\r'), Paragraph('a\r\n\r\nb\r'), Lines(dialog.lines),
    Progress(word, { counter: Counter(2, 4), indicator: Spinner(focus, { frames: '🌕🌑' }), note: 'casi' }),
    Step(1, 3, 'Compilar', { frame: focus, elapsed: '2 s' }), StepDetails([word, 'dos']),
    EquivalentCommand(['demo', '--lugar', word, '--sí'], {
      nerdFont: depth === 24, indent: 2, multiline: focus > 0, margin: { top: 1 },
    }),
    Command(['demo', '--lugar', word, '--sí']), Notice('Listo', { mark: '✔', tone: 'done' }),
  ].map(component => ui.text(component, width));
}

test('el tema de un atajo o una casilla queda limitado a esa instancia', () => {
  const ui = createTerminalUI({ tones: { done: text => 'ok ' + text } });
  const local = { key: label => '<' + label + '>', tones: { done: text => 'sí ' + text } };
  const legend = Legend([Shortcut(['Enter', 'Esc'], 'cerrar', { theme: local }), Shortcut('A', 'abrir')], { gap: 2 });
  const block = Stack([legend, Checkbox(true, null, { theme: local }), Checkbox(true)]);
  assert.deepEqual(ui.render(block, 60), ['<Enter> / <Esc> cerrar  [A] abrir', 'sí ◉', 'ok ◉']);
  assert.equal(ui.text(ConfirmLegend(true, { gap: 2 })), '[s] / [Enter] sí  [n] no');
  assert.equal(ui.text(ConfirmLegend(false, { gap: 2 })), '[s] sí  [n] / [Enter] no');
});

test('cada instancia controla sus espacios sin alterar el valor predeterminado', () => {
  const ui = createTerminalUI();
  const messages = Stack([Notice('listo', { mark: '✔', gap: 2 }), Notice('listo', { mark: '✔' }),
    IconLabel('+', 'api', { gap: 0 }), Progress('subir', { indicator: Text('+'), gap: 3 })]);
  assert.deepEqual(ui.render(messages, 80), ['✔  listo', '✔ listo', '+api', '+   subir']);
});

test('la descripción ignora el color previo, alinea continuaciones y no pierde palabras largas', () => {
  const ui = createTerminalUI();
  const description = Metadata('1', '\x1b[1mtexto\x1b[0m  la 👩‍💻123456\x1b[0m');
  assert.deepEqual(ui.render(description, 10), ['v1 · texto', '     la', '     👩‍💻123', '     456']);
  assert.deepEqual(ui.render(description, 30), ['v1 · texto la 👩‍💻123456']);
  assert.deepEqual(ui.render(description, 5), []);
});

test('la ayuda distingue la opción de su valor y el icono queda fuera del comando', () => {
  const ui = createTerminalUI({ accent: label => '*' + label + '*', muted: label => '(' + label + ')' });
  assert.equal(ui.text(Flag('name', { short: 'n', argument: 'valor' })), '*-n, --name* (<valor>)');
  const parts = ['tool', '--name', "'dos palabras'"];
  const view = EquivalentCommand(parts, { indent: 2, nerdFont: true, margin: { top: 1 } });
  assert.deepEqual(ui.render(view, 80), ['', '\uf120 Para repetirlo sin preguntas:', "  tool --name 'dos palabras'"]);
  assert.deepEqual(ui.render(EquivalentCommand(parts), 20), ['$ Para repetirlo sin preguntas:', "tool --name 'dos palabras'"]);
});

test('los saltos de Windows conservan las filas del panel, los huecos y el desplazamiento', () => {
  const ui = createTerminalUI();
  const lines = ['RAM 3072', '', 'GPU host', 'Android', 'Datos', 'Red', 'Idioma', 'Teclado', ''];
  const drawPlan = (separator, offset) => detailPanel(ui, ['fondo'], {
    title: 'Plan', body: lines.join(separator), offset, columns: 50, rows: 12,
  });
  for (const separator of ['\r\n', '\r', '\n']) {
    const content = lines.join(separator);
    const panel = drawPlan(separator, 0);
    assert.deepEqual(panel, drawPlan('\n', 0));
    const last = drawPlan(separator, 99);
    assert.deepEqual(last, drawPlan('\n', 99));
    assert.equal(last.start, 5);
    assert.deepEqual(panel.lines.filter(row => row.includes('│')).map(row => row.split('│')[1].trim()),
      ['Plan 1/9', 'RAM 3072', '', 'GPU host', 'Android', '', '[Enter] / [Esc] cerrar']);
    assert.ok(panel.lines.every(row => !/[\r\n]/u.test(row)));
    assert.deepEqual(ui.render(Text(content), 50), lines);
    assert.deepEqual(ui.render(Paragraph(content), 50), lines);
    assert.deepEqual(physicalLines(content, 50), lines);
  }
});

test('los saltos preservan banderas, tonos de piel, ideogramas y secuencias unidas', () => {
  for (const glyph of ['🇦🇷', '👋🏽', '👩‍💻', '🛡️', '語']) {
    assert.equal(visibleWidth(glyph), 2);
    assert.deepEqual(physicalLines('1' + glyph + '2', 2), ['1', glyph, '2']);
  }
});

test('paridad de componentes, medidas, foco, paginación y fondo en 112 configuraciones reproducibles', () => {
  const cases = [];
  let seed = 399;
  for (const depth of [1, 4, 8, 24]) {
    for (const word of ['🇦🇷', '👋🏽', '👩‍💻', '🛡️', 'é', '測試', '🌦️ Madrid']) {
      for (const width of [15, 25, 44, 100]) {
        seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
        cases.push({ width, depth, word, focus: seed % 8, rows: 10 + (seed >>> 8) % 18 });
      }
    }
  }
  const result = spawnSync(process.env.PYTHON || 'python3', [driver], {
    input: JSON.stringify(cases), maxBuffer: 8 * 1024 * 1024, env: { ...process.env, PYTHONUTF8: '1' },
  });
  assert.equal(result.status, 0, result.error?.message ?? result.stderr.toString());
  let offset = 0;
  for (const request of cases) {
    for (const [index, output] of draw(request).entries()) {
      assert.ok(!output.includes('secreto'));
      if (request.depth === 1) assert.ok(!output.includes('\x1b'));
      const end = result.stdout.indexOf(0, offset);
      assert.ok(end >= offset);
      const actual = result.stdout.subarray(offset, end);
      if (!actual.equals(Buffer.from(output))) {
        assert.equal(actual.toString(), output, JSON.stringify({ ...request, index }));
      }
      offset = end + 1;
    }
  }
  assert.equal(offset, result.stdout.length);
});
