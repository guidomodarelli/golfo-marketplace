import { cellSlice, truncateToWidth, visibleWidth } from './terminal-text.mjs';

/** Vistas declarativas sin estado de terminal. El tema y la medición se inyectan en createTerminalUI. */
export const Text = (content, props = {}) => ({ kind: 'text', content, props });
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
  return { kind: 'shortcut', content: [KeyGroup(keys), Text(action, { tone: 'muted' })], props };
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

/**
 * El tema se comparte. Los márgenes de una instancia se consumen antes de renderizar los hijos.
 * @param {{measure?: Function, key?: Function, muted?: Function, accent?: Function}} [theme]
 * @returns {{render: (component: object, columns: number) => string[]}}
 */
export function createTerminalUI({ measure = visibleWidth, key = label => '[' + label + ']', muted = String, accent = String } = {}) {
  function render(component, columns) {
    const [top, right, bottom, left] = margins(component.props);
    const available = size(columns) - left - right;
    if (available < 1) throw new RangeError('El margen no deja columnas disponibles');
    const lines = draw(component, available);
    return [...Array(top).fill(''), ...lines.map(line => ' '.repeat(left) + line + ' '.repeat(right)), ...Array(bottom).fill('')];
  }

  function shortcut([keys, action], columns) {
    const label = render(action, columns)[0];
    const available = Math.max(1, columns - measure(label) - 1);
    return [render(keys, available)[0], label];
  }

  function draw({ kind, content, props }, columns) {
    const gap = size(props.gap ?? 0);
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
      const paint = { muted, accent, plain: String }[props.tone ?? 'plain'];
      return content.split('\n').map(line => paint(line));
    }
    if (kind === 'shortcut') return [shortcut(content, columns).join(' ')];
    if (kind === 'legend') {
      if (content.some(child => child.kind !== 'shortcut')) throw new TypeError('Legend requiere atajos');
      if (props.layout === 'row' || content.some(child => margins(child.props).some(Boolean))) {
        return render(Row(content, { gap }), columns);
      }
      const entries = content.map(child => shortcut(child.content, columns));
      return legend(entries, columns, gap, measure);
    }
    const lines = [];
    if (kind === 'row') {
      let inline = false;
      for (const child of content) {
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
      const title = truncateToWidth(props.title, inner - 2);
      top = accent('╭─ ') + title + accent(' ' + '─'.repeat(inner - measure(title) - 1) + '╮');
    }
    const body = lines.map(line => {
      if (measure(line) > inner && props.overflow === 'unframed') return line;
      const shown = measure(line) > inner ? truncateToWidth(line, inner) : line;
      return side + ' ' + shown + ' '.repeat(inner - measure(shown) + 1) + side;
    });
    return [top, ...body, accent('╰' + border + '╯')];
  }
  return { render, measure, muted };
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
  return '\x1b[48;2;44;62;70m\x1b[1m' + foreground + ' ' + label + ' \x1b[0m';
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

export function Button(label, { selected, highlight, pointer = '❯', ...props }) {
  return Text(selected ? highlight(pointer + ' ' + label) : '  ' + label, props);
}

export function Checkbox(checked, painter, props = {}) {
  return Text(checked ? painter.paint('done', painter.glyphs.checked) : painter.muted(painter.glyphs.unchecked), props);
}

export function Option(label, { focused, painter, checked, description, alignment = 0, ...props }) {
  const highlight = text => painter.accent(text, { bold: true });
  const parts = [Text(focused ? highlight(painter.glyphs.pointer) : ' ')];
  if (checked != null) parts.push(Checkbox(checked, painter));
  parts.push(Text(focused ? highlight(label) : label));
  if (description) parts.push(Text(description, { tone: 'muted', margin: { left: alignment + 1 } }));
  return Inline(parts, { gap: 1, ...props });
}

export function Question(message, painter, { suffix = '', ...props } = {}) {
  return Inline([Text(painter.accent(painter.glyphs.question, { bold: true })), Text(painter.bold(message) + suffix)], { gap: 1, ...props });
}

export function Answer(message, answer, painter, props = {}) {
  if (painter.plain) return Text(painter.glyphs.answered + ' ' + message + ': ' + answer, props);
  return Inline([Text(painter.paint('done', painter.glyphs.answered)), Text(message),
    Text('›', { tone: 'muted' }), Text(answer, { tone: 'accent' })], { gap: 1, ...props });
}

export function Field(value, painter, { placeholder, masked, ...props } = {}) {
  const shown = masked ? painter.glyphs.secret.repeat(Array.from(value).length) : value;
  return Inline([Text(painter.glyphs.pointer, { tone: 'accent' }),
    Text(shown || placeholder || '', { tone: shown ? 'accent' : 'muted', margin: { left: 1 } }),
    Text(painter.glyphs.caret, { tone: 'accent' })], props);
}

export function Feedback(problem, painter, props = {}) {
  return Text(painter.paint('error', painter.glyphs.error + ' ' + problem), props);
}
