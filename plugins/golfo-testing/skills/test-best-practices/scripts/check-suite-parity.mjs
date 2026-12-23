#!/usr/bin/env node
/**
 * Verifica que acelerar una suite de Vitest no haya perdido tests: compara el reporte JSON de antes con los de
 * después (uno por shard, job o project) y falla si un archivo o un test falta, corre de más o dejó de correr.
 */
import { realpathSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { EXIT_FINDINGS, EXIT_OK, ReportError, readReport, runVerifier } from './vitest-reports.mjs';

/** Reglas con ID estable y su arreglo sugerido. */
export const RULES = Object.freeze({
  SUITE001: 'El archivo dejó de correr: revisar los include/exclude y que estén los reportes de todos los shards.',
  SUITE002: 'El archivo corre más veces que antes: dejarlo en un solo project, job o shard.',
  SUITE003: 'El test ya no está en el archivo: restaurarlo.',
  SUITE004: 'El test corría y ahora se saltea: sacar el skip o todo.',
  SUITE005: 'El test pasaba y ahora falla: corregir la causa, por ejemplo estado compartido con isolate: false.',
  SUITE006: 'El archivo falla fuera de sus tests: corregir el hook (beforeAll, afterAll) o el import que se rompió.',
});

const NOT_RUN_STATUSES = new Set(['skipped', 'pending', 'todo', 'disabled']);
const USAGE = `Uso: node check-suite-parity.mjs --before <reporte> --after <reporte> [--after <reporte>...]

Compara reportes de «vitest run --reporter=json --outputFile=<reporte>».

  --before <reporte>        reporte de antes del cambio (repetible)
  --after <reporte>         reporte de después, uno por shard o job (repetible)
  --root <carpeta>          prefijo a sacar de las rutas si las corridas usaron carpetas distintas (repetible)
  --rename <antes>=<ahora>  archivos renombrados, por ejemplo .test.ts=.node.test.ts (repetible)
  --json                    salida JSON
  --help                    esta ayuda

El reporte no incluye los errores no capturados fuera de un test: exigir también que Vitest salga con 0.

Salida: 0 sin diferencias, 1 si se perdió, duplicó, salteó o rompió algo, 2 si los argumentos o un reporte fallan.`;

function parseRename(value) {
  const separator = value.indexOf('=');
  if (separator < 1 || separator === value.length - 1) {
    throw new ReportError(`--rename espera <antes>=<ahora> y recibió «${value}»`);
  }
  return { before: value.slice(0, separator), after: value.slice(separator + 1) };
}

function stripRoot(file, roots) {
  for (const root of roots) {
    const prefix = `${root.replaceAll('\\', '/').replace(/\/+$/, '')}/`;
    if (file.startsWith(prefix)) return file.slice(prefix.length);
  }
  return file;
}

/** Agrupa las corridas por archivo; un archivo que corre en dos projects aparece dos veces. */
function groupRuns(results, toKey) {
  const runsByFile = new Map();
  for (const result of results) {
    const file = toKey(result.file);
    runsByFile.set(file, [...(runsByFile.get(file) ?? []), result]);
  }
  return runsByFile;
}

/** Cuenta, por nombre de test, cuántos hay y cuántos corrieron y pasaron. */
function countTests(runs) {
  const counts = new Map();
  for (const { name, status } of runs.flatMap((run) => run.tests)) {
    const count = counts.get(name) ?? { total: 0, notRun: 0, failed: 0 };
    count.total += 1;
    if (NOT_RUN_STATUSES.has(status)) count.notRun += 1;
    if (status === 'failed') count.failed += 1;
    counts.set(name, count);
  }
  return counts;
}

const countSuiteErrors = (runs) => runs.filter((run) => run.hasSuiteError).length;

/**
 * Compara dos conjuntos de resultados.
 * @param {ReturnType<typeof readReport>} before
 * @param {ReturnType<typeof readReport>} after
 * @param {{roots?: string[], renames?: {before: string, after: string}[]}} [options]
 */
export function compareSuites(before, after, { roots = [], renames = [] } = {}) {
  const afterRuns = groupRuns(after, (file) => stripRoot(file, roots));
  // Un archivo de antes se busca primero con su nombre: el renombre vale solo si el nombre viejo ya no está.
  const beforeRuns = groupRuns(before, (file) => {
    const original = stripRoot(file, roots);
    if (afterRuns.has(original)) return original;
    const candidates = renames
      .filter((rename) => original.endsWith(rename.before))
      .map((rename) => original.slice(0, -rename.before.length) + rename.after);
    return candidates.find((candidate) => afterRuns.has(candidate)) ?? original;
  });

  const findings = [];
  const report = (rule, file, test) => findings.push({ rule, file, ...(test && { test }), fix: RULES[rule] });
  for (const [file, runs] of beforeRuns) {
    const currentRuns = afterRuns.get(file) ?? [];
    if (currentRuns.length < runs.length) report('SUITE001', file);
    if (currentRuns.length > runs.length) report('SUITE002', file);
    if (currentRuns.length === 0) continue;
    if (countSuiteErrors(currentRuns) > countSuiteErrors(runs)) report('SUITE006', file);
    const currentTests = countTests(currentRuns);
    for (const [name, previous] of countTests(runs)) {
      const current = currentTests.get(name) ?? { total: 0, notRun: 0, failed: 0 };
      // Con menos corridas del archivo, SUITE001 ya explica los tests que faltan.
      if (current.total < previous.total && currentRuns.length >= runs.length) report('SUITE003', file, name);
      if (current.notRun > previous.notRun) report('SUITE004', file, name);
      if (current.failed > previous.failed) report('SUITE005', file, name);
    }
  }

  const countAll = (results) => results.reduce((total, result) => total + result.tests.length, 0);
  return {
    ok: findings.length === 0,
    before: { files: before.length, tests: countAll(before) },
    after: { files: after.length, tests: countAll(after) },
    newFiles: [...afterRuns.keys()].filter((file) => !beforeRuns.has(file)),
    findings,
  };
}

function formatComparison(comparison) {
  const { before, after, newFiles, findings } = comparison;
  return [
    `Antes: ${before.files} archivos, ${before.tests} tests. Después: ${after.files} archivos, ${after.tests} tests.`,
    ...newFiles.map((file) => `nuevo ${file}`),
    ...findings.map(({ rule, file, test, fix }) => `${rule} ${file}${test ? ` > ${test}` : ''}\n  ${fix}`),
    findings.length === 0 ? 'Sin diferencias: corren los mismos tests.' : `${findings.length} diferencias.`,
  ].join('\n');
}

function run(argv) {
  const { values } = parseArgs({
    args: argv,
    options: {
      before: { type: 'string', multiple: true, default: [] },
      after: { type: 'string', multiple: true, default: [] },
      root: { type: 'string', multiple: true, default: [] },
      rename: { type: 'string', multiple: true, default: [] },
      json: { type: 'boolean', default: false },
      help: { type: 'boolean', short: 'h', default: false },
    },
  });
  if (values.help) return { output: USAGE, exitCode: EXIT_OK };
  const missing = ['before', 'after'].filter((name) => values[name].length === 0).map((name) => `--${name}`);
  if (missing.length > 0) throw new ReportError(`falta ${missing.join(' y ')}`);

  const before = values.before.flatMap(readReport);
  if (before.length === 0) throw new ReportError('los reportes de --before no tienen ningún archivo de test');
  const comparison = compareSuites(before, values.after.flatMap(readReport), {
    roots: values.root,
    renames: values.rename.map(parseRename),
  });
  return {
    output: values.json ? JSON.stringify(comparison, null, 2) : formatComparison(comparison),
    exitCode: comparison.ok ? EXIT_OK : EXIT_FINDINGS,
  };
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runVerifier('check-suite-parity', () => run(process.argv.slice(2)));
}
