/**
 * Una sola sesión de teclado en modo crudo para toda la corrida. Se entra una vez y se sale una vez: en Windows
 * (Node 24, ConPTY), apagar el modo crudo, leer con `readline` y volver a prenderlo deja a stdin sin entregar
 * teclas, aunque `isRaw` diga `true`. Por eso ninguna pregunta usa `readline`: todas reciben teclas de acá.
 *
 * @module keyboard
 */
import { createKeyDecoder } from './keys.mjs';

/**
 * @param {{ input?: NodeJS.ReadStream, onKey: (key: import('./keys.mjs').Key) => void, onEnd?: () => void, escapeTimeoutMs?: number }} options
 * @returns {{ start: () => void, stop: () => void, readonly active: boolean }}
 */
export function createKeyboard({ input = process.stdin, onKey, onEnd = () => {}, escapeTimeoutMs = 30 }) {
  const decoder = createKeyDecoder(onKey, { escapeTimeoutMs });
  let active = false;
  const onData = (chunk) => decoder.push(String(chunk));
  return {
    get active() {
      return active;
    },
    start() {
      if (active) return;
      active = true;
      // En crudo Ctrl+C llega como tecla y no descarta los bytes finales del cuadro.
      input.setRawMode(true);
      input.setEncoding('utf8');
      input.on('data', onData);
      input.on('end', onEnd);
      input.resume();
    },
    stop() {
      if (!active) return;
      active = false;
      decoder.dispose();
      input.off('data', onData);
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
