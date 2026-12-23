/** Salida inmediata para personas: un renglón de presentación o, en una ayuda, el encabezado fijo. */
import { createPinnedHeader, launcherConfigFile } from './pinned-header.mjs';
import { isAgentSession } from './terminal-env.mjs';
import { AppTitle, BriefTitle, createTerminalUI, Paragraph, Stack } from './terminal-ui.mjs';

/**
 * Imprime un informe o una ayuda. Un informe lleva nombre, versión y descripción en un renglón, sin tomar la pantalla.
 * Con `fixedHeader`, el encabezado de una sesión, y deja una copia quieta en el historial.
 * @param {object} component Contenido declarativo, sin su título.
 * @param {object} options Identidad, stream, `fixedHeader` y opciones del encabezado.
 * @returns {void}
 */
export function printPage(component, { name, version, description, stream = process.stdout,
  ui = createTerminalUI(), agent = isAgentSession(name), fixedHeader = false, ...options }) {
  const width = Math.min(80, stream.columns || 80);
  if (!fixedHeader && !agent) {
    stream.write(ui.text(Stack([BriefTitle(name, version, description), component], { gap: 1 }), width) + '\n');
    return;
  }
  const header = !agent && stream.isTTY
    ? createPinnedHeader({ name, version, description, stream,
      configFile: launcherConfigFile(name, { overrideDirectory: process.env.VIVID_LAUNCHER_CONFIG_DIR }), ...options }) : null;
  try {
    if (header?.pin()) {
      header.print(ui.text(component, width) + '\n');
    } else {
      const title = agent ? null : AppTitle(name, version);
      stream.write(ui.text(Stack([title, Paragraph(description), component]), width) + '\n');
    }
  } finally {
    header?.unpin();
  }
}

/** Tope para una terminal que no lee (por ejemplo, congelada con Ctrl+S): cancelar no puede quedar esperándola. */
const OUTPUT_DRAIN_LIMIT_MS = 1000;
let isExiting = false;

/**
 * Termina el proceso cuando la terminal ya recibió todo. `process.exit()` tira lo que Node dejó en cola: el final de
 * una ayuda o el escape que devuelve el cursor. Sin nada en cola sale en el acto, como `process.exit()`.
 * Manda el primer código: si el programa termina mientras tanto, un 130 no se convierte en 0.
 * Desde una función, usar `return await exitAfterOutput(código)`: la promesa no se resuelve y nada sigue corriendo.
 * @param {number} exitCode
 * @returns {Promise<never>}
 */
export function exitAfterOutput(exitCode) {
  if (isExiting) return new Promise(() => {});
  isExiting = true;
  const pending = [process.stdout, process.stderr].filter((stream) => stream.writableLength > 0 && !stream.destroyed);
  if (!pending.length) process.exit(exitCode);
  setTimeout(() => process.exit(exitCode), OUTPUT_DRAIN_LIMIT_MS);
  // Un error de escritura también llama al callback: la terminal ya no está y no queda nada que esperar.
  Promise.all(pending.map((stream) => new Promise((resolve) => { stream.write('', resolve); }))).then(() => process.exit(exitCode));
  return new Promise(() => {});
}
