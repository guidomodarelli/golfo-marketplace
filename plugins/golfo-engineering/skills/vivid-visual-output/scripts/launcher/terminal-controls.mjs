/** Controles compuestos. El llamador conserva el foco, el filtro, las marcas y el desplazamiento. */
import { cellSlice, physicalLines, stripAnsi } from './terminal-text.mjs';
import { Button, Columns, Command, Counter, Detail, Feedback, Field, Fit, Inline, Key, KeyGroup, Layout, Legend, Lines,
  Option, Overlay, overlayWidth, Panel, Paragraph, Question, Row, Search, Shortcut, Stack, Text, Wrap } from './terminal-ui.mjs';

const NAVIGATION = new Map([
  ['\x1b[A', 'up'], ['\x1bOA', 'up'], ['\x1b[B', 'down'], ['\x1bOB', 'down'],
  ['\x1b[C', 'right'], ['\x1bOC', 'right'], ['\x1b[D', 'left'], ['\x1bOD', 'left'],
  ['\x1b[5~', 'pageUp'], ['\x1b[6~', 'pageDown'], ['\x1b[H', 'home'], ['\x1b[F', 'end'],
  ['\x1b', 'escape'], ['\r', 'enter'], ['\n', 'enter'], ['\x7f', 'backspace'], ['\b', 'backspace'],
]);

/** Lo que ocupa `❯ ` delante del ícono de un botón. */
const BUTTON_POINTER_COLUMNS = 2;

/** Accept normalized keys from prompts and raw terminal sequences from the launcher. */
export const navigationKey = sequence => NAVIGATION.get(sequence) ?? sequence;

/**
 * El nombre y el valor de la opción conservan sus roles en la tabla y en los ejemplos.
 * @param {string} name
 * @param {object} [props]
 * @returns {object}
 */
export function Flag(name, { short, argument, tone = 'accent', argumentTone = 'muted', gap = 1, ...props } = {}) {
  const prefix = short ? '-' + short + ', ' : '';
  const value = argument ? Text('<' + argument + '>', { tone: argumentTone }) : null;
  return Inline([Text(prefix + '--' + name, { tone }), value], { gap, ...props });
}

/** Una opción y su explicación en dos columnas o apiladas. */
export function HelpOption(label, description, { at, ...props } = {}) {
  const name = label?.kind ? label : Text(label, { tone: 'strong' });
  const detail = Paragraph(description);
  return at == null ? Stack([name, detail], props) : Columns(name, detail, { at, ...props });
}

export function HelpOptions(options, { gap = 2, stackAt = 40, descriptionMinimum = 24, ...props } = {}) {
  return Layout((ui, columns) => {
    const labels = options.map(([label]) => label?.kind ? ui.text(label, columns) : label);
    const minimum = labels.reduce((width, label) => Math.max(width, ui.measure(label)), 0) + gap;
    const at = columns > Math.max(minimum, stackAt) && columns - minimum >= descriptionMinimum ? minimum : null;
    return Stack(options.map(([label, description]) => HelpOption(label, description, { at })), { gap: at == null ? 1 : 0 });
  }, props);
}

/** El llamador elige el contexto del bloque y la sangría de la lista. */
export function Help(command, options, { intro, footer, indent = 0, ...props } = {}) {
  return Stack([Paragraph('Uso: ' + command), intro, HelpOptions(options, { margin: { left: indent } }), footer], props);
}

export function IconLabel(icon, label, { iconWidth = 0, gap = 1, ...props } = {}) {
  return Inline([icon ? Text(icon, { minimum: iconWidth }) : null, Text(label)], { gap, ...props });
}

/**
 * Mantiene el icono fuera del comando copiable. El consumidor cita los argumentos para su shell.
 * @param {string[]} parts
 * @param {object} [props]
 * @returns {object}
 */
export function EquivalentCommand(parts, {
  title = 'Para repetirlo sin preguntas:', nerdFont = false, indent = 0, multiline = false, ...props
} = {}) {
  const heading = IconLabel(nerdFont ? '\uf120' : '$', title);
  const command = Command(parts, { multiline, margin: { left: indent } });
  return Stack([heading, command], props);
}

export function InputLabel(message, { placeholder, defaultValue, ...props } = {}) {
  const hints = [placeholder ? '(' + placeholder + ')' : '', defaultValue != null ? '[' + defaultValue + ']' : ''];
  return Text([message, ...hints].filter(Boolean).join(' ') + ': ', props);
}

export const CommandPrompt = (commands, prompt, props) => Text([...commands, prompt].join(' · '), props);
export const Confirmation = (defaultYes, props) => Text(defaultYes ? '[S/n]' : '[s/N]', props);

export function ConfirmButtons(focused, { yes = 'sí', no = 'no', gap = 3, ...props } = {}) {
  return Row([Button('✅ ' + yes, { selected: focused }), Button('❌ ' + no, { selected: !focused })], { gap, ...props });
}

/**
 * Qué botón hay en una celda: `true` para sí, `false` para no y `null` fuera de los dos. `buttons` es el mismo
 * `ConfirmButtons` que se dibujó, y `line` y `column` son relativos a su primer renglón.
 */
export function confirmButtonAt(ui, columns, buttons, line, column) {
  const row = stripAnsi(ui.render(buttons, columns)[line] ?? '').trimEnd();
  if (column < 0 || column >= ui.measure(row)) return null;
  const noIcon = row.indexOf('❌');
  if (noIcon < 0) return true;
  return row.includes('✅') && column < ui.measure(row.slice(0, noIcon)) - BUTTON_POINTER_COLUMNS;
}

/** Enter confirma el botón enfocado y comparte su descripción con la tecla directa. */
export function ConfirmLegend(focused, { yes = 'sí', no = 'no', extra = [], ...props } = {}) {
  return Legend([Shortcut(focused ? ['s', 'Enter'] : 's', yes),
    Shortcut(focused ? 'n' : ['n', 'Enter'], no), ...extra], props);
}

export function Prompt(heading, body, footer, { error, ...props } = {}) {
  return Stack([heading, body, error, footer], props);
}

export function TextPrompt(message, value, footer, { painter, placeholder, masked, problem, hint, indent = 0, ...props } = {}) {
  return Prompt(Question(message, painter), Field(value, painter, { placeholder, masked, margin: { left: indent } }),
    Stack([hint ? Text(hint, { tone: 'muted' }) : null, footer], { margin: { top: 1 } }),
    { error: problem ? Feedback(problem, painter, { margin: { left: indent } }) : null, ...props });
}

/** Título que separa opciones sin ser una de ellas. Va en la columna 0 para distinguirlo de una fila elegible. */
export function GroupTitle(title, { tone = 'muted', ...props } = {}) {
  return Text('── ' + title, { tone, clip: true, ...props });
}

/** La numeración sigue al cambiar de grupo y el ancho de las etiquetas se mide en celdas. */
export function NumberedList(items, { indent = 0, ...props } = {}) {
  return Layout(ui => {
    const width = items.reduce((maximum, item) => Math.max(maximum, ui.measure(item.label)), 0);
    const digits = String(items.length).length;
    return Stack(items.flatMap(({ label, description, mark, before, group }, index) => [group ? GroupTitle(group, { margin: { top: Number(index > 0) } }) : null, Inline([
      Text(String(index + 1).padStart(digits) + ')'), Text(label, { minimum: description ? width : 0 }),
      description ? Text(description, { margin: { left: 1 } }) : null, mark ? Text(mark) : null,
    ], { gap: 1, margin: { top: before ?? 0, left: indent } })]));
  }, props);
}

/** La etiqueta de cada opción se alinea con la más ancha de la lista. */
export function Options(items, cursor, { highlight = true, ...props } = {}) {
  return Layout(ui => {
    const width = items.reduce((maximum, item) => Math.max(maximum, ui.measure(item.label)), 0);
    return Stack(items.map(({ label, description, checked }, index) => Option(label, {
      focused: index === cursor, checked, description, labelWidth: description ? width : 0, highlight,
    })));
  }, props);
}

export function Filter(query, { gap = 1, ...props } = {}) {
  return Inline([Text('›', { tone: 'muted' }), Text(query, { tone: 'strong' })], { gap, ...props });
}

export function ListHeading(message, { painter, marked, query, ...props } = {}) {
  const title = Detail([Question(message, painter), marked != null ? Counter(marked) : null]);
  return Wrap(Inline([title, query ? Filter(query) : null], { gap: 1 }), props);
}

export function More(count, { above = false, tone = 'muted', ...props } = {}) {
  return Text((above ? '↑ ' : '↓ ') + count + ' más', { tone, ...props });
}

export function Pagination(position, total, props) {
  return Inline([Counter(position, total), Text(' ·', { tone: 'muted' }), Key('PgUp/PgDn')], props);
}

/** Solo las últimas respuestas vigentes que caben por encima del bloque activo. */
export function History(answers, live, rows, props) {
  return Layout((ui, columns) => {
    const active = ui.render(live, columns);
    const room = Math.max(0, rows - active.length);
    const previous = ui.render(Wrap(Lines(answers.filter(Boolean))), columns);
    return Stack([room ? Lines(previous.slice(-room)) : null, Lines(active)]);
  }, props);
}
/**
 * Las posiciones que se dibujan: `size` filas con el resaltado en el medio, pegadas al principio o al final en
 * los bordes. `hiddenAbove` y `hiddenBelow` son los números de `↑ N más` y `↓ N más`.
 * @param {number} cursor
 * @param {number} total
 * @param {number} size
 * @returns {{ start: number, end: number, hiddenAbove: number, hiddenBelow: number }}
 */
export function visibleWindow(cursor, total, size) {
  const windowRows = Math.max(0, Math.min(size, total));
  const start = Math.max(0, Math.min(cursor - Math.floor(windowRows / 2), total - windowRows));
  const end = start + windowRows;
  return { start, end, hiddenAbove: start, hiddenBelow: total - end };
}

/** Centra por filas físicas. Los indicadores solo ocupan lugar si hay desborde. */
export function physicalWindow(heights, cursor, capacity) {
  if (heights.reduce((sum, height) => sum + height, 0) <= capacity) {
    return visibleWindow(cursor, heights.length, heights.length);
  }
  let start = cursor;
  let end = cursor + 1;
  let remaining = capacity - 2 - heights[cursor];
  while (remaining > 0) {
    if (start && heights[start - 1] <= remaining) remaining -= heights[--start];
    else if (end >= heights.length || heights[end] > remaining) break;
    if (end < heights.length && heights[end] <= remaining) remaining -= heights[end++];
  }
  return { start, end, hiddenAbove: start, hiddenBelow: heights.length - end };
}

/**
 * Mide el espacio con los propios controles, tanto al abrir como al redibujar. `groups` son pares de posición y título:
 * si no entran junto con la lista completa, se muestra la lista sin títulos. `commands` son opciones fijas debajo de la
 * lista: `cursor` y `targets` las cuentan después de `items`.
 * @returns {{content: object, size: number, fits: boolean}} Las teclas avanzan por opciones que entraron completas.
 */
export function selectionPage(ui, width, rows, { heading, items, cursor, legend, navigation, error, empty,
  minimum = 3, indent = 0, groups = [], commands = [] }) {
  const columns = Math.max(width, indent + 1);
  let title = ui.render(heading, columns);
  const fixed = commands.map(item => ui.render(Wrap(item), columns));
  const bottom = ui.render(Stack([fixed.length ? Stack(fixed.map(block => Lines(block)), { margin: { top: 1 } }) : null,
    navigation, error, legend]), columns);
  const blocks = items.map((item, index) =>
    ui.render(Wrap(item, { continuation: index === cursor ? 'strong' : 'plain' }), columns));
  const capacity = rows - title.length - bottom.length;
  const focus = Math.max(0, Math.min(cursor, blocks.length - 1));
  const heights = blocks.map(block => block.length);
  const titles = new Map(groups.map(([position, title]) =>
    [position, ui.render(GroupTitle(title, { margin: { top: Number(position > 0) } }), columns)]));
  const rowsWithTitles = [...heights, ...[...titles.values()].map(title => title.length)].reduce((sum, height) => sum + height, 0);
  if (rowsWithTitles > capacity) titles.clear();
  const visible = physicalWindow(heights, focus, Math.max(1, capacity));
  const size = Math.max(1, visible.end - visible.start);
  if (items.length > size && title.length === 1 && cursor < items.length) {
    const full = Detail([Lines(title), Pagination(cursor + 1, items.length)]);
    const compact = Detail([Lines(title), Counter(cursor + 1, items.length)]);
    title = ui.render(Fit([full, compact, Lines(title)]), columns);
  }
  const above = visible.hiddenAbove ? ui.render(More(visible.hiddenAbove, { above: true, margin: { left: indent } }), columns) : [];
  const body = blocks.slice(visible.start, visible.end).map((block, index) => ({ block, title: titles.get(index) ?? [] }));
  const placeholder = blocks.length || !empty ? [] : ui.render(empty, columns);
  const below = visible.hiddenBelow ? ui.render(More(visible.hiddenBelow, { margin: { left: indent } }), columns) : [];
  // Qué opción ocupa cada renglón, para el mouse. Las fijas van después de un renglón vacío.
  const targets = [...title, ...placeholder, ...above].map(() => null).concat(
    body.flatMap(({ block, title: group }, index) => [...group.map(() => null), ...block.map(() => visible.start + index)]),
    below.map(() => null), fixed.length ? [null] : [], fixed.flatMap((block, index) => block.map(() => items.length + index)));
  const content = Stack([Lines(title), Lines(placeholder), Lines(above),
    ...body.flatMap(({ block, title: group }) => [Lines(group), Lines(block)]),
    Lines(below), Lines(bottom)]);
  const required = heights.reduce((maximum, height) => Math.max(maximum, height), Math.min(minimum, items.length));
  return { content, size, targets, fits: capacity - 2 >= required };
}

/** Ventana centrada de filas simples. La reserva evita que un panel salte al filtrar. */
export function menuPage(ui, columns, rows, { heading, items, cursor, legend, empty, reserve = 0 }) {
  const header = ui.render(heading, columns);
  const footer = ui.render(legend, columns);
  const size = Math.max(1, Math.min(Math.max(reserve, items.length), rows - header.length - footer.length));
  const window = visibleWindow(cursor, items.length, size);
  const body = items.length ? items.slice(window.start, window.end) : [empty];
  const content = Stack([Lines(header), Stack(body, { margin: { bottom: reserve ? size - body.length : 0 } }), Lines(footer)]);
  return { content, size, fits: header.length + footer.length + 1 <= rows };
}

/** En paneles angostos prioriza las teclas enteras sobre la descripción. */
export function CloseLegend({ paged = false, keys = ['Enter', 'Esc'], action = 'cerrar', ...props } = {}) {
  const close = Legend([Shortcut(keys, action)]);
  const choices = paged ? [Inline([Key('↑/↓'), close], { gap: 3 })] : [];
  return Fit([...choices, close, KeyGroup(keys, { wrap: true })], props);
}

/** Dos bordes, título, espacio antes de la leyenda y una fila de atajos. */
export const pageSize = rows => Math.max(1, Math.floor(rows * 3 / 4) - 5);

/** Compone el panel y devuelve el primer renglón visible para la próxima pulsación. */
export function detailPanel(ui, background, { title, body, offset, columns, rows, footerGap = 1 }) {
  const width = overlayWidth(columns);
  const inner = Math.max(1, width - 4);
  const lines = physicalLines(body, inner);
  let size = Math.min(pageSize(rows), Math.max(1, rows - 4 - footerGap));
  const footer = CloseLegend({ paged: lines.length > size, margin: { top: footerGap } });
  size = Math.min(size, Math.max(1, rows - 3 - ui.render(footer, inner).length));
  const start = Math.min(Math.max(0, offset), Math.max(0, lines.length - size));
  const counter = lines.length > size ? Counter(start + 1, lines.length) : null;
  const available = inner - (counter ? ui.measure(ui.render(counter, inner)[0]) + 1 : 0);
  const heading = Inline([Text(cellSlice(title, 0, Math.max(0, available)), { tone: 'strong' }), counter], { gap: 1 });
  const dialog = Panel([heading, Lines(lines.slice(start, start + size)), footer]);
  const height = width >= 5 ? Math.min(rows, Math.max(background.length, ui.render(dialog, width).length + 2)) : rows;
  return { lines: Overlay(dialog, { columns, rows: height }).compose(ui, background), start };
}

/** Una validación junto al campo se sustituye por los atajos al volver a editar. */
export function PromptFooter(actions, { problem, gap = 0, ...props } = {}) {
  return Stack([problem ? Feedback(problem) : Legend(actions, { layout: 'row', gap })], props);
}

export function InlineQuestion(message, value, footer, { placeholder, ...props } = {}) {
  const field = Field(value, null, { pointer: false, placeholder, valueTone: 'plain' });
  return Prompt(Inline([Question(message), field], { gap: 1 }), null, footer, props);
}

/** La lista conserva su límite visual aunque el filtro reduzca los resultados. */
export function FilterSelect(message, items, cursor, footer, { query, total, limit, placeholder, empty, ...props }) {
  const first = Math.max(0, Math.min(cursor - limit + 1, items.length - limit));
  const count = Counter(items.length, total, { separator: ' de ', margin: { left: 1 } });
  const title = Inline([Question(message), Search(query, { placeholder }), count], { gap: 1 });
  const options = items.length ? Options(items.slice(first, first + limit), cursor - first) : empty;
  return Prompt(title, options, footer, props);
}

export function Checklist(message, items, cursor, footer, props) {
  const count = Counter(items.filter(item => item.checked).length, items.length, { separator: ' de ' });
  return Prompt(Inline([Question(message), count], { gap: 1 }), Options(items, cursor, { highlight: false }), footer, props);
}
