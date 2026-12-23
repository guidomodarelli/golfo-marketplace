#!/usr/bin/env node
/**
 * Ordena los archivos de un reporte JSON de Vitest por duración y señala los tests que pasan pero duran casi lo
 * mismo que un timeout habitual: suelen esperar algo que nunca llega y tragarse el error.
 */
import { realpathSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { EXIT_OK, ReportError, readReport, runVerifier } from './vitest-reports.mjs';

/** Timeouts por defecto frecuentes: Testing Library (1 s), clientes HTTP y de base de datos (5, 10 y 30 s). */
export const COMMON_TIMEOUTS_MS = Object.freeze([1_000, 5_000, 10_000, 30_000]);
/** Cuánto puede pasarse un test del timeout y seguir contando como sospechoso. */
const TOLERANCE_RATIO = 0.1;
const DEFAULT_TOP = 10;

const USAGE = `Uso: node find-hidden-waits.mjs <reporte> [<reporte>...]

Lee reportes de «vitest run --reporter=json --outputFile=<reporte>» y muestra los archivos más lentos y los
tests que pasan con una duración casi igual a un timeout habitual (${COMMON_TIMEOUTS_MS.join(', ')} ms).

  --timeout <ms>  suma un timeout propio del proyecto (repetible)
  --top <n>       cantidad de archivos lentos (${DEFAULT_TOP} por defecto)
  --json          salida JSON
  --help          esta ayuda

Son pistas para investigar, no fallas. Salida: 0 siempre que pueda leer los reportes, 2 si no.`;

function parsePositiveInteger(flag, value) {
  if (!/^[1-9]\d*$/.test(value)) throw new ReportError(`${flag} espera un entero positivo y recibió «${value}»`);
  return Number(value);
}

/**
 * @param {ReturnType<typeof readReport>} results
 * @param {{timeoutsMs?: readonly number[], top?: number}} [options]
 */
export function findHiddenWaits(results, { timeoutsMs = COMMON_TIMEOUTS_MS, top = DEFAULT_TOP } = {}) {
  const suspects = results.flatMap(({ file, tests }) =>
    tests.flatMap(({ name, status, durationMs }) => {
      const timeoutMs = timeoutsMs.find(
        (candidate) => durationMs >= candidate && durationMs <= candidate * (1 + TOLERANCE_RATIO),
      );
      return status === 'passed' && timeoutMs ? [{ file, test: name, durationMs: Math.round(durationMs), timeoutMs }] : [];
    }),
  );
  return {
    slowestFiles: results
      .map(({ file, durationMs }) => ({ file, durationMs: Math.round(durationMs) }))
      .sort((first, second) => second.durationMs - first.durationMs)
      .slice(0, top),
    suspects: suspects.sort((first, second) => second.durationMs - first.durationMs),
  };
}

function formatWaits({ slowestFiles, suspects }) {
  return [
    'Archivos más lentos:',
    ...slowestFiles.map(({ file, durationMs }) => `  ${durationMs} ms  ${file}`),
    suspects.length === 0 ? 'Ningún test dura casi lo mismo que un timeout.' : 'Tests que duran casi lo mismo que un timeout:',
    ...suspects.map(({ file, test, durationMs, timeoutMs }) => `  ${durationMs} ms (timeout de ${timeoutMs})  ${file} > ${test}`),
  ].join('\n');
}

function run(argv) {
  const { values, positionals } = parseArgs({
    args: argv,
    allowPositionals: true,
    options: {
      timeout: { type: 'string', multiple: true, default: [] },
      top: { type: 'string', default: String(DEFAULT_TOP) },
      json: { type: 'boolean', default: false },
      help: { type: 'boolean', short: 'h', default: false },
    },
  });
  if (values.help) return { output: USAGE, exitCode: EXIT_OK };
  if (positionals.length === 0) throw new ReportError('falta al menos un reporte');
  const ownTimeouts = values.timeout.map((value) => parsePositiveInteger('--timeout', value));
  const waits = findHiddenWaits(positionals.flatMap(readReport), {
    timeoutsMs: [...COMMON_TIMEOUTS_MS, ...ownTimeouts],
    top: parsePositiveInteger('--top', values.top),
  });
  return { output: values.json ? JSON.stringify(waits, null, 2) : formatWaits(waits), exitCode: EXIT_OK };
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runVerifier('find-hidden-waits', () => run(process.argv.slice(2)));
}
