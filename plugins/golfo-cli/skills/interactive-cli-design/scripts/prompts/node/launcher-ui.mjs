/** Tema RGB del lanzador y composiciones puras del encabezado fijo. */
import { ESCAPE, RESET, foreground, gradientColor } from './effects.mjs';
import { Columns, createTerminalUI, Detail, Fit, Inline, keycap, Lines, Metadata, Notice, Paragraph, Row, Shortcut, Stack, Text } from './terminal-ui.mjs';

const FAVORITE_COLOR = [255, 205, 90];
const SUCCESS_COLOR = [120, 210, 140];
const WARNING_COLOR = [240, 190, 90];

/** El encabezado, el reproductor y la demo comparten teclas y roles de color. */
export function launcherUI(theme, { measure } = {}) {
  const color = (rgb, bold = false) => {
    const prefix = (bold ? ESCAPE + '1m' : '') + foreground(rgb);
    return text => prefix + text + RESET;
  };
  return createTerminalUI({
    measure, key: label => keycap(label, foreground(theme.key ?? theme.highlight)),
    muted: color(theme.muted), accent: color(theme.accent),
    tones: { strong: color(theme.accent, true), highlight: color(theme.highlight),
      favorite: color(FAVORITE_COLOR), done: color(SUCCESS_COLOR), warning: color(WARNING_COLOR) },
  });
}

/**
 * Samples a gradient at even intervals for one line of the palette selector.
 * @param {number[][]} gradient - Validated RGB stops.
 * @param {number} count - Number of double-width samples.
 * @returns {object} Terminal row.
 */
export function Swatches(gradient, count) {
  return Inline(Array.from({ length: count }, (_, index) => {
    const color = foreground(gradientColor(gradient, index / Math.max(1, count - 1)));
    return Text('██', { tone: text => color + text + RESET });
  }));
}

/** Keep legacy prompts without a version legible without inventing release metadata. */
export function HeaderMetadata(version, description) {
  return version ? Metadata(version, description) : Paragraph(description);
}

export function HeaderControls(actions, values, { mode, vertical, gap = 0, ...props } = {}) {
  const labels = actions.map(([key, label]) => Shortcut(key, label));
  if (vertical) return Stack(labels, props);
  if (!mode) return Row(labels, { gap, ...props });
  const status = Text(mode, { tone: 'strong' });
  const detailed = actions.map(([key, label], index) =>
    Shortcut(key, Detail([Text(label, { tone: 'muted' }), Text(values[index], { tone: 'muted' })])));
  const compact = actions.map(([key], index) => Shortcut(key, values[index]));
  return Fit([Inline([...detailed, status], { gap }), Inline([...compact, status], { gap: 1 }),
    Row(labels, { gap })], props);
}

/** La fila del aviso sigue reservada cuando vence. El bloque vivo no cambia de posición. */
export function FixedHeader(frame, controls, metadata, { notice, side, gap = 0, trim = true, ...props } = {}) {
  const banner = Lines(frame);
  const main = side != null ? Columns(banner, controls, { at: side }) : Stack([banner, controls], { gap });
  return Stack([main, notice ?? Text(''), Lines(metadata)], { trim, ...props });
}

export function ChoiceNotice(label, { description, saved, ...props } = {}) {
  const title = Inline([Text('✦', { tone: 'highlight' }), Text(label, { tone: 'strong' })], { gap: 1 });
  const full = Detail([title, description ? Text(description, { tone: 'muted' }) : null,
    saved ? Text('guardado', { tone: 'muted' }) : null]);
  return Fit([full, title, Text('')], props);
}

export function SaveWarning(reason, props) {
  return Fit([Notice('no pude guardar la elección (' + reason + ')', { tone: 'warning', mark: '⚠' }),
    Notice('sin guardar', { tone: 'warning', mark: '⚠' }), Text('')], props);
}
