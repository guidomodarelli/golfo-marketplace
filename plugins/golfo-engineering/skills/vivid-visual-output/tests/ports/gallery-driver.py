"""Emite los tres bloques de la galería sin activar reloj, teclado ni almacenamiento."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "launcher"))

from effects import create_theme
from gallery_views import Player, EffectMenu, GallerySummary
from launcher_ui import FixedHeader, launcher_ui
from terminal_ui import Lines, Stack


def gallery(case):
    width = case["width"]
    favorites = case["favorites"]
    header = FixedHeader(["GOLFO  "], Lines(["acciones"]), [], trim=False)
    player = Player(header, gap=0, effect="brillo", index=1, total=3, favorite="brillo" in favorites,
                    size=1 if width < 40 else 2, requested=2, width=width, version="1.2", description="Prueba de 👋🏽")
    menu = EffectMenu(case["entries"], 0, favorites=favorites, only_favorites=case["onlyFavorites"],
                      search=case["search"], rows=case["rows"])
    summary = GallerySummary(case["chosen"], "efecto.json", favorites, "favoritos.json", gap=2)
    return launcher_ui(create_theme()).text(Stack(player, menu, summary, gap=1), width)


for scenario in json.load(sys.stdin):
    sys.stdout.buffer.write(gallery(scenario).encode("utf-8") + b"\0")
