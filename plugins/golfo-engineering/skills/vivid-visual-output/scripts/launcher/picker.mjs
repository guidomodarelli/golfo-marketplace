/** Selector temporal del encabezado. El único lector le presta las teclas hasta Enter o Esc. */
const PAGE_SIZE = 8;
const MODAL_WIDTH = 56;

/** Dibuja sobre la pregunta con coordenadas absolutas sin alterar el cursor del lector. */
export function modal(menu, columns, rows, headerRows, { chip, muted, accent, visibleWidth, moveTo }) {
  const width = Math.min(MODAL_WIDTH, columns - 2);
  const available = rows - headerRows;
  if (!menu || width < 24 || available < 8) return '';
  const inner = width - 4;
  const lines = menu.lines(inner, available - 2, chip, muted, accent);
  const border = '─'.repeat(width - 2);
  const side = accent('│');
  const box = [accent(`╭${border}╮`), ...lines.map((line) =>
    `${side} ${line}${' '.repeat(Math.max(0, inner - visibleWidth(line)))} ${side}`), accent(`╰${border}╯`)];
  const top = headerRows + 1 + Math.floor((available - box.length) / 2);
  const left = 1 + Math.floor((columns - width) / 2);
  return box.map((line, offset) => moveTo(top + offset, left) + line).join('');
}
const NAVIGATION = new Map([
  ['\x1b[A', 'up'], ['\x1bOA', 'up'], ['\x1b[B', 'down'], ['\x1bOB', 'down'],
  ['\x1b[5~', 'pageUp'], ['\x1b[6~', 'pageDown'], ['\x1b[H', 'home'], ['\x1b[F', 'end'],
  ['\x1b', 'escape'], ['\r', 'enter'], ['\n', 'enter'], ['\x7f', 'backspace'], ['\b', 'backspace'],
]);

/** Mantiene cada tecla junto a su acción al repartir la leyenda entre filas. */
export function keyRows(pairs, columns, chip, muted) {
  const rows = [];
  let width = 0;
  for (const [key, action] of pairs) {
    const length = key.length + action.length + 3;
    if (!width || width + length + 1 > columns) {
      rows.push('');
      width = 0;
    }
    rows[rows.length - 1] += `${width ? ' ' : ''}${chip(key)} ${muted(action)}`;
    width += length + (width ? 1 : 0);
  }
  return rows;
}

export const HEADER_KEYS = [['Shift+F2', 'anterior'], ['Ctrl+F2', 'efectos'], ['Shift+F4', 'anterior'], ['Ctrl+F4', 'paletas']];
const PICKER_KEYS = [['↑/↓', 'mover'], ['escribí', 'filtrar'], ['Enter', 'elegir'], ['Esc', 'volver']];

/** El filtro y el foco pertenecen al selector, nunca a la pregunta que quedó detrás. */
export function createPicker(title, options, selected) {
  let query = '';
  let matches = options;
  let index = options.indexOf(selected);
  let page = PAGE_SIZE;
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
      const legend = keyRows(PICKER_KEYS, columns - 1, chip, muted);
      page = Math.max(1, Math.min(PAGE_SIZE, available - legend.length - 3));
      const first = Math.max(0, Math.min(index - Math.floor(page / 2), matches.length - page));
      const label = `${title} ${matches.length ? index + 1 : 0}/${matches.length}${query ? ' · ' + query : ''}`;
      const items = matches.slice(first, first + page).map((name, offset) => first + offset === index ? accent(`❯ ${name}`) : `  ${name}`);
      if (!items.length) items.push('Sin resultados');
      while (items.length < page) items.push('');
      return [accent(label.slice(0, columns - 1)), ...items, '', ...legend];
    },
  };
}
