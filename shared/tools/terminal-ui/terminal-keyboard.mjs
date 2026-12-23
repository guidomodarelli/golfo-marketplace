/**
 * Lectura única del teclado: modo crudo una sola vez y secuencias completas aunque lleguen partidas entre lecturas.
 * Cada kit decide qué hace con cada secuencia. Todo cambio va también en `terminal_keyboard.py`.
 *
 * No alternar modos: en Node sobre Windows (ConPTY), apagar el modo crudo, preguntar con `readline` y volver a
 * prenderlo deja a stdin sin entregar teclas.
 */

/** Cuánto se espera el resto de una secuencia antes de tomarla como un Esc solo. */
export const ESCAPE_TIMEOUT_MS = 50;

/**
 * Las teclas que borran. Backspace manda `DEL` y Ctrl+Backspace, `^H`: una terminal configurada para mandar `^H` con
 * Backspace borra de a una palabra. ⌘⌫ llega como `^U` y Ctrl+Inicio es su equivalente en Windows.
 */
export const EDITING_SEQUENCES = Object.freeze({
  backspace: ['\x7f'],
  deleteWord: ['\x17', '\x1b\x7f', '\x1b\b', '\b'],
  clearLine: ['\x15', '\x1b[1;5H', '\x1b[1;5~'],
});

/**
 * Las teclas que borran una palabra y la línea, con el nombre que llevan en cada sistema.
 * @param {NodeJS.Platform} platform
 * @returns {{ deleteWord: string, clearLine: string }}
 */
export function editingLabels(platform) {
  if (platform === 'darwin') return { deleteWord: '⌥⌫/Ctrl+W', clearLine: '⌘⌫/Ctrl+U' };
  return { deleteWord: 'Ctrl+⌫/Alt+⌫/Ctrl+W', clearLine: platform === 'win32' ? 'Ctrl+Inicio/Ctrl+U' : 'Ctrl+U' };
}

/** La consola clásica de Windows cruza Backspace (`^H`) con Ctrl+Backspace (`DEL`). */
const WINDOWS_CONSOLE_KEYS = new Map([['\b', '\x7f'], ['\x7f', '\b'], ['\x1b\b', '\x1b\x7f']]);

/** La secuencia que mandaría una terminal VT por esa tecla de la consola clásica de Windows. */
export const consoleSequence = sequence => WINDOWS_CONSOLE_KEYS.get(sequence) ?? sequence;

/**
 * Si Node entrega las teclas de la consola clásica. Desde 22.17 y 24.2 pide las secuencias VT en Windows.
 * @param {NodeJS.Platform} platform
 * @param {string} version `process.versions.node`.
 * @returns {boolean}
 */
export function readsConsoleKeys(platform, version) {
  if (platform !== 'win32') return false;
  const [major, minor] = version.split('.').map(Number);
  return major < 22 || major === 23 || (major === 22 && minor < 17) || (major === 24 && minor < 2);
}

/** Respuesta de la terminal (OSC), F de la consola de Linux, CSI, SS3, Alt+tecla, Esc suelto o un carácter. */
const SEQUENCE = /\x1b\]\d[^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[\[[A-E]|\x1b\[[0-9;?<]*[@-~]|\x1bO[0-9;]*[A-Za-z]|\x1b[^\x1b[O]|\x1b|[^\x1b]/gu;
const INCOMPLETE_AT_END = /\x1b(?:\](?:\d[^\x07\x1b]*\x1b?)?|\[\[?|\[[0-9;?<]+|O[0-9;]*)?$/u;

/**
 * Separa un bloque en secuencias. Lo que al final puede estar cortado vuelve en `rest`. Con `flush` sale entero, como
 * una sola tecla: después de esperar, un Esc solo es Esc.
 * @param {string} data
 * @param {{ flush?: boolean }} [options]
 * @returns {{ sequences: string[], rest: string }}
 */
export function splitSequences(data, { flush = false } = {}) {
  const text = String(data);
  const rest = text.match(INCOMPLETE_AT_END)?.[0] ?? '';
  const sequences = text.slice(0, text.length - rest.length).match(SEQUENCE) ?? [];
  return flush && rest ? { sequences: [...sequences, rest], rest: '' } : { sequences: [...sequences], rest };
}

/**
 * @param {{ input?: NodeJS.ReadStream, onSequence: (sequence: string) => void, onEnd?: () => void, onStart?: () => void, escapeTimeoutMs?: number }} options
 * @returns {{ feed: (chunk: string) => void, start: () => boolean, stop: () => void, readonly active: boolean }}
 */
export function createSequenceReader({ input = process.stdin, onSequence, onEnd = () => {}, onStart = () => {}, escapeTimeoutMs = ESCAPE_TIMEOUT_MS }) {
  // El resto del kit ve las mismas teclas en todos los sistemas.
  const translate = readsConsoleKeys(process.platform, process.versions.node) ? consoleSequence : sequence => sequence;
  let pending = '';
  let timer = null;
  let active = false;
  function receive(chunk, flush) {
    clearTimeout(timer);
    const { sequences, rest } = splitSequences(pending + chunk, { flush });
    pending = rest;
    if (pending) timer = setTimeout(() => receive('', true), escapeTimeoutMs);
    for (const sequence of sequences) onSequence(translate(sequence));
  }
  const feed = chunk => receive(String(chunk), false);
  return {
    feed,
    get active() {
      return active;
    },
    /** Sin una terminal no hace nada y devuelve `false`. */
    start() {
      if (active) return true;
      if (!input.isTTY) return false;
      active = true;
      // En crudo Ctrl+C llega como tecla y no descarta los bytes finales del cuadro.
      input.setRawMode(true);
      input.setEncoding('utf8');
      input.on('data', feed);
      input.on('end', onEnd);
      input.resume();
      // Consultas a la terminal: sin el modo crudo, la respuesta se vería en pantalla.
      onStart();
      return true;
    },
    stop() {
      clearTimeout(timer);
      pending = '';
      if (!active) return;
      active = false;
      input.off('data', feed);
      input.off('end', onEnd);
      try {
        input.setRawMode(false);
      } catch (restoreError) {
        // La terminal ya se cerró (el proceso padre murió): no queda modo que restaurar.
        if (restoreError?.code !== 'EBADF' && restoreError?.code !== 'EIO') throw restoreError;
      }
      input.pause();
    },
  };
}
