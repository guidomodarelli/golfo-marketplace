import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { createPainter, parseTime, TimeField, TimePicker, TimePrompt, TimeSelection, timeInput, timeLabel, timePattern } from '../node/index.mjs';
import { createTerminalUI, promptUI, Stack } from '../node/terminal-ui.mjs';

const start = Object.freeze({ hours: 2, minutes: 15 });
const pause = Object.freeze({ minutes: 15, seconds: 30 });
const ui = createTerminalUI();

test('el orden y el espaciado son estables, incluso para cero o una sola unidad', () => {
  assert.equal(ui.text(TimePicker({ minutes: 15, hours: 2 })), '[ 2 h ] [ 15 m ]');
  assert.equal(ui.text(TimePicker(pause)), '[ 15 m ] [ 30 s ]');
  assert.equal(ui.text(TimePicker({ hours: 0 })), '[ 0 h ]');
  assert.equal(ui.text(TimePicker({ minutes: 0 })), '[ 0 m ]');
  assert.equal(ui.text(TimePicker({ seconds: 5 })), '[ 5 s ]');
  assert.equal(ui.text(TimePicker(start), 12), '[ 2 h ]\n[ 15 m ]');
  assert.equal(ui.text(TimeField('minutes', 5, { margin: { left: 2 } })), '  [ 5 m ]');
  const theme = { tones: { strong: label => '<' + label + '>' } };
  const custom = TimePicker(start, { focus: 'minutes', gap: 3, margin: { left: 2 }, theme });
  assert.equal(ui.text(Stack([custom, TimePicker(start)])), '  [ 2 h ]   <[> <15> <m ]>\n[ 2 h ] [ 15 m ]');
  assert.doesNotMatch(ui.text(TimePrompt('Hora', new TimeSelection({ minutes: 0 }))), /←|→|unidad/);
});

test('las flechas rotan solo el campo activo y Enter devuelve una copia', () => {
  const selection = new TimeSelection({ hours: 23, minutes: 0 });
  selection.input('up');
  assert.deepEqual(selection.value, { hours: 0, minutes: 0 });
  selection.input('left');
  selection.input('down');
  assert.deepEqual(selection.value, { hours: 0, minutes: 59 });
  selection.input('right');
  selection.input('down');
  const confirmed = selection.input('enter');
  assert.deepEqual(confirmed, { hours: 23, minutes: 59 });
  selection.input('up');
  assert.equal(confirmed.hours, 23);
});

test('E edita en el lugar, conserva el dato anterior hasta Enter y permite cancelar o corregir', () => {
  const selection = new TimeSelection(start);
  for (const key of ['E', 'enter', '2', '4', 'enter']) assert.equal(selection.input(key), undefined);
  assert.deepEqual(selection.value, start);
  assert.match(selection.error, /horas de 0 a 23/);
  assert.match(ui.text(TimePrompt('Inicio', selection)), /\[ 24▏ h \] \[ 15 m \]/);
  selection.input('escape');
  assert.equal(selection.error, '');
  assert.equal(selection.draft, null);
  assert.deepEqual(selection.value, start);
  for (const key of ['right', 'e', 'x']) selection.input(key);
  assert.match(selection.error, /Solo números/);
  for (const key of ['backspace', '-', '5', 'enter']) selection.input(key);
  assert.equal(selection.draft, '-5');
  assert.match(selection.error, /Solo números/);
  assert.deepEqual(selection.value, start);
  for (const key of ['escape', 'e', '5', '9', '0', 'enter']) selection.input(key);
  assert.equal(selection.draft, '590');
  assert.match(selection.error, /minutos de 0 a 59/);
  selection.input('backspace');
  assert.equal(selection.error, '');
  assert.equal(selection.input('enter'), undefined);
  assert.deepEqual(selection.input('enter'), { hours: 2, minutes: 59 });
});

test('el mismo contrato valida los flags, el valor inicial y la entrada sin color', () => {
  assert.equal(timeInput({ hours: 2, minutes: 5 }), '2:05');
  assert.equal(timePattern(pause), 'm:s');
  assert.deepEqual(parseTime('00:09', pause), { minutes: 0, seconds: 9 });
  assert.deepEqual(parseTime('5', { minutes: 0 }), { minutes: 5 });
  assert.deepEqual(parseTime('23:59:59', { ...start, seconds: 0 }), { hours: 23, minutes: 59, seconds: 59 });
  for (const invalid of ['', '1', '0:0:0', '0:', '24:00', '1:60', '-1:1', 'a:2', '1:2.5', '1:009', '1: 5', '1:١']) {
    assert.throws(() => parseTime(invalid, start), RangeError);
  }
  assert.throws(() => TimeField('minutes', 60), RangeError);
  assert.throws(() => TimeField('years', 1), RangeError);
  for (const invalid of [{}, null, { hours: 1, seconds: 2 }, { day: 2 }, { hours: 24 }, { minutes: -1 },
    { hours: 0.5 }, { seconds: true }, { minutes: '9' }]) {
    assert.throws(() => TimePicker(invalid), RangeError);
  }
});

function renderCase({ initial, keys, width, depth, sample }) {
  try {
    const selection = new TimeSelection(initial);
    const painter = createPainter(depth);
    const renderer = promptUI(painter);
    for (const key of keys) selection.input(key);
    const snapshot = [renderer.text(TimePicker(selection.value, { gap: 2, margin: { left: 1 } }), width),
      renderer.text(TimePrompt('Inicio', selection, { painter }), width),
      timeInput(selection.value), timeLabel(selection.value), timePattern(selection.value)];
    const parsed = parseTime(sample ?? timeInput(selection.value), initial);
    return [...snapshot, JSON.stringify(parsed)];
  } catch (error) {
    if (!(error instanceof RangeError)) throw error;
    return [error.message];
  }
}

test('Node y Python producen los mismos bytes en cada estado, ancho, tema y recorrido con semilla', () => {
  const cases = [];
  const sequence = ['\x1b[C', 'E', '6', '0', '\r', '\x7f', '\b', '4', '5', '\n', '\x1bOD', '\x1bOA', '\x1b[B', 'e', 'z', '\x1b'];
  for (const width of [18, 40, 80, 120]) {
    for (const depth of [1, 4, 8, 24]) {
      for (let index = 0; index <= sequence.length; index++) {
        cases.push({ width, depth, initial: index % 2 ? start : pause, keys: sequence.slice(0, index) });
      }
    }
  }
  for (const sample of ['23:59', '24:00', '0:60', '-1:2', '1', '1:02:03', '01:09', '1:００']) {
    cases.push({ initial: start, width: 80, depth: 1, keys: [], sample });
  }
  for (const initial of [{}, { hours: 5, seconds: 2 }, { hours: 24 }, { seconds: true }, { minutes: 0.5 }]) {
    cases.push({ initial, width: 80, depth: 1, keys: [] });
  }
  for (const keys of [['e', '-', '5', 'enter'], ['E', '1', 'a', '2', 'enter'], ['e', '1', '٣', 'enter']]) {
    cases.push({ initial: start, width: 80, depth: 24, keys });
  }
  const variants = [{ hours: 0 }, { minutes: 59 }, { seconds: 0 }, start, pause, { ...start, seconds: 59 }];
  const actions = [...sequence, 'right', 'up', 'left', 'down', '1', '2', '0', '9', 'enter'];
  let seed = 7634;
  for (let index = 0; index < 160; index++) {
    const keys = Array.from({ length: index % 31 }, () => {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      return actions[seed % actions.length];
    });
    cases.push({ initial: variants[index % variants.length], width: 20 + index % 80, depth: 24, keys });
  }
  const driver = fileURLToPath(new URL('time_driver.py', import.meta.url));
  const run = spawnSync(process.env.PYTHON || 'python3', [driver], {
    input: JSON.stringify(cases), env: { ...process.env, PYTHONUTF8: '1' }, maxBuffer: 4 * 1024 * 1024,
  });
  assert.equal(run.status, 0, run.error?.message ?? run.stderr.toString());
  let offset = 0;
  for (const scenario of cases) {
    const end = run.stdout.indexOf(0, offset);
    const expected = Buffer.from(renderCase(scenario).join('\n'));
    assert.ok(end >= offset, JSON.stringify(scenario));
    const actual = run.stdout.subarray(offset, end);
    if (!actual.equals(expected)) assert.equal(actual.toString(), expected.toString(), JSON.stringify(scenario));
    offset = end + 1;
  }
  assert.equal(offset, run.stdout.length);
});
