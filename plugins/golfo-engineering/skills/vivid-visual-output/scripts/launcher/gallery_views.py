"""Vistas puras de la galería. La sesión se ocupa de las teclas, el reloj y los favoritos."""

from effects import EFFECTS
from terminal_controls import menu_page
from terminal_ui import (CountLabel, Counter, Detail, EmptyState, Favorite, Inline, Layout, Legend, Metadata, Notice,
                         Option, ResultTitle, Search, Stack, Text)

PLAYER_KEYS = (("Enter", "siguiente"), ("←", "anterior"), ("e", "elegir"), ("f", "favorito"),
               ("m", "menú"), ("+/-", "tamaño"), ("q", "salir"))
PLAY_KEYS = (("↑/↓", "mover"), ("Enter", "reproducir"))


def Player(frame, *, effect, index, total, favorite, size, requested, width, version, description, gap=1, **props):
    title = Inline(Counter(index + 1, total, brackets=True), Favorite(favorite),
                   Text(effect, tone="strong"), gap=1)
    size_note = Notice(f"(pediste {requested}, con {width} columnas no entra)") if size < requested else None
    dimensions = Detail(Notice(f"tamaño {size}"), Notice(f"{width} columnas de encabezado"))
    heading = Stack(Detail(title, Text(EFFECTS[effect].description)), Inline(dimensions, size_note, gap=1))
    content = Stack(frame, Metadata(version, description))
    return Stack(heading, content, Legend(PLAYER_KEYS, layout="row", gap=3), gap=gap, **props)


def EffectMenu(entries, cursor, *, favorites, only_favorites, search, rows, **props):
    searching = search is not None
    summary = Notice("solo favoritos") if only_favorites else CountLabel(len(favorites), "favorito", "favoritos")
    title = Detail(Text("Efectos del lanzador", tone="strong"), summary, clip=True)
    count = CountLabel(len(entries), "resultado", "resultados")
    query = Search(search, label="Buscar", count=count, clip=True) if searching else None
    heading = Stack(title, query, margin={"bottom": 0 if searching else 1})
    if searching:
        hints = (*PLAY_KEYS, ("Esc", "limpiar"))
        empty = EmptyState("Sin resultados.")
    else:
        hints = (("/", "buscar"), *PLAY_KEYS, ("e", "elegir"), ("f", "favorito"),
                 ("v", "ver todos" if only_favorites else "solo favoritos"), ("Esc", "volver"), ("q", "salir"))
        empty = EmptyState("Todavía no marcaste favoritos.")
    items = [Option(name, index == cursor, leading=Favorite(name in favorites), label_width=10,
                    description=EFFECTS[name].description, clip=True) for index, name in enumerate(entries)]
    legend = Legend(hints, layout="row", gap=3, margin={"top": 1})
    return Layout(lambda ui, columns: menu_page(ui, columns, rows, heading=heading, items=items, cursor=cursor,
                                               legend=legend, empty=empty).content, **props)


def GallerySummary(chosen, output, favorites, path, *, gap=1, **props):
    selection = None
    if chosen:
        title = Inline(ResultTitle("Elegiste"), Text(chosen), gap=1)
        selection = Detail(title, Notice(EFFECTS[chosen].description))
    saved = Notice(f"Elección en {output}", mark="💾", tone="plain") if chosen and output else None
    if favorites:
        labels = [Detail(Inline(Favorite(True), Text(name), gap=1), Notice(EFFECTS[name].description))
                  for name in favorites]
        listing = Stack(Inline(Favorite(True), Text("Tus favoritos", tone="strong"), gap=1),
                        Layout(lambda _ui, columns: Stack(*labels, margin={"left": min(2, columns - 1)})), Notice(f"Guardados en {path}"))
    else:
        listing = EmptyState("No marcaste favoritos.")
    return Stack(selection, saved, listing, gap=gap, **props)
