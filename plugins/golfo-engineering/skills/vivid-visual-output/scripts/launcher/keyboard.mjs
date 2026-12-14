/**
 * Una sola sesión de teclado para toda la corrida: modo crudo una vez, un solo lector que arma teclas completas
 * aunque lleguen partidas entre lecturas, y un despachador que manda Ctrl+C al corte, los atajos globales (F2) a su
 * acción y el resto a la pregunta abierta. Es el patrón de interactive-cli-design (plugin golfo-cli),
 * `references/native-prompts.md` → «Teclas globales: una sola sesión de teclado»; acá ya resuelto.
 *
 * Por qué no alternar modos: en Node sobre Windows (ConPTY), apagar el modo crudo, preguntar con `readline` y
 * volver a prenderlo deja a stdin sin entregar teclas. Las preguntas se dibujan con este mismo lector.
 */

// El mismo mapa determina el chip y el byte de Control en modo crudo.
const MAC_CONTROLS = Object.freeze({
  F2: 'N', F3: 'T', F4: 'F', F5: 'R',
  'Shift+F2': 'P', 'Ctrl+F2': 'E', 'Shift+F4': 'B', 'Ctrl+F4': 'G',
});

/** Etiqueta visible del atajo del encabezado en la plataforma actual. */
export function headerLabel(key) {
  return process.platform === 'darwin' ? '⌃' + MAC_CONTROLS[key] : key;
}

function headerKeys(key, sequences) {
  if (process.platform === 'darwin') sequences.push(String.fromCharCode(MAC_CONTROLS[key].charCodeAt(0) & 31));
  return Object.freeze(sequences);
}

/** F2 según la terminal: xterm y Windows Terminal, VT220, consola de Linux. */
export const F2_KEYS = headerKeys('F2', ['\x1bOQ', '\x1b[12~', '\x1b[[B']);
export const F3_KEYS = headerKeys('F3', ['\x1bOR', '\x1b[13~', '\x1b[[C']);
export const F5_KEYS = headerKeys('F5', ['\x1b[15~', '\x1b[[E']);
export const F4_KEYS = headerKeys('F4', ['\x1bOS', '\x1b[14~', '\x1b[[D']);
/** Shift+F2 según la terminal. */
export const SHIFT_F2_KEYS = headerKeys('Shift+F2', ['\x1b[1;2Q', '\x1b[12;2~', '\x1bO2Q']);
export const SHIFT_F4_KEYS = headerKeys('Shift+F4', ['\x1b[1;2S', '\x1b[14;2~', '\x1bO2S']);
export const CTRL_F2_KEYS = headerKeys('Ctrl+F2', ['\x1b[1;5Q', '\x1b[12;5~', '\x1bO5Q']);
export const CTRL_F4_KEYS = headerKeys('Ctrl+F4', ['\x1b[1;5S', '\x1b[14;5~', '\x1bO5S']);
export const INTERRUPT_KEY = '\x03';
export const ENTER_KEYS = Object.freeze(['\r', '\n']);
/** Cuánto se espera el resto de una secuencia antes de tomarla como un Esc solo. */
export const ESCAPE_TIMEOUT_MS = 50;

// Una tecla completa: F2 de la consola Linux, CSI (`ESC [ 12 ~`), SS3 (`ESC O Q`), Alt+tecla o un carácter.
const COMPLETE_KEY = /^(?:\x1b\[\[[A-E]|\x1b\[[0-9;]*[A-Za-z~]|\x1bO[0-9;]*[A-Za-z]|\x1b[^[O]|[^\x1b])/u;

/**
 * Separa las teclas completas del principio de `input`. Devuelve `{ keys, rest }`: `rest` es el principio de una
 * secuencia que todavía no llegó entera (o vacío).
 */
export function splitKeys(input) {
  const keys = [];
  let rest = input;
  let key;
  while ((key = rest.match(COMPLETE_KEY)?.[0])) {
    keys.push(key);
    rest = rest.slice(key.length);
  }
  return { keys, rest };
}

/** true si la tecla es texto que se puede escribir (no una secuencia ni un control). */
export const isPrintableKey = (key) => key.length >= 1 && !key.startsWith('\x1b') && key >= ' ' && key !== '\x7f';

/**
 * Crea la sesión de teclado. `onInterrupt` corre con Ctrl+C (en modo crudo no llega SIGINT). Los atajos se
 * registran con `addShortcuts(keys, action)` y la pregunta abierta con `setActivePrompt({ onKey })`.
 */
export function createKeyboard({ input = process.stdin, onInterrupt, escapeTimeoutMs = ESCAPE_TIMEOUT_MS } = {}) {
  const shortcuts = new Map();
  let activePrompt = null;
  let interceptKey;
  let pendingInput = '';
  let escapeTimer = null;
  let listening = false;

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

  function flushPendingInput() {
    const rest = pendingInput;
    pendingInput = '';
    if (rest) dispatchKey(rest); // Esc solo, o una secuencia que nunca se completó
  }

  /** Entrega un bloque leído de la terminal. Público para los tests y para quien ya lee stdin por su cuenta. */
  function feed(chunk) {
    clearTimeout(escapeTimer);
    const { keys, rest } = splitKeys(pendingInput + String(chunk));
    pendingInput = rest;
    for (const key of keys) dispatchKey(key);
    if (pendingInput) escapeTimer = setTimeout(flushPendingInput, escapeTimeoutMs);
  }

  return {
    feed,
    get listening() {
      return listening;
    },
    addShortcuts(keys, action) {
      for (const key of keys) shortcuts.set(key, action);
    },
    setInterceptor(handler) { interceptKey = handler; },
    setActivePrompt(prompt) {
      activePrompt = prompt;
    },
    /** Modo crudo una sola vez. Sin TTY no hace nada y devuelve false. */
    start() {
      if (listening) return true;
      if (!input.isTTY) return false;
      input.setRawMode(true);
      input.setEncoding('utf8');
      input.on('data', feed);
      input.resume();
      listening = true;
      return true;
    },
    /** Sale del modo crudo: al terminar o en el corte. */
    stop() {
      clearTimeout(escapeTimer);
      if (!listening) return;
      listening = false;
      input.off('data', feed);
      input.setRawMode(false);
      input.pause();
    },
  };
}
