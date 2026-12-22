#!/usr/bin/env node
/**
 * Comprueba una tabla de decisión: que cada combinación de entradas tenga exactamente una regla
 * y, si se pasa una segunda tabla, que las dos decidan lo mismo.
 *
 * Uso: node check-decision-table.mjs <tabla.json> [tabla-simplificada.json]
 * Formato: {"inputs": {"cliente": ["nuevo", "vip"]}, "rules": [{"when": {"cliente": "vip"}, "then": "10%"}]}
 * En `when`, una entrada ausente significa «cualquiera» y una lista significa «alguno de estos».
 *
 * Salida JSON. Exit 0 sin errores, 1 con errores, 2 si no se pudo comprobar.
 */
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const MAX_COMBINATIONS = 100_000;
const MAX_EXAMPLES = 10;

/** Serializa un resultado con las claves ordenadas: el orden de un objeto no cambia la decisión. */
const outcomeKey = (outcome) => JSON.stringify(outcome, (_key, value) =>
  value && typeof value === 'object' && !Array.isArray(value)
    ? Object.fromEntries(Object.entries(value).sort(([left], [right]) => (left < right ? -1 : 1)))
    : value);

/** Lista los valores que acepta una regla para una entrada. */
const acceptedValues = (rule, input, domain) => {
  const condition = rule.when?.[input];
  if (condition === undefined) return domain;
  return Array.isArray(condition) ? condition : [condition];
};

/** Valida la forma de la tabla y falla con el dato que hay que corregir. */
export function validateTable(table, name) {
  // `{}` es válido: una regla sin condiciones, lo más simple a lo que se puede llegar.
  if (typeof table?.inputs !== 'object' || table.inputs === null) throw new Error(`${name}: falta "inputs" con los valores posibles de cada entrada`);
  const inputs = Object.entries(table.inputs);
  if (!Array.isArray(table.rules) || table.rules.length === 0) throw new Error(`${name}: falta "rules" con al menos una regla`);
  for (const [input, values] of inputs) {
    if (!Array.isArray(values) || values.length === 0) throw new Error(`${name}: la entrada "${input}" necesita una lista de valores`);
  }
  table.rules.forEach((rule, index) => {
    if (rule.then === undefined) throw new Error(`${name}: la regla ${index + 1} no tiene "then"`);
    for (const input of Object.keys(rule.when ?? {})) {
      const domain = table.inputs[input];
      if (!domain) throw new Error(`${name}: la regla ${index + 1} usa la entrada "${input}", que no está en "inputs"`);
      const unknown = acceptedValues(rule, input, domain).filter((value) => !domain.includes(value));
      if (unknown.length > 0) throw new Error(`${name}: la regla ${index + 1} usa valores fuera de "${input}": ${unknown.join(', ')}`);
    }
  });
  const total = inputs.reduce((product, [, values]) => product * values.length, 1);
  if (total > MAX_COMBINATIONS) throw new Error(`${name}: ${total} combinaciones superan el máximo de ${MAX_COMBINATIONS}; dividir la tabla`);
}

/** Genera todas las combinaciones de valores de entrada. */
export function listCombinations(inputs) {
  return Object.entries(inputs).reduce(
    (combinations, [input, values]) => combinations.flatMap((partial) => values.map((value) => ({ ...partial, [input]: value }))),
    [{}],
  );
}

/** Devuelve los números (desde 1) de las reglas que coinciden con una combinación. */
const matchingRules = (table, combination) => table.rules.flatMap((rule, index) =>
  Object.keys(table.inputs).every((input) => acceptedValues(rule, input, table.inputs[input]).includes(combination[input])) ? [index + 1] : []);

/** Busca pares de reglas con la misma salida que difieren en una sola entrada. */
export function findMergeableRules(table) {
  const signature = (rule, input) => JSON.stringify([...new Set(acceptedValues(rule, input, table.inputs[input]))].sort());
  const pairs = [];
  table.rules.forEach((rule, index) => {
    table.rules.slice(index + 1).forEach((other, offset) => {
      if (outcomeKey(rule.then) !== outcomeKey(other.then)) return;
      const different = Object.keys(table.inputs).filter((input) => signature(rule, input) !== signature(other, input));
      if (different.length <= 1) pairs.push({ rules: [index + 1, index + offset + 2], input: different[0] ?? null });
    });
  });
  return pairs;
}

/** Comprueba una tabla y, opcionalmente, su equivalencia con la versión simplificada. */
export function checkTables(table, simplified) {
  validateTable(table, 'tabla');
  const findings = [];
  const report = (rule, message, cases) => {
    if (cases.length > 0) findings.push({ rule, message, count: cases.length, examples: cases.slice(0, MAX_EXAMPLES) });
  };
  const combinations = listCombinations(table.inputs);
  const checkCoverage = (target, name) => {
    const matches = combinations.map((combination) => ({ combination, rules: matchingRules(target, combination) }));
    report('DT001', `${name}: combinaciones sin ninguna regla`, matches.filter(({ rules }) => rules.length === 0).map(({ combination }) => combination));
    report('DT002', `${name}: combinaciones con más de una regla`, matches.filter(({ rules }) => rules.length > 1));
    return matches;
  };
  const before = checkCoverage(table, 'tabla');
  if (simplified) {
    validateTable(simplified, 'tabla simplificada');
    // Una entrada quitada equivale a «cualquiera»; una agregada o con otros valores no se puede comparar.
    for (const [input, values] of Object.entries(simplified.inputs)) {
      const original = table.inputs[input];
      if (!original || original.length !== values.length || !values.every((value) => original.includes(value))) {
        throw new Error(`tabla simplificada: la entrada "${input}" no tiene los mismos valores que en la original`);
      }
    }
    const after = checkCoverage(simplified, 'tabla simplificada');
    const outcomes = (target, rules) => [...new Set(rules.map((rule) => outcomeKey(target.rules[rule - 1].then)))].sort().join();
    report('DT003', 'La versión simplificada decide distinto', before
      .filter(({ rules }, index) => outcomes(table, rules) !== outcomes(simplified, after[index].rules))
      .map(({ combination }) => combination));
  }
  return { ok: findings.length === 0, combinations: combinations.length, findings, mergeable: findMergeableRules(simplified ?? table) };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    const paths = process.argv.slice(2);
    if (paths.length < 1 || paths.length > 2) throw new Error('uso: check-decision-table.mjs <tabla.json> [tabla-simplificada.json]');
    const [table, simplified] = paths.map((path) => {
      try {
        return JSON.parse(readFileSync(path, 'utf8'));
      } catch (error) {
        throw new Error(`no se pudo leer ${path}: ${error.message}`, { cause: error });
      }
    });
    const result = checkTables(table, simplified);
    console.log(JSON.stringify(result, null, 2));
    process.exitCode = result.ok ? 0 : 1;
  } catch (error) {
    console.error(`check-decision-table: ${error.message}`);
    process.exitCode = 2;
  }
}
