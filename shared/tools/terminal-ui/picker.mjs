/** Selector temporal del encabezado. El único lector le presta las teclas hasta Enter o Esc. */
import { readFileSync } from 'node:fs';
import { CUSTOM_PALETTE } from './header-palette.mjs';
import { visibleWidth } from './effects.mjs';
import { Button, Counter, createTerminalUI, Detail, EmptyState, Inline, Legend, Overlay, overlayWidth, Panel, Text } from './terminal-ui.mjs';
import { menuPage, navigationKey } from './terminal-controls.mjs';
import { editedText } from './terminal-text.mjs';

/** Dibuja sobre la pregunta con coordenadas absolutas sin alterar el cursor del lector. */
export function modal(menu, columns, rows, headerRows, { chip, muted, accent, visibleWidth, moveTo }) {
  const width = overlayWidth(columns);
  const available = rows - headerRows;
  if (!menu || width < 24 || available < 8) return '';
  const ui = createTerminalUI({ measure: visibleWidth, key: chip, muted, accent });
  const view = menu.content(ui, width - 4, Math.max(6, Math.floor(available * 3 / 4) - 2));
  return Overlay(Panel([view]), { columns, rows: available }).draw(ui, moveTo, headerRows);
}
/** Mantiene cada tecla junto a su acción al repartir la leyenda entre filas. */
export function keyRows(pairs, columns, chip, muted, { margin } = {}) {
  const ui = createTerminalUI({ measure: visibleWidth, key: chip, muted });
  return ui.render(Legend(pairs, { layout: 'row', gap: 1, margin }), Math.max(1, columns));
}

export const HEADER_CONTROLS = JSON.parse(readFileSync(new URL('./header-controls.json', import.meta.url), 'utf8'));
export const HEADER_KEYS = HEADER_CONTROLS.actions.map(({ key, title }) => [key, title.toLowerCase()]);
const PICKER_KEYS = [['↑/↓', 'mover'], ['Enter', 'elegir'], ['Esc', 'volver']];

/** El filtro y el foco pertenecen al selector, nunca a la pregunta que quedó detrás. */
export function createPicker(title, options, selected, editor = null) {
  const keys = editor ? [...PICKER_KEYS, ['Tab', 'personalizar']] : PICKER_KEYS;
  let query = '';
  let matches = options;
  let index = options.indexOf(selected);
  let page = 1;
  function content(ui, columns, available) {
    if (editor?.draft != null) return editor.content(columns - 1);
    const position = Counter(matches.length ? index + 1 : 0, matches.length, { tone: 'accent' });
    const label = Inline([Text(title, { tone: 'accent' }), position], { gap: 1 });
    const heading = Detail([label, query ? Text(query, { tone: 'accent' }) : null], { clip: true });
    const view = menuPage(ui, Math.max(1, columns - 1), available, {
      heading, cursor: index, items: matches.map((name, position) =>
        editor?.option(name, position === index, columns - 1) ?? Button(name, { selected: position === index })),
      empty: EmptyState('Sin resultados'), reserve: options.length,
      legend: Legend(keys, { layout: 'row', gap: 1, margin: { top: Number(available >= keys.length + 3) } }),
    });
    page = view.size;
    return view.content;
  }
  return {
    content,
    get selected() { return editor?.draft != null ? CUSTOM_PALETTE : matches[index]; },
    get colors() { return editor?.colorsInDraft ?? editor?.custom; },
    input(sequence) {
      const action = editor?.input(sequence, matches[index]);
      if (action) return action;
      const key = navigationKey(sequence);
      if (key === 'escape') return 'cancel';
      if (key === 'enter') return matches.length ? 'confirm' : 'ignore';
      const erases = ['backspace', 'deleteWord', 'clearLine'].includes(key);
      if (erases || /^[a-z0-9_-]$/i.test(key)) {
        query = erases ? editedText(query, key) : (query + key.toLowerCase()).slice(0, 32);
        matches = options.filter((name) => name.toLowerCase().includes(query));
        index = 0;
      } else if (matches.length) {
        if (key === 'home') index = 0;
        else if (key === 'end') index = matches.length - 1;
        else if (key === 'pageUp') index = Math.max(0, index - page);
        else if (key === 'pageDown') index = Math.min(matches.length - 1, index + page);
        else if (key === 'up' || key === 'down') index = (index + matches.length + (key === 'up' ? -1 : 1)) % matches.length;
        else return 'ignore';
      }
      return 'preview';
    },
    lines(columns, available, chip, muted, accent) {
      const ui = createTerminalUI({ measure: visibleWidth, key: chip, muted, accent });
      return ui.render(content(ui, columns, available), columns);
    },
  };
}
