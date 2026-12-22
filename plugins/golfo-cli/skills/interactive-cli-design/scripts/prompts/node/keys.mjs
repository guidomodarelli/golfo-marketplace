/**
 * Nombre de cada tecla. La lectura y la separación en secuencias viven en `terminal-keyboard.mjs`.
 *
 * @module keys
 */

import { readFileSync } from 'node:fs';
import { EDITING_SEQUENCES, splitSequences } from './terminal-keyboard.mjs';

const { actions } = JSON.parse(readFileSync(new URL('./header-controls.json', import.meta.url), 'utf8'));
const UNAVAILABLE_CONTROL_KEYS = Object.assign({}, ...Object.values(JSON.parse(readFileSync(new URL('./control-keys.json', import.meta.url), 'utf8'))));
const CONTROL_KEY = /^ctrl\+([a-z[\\])$/iu;
const CONTROL_MASK = 0x1f;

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
  ...EDITING_SEQUENCES, // backspace, deleteWord y clearLine
  escape: ['\x1b'],
  space: [' '],
  tab: ['\t'],
  interrupt: ['\x03'],
  f1: ['\x1bOP', '\x1b[11~', '\x1b[[A', ...(process.platform === 'darwin' ? ['\x18'] : [])],
  ...Object.fromEntries(actions.map(({ key, sequence }) => [key.toLowerCase(), [sequence]])),
  'ctrl+a': ['\x01'],
  'ctrl+s': ['\x13'],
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

/**
 * El byte que manda un atajo como `ctrl+t`. Rechaza los que la terminal no distingue de otra tecla, los que son una
 * señal y los que el kit usa al editar (`control-keys.json`).
 * @param {string} key
 * @returns {string}
 */
export function controlSequence(key) {
  const letter = CONTROL_KEY.exec(key)?.[1].toUpperCase();
  if (!letter) throw new TypeError(`controlSequence: «${key}» no es un atajo de Control, como ctrl+t`);
  const reason = UNAVAILABLE_CONTROL_KEYS[`Ctrl+${letter}`];
  if (reason) throw new TypeError(`controlSequence: Ctrl+${letter} no se puede usar como atajo: ${reason}`);
  return String.fromCharCode(letter.charCodeAt(0) & CONTROL_MASK);
}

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
export function splitKeys(data, options) {
  const { sequences, rest } = splitSequences(data, options);
  return { keys: sequences.map(describeKey), rest };
}
