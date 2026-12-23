"""Arma el documento HTML autocontenido que comparten las tres presentaciones de golfo-demo.

Los estilos, el motor de transiciones, la plantilla y la fuente viven una sola vez en `assets/`. Cada skill
aporta sus láminas y, si hace falta, controles propios. Solo usa la librería estándar de Python (3.9 o posterior).
"""
import base64
import colorsys
import hashlib
import html
import re
from pathlib import Path
from typing import NamedTuple

ASSETS = Path(__file__).resolve().parents[1] / "assets"
FONT = "fonts/figtree-latin-wght-normal.woff2"
STYLES = ("deck.css", "stage.css")
RELATIONS = ("advance", "detail", "return")
TONES = ("paper", "bold")
HEX_COLOR = re.compile(r"#([0-9a-fA-F]{6})$")
# Contraste del acento contra blanco: deja margen para el texto sobre fondos teñidos.
ACCENT_CONTRAST = 6.0
MORPH_KEY = re.compile(r"[a-z][a-z0-9-]*$")
# Las claves automáticas nombran algo que el componente ya identifica (una ruta, una captura): si se repite en la
# misma lámina, solo la primera aparición viaja. Una clave escrita con keep() tiene que ser única.
AUTOMATIC_KEY = re.compile(r' data-morph="(auto-[^"]+)"')
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")
NAVIGATION = (
    '<nav aria-label="{label}"><button type="button" id="previous" aria-label="{previous}">'
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg></button>'
    '<button type="button" id="next" aria-label="{next}">'
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg></button></nav>'
)


def read_asset(name):
    return (ASSETS / name).read_text(encoding="utf-8")


def styles(*extra):
    """Devuelve el CSS compartido con la fuente incrustada, seguido por el CSS propio de la skill."""
    font = "data:font/woff2;base64," + base64.b64encode((ASSETS / FONT).read_bytes()).decode("ascii")
    shared = "\n".join(read_asset(name) for name in STYLES)
    return "\n".join((shared.replace("{{font}}", font), *extra))


def _contrast_with_white(channels):
    linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
    return 1.05 / (sum(value * weight for value, weight in zip(linear, (0.2126, 0.7152, 0.0722))) + 0.05)


def readable_accent(color):
    """Devuelve el color de marca, oscurecido solo lo necesario para que se lea sobre blanco y con texto blanco."""
    match = HEX_COLOR.match(color) if isinstance(color, str) else None
    if not match:
        raise ValueError(f"deck_stage.readable_accent: usá un color #RRGGBB: {color!r}")
    channels = [int(match.group(1)[start:start + 2], 16) / 255 for start in (0, 2, 4)]
    hue, lightness, saturation = colorsys.rgb_to_hls(*channels)
    while _contrast_with_white(channels) < ACCENT_CONTRAST:
        lightness -= 0.01
        channels = colorsys.hls_to_rgb(hue, lightness, saturation)
    return "#" + "".join(f"{round(value * 255):02X}" for value in channels)


def navigation(label="Láminas", previous="Anterior", following="Siguiente"):
    return NAVIGATION.format(label=label, previous=previous, next=following)


def automatic_key(kind, identity):
    """Atributo para un elemento que un componente reconoce solo, como la misma ruta en dos láminas."""
    digest = hashlib.sha256(identity if isinstance(identity, bytes) else identity.encode("utf-8")).hexdigest()[:10]
    return f' data-morph="auto-{kind}-{digest}"'


def _keep_first(body):
    seen = set()

    def once(match):
        if match.group(1) in seen:
            return ""
        seen.add(match.group(1))
        return match.group(0)

    return AUTOMATIC_KEY.sub(once, body)


def keep(key, fragment):
    """Marca un elemento que se repite en otra lámina: con la misma clave, se transforma con continuidad."""
    if not isinstance(key, str) or not MORPH_KEY.match(key) or key.startswith("auto-"):
        raise ValueError(f"deck_stage.keep: la clave usa minúsculas, números y guiones: {key!r}")
    return f'<div data-morph="{key}">{fragment}</div>'


class Sheet(NamedTuple):
    """Una lámina. `relation` dice cómo se llega desde la anterior: avanzar, entrar en un detalle o volver.

    `art` es el objeto del tema para una portada `bold`: se dibuja grande y cortado por el borde.
    """

    title: str
    lead: str = ""
    body: str = ""
    kicker: str = ""
    relation: str = "advance"
    tone: str = "paper"
    sources: tuple = ()
    art: str = ""


def _levels(sheets):
    """Profundidad de cada lámina. Un detalle baja un nivel y `return` vuelve al anterior."""
    level, levels = 0, []
    for number, sheet in enumerate(sheets, 1):
        if sheet.relation not in RELATIONS:
            raise ValueError(f"deck_stage.document: lámina {number}, relación no admitida "
                             f"(usar {', '.join(RELATIONS)}): {sheet.relation!r}")
        if number == 1 and sheet.relation != "advance":
            raise ValueError("deck_stage.document: la primera lámina no tiene una anterior; usá advance")
        if sheet.relation == "return" and level == 0:
            raise ValueError(f"deck_stage.document: lámina {number}, return necesita un detalle abierto antes")
        level += {"detail": 1, "return": -1}.get(sheet.relation, 0)
        levels.append(level)
    return levels


def section(sheet, number, level=0):
    """HTML de una lámina. `lead`, `body` y `sources` son fragmentos de confianza."""
    if sheet.tone not in TONES:
        raise ValueError(f"deck_stage.section: tono no admitido (usar {', '.join(TONES)}): {sheet.tone!r}")
    if not sheet.title.strip():
        raise ValueError(f"deck_stage.section: la lámina {number} necesita un título")
    if sheet.art and sheet.tone != "bold":
        raise ValueError(f"deck_stage.section: lámina {number}, art va en una portada con tone=\"bold\"")
    fragment = _keep_first(sheet.body)
    keys = re.findall(r'data-morph="([^"]+)"', sheet.art + fragment)
    repeated = sorted({key for key in keys if keys.count(key) > 1})
    if repeated:
        raise ValueError(f"deck_stage.section: la lámina {number} repite la clave de keep: {', '.join(repeated)}")
    lead = f'<p class="lead">{sheet.lead}</p>' if sheet.lead else ""
    body = f'<div class="body">{fragment}</div>' if fragment else ""
    sources = "".join(sheet.sources)
    footer = f'<footer class="sources" aria-label="Fuentes"><span>Fuentes</span>{sources}</footer>' if sources else ""
    art = f'<div class="cover-art" data-bleed aria-hidden="true">{sheet.art}</div>' if sheet.art else ""
    return (
        f'<section class="slide {sheet.tone}" data-slide data-level="{level}" '
        f'data-title="{html.escape(sheet.title)}" data-kicker="{html.escape(sheet.kicker)}" aria-labelledby="titulo-{number}">'
        f'{art}<header class="head"><h1 id="titulo-{number}" tabindex="-1">{html.escape(sheet.title, quote=False)}</h1>{lead}</header>'
        f'{body}{footer}</section>'
    )


def shell(*, title, brand, sections, count, kicker="", lang="es", fit="canvas", tools="", corner="", nav="", extra="",
          guide="", css=(), scripts=(), accent=""):
    """Completa la plantilla compartida. `css` y `scripts` son el contenido propio de cada skill.

    `accent` es el color de marca (#RRGGBB). El CSS deriva de él la portada, los tonos y la habitación.
    """
    if fit not in ("canvas", "fluid"):
        raise ValueError(f"deck_stage.shell: fit no admitido (usar canvas o fluid): {fit!r}")
    values = {
        "title": html.escape(title, quote=False), "brand": html.escape(brand, quote=False),
        "kicker": html.escape(kicker, quote=False), "lang": lang, "fit": fit, "count": count,
        "styles": styles(*((f":root{{--accent:{readable_accent(accent)}}}",) if accent else ()), *css), "sections": sections, "tools": tools,
        "corner": f'<div class="corner">{corner}</div>' if corner else "", "nav": nav, "extra": extra, "guide": guide,
        "scripts": "\n".join((read_asset("motion.js"), read_asset("stage.js"), *scripts)),
    }
    return PLACEHOLDER.sub(lambda match: values[match.group(1)], read_asset("stage.html"))


def document(sheets, *, brand, lang="es", guide="", css=(), scripts=(), accent=""):
    """Deck navegable: todas las láminas en un documento, así la cámara puede recorrerlas sin cortes."""
    sheets = list(sheets)
    if not sheets:
        raise ValueError("deck_stage.document: agregá al menos una lámina")
    sections = "\n".join(section(sheet, number, level)
                         for number, (sheet, level) in enumerate(zip(sheets, _levels(sheets)), 1))
    return shell(title=sheets[0].title, brand=brand, kicker=sheets[0].kicker, lang=lang, sections=sections,
                 count=f"1 / {len(sheets)}", nav=navigation(), guide=guide, accent=accent, css=css,
                 scripts=(*scripts, read_asset("sections.js")))


def standalone(sheet, number, total, *, brand, lang="es", guide="", css=(), scripts=(), accent=""):
    """Una lámina suelta para compartir por separado, con el mismo aspecto que en el deck."""
    return shell(title=sheet.title, brand=brand, kicker=sheet.kicker, lang=lang, sections=section(sheet, number),
                 count=f"{number} / {total}", guide=guide, css=css, scripts=scripts, accent=accent)
