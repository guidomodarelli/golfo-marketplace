"""Presentaciones de cualquier tema como un único HTML con cámara 3D.

Uso: declarar las láminas con `Slide(...)`, componer su contenido con los bloques y escribirlas con `write(...)`.
Los bloques y el motor son los mismos de las otras presentaciones del plugin. Requiere Python 3.9 o posterior.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import deck_stage  # noqa: E402
from deck_blocks import (  # noqa: E402,F401  (API pública de la skill)
    bars, callout, chips, code, code_block, columns, distance, drawing, emblem, figure, keep, layers, metric, points, quote,
    stack, table, timeline,
)
from deck_stage import Sheet as Slide  # noqa: E402


def write(path, slides, *, brand, lang="es", accent=""):
    """Escribe la presentación en `path` y devuelve la ruta. `brand` es el texto fijo del pie.

    `accent` es el color del tema (#RRGGBB): de él salen la portada, los acentos y el fondo.
    """
    path = Path(path)
    document = deck_stage.document(slides, brand=brand, lang=lang, accent=accent)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(document, encoding="utf-8")
    return path
