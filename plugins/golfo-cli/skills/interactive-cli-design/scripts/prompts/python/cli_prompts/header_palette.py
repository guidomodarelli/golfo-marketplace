"""Catálogo y editor de Ctrl+P. El encabezado es dueño del guardado, el teclado y la vista previa."""

import json
import re
from pathlib import Path

if __package__:
    from .effects import gradient_color, gradient_stops
    from .header_colors import readable_theme
    from .launcher_ui import Swatches
    from .terminal_controls import navigation_key
    from .terminal_text import edited_text
    from .terminal_ui import Button, Columns, Counter, Field, Fit, Inline, Key, Layout, Legend, Shortcut, Stack, Text
else:
    from effects import gradient_color, gradient_stops
    from header_colors import readable_theme
    from launcher_ui import Swatches
    from terminal_controls import navigation_key
    from terminal_text import edited_text
    from terminal_ui import Button, Columns, Counter, Field, Fit, Inline, Key, Layout, Legend, Shortcut, Stack, Text

_CATALOG = json.loads(Path(__file__).with_name("palettes.json").read_text(encoding="utf-8"))
_NAMED = {**json.loads(Path(__file__).with_name("omarchy.json").read_text(encoding="utf-8")), **_CATALOG["gradients"]}
CUSTOM_PALETTE = _CATALOG["custom"]
PALETTE_NAMES = (_CATALOG["project"], *_NAMED)
_SWATCH_COUNT = 6


def normalize_palette(stops):
    """Normaliza colores de tres o seis dígitos antes de mostrarlos o guardarlos."""
    if not isinstance(stops, (list, tuple)) or not _CATALOG["minimum"] <= len(stops) <= _CATALOG["maximum"]:
        return None
    colors = []
    for color in stops:
        if not isinstance(color, str) or not re.fullmatch(r"#?(?:[0-9a-f]{3}|[0-9a-f]{6})", color, re.I):
            return None
        value = color.lstrip("#").lower()
        colors.append("#" + ("".join(digit * 2 for digit in value) if len(value) == 3 else value))
    return colors


def resolve_palette(requested, saved, warn):
    """La opción de la API tiene prioridad sobre la preferencia de la corrida anterior."""
    custom = normalize_palette(saved.get("customPalette"))
    if requested is not None and not isinstance(requested, str):
        colors = normalize_palette(requested)
        if not colors:
            raise ValueError(f"Usá de {_CATALOG['minimum']} a {_CATALOG['maximum']} colores hexadecimales en palette.")
        return CUSTOM_PALETTE, colors
    palette = requested if requested is not None else saved.get("palette", _CATALOG["default"])
    if palette in PALETTE_NAMES or (palette == CUSTOM_PALETTE and custom):
        return palette, custom
    warn(f"Paleta no disponible. Se usa {_CATALOG['default']}.")
    return _CATALOG["default"], custom


def _rgb(colors):
    return [tuple(bytes.fromhex(color[1:])) for color in colors]


def palette_theme(name, custom, project, background="dark"):
    """El tema de una paleta, con todos sus colores legibles sobre el fondo. El acento es su color más vivo: el del proyecto
    desentona sobre otra paleta. El efecto de brasas consume tres colores, incluso si el degradado solo tiene dos."""
    if name == _CATALOG["project"]:
        return readable_theme(project, background)
    gradient = _rgb(custom if name == CUSTOM_PALETTE else _NAMED[name])
    ember = [gradient[0], gradient_color(gradient, 0.5), gradient[1]] if len(gradient) < 3 else gradient[-3:]
    accent = max(gradient, key=lambda color: max(color) - min(color))
    return readable_theme({**project, "gradient": gradient, "accent": accent, "ember": ember}, background)


_EDIT_KEYS = (("Enter", "guardar"), ("Esc", "cancelar"))
_HINT = f"{_CATALOG['minimum']} a {_CATALOG['maximum']} colores HEX"


class PaletteEditor:
    """Conserva un borrador propio hasta confirmar una selección válida."""

    def __init__(self, project, custom):
        self.project = normalize_palette(["#" + bytes(rgb).hex() for rgb in gradient_stops(project)])
        self.custom = custom
        self.draft = None
        self.stops = None

    def colors(self, name):
        if name == _CATALOG["project"]:
            return self.project
        return self.custom if name == CUSTOM_PALETTE else _NAMED.get(name)

    def option(self, name, selected, columns):
        label = Button(name, selected)
        colors = self.colors(name)
        if colors and columns >= 34:
            return Columns(label, Layout(lambda ui, width: Swatches(_rgb(colors), _SWATCH_COUNT)), at=columns - _SWATCH_COUNT * 2)
        return label

    def input(self, key, selected):
        """Tab copia la paleta enfocada. Pegar un # abre un borrador nuevo."""
        key = navigation_key(key)
        if self.draft is None:
            if key not in ("tab", "\t", "#") and not (key == "enter" and selected == CUSTOM_PALETTE and not self.custom):
                return None
            self.draft = " ".join(self.colors(selected) or [])
            self.replace = True
            self.error = ""
            if key != "#":
                return "preview" if self.colors_in_draft else "redraw"
        if key == "escape":
            return "cancel"
        if key in ("left", "right", "tab", "\t"):
            colors = self.colors_in_draft
            if not colors:
                self.error = "Revisá los colores HEX."
                return "redraw"
            whole = self.stops and key in ("tab", "\t")
            direction = -1 if key == "left" else 1
            current = self.index if self.stops else (-1 if direction == 1 else 0)
            self.index = (current + direction) % len(colors)
            self.stops = None if whole else colors
            self.draft = " ".join(colors) if whole else colors[self.index]
            self.replace = True
            self.error = ""
            return "redraw"
        if key == "enter":
            if self.colors_in_draft:
                return "confirm"
            self.error = "Revisá los colores HEX."
            return "redraw"
        if key == "space":
            key = " "
        if key in ("backspace", "deleteWord", "clearLine"):
            self.draft = edited_text(self.draft, key)
        elif len(key) == 1 and key >= " ":
            if self.replace:
                self.draft = ""
            if len(self.draft) <= _CATALOG["inputLimit"]:
                self.draft += key if " " <= key <= "~" else "?"
        else:
            return "ignore"
        self.replace = False
        self.error = "Entrada muy larga." if len(self.draft) > _CATALOG["inputLimit"] else ""
        return "preview" if self.colors_in_draft else "redraw"

    @property
    def colors_in_draft(self):
        if self.draft is None or len(self.draft) > _CATALOG["inputLimit"]:
            return None
        if not self.stops:
            return normalize_palette(re.split("[, ]+", self.draft.strip()))
        colors = list(self.stops)
        colors[self.index] = self.draft.strip()
        return normalize_palette(colors)

    def content(self, columns):
        colors = self.colors_in_draft
        field = Field(self.draft[1 - columns:], pointer=False, placeholder="#5cf #f7a")
        position = Counter(self.index + 1, len(self.stops), tone="accent") if self.stops else None
        title = Inline(Text("Personalizada", tone="accent"), position, gap=1)
        status = Text(_HINT)
        if self.error:
            status = Text(self.error, tone="accent", clip=True)
        elif colors:
            arrows = "←/→"
            move = Shortcut(arrows, "color")
            edit = Shortcut("Tab", "todos") if self.stops else Text("Pegá HEX")
            sample = Swatches(_rgb(colors), _SWATCH_COUNT)
            status = Fit(Inline(sample, move, edit, gap=2), Inline(move, edit, gap=1),
                         Inline(Key(arrows), edit, gap=1))
        return Stack(title, field, status,
                     Legend(_EDIT_KEYS, layout="row", gap=1, margin={"top": 1}))
