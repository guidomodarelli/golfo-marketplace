/**
 * Mouse de los prompts: clic para elegir y rueda para mover el foco. Todo cambio va también en `python/cli_prompts/mouse.py`.
 *
 * La terminal informa el clic en coordenadas de la pantalla y la pregunta se dibuja desde donde haya quedado el cursor.
 * Por eso, ante un clic se le pide la posición del cursor, que está siempre en el último renglón de la pregunta.
 *
 * @module mouse
 */
import { isFalsyFlag } from './terminal-env.mjs';

const ENABLE = '\x1b[?1006h\x1b[?1000h';
const DISABLE = '\x1b[?1000l\x1b[?1006l';
const REQUEST_CURSOR_POSITION = '\x1b[6n';
/** Formato SGR: botón, columna, fila y `M` al apretar o `m` al soltar. */
const MOUSE_EVENT = /^\x1b\[<(\d+);(\d+);(\d+)([Mm])$/u;
const CURSOR_POSITION = /^\x1b\[(\d+);\d+R$/u;
const LEFT_BUTTON = 0;
const KEY_BY_WHEEL_BUTTON = new Map([[64, '\x1b[A'], [65, '\x1b[B']]);

/** La rueda equivale a ↑ y ↓: así también recorre la ayuda, el plan y los selectores del encabezado. */
export function wheelKey(sequence) {
  const event = MOUSE_EVENT.exec(sequence);
  return event ? KEY_BY_WHEEL_BUTTON.get(Number(event[1])) ?? null : null;
}

/** En Windows la consola no entrega los eventos por el lector del kit. `PROMPT_MOUSE=0` lo apaga en el resto. */
export const mouseAvailable = (env = process.env, platform = process.platform) => platform !== 'win32' && !isFalsyFlag(env.PROMPT_MOUSE);

/**
 * @param {{ enabled: boolean, write: (text: string) => void }} options
 */
export function createMouse({ enabled, write }) {
  let tracking = false;
  let clicks = [];
  return {
    /** Mientras informa eventos, la terminal no selecciona texto: se prende solo en preguntas con algo para clickear. */
    track(wanted) {
      const next = enabled && wanted;
      if (next === tracking) return;
      tracking = next;
      clicks = [];
      write(tracking ? ENABLE : DISABLE);
    },
    /**
     * Consume los eventos del mouse. Devuelve `null` si es otra tecla, `{}` si no hay nada que hacer todavía y
     * `{ line, column }`, desde 0 y relativos a la pregunta, cuando se sabe dónde cayó el clic.
     * @param {string} sequence
     * @param {number} lineCount Renglones que ocupa la pregunta.
     */
    read(sequence, lineCount) {
      const event = MOUSE_EVENT.exec(sequence);
      if (event) {
        const [, button, column, row, action] = event;
        if (tracking && Number(button) === LEFT_BUTTON && action === 'M') {
          clicks.push({ row: Number(row), column: Number(column) - 1 });
          write(REQUEST_CURSOR_POSITION);
        }
        return {};
      }
      const position = clicks.length ? CURSOR_POSITION.exec(sequence) : null;
      if (!position) return null;
      const { row, column } = clicks.shift();
      const line = lineCount - 1 - (Number(position[1]) - row);
      return line >= 0 && line < lineCount ? { line, column } : {};
    },
  };
}
