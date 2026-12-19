/** Vistas puras de la galería. La sesión se ocupa de las teclas, el reloj y los favoritos. */
import { EFFECTS } from './effects.mjs';
import { menuPage } from './terminal-controls.mjs';
import { CountLabel, Counter, Detail, EmptyState, Favorite, Inline, Layout, Legend, Metadata, Notice, Option, ResultTitle, Search,
  Stack, Text } from './terminal-ui.mjs';

const PLAYER_KEYS = [['Enter', 'siguiente'], ['←', 'anterior'], ['e', 'elegir'], ['f', 'favorito'],
  ['m', 'menú'], ['+/-', 'tamaño'], ['q', 'salir']];
const PLAY_KEYS = [['↑/↓', 'mover'], ['Enter', 'reproducir']];

export function Player(frame, { effect, index, total, favorite, size, requested, width, version, description, gap = 1, ...props }) {
  const title = Inline([Counter(index + 1, total, { brackets: true }), Favorite(favorite), Text(effect, { tone: 'strong' })], { gap: 1 });
  const sizeNote = size < requested ? Notice('(pediste ' + requested + ', con ' + width + ' columnas no entra)') : null;
  const dimensions = Detail([Notice('tamaño ' + size), Notice(width + ' columnas de encabezado')]);
  const heading = Stack([Detail([title, Text(EFFECTS[effect].description)]), Inline([dimensions, sizeNote], { gap: 1 })]);
  const content = Stack([frame, Metadata(version, description)]);
  return Stack([heading, content, Legend(PLAYER_KEYS, { layout: 'row', gap: 3 })], { gap, ...props });
}

export function EffectMenu(entries, cursor, { favorites, onlyFavorites, search, rows, ...props }) {
  const searching = search != null;
  const summary = onlyFavorites ? Notice('solo favoritos') : CountLabel(favorites.size, 'favorito', 'favoritos');
  const title = Detail([Text('Efectos del lanzador', { tone: 'strong' }), summary], { clip: true });
  const count = CountLabel(entries.length, 'resultado', 'resultados');
  const query = searching ? Search(search, { label: 'Buscar', count, clip: true }) : null;
  const heading = Stack([title, query], { margin: { bottom: searching ? 0 : 1 } });
  const hints = searching ? [...PLAY_KEYS, ['Esc', 'limpiar']]
    : [['/', 'buscar'], ...PLAY_KEYS, ['e', 'elegir'], ['f', 'favorito'],
      ['v', onlyFavorites ? 'ver todos' : 'solo favoritos'], ['Esc', 'volver'], ['q', 'salir']];
  const empty = EmptyState(searching ? 'Sin resultados.' : 'Todavía no marcaste favoritos.');
  const items = entries.map((name, index) => Option(name, {
    focused: index === cursor, leading: Favorite(favorites.has(name)), labelWidth: 10,
    description: EFFECTS[name].description, clip: true,
  }));
  const legend = Legend(hints, { layout: 'row', gap: 3, margin: { top: 1 } });
  return Layout((ui, columns) => menuPage(ui, columns, rows, { heading, items, cursor, legend, empty }).content, props);
}

export function GallerySummary(chosen, output, favorites, path, { gap = 1, ...props } = {}) {
  const title = Inline([ResultTitle('Elegiste'), Text(chosen)], { gap: 1 });
  const selection = chosen ? Detail([title, Notice(EFFECTS[chosen].description)]) : null;
  const saved = chosen && output ? Notice('Elección en ' + output, { mark: '💾', tone: 'plain' }) : null;
  const labels = favorites.map(name =>
    Detail([Inline([Favorite(true), Text(name)], { gap: 1 }), Notice(EFFECTS[name].description)]));
  const listing = labels.length
    ? Stack([Inline([Favorite(true), Text('Tus favoritos', { tone: 'strong' })], { gap: 1 }),
      Layout((_ui, columns) => Stack(labels, { margin: { left: Math.min(2, columns - 1) } })), Notice('Guardados en ' + path)])
    : EmptyState('No marcaste favoritos.');
  return Stack([selection, saved, listing], { gap, ...props });
}
