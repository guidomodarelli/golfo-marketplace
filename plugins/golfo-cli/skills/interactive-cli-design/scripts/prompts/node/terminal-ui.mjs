import { cellSlice, highlightCharacters, highlightedLines, normalizeLineBreaks, truncateToWidth, visibleWidth, wordLines } from './terminal-text.mjs';

export const plainKey = label => '[' + label + ']';

/** Vistas declarativas sin estado de terminal. El tema y la medición se inyectan en createTerminalUI. */
export const Text = (content, props = {}) => ({ kind: 'text', content, props });
/** Filas de una animación o de un bloque ya medido. */
export const Lines = (content, props = {}) => ({ kind: 'lines', content, props });
/** Elige los hijos con el tema y el ancho interior de esta instancia. */
export const Layout = (compose, props = {}) => ({ kind: 'layout', content: compose, props });
export const Columns = (left, right, props) => ({ kind: 'columns', content: [left, right], props });
/** Primera variante que entra completa. La última es el respaldo. */
export const Fit = (variants, props = {}) => ({ kind: 'fit', content: variants, props });
export const Wrap = (child, props = {}) => ({ kind: 'wrap', content: child, props });
/** Ajusta entre palabras sin cortar un nombre de opción o una ruta larga. */
export function Paragraph(value, { tone = 'plain', ...props } = {}) {
  return Layout((ui, columns) => {
    const lines = normalizeLineBreaks(value).split('\n').flatMap(sentence => wordLines(sentence, columns, { measure: ui.measure }));
    return Stack(lines.map(line => Text(line, { tone })));
  }, props);
}

export const Key = (content, props = {}) => ({ kind: 'key', content, props });
/**
 * Teclas alternativas de una acción. Un acorde como Ctrl+K es una sola etiqueta.
 * @param {string|string[]} keys
 * @param {object} [props]
 * @returns {object} Grupo que conserva el estilo de cada tecla.
 */
export function KeyGroup(keys, props = {}) {
  const labels = Array.isArray(keys) ? keys : [keys];
  return { kind: 'keys', content: labels.map(label => Key(label)), props };
}

/** Una o varias teclas alternativas y su acción. */
export function Shortcut(keys, action, props = {}) {
  return { kind: 'shortcut', content: [KeyGroup(keys), typeof action === 'string' ? Text(action, { tone: 'muted' }) : action], props };
}
/** Admite atajos ya construidos o pares [teclas, descripción]. */
export const Legend = (actions, props = {}) => ({
  kind: 'legend', content: actions.map(entry => Array.isArray(entry) ? Shortcut(...entry) : entry), props,
});
export const Stack = (content, props = {}) => ({ kind: 'stack', content, props });
export const Row = (content, props = {}) => ({ kind: 'row', content, props });
export const Panel = (content, props = {}) => ({ kind: 'panel', content, props });

/** Política de los paneles flotantes. No se aplica a los paneles integrados. */
export function overlayWidth(columns, { maximum = 56, minimum = 24, inset = 2 } = {}) {
  return Math.max(0, Math.min(maximum, columns - inset * 2, Math.max(minimum, Math.floor(columns * 2 / 3))));
}

function size(value) {
  if (!Number.isSafeInteger(value) || value < 0) throw new RangeError('El espacio debe ser un entero no negativo');
  return value;
}

function margins({ margin }) {
  return ['top', 'right', 'bottom', 'left'].map(side => size(margin?.[side] ?? 0));
}

function mergeTheme(base, override) {
  return { ...base, ...override, tones: { ...base.tones, ...override.tones },
    renderers: { ...base.renderers, ...override.renderers } };
}

/**
 * El tema se comparte. Los márgenes de una instancia se consumen antes de renderizar los hijos.
 * @param {{measure?: Function, key?: Function, muted?: Function, accent?: Function, tones?: Record<string, Function>, renderers?: Record<string, Function>, truncate?: Function}} [theme]
 * @returns {{render: (component: object, columns: number) => string[], text: (component: object, columns?: number) => string, measure: Function, key: Function, muted: Function, accent: Function, strong: Function, withTheme: Function, withDefaults: Function}}
 */
export function createTerminalUI(theme = {}) {
  return renderer(theme, {});
}

function renderer(theme, overrides) {
  const { measure = visibleWidth, key = plainKey, muted = String, accent = String,
    tones = {}, renderers = {}, truncate = truncateToWidth } = theme;
  const palette = { strong: accent, ...tones, muted, accent, plain: String };
  const tone = name => typeof name === 'function' ? name : palette[name ?? 'plain'] ?? String;
  const text = (component, columns = 80) => render(component, columns).join('\n');
  // Solo las propiedades declaradas en el árbol sobreviven al cambio de paleta de base.
  const withTheme = props => renderer(mergeTheme(theme, props), mergeTheme(overrides, props));
  const withDefaults = defaults => defaults.withTheme(overrides);
  const ui = { render, text, measure, muted, accent, key, strong: palette.strong, withTheme, withDefaults };
  function render(component, columns) {
    if (component == null) return [];
    const override = component.props.theme;
    if (override) {
      const local = withTheme(override);
      const { theme: _theme, ...props } = component.props;
      return local.render({ ...component, props }, columns);
    }
    const [top, right, bottom, left] = margins(component.props);
    const available = size(columns) - left - right;
    if (available < 1) throw new RangeError('El margen no deja columnas disponibles');
    const block = draw(component, available);
    const lines = component.props.clip ? block.map(line => truncate(line, available)) : block;
    const output = component.props.trim ? lines.map(line => line.replace(/ +$/, '')) : lines;
    return [...Array(top).fill(''), ...output.map(line => ' '.repeat(left) + line + ' '.repeat(right)), ...Array(bottom).fill('')];
  }

  function shortcut([keys, action], columns) {
    const label = render(action, columns)[0];
    const available = Math.max(1, columns - measure(label) - 1);
    return [render(keys, available)[0], label];
  }

  function draw({ kind, content, props }, columns) {
    const gap = size(props.gap ?? 0);
    if (Object.hasOwn(renderers, kind)) return renderers[kind](ui, columns, content, props);
    if (kind === 'lines') return [...content];
    if (kind === 'layout') return render(content(ui, columns), columns);
    if (kind === 'fit') {
      let block = [];
      for (const variant of content) {
        block = render(variant, columns);
        if (block.every(line => measure(line) <= columns)) break;
      }
      return block;
    }
    if (kind === 'wrap') {
      return render(content, columns).flatMap(line => measure(line) <= columns
        ? [line] : highlightedLines(line, columns).map(part => tone(props.continuation)(part)));
    }
    if (kind === 'columns') {
      const at = size(props.at);
      const left = render(content[0], Math.max(1, at));
      const right = render(content[1], Math.max(1, columns - at));
      return Array.from({ length: Math.max(left.length, right.length) }, (_, index) => {
        const line = left[index] ?? '';
        return index < right.length ? line + ' '.repeat(Math.max(0, at - measure(line))) + right[index] : line;
      });
    }
    if (kind === 'key') return [key(content)];
    if (kind === 'keys') {
      const keys = content.map(child => render(child, columns)[0]);
      if (keys.length < 2) return [keys[0] ?? ''];
      const slash = muted('/');
      const spaced = keys.join(' ' + slash + ' ');
      if (measure(spaced) <= columns) return [spaced];
      const compact = keys.join(slash);
      if (!props.wrap || measure(compact) <= columns) return [compact];
      const parts = keys.flatMap((label, index) => index ? [Text(slash), Text(label)] : [Text(label)]);
      return render(Row(parts), columns);
    }
    if (kind === 'text') {
      const paint = tone(props.tone);
      const minimum = size(props.minimum ?? 0);
      return normalizeLineBreaks(content).split('\n').map(line =>
        paint(minimum ? line + ' '.repeat(Math.max(0, minimum - measure(line))) : line));
    }
    if (kind === 'shortcut') return [shortcut(content, columns).join(' ')];
    if (kind === 'legend') {
      if (content.some(child => child.kind !== 'shortcut')) throw new TypeError('Legend requiere atajos');
      if (props.layout === 'row' || Object.hasOwn(renderers, 'shortcut') ||
          content.some(child => child.props.theme || margins(child.props).some(Boolean))) {
        return render(Row(content, { gap }), columns);
      }
      const entries = content.map(child => shortcut(child.content, columns));
      return legend(entries, columns, gap, measure);
    }
    const lines = [];
    if (kind === 'row') {
      let inline = false;
      for (const child of content) {
        if (child == null) continue;
        let available = columns;
        if (props.wrap === false && child.props.margin) {
          const [, right, , left] = margins(child.props);
          available = Math.max(columns, 1 + left + right);
        }
        const block = render(child, available);
        if (!block.length) continue;
        if (inline && block.length === 1 && (props.wrap === false || measure(lines.at(-1)) + gap + measure(block[0]) <= columns)) {
          lines[lines.length - 1] += ' '.repeat(gap) + block[0];
        } else lines.push(...block);
        inline = block.length === 1;
      }
      return lines;
    }
    if (!['panel', 'stack'].includes(kind)) throw new TypeError('Componente desconocido: ' + kind);
    const inner = kind === 'panel' ? columns - 4 : columns;
    if (inner < 1) throw new RangeError('El panel necesita al menos cinco columnas');
    for (const child of content) {
      const block = render(child, inner);
      if (lines.length && block.length) lines.push(...Array(gap).fill(''));
      lines.push(...block);
    }
    if (kind === 'stack') return lines;
    const border = '─'.repeat(inner + 2);
    const side = accent('│');
    let top = accent('╭' + border + '╮');
    if (props.title && inner >= 3) {
      const title = truncate(props.title, inner - 2);
      top = accent('╭─ ') + title + accent(' ' + '─'.repeat(inner - measure(title) - 1) + '╮');
    }
    const body = lines.map(line => {
      if (measure(line) > inner && props.overflow === 'unframed') return line;
      const shown = measure(line) > inner ? truncate(line, inner) : line;
      return side + ' ' + shown + ' '.repeat(inner - measure(shown) + 1) + side;
    });
    return [top, ...body, accent('╰' + border + '╯')];
  }
  return ui;
}

/** Alinea acciones por ancho visible. Solo divide entre pares. */
function legend(entries, columns, gap, measure) {
  for (let count = Math.min(4, entries.length); count > 0; count--) {
    const height = Math.floor(entries.length / count);
    const extra = entries.length % count;
    let start = 0;
    const blocks = Array.from({ length: count }, (_, index) => {
      const end = start + height + Number(index < extra);
      const group = entries.slice(start, end);
      start = end;
      const keyWidth = Math.max(...group.map(([key]) => measure(key)));
      const lines = group.map(([key, label]) => ' '.repeat(keyWidth - measure(key)) + key + ' ' + label);
      return { lines, width: Math.max(...lines.map(measure)) };
    });
    const used = blocks.reduce((sum, block) => sum + block.width, 0) + gap * (count - 1);
    if (used <= columns || count === 1) {
      return Array.from({ length: height + Number(extra > 0) }, (_, row) => blocks
        .filter(({ lines }) => row < lines.length)
        .map(({ lines, width }) => lines[row] + ' '.repeat(width - measure(lines[row])))
        .join(' '.repeat(gap)).trimEnd());
    }
  }
  return [];
}

/** Estilo de tecla para terminales RGB. El tema puede cambiar el primer plano. */
export function keycap(label, foreground = '\x1b[38;2;236;246;255m') {
  if (Array.isArray(foreground)) foreground = '\x1b[38;2;' + foreground.join(';') + 'm';
  return '\x1b[48;2;44;62;70m\x1b[1m' + foreground + ' ' + label + ' \x1b[0m';
}

/**
 * Una sola política de teclas para texto plano, color indexado y RGB.
 * @param {string} label
 * @param {1|4|8|24} depth
 * @param {(text: string) => string} accent
 * @param {string|number[]} [foreground]
 * @returns {string}
 */
export function themedKey(label, depth, accent, foreground) {
  if (depth <= 1) return plainKey(label);
  if (depth === 24) return keycap(label, foreground);
  return accent(' ' + label + ' ');
}

/** Compone sobre el fondo vigente sin mutarlo. Sin panel devuelve la vista original. */
export function Overlay(panel, { columns, rows }) {
  const width = overlayWidth(columns);
  const left = Math.floor((columns - width) / 2);
  function position(ui) {
    const box = panel && width >= 5 ? ui.render(panel, width).slice(0, Math.max(0, rows)) : [];
    return { box, top: Math.floor((rows - box.length) / 2) };
  }
  return {
    compose(ui, background, sliceCells = cellSlice) {
      const { box, top } = position(ui);
      if (!box.length) return [...background];
      const frame = background.concat(Array(Math.max(0, rows - background.length)).fill(''));
      box.forEach((line, index) => {
        const before = sliceCells(frame[top + index], 0, Math.max(0, left - 1));
        const after = sliceCells(frame[top + index], left + width + 1, columns - 1);
        frame[top + index] = ui.muted(before) + ' '.repeat(left - ui.measure(before)) + line + (after ? ' ' + ui.muted(after) : '');
      });
      return frame;
    },
    draw(ui, moveTo, reserved = 0) {
      const { box, top } = position(ui);
      return box.map((line, index) => moveTo(reserved + top + index + 1, left + 1) + line).join('');
    },
  };
}

/** Fragmentos de una misma línea lógica. El contenedor decide dónde partirla. */
export const Inline = (children, props = {}) => Row(children, { ...props, wrap: false });

/** Adapta el pintor vigente sin acoplar los componentes al teclado ni a la sesión. */
export function promptUI(painter) {
  return createTerminalUI({ key: painter.key, muted: painter.muted, accent: painter.accent, tones: {
    strong: text => painter.accent(text, { bold: true }), bold: painter.bold,
    done: text => painter.paint('done', text), error: text => painter.paint('error', text),
    warning: text => painter.paint('warning', text),
  } });
}

export function Button(label, { selected, highlight, pointer = '❯', ...props }) {
  return Text(selected ? pointer + ' ' + label : '  ' + label, { tone: selected ? highlight ?? 'strong' : 'plain', ...props });
}

export function Checkbox(checked, painter, props = {}) {
  const glyphs = painter?.glyphs ?? { checked: '◉', unchecked: '◯' };
  if (checked) return Text(glyphs.checked, { tone: painter ? text => painter.paint('done', text) : 'done', ...props });
  return Text(glyphs.unchecked, { tone: painter?.muted ?? 'muted', ...props });
}

/** El mismo renglón admite casilla o favorito y alinea la descripción por celdas. */
export function Option(label, { focused, painter, checked, description, alignment = 0, leading,
  labelWidth = 0, highlight = true, matched, gap = 1, ...props }) {
  // Lo que coincide con la búsqueda: fondo invertido en la opción enfocada, subrayado en las demás, sin marca si no hay color.
  const shownLabel = matched?.size && !painter?.plain ? highlightCharacters(label, matched, focused ? 'inverse' : 'underline') : label;
  const strong = painter ? text => painter.accent(text, { bold: true }) : 'strong';
  const pointer = painter?.glyphs.pointer ?? '❯';
  const marker = Text(focused ? pointer : ' ', { tone: focused ? strong : 'plain' });
  const box = checked != null ? Checkbox(checked, painter) : null;
  const title = Text(shownLabel, { tone: focused && highlight ? strong : 'plain', minimum: labelWidth });
  const detail = description ? Text(description, { tone: 'muted', margin: { left: alignment + 1 } }) : null;
  return Inline([marker, leading, box, title, detail], { gap, ...props });
}

export function Question(message, painter, { suffix = '', gap = 1, ...props } = {}) {
  const mark = painter?.glyphs.question ?? '?';
  const strong = painter ? text => painter.accent(text, { bold: true }) : 'strong';
  const title = Text(message, { tone: painter?.bold ?? 'plain' });
  return Inline([Text(mark, { tone: strong }), Inline([title, suffix ? Text(suffix) : null])], { gap, ...props });
}

export function Answer(message, answer, painter, { mark = '✔', gap = 1, ...props } = {}) {
  const glyph = painter?.glyphs.answered ?? mark;
  if (painter?.plain) return Text(glyph + ' ' + message + ': ' + answer, props);
  const done = painter ? text => painter.paint('done', text) : 'done';
  return Inline([Text(glyph, { tone: done }), Text(message), Text('›', { tone: 'muted' }),
    Text(answer, { tone: painter ? 'accent' : 'strong' })], { gap, ...props });
}

/** El nodo no conserva el valor real de un secreto. */
export function Field(value, painter, { placeholder, masked, pointer = true, caret = true, valueTone = 'accent', ...props } = {}) {
  const glyphs = painter?.glyphs ?? { secret: '•', caret: '▏', pointer: '❯' };
  const shown = masked ? glyphs.secret.repeat(Array.from(value).length) : value;
  return Inline([pointer ? Text(glyphs.pointer, { tone: 'accent' }) : null,
    Text(shown || placeholder || '', { tone: shown ? valueTone : 'muted', margin: { left: Number(pointer) } }),
    caret ? Text(glyphs.caret, { tone: 'accent' }) : null], props);
}

export function Feedback(problem, painter, { mark = '✖', gap = 1, ...props } = {}) {
  if (painter) return Text(painter.glyphs.error + ' ' + problem, { tone: text => painter.paint('error', text), ...props });
  return Inline([Text(mark, { tone: 'error' }), Text(problem, { tone: 'error' })], { gap, ...props });
}

export function Counter(current, total, { separator = '/', brackets = false, tone = 'muted', ...props } = {}) {
  const label = total == null ? String(current) : current + separator + total;
  return Text(brackets ? '[' + label + ']' : label, { tone, ...props });
}

/** Separa datos relacionados con un punto que pertenece al tema. */
export function Detail(children, props = {}) {
  const parts = [];
  for (const child of children) {
    if (child == null) continue;
    if (parts.length) parts.push(Text('·', { tone: 'muted' }));
    parts.push(child);
  }
  return Inline(parts, { gap: 1, ...props });
}

export function Notice(message, { mark, tone = 'muted', gap = 1, ...props } = {}) {
  return Inline([mark ? Text(mark, { tone }) : null, Text(message, { tone })], { gap, ...props });
}

export function ResultTitle(title, { mark = '✔', status = 'done', gap = 1, ...props } = {}) {
  return Inline([Text(mark, { tone: status }), Text(title, { tone: 'strong' })], { gap, ...props });
}

export function AppTitle(name, version, props = {}) {
  return Inline([Text(name, { tone: 'strong' }), Text('v' + version, { tone: 'muted' })], { gap: 1, ...props });
}

/** Nombre, versión y descripción en un renglón, con ajuste al ancho disponible. */
export const BriefTitle = (name, version, description, props) =>
  Wrap(Detail([version ? AppTitle(name, version) : Text(name, { tone: 'strong' }), description ? Text(description, { tone: 'muted' }) : null], props));

export function CountLabel(count, singular, plural, props) {
  return Counter(count + ' ' + (count === 1 ? singular : plural), undefined, props);
}

export const EmptyState = (message, props = {}) => Notice(message, props);
export const Favorite = (active, props = {}) => Text(active ? '★' : '☆', { tone: active ? 'favorite' : 'muted', ...props });

export function Search(query, { label, placeholder, count, ...props } = {}) {
  const field = Field(query, null, { placeholder, pointer: false, valueTone: 'plain' });
  const value = label ? Inline([Text(label, { tone: 'accent' }), Text('/'), field], { gap: 1 }) : field;
  return Detail([value, count], props);
}

/** Alinea las continuaciones con el inicio de la descripción, incluso con CJK. */
export function Metadata(version, description, { wrap, ...props } = {}) {
  return Layout((ui, columns) => {
    const prefix = 'v' + version;
    const indent = ui.measure(prefix) + 3;
    const width = columns - indent;
    if (width < 1) return null;
    const lines = wrap ? wrap(description, width) : wordLines(description, width, { measure: ui.measure, splitLong: true });
    return Stack(lines.map((line, index) => index
      ? Text(line, { tone: 'muted', margin: { left: indent } })
      : Detail([Text(prefix, { tone: 'strong' }), Text(line, { tone: 'muted' })])));
  }, props);
}

export const SPINNER_FRAMES = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏';

/** El reloj pertenece al consumidor. Dos renders del mismo cuadro producen la misma salida. */
export function Spinner(frame, { frames = SPINNER_FRAMES, tone = 'accent', ...props } = {}) {
  const symbols = Array.from(frames);
  return Text(symbols[((frame % symbols.length) + symbols.length) % symbols.length], { tone, ...props });
}

export function Progress(title, { counter, indicator, elapsed, note, gap = 1, ...props } = {}) {
  return Inline([indicator, counter, Text(title), elapsed ? Text(elapsed, { tone: 'muted' }) : null,
    note ? Inline([Text('·', { tone: 'muted' }), Text(note, { tone: 'muted' })], { gap: 1 }) : null], { gap, ...props });
}

/** Paso numerado, animado mientras hay un cuadro y con estado explícito al cerrar. */
export function Step(index, total, title, { frame, elapsed, mark = '✔', status = 'done', plain = false, frames, ...props } = {}) {
  const counter = Counter(index, total, { brackets: true, tone: plain ? 'plain' : 'strong' });
  if (plain) return Inline([counter, Text(title + (status === 'error' ? '… error' : '… ok'))], { gap: 1, ...props });
  const indicator = frame != null ? Spinner(frame, { frames }) : Text(mark, { tone: status });
  return Progress(title, { counter, indicator, elapsed, ...props });
}

export function StepDetails(details, props) {
  return Stack(details.map(detail => Inline([Text('│', { tone: 'muted' }), Text(detail)], { gap: 1 })), props);
}

/** Comando ya escapado. Solo se puede partir entre argumentos completos. */
export function Command(parts, { multiline = true, continuation = 2, ...props } = {}) {
  return Layout((ui, columns) => {
    const line = parts.join(' ');
    if (!multiline || ui.measure(line) < columns) return Text(line);
    return Stack(parts.map((part, index) =>
      Text(part + (index + 1 < parts.length ? ' \\' : ''), { margin: { left: index ? Math.min(continuation, columns - 1) : 0 } })));
  }, props);
}
