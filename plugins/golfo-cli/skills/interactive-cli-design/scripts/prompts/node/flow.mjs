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

const PANEL_COLUMNS = 56;

export const pageSize = rows => Math.max(1, Math.floor(rows * 3 / 4) - 4);

/** Superpone el detalle centrado y conserva el menú visible en los cuatro márgenes. */
export function panel(background, title, body, offset, columns, rows, painter) {
  const width = Math.min(PANEL_COLUMNS, columns - 4, Math.max(24, Math.floor(columns * 2 / 3)));
  const inner = Math.max(1, width - 4);
  const lines = physicalLines(body, inner);
  const size = pageSize(rows);
  const start = Math.min(Math.max(0, offset), Math.max(0, lines.length - size));
  const side = painter.accent('│');
  const row = text => side + ' ' + text + ' '.repeat(Math.max(1, inner - visibleWidth(text) + 1)) + side;
  const border = '─'.repeat(inner + 2);
  const counter = lines.length > size ? ' ' + (start + 1) + '/' + lines.length : '';
  const heading = cellSlice(title, 0, Math.max(0, inner - counter.length)) + counter;
  const keys = painter.key('Enter') + ' ' + painter.key('Esc');
  let close = keys + ' ' + painter.muted('cerrar');
  if (inner < visibleWidth(close)) close = keys;
  if (counter && inner >= visibleWidth(close) + 8) close = painter.key('↑/↓') + '   ' + close;
  const box = [painter.accent('╭' + border + '╮'), row(painter.accent(heading, { bold: true })),
    ...lines.slice(start, start + size).map(row), row(close),
    painter.accent('╰' + border + '╯')];
  const left = Math.max(0, Math.floor((columns - width) / 2));
  const height = Math.max(background.length, box.length + 2);
  const frame = background.concat(Array(height - background.length).fill(''));
  const top = Math.floor((height - box.length) / 2);
  box.forEach((line, index) => {
    const before = cellSlice(frame[top + index], 0, Math.max(0, left - 1));
    const after = cellSlice(frame[top + index], left + width + 1, columns - 1);
    frame[top + index] = painter.muted(before) + ' '.repeat(left - visibleWidth(before)) + line + (after ? ' ' + painter.muted(after) : '');
  });
  return { lines: frame, start };
}
