/**
 * Lectura de reportes de `vitest run --reporter=json`, compartida por los verificadores de esta carpeta.
 */
import { readFileSync } from 'node:fs';

export const EXIT_OK = 0;
export const EXIT_FINDINGS = 1;
export const EXIT_USAGE = 2;

/** Error de uso o de lectura, que termina con exit 2. */
export class ReportError extends Error {}

/**
 * Lee un reporte JSON de Vitest.
 * @param {string} reportPath
 * @returns {{file: string, durationMs: number, hasSuiteError: boolean, tests: {name: string, status: string, durationMs: number}[]}[]}
 * `hasSuiteError` marca un archivo que falló sin que falle ninguno de sus tests: un hook como `afterAll` o un import roto.
 * @throws {ReportError} Si el archivo no se puede leer o no es un reporte de Vitest.
 */
export function readReport(reportPath) {
  let report;
  try {
    report = JSON.parse(readFileSync(reportPath, 'utf8'));
  } catch (cause) {
    throw new ReportError(`no se pudo leer el reporte «${reportPath}»: ${cause.message}`, { cause });
  }
  if (!Array.isArray(report?.testResults)) {
    throw new ReportError(`«${reportPath}» no es un reporte JSON de Vitest: falta testResults`);
  }
  return report.testResults.map((result) => ({
    file: result.name.replaceAll('\\', '/'),
    durationMs: Math.max(0, (result.endTime ?? 0) - (result.startTime ?? 0)),
    hasSuiteError: result.status === 'failed' && !(result.assertionResults ?? []).some((test) => test.status === 'failed'),
    tests: (result.assertionResults ?? []).map((test) => ({
      name: test.fullName,
      status: test.status,
      durationMs: test.duration ?? 0,
    })),
  }));
}

/**
 * Corre un verificador como CLI: imprime el resultado en stdout, los errores en stderr y fija el exit code.
 * @param {string} name Nombre del comando, para los errores.
 * @param {() => {output: string, exitCode: number}} run
 */
export function runVerifier(name, run) {
  try {
    const { output, exitCode } = run();
    process.stdout.write(`${output}\n`);
    process.exitCode = exitCode;
  } catch (error) {
    // `parseArgs` marca sus errores de uso con este prefijo; cualquier otro error es un bug y conserva su stack.
    if (!(error instanceof ReportError) && !String(error.code).startsWith('ERR_PARSE_ARGS')) throw error;
    process.stderr.write(`${name}: ${error.message}. Probá --help.\n`);
    process.exitCode = EXIT_USAGE;
  }
}
