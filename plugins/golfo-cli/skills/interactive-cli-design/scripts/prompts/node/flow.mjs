import { detailPanel } from './terminal-controls.mjs';
import { promptUI } from './terminal-ui.mjs';
export { pageSize } from './terminal-controls.mjs';

export const navigation = new Map([
  ['ctrl+k', { value: ':atras', label: 'Volver atrás', icon: '↩️' }],
  ['ctrl+l', { value: ':menu', label: 'Volver al menú principal', icon: '🏠' }],
]);

export class Navigate extends Error {}

/** El llamador ejecuta después de capturar. undefined termina la captura. */
export async function capture(state, nextStep, print) {
  const answers = [];
  state.history = [];
  try {
    for (;;) {
      state.navigable = answers.length > 0;
      state.pendingSummary = '';
      try {
        const answer = await nextStep([...answers]);
        if (answer === undefined) {
          const summaries = state.history.filter(Boolean).join('\n');
          if (summaries) print(summaries + '\n');
          return answers;
        }
        answers.push(answer);
        state.history.push(state.pendingSummary);
      } catch (error) {
        if (!(error instanceof Navigate)) throw error;
        answers.splice(error.message === ':menu' ? 0 : -1);
        state.history.length = answers.length;
      }
    }
  } finally {
    state.navigable = false;
    state.history = null;
    state.pendingSummary = '';
  }
}


/** Conserva la API del flujo. El panel recibe el espacio de su leyenda en este uso. */
export function panel(background, title, body, offset, columns, rows, painter) {
  return detailPanel(promptUI(painter), background, { title, body, offset, columns, rows, footerGap: 1 });
}
