import { createTerminalUI, Key, Overlay, overlayWidth, Panel, Row, Shortcut, Text } from './terminal-ui.mjs';
import { cellSlice, physicalLines, visibleWidth } from './text.mjs';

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
          for (const summary of state.history) if (summary) print(summary + '\n');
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


export const pageSize = rows => Math.max(1, Math.floor(rows * 3 / 4) - 4);

/** Superpone el detalle centrado y conserva el menú visible en los cuatro márgenes. */
export function panel(background, title, body, offset, columns, rows, painter) {
  const width = overlayWidth(columns);
  const inner = Math.max(1, width - 4);
  const lines = physicalLines(body, inner);
  const size = pageSize(rows);
  const start = Math.min(Math.max(0, offset), Math.max(0, lines.length - size));
  const counter = lines.length > size ? ' ' + (start + 1) + '/' + lines.length : '';
  const heading = cellSlice(title, 0, Math.max(0, inner - counter.length)) + counter;
  const ui = createTerminalUI({ measure: visibleWidth, ...painter });
  let close = Shortcut(['Enter', 'Esc'], 'cerrar');
  if (visibleWidth(ui.render(close, inner)[0]) > inner) close = Row([Key('Enter'), Key('Esc')], { gap: 1 });
  if (counter && inner >= visibleWidth(ui.render(close, inner)[0]) + 8) close = Row([Key('↑/↓'), close], { gap: 3 });
  const dialog = Panel([Text(painter.accent(heading, { bold: true })), ...lines.slice(start, start + size).map(line => Text(line)), close]);
  const height = width >= 5 ? Math.min(rows, Math.max(background.length, ui.render(dialog, width).length + 2)) : rows;
  return { lines: Overlay(dialog, { columns, rows: height }).compose(ui, background, cellSlice), start };
}
