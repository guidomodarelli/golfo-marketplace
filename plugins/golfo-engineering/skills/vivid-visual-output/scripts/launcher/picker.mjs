/** Selector temporal del encabezado. El único lector le presta las teclas hasta Enter o Esc. */
import { visibleWidth } from './effects.mjs';
import { Button, createTerminalUI, Legend, Overlay, overlayWidth, Panel, Text } from './terminal-ui.mjs';

/** Dibuja sobre la pregunta con coordenadas absolutas sin alterar el cursor del lector. */
export function modal(menu, columns, rows, headerRows, { chip, muted, accent, visibleWidth, moveTo }) {
  const width = overlayWidth(columns);
  const available = rows - headerRows;
  if (!menu || width < 24 || available < 8) return '';
  const inner = width - 4;
  const lines = menu.lines(inner, Math.max(6, Math.floor(available * 3 / 4) - 2), chip, muted, accent);
  const ui = createTerminalUI({ measure: visibleWidth, key: chip, muted, accent });
  return Overlay(Panel(lines.map(line => Text(line))), { columns, rows: available }).draw(ui, moveTo, headerRows);
}
const NAVIGATION = new Map([
  ['\x1b[A', 'up'], ['\x1bOA', 'up'], ['\x1b[B', 'down'], ['\x1bOB', 'down'],
  ['\x1b[5~', 'pageUp'], ['\x1b[6~', 'pageDown'], ['\x1b[H', 'home'], ['\x1b[F', 'end'],
  ['\x1b', 'escape'], ['\r', 'enter'], ['\n', 'enter'], ['\x7f', 'backspace'], ['\b', 'backspace'],
]);

/** Mantiene cada tecla junto a su acción al repartir la leyenda entre filas. */
export function keyRows(pairs, columns, chip, muted, { margin } = {}) {
  const ui = createTerminalUI({ measure: visibleWidth, key: chip, muted });
  return ui.render(Legend(pairs, { layout: 'row', gap: 1, margin }), Math.max(1, columns));
}

export const HEADER_KEYS = [['Ctrl+E', 'efectos'], ['Ctrl+G', 'paletas']];
const PICKER_KEYS = [['↑/↓', 'mover'], ['Enter', 'elegir'], ['Esc', 'volver']];

/** El filtro y el foco pertenecen al selector, nunca a la pregunta que quedó detrás. */
export function createPicker(title, options, selected) {
  let query = '';
  let matches = options;
  let index = options.indexOf(selected);
  let page = 1;
  return {
    get selected() { return matches[index]; },
    input(sequence) {
      const key = NAVIGATION.get(sequence) ?? sequence;
      if (key === 'escape') return 'cancel';
      if (key === 'enter') return matches.length ? 'confirm' : 'ignore';
      if (key === 'backspace' || /^[a-z0-9_-]$/i.test(key)) {
        query = key === 'backspace' ? query.slice(0, -1) : (query + key.toLowerCase()).slice(0, 32);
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
      const legend = keyRows(PICKER_KEYS, columns - 1, chip, muted, { margin: { top: 1 } });
      page = Math.max(1, Math.min(options.length, available - legend.length - 2));
      const first = Math.max(0, Math.min(index - Math.floor(page / 2), matches.length - page));
      const label = `${title} ${matches.length ? index + 1 : 0}/${matches.length}${query ? ' · ' + query : ''}`;
      const ui = createTerminalUI({ measure: visibleWidth, key: chip, muted, accent });
      const items = matches.slice(first, first + page).map((name, offset) =>
        ui.render(Button(name, { selected: first + offset === index, highlight: accent }), columns)[0]);
      if (!items.length) items.push('Sin resultados');
      while (items.length < page) items.push('');
      return [accent(label.slice(0, columns - 1)), ...items, ...legend];
    },
  };
}
