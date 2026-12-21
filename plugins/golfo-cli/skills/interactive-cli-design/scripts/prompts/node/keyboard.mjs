/**
 * Teclado de las preguntas: cada secuencia del lector compartido llega con su nombre.
 *
 * @module keyboard
 */
import { describeKey } from './keys.mjs';
import { createSequenceReader } from './terminal-keyboard.mjs';

/**
 * @param {{ input?: NodeJS.ReadStream, onKey: (key: import('./keys.mjs').Key) => void, onEnd?: () => void }} options
 * @returns {ReturnType<typeof createSequenceReader>}
 */
export function createKeyboard({ onKey, ...options }) {
  return createSequenceReader({ ...options, onSequence: sequence => onKey(describeKey(sequence)) });
}
