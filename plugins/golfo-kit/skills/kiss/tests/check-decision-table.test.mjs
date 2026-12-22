import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { fileURLToPath } from 'node:url';

const SCRIPT = fileURLToPath(new URL('../scripts/check-decision-table.mjs', import.meta.url));
const directory = mkdtempSync(join(tmpdir(), 'decision-table-'));
after(() => rmSync(directory, { recursive: true, force: true }));

const inputs = { cliente: ['nuevo', 'vip'], pago: ['efectivo', 'tarjeta'] };
const complete = {
  inputs,
  rules: [
    { when: { cliente: 'vip', pago: 'efectivo' }, then: '10%' },
    { when: { cliente: 'vip', pago: 'tarjeta' }, then: '10%' },
    { when: { cliente: 'nuevo' }, then: '0%' },
  ],
};

/** Corre el CLI con las tablas dadas y devuelve su resultado. */
function run(...tables) {
  const paths = tables.map((table, index) => {
    const path = join(directory, `${index}.json`);
    writeFileSync(path, typeof table === 'string' ? table : JSON.stringify(table));
    return path;
  });
  const { status, stdout, stderr } = spawnSync(process.execPath, [SCRIPT, ...paths], { encoding: 'utf8' });
  return { status, stderr, report: stdout ? JSON.parse(stdout) : null };
}
const ruleIds = ({ report }) => report.findings.map(({ rule }) => rule);

test('acepta una tabla completa y señala las reglas que se pueden unir', () => {
  const result = run(complete);
  assert.equal(result.status, 0);
  assert.equal(result.report.combinations, 4);
  assert.deepEqual(result.report.mergeable, [{ rules: [1, 2], input: 'pago' }]);
});

test('marca combinaciones sin regla', () => {
  const result = run({ inputs, rules: [{ when: { cliente: 'vip' }, then: '10%' }] });
  assert.equal(result.status, 1);
  assert.deepEqual(ruleIds(result), ['DT001']);
  assert.equal(result.report.findings[0].count, 2);
});

test('marca combinaciones con más de una regla', () => {
  const result = run({ inputs, rules: [{ then: '0%' }, { when: { cliente: ['vip'] }, then: '10%' }] });
  assert.equal(result.status, 1);
  assert.deepEqual(ruleIds(result), ['DT002']);
});

test('acepta una versión simplificada que decide lo mismo, aunque quite una entrada', () => {
  const result = run(complete, {
    inputs: { cliente: inputs.cliente },
    rules: [{ when: { cliente: 'vip' }, then: '10%' }, { when: { cliente: 'nuevo' }, then: '0%' }],
  });
  assert.equal(result.status, 0);
  assert.deepEqual(result.report.mergeable, []);
});

test('acepta quitar la última entrada cuando todo se decide igual', () => {
  const alwaysZero = { inputs: { vip: [true, false] }, rules: [{ when: { vip: true }, then: '0%' }, { when: { vip: false }, then: '0%' }] };
  assert.equal(run(alwaysZero, { inputs: {}, rules: [{ then: '0%' }] }).status, 0);
  assert.deepEqual(ruleIds(run(alwaysZero, { inputs: {}, rules: [{ then: '5%' }] })), ['DT003']);
});

test('compara resultados con estructura sin mirar el orden de las claves, pero sí el de las listas', () => {
  const structured = { inputs: { vip: [true, false] }, rules: [
    { when: { vip: true }, then: { rate: 0, tax: { code: 'A', items: [1, 2] } } },
    { when: { vip: false }, then: { tax: { items: [1, 2], code: 'A' }, rate: 0 } },
  ] };
  const unconditional = (items) => ({ inputs: {}, rules: [{ then: { tax: { items, code: 'A' }, rate: 0 } }] });
  assert.deepEqual(run(structured).report.mergeable, [{ rules: [1, 2], input: 'vip' }]);
  assert.equal(run(structured, unconditional([1, 2])).status, 0);
  assert.deepEqual(ruleIds(run(structured, unconditional([2, 1]))), ['DT003']);
});

test('marca una versión simplificada que cambia una decisión', () => {
  const result = run(complete, { inputs, rules: [{ then: '0%' }] });
  assert.equal(result.status, 1);
  assert.deepEqual(ruleIds(result), ['DT003']);
  assert.equal(result.report.findings[0].count, 2);
});

test('sale con 2 y dice qué corregir cuando no puede comprobar', () => {
  const invalid = [
    [['{'], /no se pudo leer/],
    [[], /uso:/],
    [[{ rules: [{ then: '0%' }] }], /falta "inputs"/],
    [[{ inputs, rules: [{ when: { cliente: 'viejo' }, then: '0%' }] }], /viejo/],
    [[complete, { inputs: { zona: ['norte'] }, rules: [{ then: '0%' }] }], /zona/],
  ];
  for (const [tables, message] of invalid) {
    const result = run(...tables);
    assert.equal(result.status, 2);
    assert.match(result.stderr, message);
  }
});
