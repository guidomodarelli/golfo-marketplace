/**
 * Despachador del teclado del lanzador: manda Ctrl+C al corte, los atajos globales (Ctrl+E, Ctrl+P y Ctrl+F) a su
 * acción y el resto a la pregunta abierta. La lectura vive en `terminal-keyboard.mjs`.
 */

import { createSequenceReader, splitSequences } from './terminal-keyboard.mjs';

export const INTERRUPT_KEY = '\x03';
export const ENTER_KEYS = Object.freeze(['\r', '\n']);
/** Separa las teclas completas de `input`. `rest` es el principio de una que todavía no llegó entera. */
export function splitKeys(input) {
  const { sequences, rest } = splitSequences(input);
  return { keys: sequences, rest };
}

/** true si la tecla es texto que se puede escribir (no una secuencia ni un control). */
export const isPrintableKey = (key) => key.length >= 1 && !key.startsWith('\x1b') && key >= ' ' && key !== '\x7f';

/**
 * Crea la sesión de teclado. `onInterrupt` corre con Ctrl+C (en modo crudo no llega SIGINT). Los atajos se
 * registran con `addShortcuts(keys, action)` y la pregunta abierta con `setActivePrompt({ onKey })`.
 */
export function createKeyboard({ input, onInterrupt, escapeTimeoutMs } = {}) {
  const shortcuts = new Map();
  let activePrompt = null;
  let interceptKey;
  let startHandler;

  function dispatchKey(key) {
    if (key === INTERRUPT_KEY) {
      onInterrupt?.();
      return;
    }
    if (interceptKey?.(key)) return;
    const shortcut = shortcuts.get(key);
    if (shortcut) {
      shortcut(key);
      return;
    }
    activePrompt?.onKey(key);
  }

  const reader = createSequenceReader({ input, onSequence: dispatchKey, onStart: () => startHandler?.(), escapeTimeoutMs });
  return {
    /** Entrega un bloque ya leído. Para las pruebas y para quien lee stdin por su cuenta. */
    feed: reader.feed,
    get listening() {
      return reader.active;
    },
    addShortcuts(keys, action) {
      for (const key of keys) shortcuts.set(key, action);
    },
    setInterceptor(handler) { interceptKey = handler; },
    /** Corre al tomar el teclado: es el momento de consultar a la terminal. */
    setStartHandler(handler) { startHandler = handler; },
    setActivePrompt(prompt) {
      activePrompt = prompt;
    },
    /** Modo crudo una sola vez. Sin TTY no hace nada y devuelve false. */
    start: reader.start,
    /** Sale del modo crudo: al terminar o en el corte. */
    stop: reader.stop,
  };
}
