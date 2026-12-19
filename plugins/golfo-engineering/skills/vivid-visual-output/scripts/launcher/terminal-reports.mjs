/** Componentes de informe. El kit se inyecta para que cada proyecto pueda copiarlo de forma independiente. */
import { createTerminalUI, Inline, Layout, Stack, Text, themedKey } from './terminal-ui.mjs';

/** Pares etiqueta/valor alineados por el ancho visible de la etiqueta más larga. */
export function Definitions(fields, { gap = 1, ...props } = {}) {
  return Layout(ui => {
    const width = fields.reduce((maximum, [label]) => Math.max(maximum, ui.measure(label)), 0);
    return Stack(fields.map(([label, value]) =>
      Inline([Text(label, { minimum: width }), value?.kind ? value : Text(value)], { gap })));
  }, props);
}

export function Summary(title, children, { gap = 0, ...props } = {}) {
  return { kind: 'summary', content: [title, Stack(children, { gap })], props };
}

/** Mismo formato de columnas del kit. Cada read puede devolver texto o un componente. */
export const Table = (columns, rows, props = {}) => ({ kind: 'table', content: [columns, rows], props });
export const Status = (name, label, props = {}) => ({ kind: 'status', content: [name, label], props });
export const DangerBanner = (environment, subtitle, props = {}) => ({ kind: 'danger', content: [environment, subtitle], props });
export const LaunchBanner = (name, version, description, props = {}) => ({ kind: 'launcher', content: { name, version, description }, props });

/**
 * Conecta los renderizadores del kit sin I/O. El ancho y la paleta se resuelven por instancia.
 * @param {object} kit Módulo de salida estática.
 * @param {object} output Capacidades de la terminal.
 * @param {object} [options] Paleta y primer plano de las teclas RGB.
 * @returns {ReturnType<typeof createTerminalUI>}
 */
export function createReportUI(kit, output, { palette = output.theme ?? kit.THEME, keyColor } = {}) {
  const context = (columns, props) => ({
    width: columns, layoutWidth: Math.min(columns, output.layoutWidth), isAgent: output.isAgent,
    depth: output.depth, theme: props.palette ?? palette,
  });
  const childrenUI = (ui, target) => target.theme === palette ? ui
    : ui.withDefaults(createReportUI(kit, output, { palette: target.theme, keyColor }));
  const renderers = {
    summary(ui, columns, [title, body], props) {
      const target = context(columns, props);
      const local = childrenUI(ui, target);
      if (props.framed === false) return local.render(body, target.layoutWidth);
      const inner = Math.max(1, target.layoutWidth - 4);
      const heading = title?.kind ? kit.stripAnsi(local.text(title, inner)) : title;
      return kit.renderBox(target, heading, local.render(body, inner)).split('\n');
    },
    table(ui, width, [columns, rows], props) {
      const target = context(width, props);
      const local = childrenUI(ui, target);
      const mapped = columns.map(column => {
        // El kit mide cada celda varias veces. Componerla una vez por fila y por render.
        const cells = new Map();
        return {
          ...column,
          read(row) {
            if (!cells.has(row)) {
              const cell = column.read(row);
              cells.set(row, cell?.kind ? local.text(cell, target.layoutWidth) : String(cell));
            }
            return cells.get(row);
          },
        };
      });
      const render = props.stacked ? kit.renderStackedRows : kit.renderTable;
      return render(target, mapped, rows).split('\n');
    },
    status(_ui, columns, [name, label], props) {
      const target = context(columns, props);
      const { glyph, word } = target.theme.statuses[name];
      if (props.compact) return [label ?? word];
      return [label == null ? kit.statusLabel(name, target.theme) : glyph + ' ' + label];
    },
    task: (_ui, columns, label, props) => [kit.renderTask(context(columns, props), kit.Task(label, props))],
    danger: (_ui, columns, content, props) => kit.renderDangerBanner(context(columns, props), ...content),
    launcher: (_ui, columns, content, props) => kit.renderLauncher(context(columns, props), content).lines,
  };
  const target = context(output.layoutWidth, {});
  const tone = (name, bold = false) => text => kit.paint(target, name, text, { bold });
  const accent = tone('accent', true);
  const key = label => themedKey(label, output.depth, accent, keyColor);
  return createTerminalUI({
    measure: kit.visibleWidth, truncate: kit.truncateVisible, key, muted: tone('muted'), accent,
    tones: { bold: text => kit.paintBold(output, text), done: tone('done'), error: tone('error'), warning: tone('warning') },
    renderers,
  });
}
