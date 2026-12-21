/**
 * Teclas de una terminal en modo crudo: separa cada lectura en teclas (una secuencia de escape completa o un
 * carácter) y les pone nombre. Una lectura puede traer varias teclas juntas (Abajo y Enter, un texto pegado) o
 * cortar una secuencia a la mitad: lo incompleto queda pendiente para la lectura siguiente.
 *
 * @module keys
 */

import { readFileSync } from 'node:fs';

const { actions } = JSON.parse(readFileSync(new URL('./header-controls.json', import.meta.url), 'utf8'));

/** Secuencias de cada tecla con nombre. F1 y F2 cambian según la terminal (xterm, VT220, consola de Linux). */
export const KEY_SEQUENCES = Object.freeze({
  up: ['\x1b[A', '\x1bOA'],
  down: ['\x1b[B', '\x1bOB'],
  right: ['\x1b[C', '\x1bOC'],
  left: ['\x1b[D', '\x1bOD'],
  pageUp: ['\x1b[5~'],
  pageDown: ['\x1b[6~'],
  f5: ['\x1b[15~', '\x1b[[E'],
  home: ['\x1b[H', '\x1bOH', '\x1b[1~'],
  end: ['\x1b[F', '\x1bOF', '\x1b[4~'],
  delete: ['\x1b[3~'],
  enter: ['\r', '\n'],
  backspace: ['\x7f', '\b'],
  escape: ['\x1b'],
  space: [' '],
  tab: ['\t'],
  interrupt: ['\x03'],
  clearLine: ['\x15'],
  f1: ['\x1bOP', '\x1b[11~', '\x1b[[A', ...(process.platform === 'darwin' ? ['\x18'] : [])],
  ...Object.fromEntries(actions.map(({ key, sequence }) => [key.toLowerCase(), [sequence]])),
  'ctrl+k': ['\x0b'],
  'ctrl+l': ['\x0c'],
  f2: ['\x1bOQ', '\x1b[12~', '\x1b[[B'],
  f3: ['\x1bOR', '\x1b[13~', '\x1b[[C'],
  f4: ['\x1bOS', '\x1b[14~', '\x1b[[D'],
  'shift+left': ['\x1b[1;2D'],
  'shift+right': ['\x1b[1;2C'],
  'shift+f4': ['\x1b[1;2S', '\x1b[14;2~', '\x1bO2S'],
  'ctrl+f2': ['\x1b[1;5Q', '\x1b[12;5~', '\x1bO5Q'],
  'ctrl+f4': ['\x1b[1;5S', '\x1b[14;5~', '\x1bO5S'],
  'shift+f2': ['\x1b[1;2Q', '\x1b[12;2~', '\x1bO2Q'],
});

const NAME_BY_SEQUENCE = new Map(
  Object.entries(KEY_SEQUENCES).flatMap(([name, sequences]) => sequences.map((sequence) => [sequence, name])),
);

/** Una tecla por coincidencia: secuencias CSI, SS3, las F de la consola de Linux, Esc suelto o un carácter. */
const KEY_TOKENIZER = /\x1b\[\[[A-E]|\x1b\[[0-9;?]*[@-~]|\x1bO[0-9]?[A-Za-z]|\x1b|[\s\S]/gu;
/** Final de una lectura que puede ser el principio de una secuencia todavía incompleta. */
const INCOMPLETE_SEQUENCE_AT_END = /\x1b(?:\[\[?|\[[0-9;?]+|O[0-9]?)?$/u;

/**
 * @typedef {object} Key
 * @property {string} name Nombre de `KEY_SEQUENCES`, `character` si es texto imprimible o `unknown`.
 * @property {string} sequence Lo que mandó la terminal.
 * @property {string} text Lo que la tecla suma a un texto: el carácter imprimible, o vacío.
 */

/**
 * Nombra una tecla ya separada.
 * @param {string} sequence
 * @returns {Key}
 */
export function describeKey(sequence) {
  const name = NAME_BY_SEQUENCE.get(sequence);
  if (name) return { name, sequence, text: name === 'space' ? ' ' : '' };
  if (!sequence.startsWith('\x1b') && !/[\x00-\x1f\x7f]/u.test(sequence)) {
    return { name: 'character', sequence, text: sequence };
  }
  return { name: 'unknown', sequence, text: '' };
}

/**
 * Separa un bloque leído en teclas. Lo que al final puede ser una secuencia cortada vuelve en `rest`, salvo
 * que `flush` pida entregarlo igual (después de esperar un instante, un Esc solo es Esc).
 * @param {string} data
 * @param {{ flush?: boolean }} [options]
 * @returns {{ keys: Key[], rest: string }}
 */
export function splitKeys(data, { flush = false } = {}) {
  let complete = String(data);
  let rest = '';
  const incomplete = flush ? null : complete.match(INCOMPLETE_SEQUENCE_AT_END);
  if (incomplete) {
    rest = incomplete[0];
    complete = complete.slice(0, incomplete.index);
  }
  const keys = (complete.match(KEY_TOKENIZER) ?? []).map(describeKey);
  return { keys, rest };
}

/**
 * Decodificador con estado para un stream en modo crudo: `push` recibe cada lectura y llama a `onKey` por
 * tecla. Un final que puede ser una secuencia cortada espera `escapeTimeoutMs`; si no llega el resto, se
 * entrega como teclas sueltas (el Esc solo, que no trae nada detrás).
 * @param {(key: Key) => void} onKey
 * @param {{ escapeTimeoutMs?: number }} [options]
 * @returns {{ push: (chunk: string) => void, dispose: () => void }}
 */
export function createKeyDecoder(onKey, { escapeTimeoutMs = 30 } = {}) {
  let pending = '';
  let timer = null;
  const deliver = (keys) => {
    for (const key of keys) onKey(key);
  };
  const flushPending = () => {
    timer = null;
    const { keys } = splitKeys(pending, { flush: true });
    pending = '';
    deliver(keys);
  };
  return {
    push(chunk) {
      if (timer) clearTimeout(timer);
      timer = null;
      const { keys, rest } = splitKeys(pending + chunk);
      pending = rest;
      deliver(keys);
      if (pending) timer = setTimeout(flushPending, escapeTimeoutMs);
    },
    dispose() {
      if (timer) clearTimeout(timer);
      timer = null;
      pending = '';
    },
  };
}
