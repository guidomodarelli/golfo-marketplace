"""Construye una presentación local con traducciones y capturas provistas por el autor."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import deck_stage  # noqa: E402
from deck_blocks import image_uri  # noqa: E402

ASSETS = Path(__file__).resolve().parents[1] / "assets"
LANGUAGES = ("es", "pt-BR")
OUTCOMES = ("success", "error")
# Lo que entra en el tablero a 1280 × 720 sin achicar el texto.
BOARD_LIMIT = 10
# Cómo se muestra un resultado: se corre delante de la audiencia, se simula, ya se grabó o falta ensayarlo.
MODES = ("live", "simulated", "recorded", "pending")


def _prepare(slide, number):
    """Incluye solo campos públicos y exige una explicación si falta evidencia."""
    kind = slide.get("kind")
    if kind not in (*OUTCOMES, "intro", "closing", "step", "cases"):
        raise ValueError(f"Slide {number}: tipo desconocido {kind!r}")
    result = {"kind": kind}
    if "mode" in slide:
        if kind not in OUTCOMES or slide["mode"] not in MODES:
            raise ValueError(f"Slide {number}: mode va en un caso de éxito o error y admite {', '.join(MODES)}: {slide['mode']!r}")
        result["mode"] = slide["mode"]
    fields = ["title", "body"]
    if any("action" in slide.get(language, {}) for language in LANGUAGES if isinstance(slide.get(language), dict)):
        fields.append("action")
    if slide.get("image"):
        result["image"] = image_uri(slide["image"])
        fields.extend(("alt", "source"))
    elif kind in OUTCOMES:
        fields.append("reason")
    for language in LANGUAGES:
        copy = slide.get(language, {})
        result[language] = {}
        for field in fields:
            value = copy.get(field) if isinstance(copy, dict) else None
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Slide {number}: completá {language}.{field}")
            result[language][field] = value.strip()
    return result


def _check_board(slides):
    """El tablero anticipa los casos: necesita uno que salga bien y uno que falle, y va antes que ellos."""
    kinds = [slide["kind"] for slide in slides]
    boards = [number for number, kind in enumerate(kinds, 1) if kind == "cases"]
    if len(boards) > 1:
        raise ValueError(f"Slide {boards[1]}: la demo admite un solo tablero de casos")
    if boards and (set(OUTCOMES) - set(kinds[boards[0]:]) or set(OUTCOMES) & set(kinds[:boards[0]])):
        raise ValueError(f"Slide {boards[0]}: el tablero va antes de los casos y necesita al menos uno de éxito y uno de error")
    for kind in OUTCOMES if boards else ():
        if kinds.count(kind) > BOARD_LIMIT:
            raise ValueError(f"Slide {boards[0]}: hay {kinds.count(kind)} casos {kind!r} y el tablero admite {BOARD_LIMIT}. "
                             "Dividí la demo por parte de la feature, con un tablero en cada una")


def _choices(slide, number, total):
    """Los destinos se numeran desde uno. Los puntos son fracciones de la imagen original."""
    choices = slide.get("choices", [])
    if not isinstance(choices, list):
        raise ValueError(f"Slide {number}: choices debe ser una lista")
    result = []
    for position, choice in enumerate(choices, 1):
        context = f"Slide {number}, opción {position}"
        target = choice.get("target") if isinstance(choice, dict) else None
        if type(target) is not int or target == number or not 1 <= target <= total:
            raise ValueError(f"{context}: destino inválido, elegí otra slide entre 1 y {total}")
        public = {"target": target}
        for language in LANGUAGES:
            label = choice.get(language)
            if not isinstance(label, str) or not label.strip():
                raise ValueError(f"{context}: falta el texto en {language}")
            public[language] = label.strip()
        if "point" in choice:
            point = choice["point"]
            if (not slide.get("image") or not isinstance(point, (tuple, list)) or len(point) != 2
                    or not all(type(value) in (float, int) and 0 <= value <= 1 for value in point)):
                raise ValueError(f"{context}: point requiere una imagen y dos coordenadas entre 0 y 1")
            public["point"] = point
        result.append(public)
    return result


def render(slides, *, brand="Demo", accent=""):
    """Devuelve HTML autónomo. `accent` es el color de marca (#RRGGBB). Las imágenes se leen desde el directorio de ejecución."""
    slides = list(slides)
    prepared = []
    for number, slide in enumerate(slides, 1):
        item = _prepare(slide, number)
        item["choices"] = _choices(slide, number, len(slides))
        prepared.append(item)
    if not prepared:
        raise ValueError("Agregá al menos una diapositiva a la presentación.")
    _check_board(prepared)
    # Evita que el texto de una captura o título pueda cerrar el bloque de datos.
    payload = json.dumps(prepared, ensure_ascii=False).replace("<", "\\u003c")
    template = (ASSETS / "product-slides.html").read_text(encoding="utf-8")
    scene, rest = template.split("<!--tools-->")
    tools, rest = rest.split("<!--corner-->")
    corner, extra = rest.split("<!--extra-->")
    own = {name: (ASSETS / name).read_text(encoding="utf-8") for name in ("interaction.css", "interaction.js")}
    return deck_stage.shell(
        title=prepared[0]["es"]["title"], brand=brand, accent=accent, sections=scene, count=f"1 / {len(prepared)}", fit="fluid",
        tools=tools, corner=corner, nav=deck_stage.navigation(), extra=extra.replace("{{slides}}", payload),
        css=(own["interaction.css"],), scripts=(own["interaction.js"],))
