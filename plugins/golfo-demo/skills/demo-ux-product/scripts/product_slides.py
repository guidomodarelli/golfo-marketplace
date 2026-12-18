"""Construye una presentación local con traducciones y capturas provistas por el autor."""

import base64
import json
import runpy
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "product-slides.html"
DECK_COMPONENTS = TEMPLATE.parents[2] / "demo-tech-deck" / "scripts" / "deck_components.py"
LANGUAGES = ("es", "pt-BR")
OUTCOMES = ("success", "error")


def _image_uri(path):
    data = Path(path).read_bytes()
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    else:
        raise ValueError(f"Captura inválida en {path}. Usá PNG o JPEG.")
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def _prepare(slide, number):
    """Incluye solo campos públicos y exige una explicación si falta evidencia."""
    kind = slide.get("kind")
    if kind not in (*OUTCOMES, "intro", "closing", "step"):
        raise ValueError(f"Slide {number}: tipo desconocido {kind!r}")
    result = {"kind": kind}
    fields = ["title", "body"]
    if any("action" in slide.get(language, {}) for language in LANGUAGES if isinstance(slide.get(language), dict)):
        fields.append("action")
    if slide.get("image"):
        result["image"] = _image_uri(slide["image"])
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


def render(slides):
    """Devuelve HTML autónomo. Las imágenes se leen desde el directorio de ejecución."""
    prepared = [_prepare(slide, number) for number, slide in enumerate(slides, 1)]
    if not prepared:
        raise ValueError("Agregá al menos una diapositiva a la presentación.")
    # Evita que el texto de una captura o título pueda cerrar el bloque de datos.
    payload = json.dumps(prepared, ensure_ascii=False).replace("<", "\\u003c")
    # Las dos skills viajan juntas. Solo se incorpora el CSS, sin el JS ni los paneles técnicos.
    styles = runpy.run_path(str(DECK_COMPONENTS))["CSS"]
    template = TEMPLATE.read_text(encoding="utf-8").replace("/*deck-css*/", styles)
    return template.replace("<!--slides-->", payload)
