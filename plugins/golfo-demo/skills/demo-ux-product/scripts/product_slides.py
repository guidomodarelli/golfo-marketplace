"""Construye una presentación local con traducciones y capturas provistas por el autor."""

import base64
import json
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "product-slides.html"
STYLESHEET = Path(__file__).resolve().parents[3] / "assets" / "deck.css"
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


def render(slides):
    """Devuelve HTML autónomo. Las imágenes se leen desde el directorio de ejecución."""
    slides = list(slides)
    prepared = []
    for number, slide in enumerate(slides, 1):
        item = _prepare(slide, number)
        item["choices"] = _choices(slide, number, len(slides))
        prepared.append(item)
    if not prepared:
        raise ValueError("Agregá al menos una diapositiva a la presentación.")
    # Evita que el texto de una captura o título pueda cerrar el bloque de datos.
    payload = json.dumps(prepared, ensure_ascii=False).replace("<", "\\u003c")
    styles = STYLESHEET.read_text(encoding="utf-8")
    template = TEMPLATE.read_text(encoding="utf-8").replace("/*deck-css*/", "\n" + styles)
    for asset in ("interaction.css", "interaction.js"):
        source = TEMPLATE.with_name(asset).read_text(encoding="utf-8")
        template = template.replace(f"/*{asset}*/", source)
    return template.replace("<!--slides-->", payload)
