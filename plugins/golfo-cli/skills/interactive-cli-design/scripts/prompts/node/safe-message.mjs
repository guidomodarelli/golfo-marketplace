/**
 * Mensaje de un fallo sin prever, apto para `error.message` de `--json`: nombra la causa y tapa lo que podría ser una
 * credencial. Todo cambio va también en `cli_prompts/safe_message.py`, con su caso en `tests/run-cli.test.mjs`.
 *
 * @module safe-message
 */
const HIDDEN = '••••••';
const MAXIMUM_LENGTH = 200;
const MINIMUM_SECRET_LENGTH = 4;
const CREDENTIALS = [
  [/(:\/\/)[^\s/@]+@/g, `$1${HIDDEN}@`],
  [/\b(bearer|basic)\s+[^\s"',;]+/gi, `$1 ${HIDDEN}`],
  [/([\w-]*(?:token|secret|password|passwd|authorization|cookie|api[_-]?key|clave|contraseña)["']?\s*[=:]\s*)(?!(?:bearer|basic)\s)(?:"[^"]*"|'[^']*'|[^\s"',;&]+)/gi, `$1${HIDDEN}`],
  [/[A-Za-z0-9_]{32,}/g, HIDDEN],
];

/**
 * Cada valor de los parámetros secretos o `sensitive`, también los de una lista, que en un error aparecen sueltos.
 *
 * @param {{ key: string, kind: string, sensitive?: boolean }[]} params
 * @param {Record<string, unknown>} values
 * @returns {string[]}
 */
export function sensitiveValues(params, values) {
  return params.filter(item => item.kind === 'secret' || item.sensitive).flatMap(item => values[item.key])
    .filter(value => typeof value === 'string' || typeof value === 'number').map(String);
}

/**
 * @param {unknown} error
 * @param {string[]} [secrets] Valores que nunca pueden aparecer, como el contenido de un `--token-file`.
 * @returns {string} Una línea con el tipo de error y su mensaje.
 */
export function unexpectedMessage(error, secrets = []) {
  const name = error instanceof Error ? error.name : 'Error';
  let detail = String(error instanceof Error ? error.message : error ?? '');
  // Del más largo al más corto: tapar primero «clave» dejaría a la vista el final de «clave-2».
  for (const secret of [...secrets].sort((first, second) => second.length - first.length)) if (secret.length >= MINIMUM_SECRET_LENGTH) detail = detail.replaceAll(secret, HIDDEN);
  detail = detail.trim().split(/\r?\n/, 1)[0];
  for (const [pattern, replacement] of CREDENTIALS) detail = detail.replace(pattern, replacement);
  const characters = Array.from(detail);
  if (characters.length > MAXIMUM_LENGTH) detail = characters.slice(0, MAXIMUM_LENGTH).join('') + '…';
  return 'Falló sin un motivo previsto (' + name + (detail ? '): ' + detail : ').');
}
