"""Verifica un deck generado con deck_components antes de entregarlo.

Uso: python3 -B -I scripts/check_deck.py <carpeta-del-deck>

La carpeta contiene slides/*.html y, opcionalmente, titles.json. Comprueba:
- cada slide es autocontenida: no carga imágenes, estilos, scripts ni fuentes desde la red ni
  desde archivos locales; solo admite recursos incrustados como data URI, también en cada
  candidato de srcset (imágenes JPEG, PNG, WebP, GIF, AVIF o SVG en base64);
- cada slide tiene un único lienzo, un <title> y el contador «n / total» correcto;
- titles.json, si existe, coincide en cantidad y orden con los <title>;
- no quedan secretos en el texto: tokens Bearer, cookies, JWT, claves de AWS, GitHub o API,
  ni URLs firmadas. Usá placeholders como <TOKEN> o $TOKEN en su lugar.

Sale con 0 si el deck está listo y con 1 si encontró problemas (uno por línea en stderr).
No revisa desbordes visuales: eso requiere abrir las slides en un navegador a 1280x720.
Solo usa la librería estándar de Python (3.9 o posterior).
"""
import argparse
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from typing import List, NamedTuple

DATA_URI = re.compile(r"data:[\w/+.-]+;base64,[A-Za-z0-9+/=]+")
TITLE = re.compile(r"<title>(.*?)</title>", re.S)
COUNTER = re.compile(r'<span class="count">(\d+) / (\d+)</span>')
SLIDE_SECTION = re.compile(r"<section\b[^>]*\bdata-slide\b")
# Cualquier recurso que no esté incrustado (remoto o archivo local) rompe la slide al compartirla sola.
RESOURCE_REFERENCES = (
    ("recurso en src sin incrustar", re.compile(r"""\bsrc\s*=\s*["']?\s*(?!data:)[^"'\s>]""", re.I)),
    ("<link> a un archivo o URL", re.compile(r"""<link\b[^>]*\bhref\s*=\s*["']?\s*(?!data:)[^"'\s>]""", re.I)),
    ("@import en CSS", re.compile(r"@import\b", re.I)),
    ("url() de CSS sin incrustar", re.compile(r"""url\(\s*["']?\s*(?!data:|#)[^"')\s]""", re.I)),
)
EMBEDDED_IMAGE = re.compile(r"data:image/(?:jpeg|png|webp|gif|avif|svg\+xml);base64,[A-Za-z0-9+/=]+$", re.I)
HTML_TAG = re.compile(r"<[^>]+>")
INLINE_TAG = re.compile(r"</?(?:span|wbr)\b[^>]*>", re.I)
# CSS real de la slide: bloques <style> (los atributos style= ya están dentro de las etiquetas).
STYLE_BLOCK = re.compile(r"<style\b[^>]*>(.*?)</style>", re.I | re.S)
# Valor de un header: un placeholder <TOKEN> entero o texto hasta un espacio, comilla o etiqueta HTML.
HEADER_VALUE = r"(<[^<>\s]*>|[^\s'\"\\<>;]+)"
PLACEHOLDER = re.compile(r"^(?:<[^>]*>|\$\{?\w+\}?|\{\{.*\}\}|x{3,}|\*{3,}|\.{3}|…|redacted|placeholder)$", re.I)
SECRET_PATTERNS = (
    ("token Bearer", re.compile(r"\bBearer\s+" + HEADER_VALUE, re.I)),
    # La comilla opcional cubre el header dentro de un JSON: «"X-Api-Key": "valor"».
    ("header de API key", re.compile(r"\b(?:X-Api-Key|Api-Key|X-Auth-Token)[\"']?\s*:\s*[\"']?" + HEADER_VALUE, re.I)),
    ("JWT", re.compile(r"\b(eyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]+)")),
    ("clave de acceso de AWS", re.compile(r"\b((?:AKIA|ASIA)[0-9A-Z]{16})\b")),
    ("token de GitHub", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b")),
    ("clave de API sk-", re.compile(r"\b(sk-[A-Za-z0-9_-]{20,})\b")),
    # Se captura solo el valor de la firma, así un placeholder («=$SIGNATURE», «=redacted») pasa.
    ("URL firmada", re.compile(r"[?&](?:X-Amz-Signature|X-Goog-Signature|Signature|sig)=([^&\s'\"<>]+)", re.I)),
)


# Un header Cookie lleva pares nombre=valor separados por «;»: cada valor se evalúa por separado.
# Un valor entre comillas dobles es una unidad: la comilla no corta el header.
COOKIE_HEADER = re.compile(r"\b(?:Set-)?Cookie[\"']?\s*:\s*((?:\"[^\"\r\n]*\"|[^\r\n'\"\\])+)", re.I)
COOKIE_ATTRIBUTES = {"path", "domain", "expires", "max-age", "samesite", "secure", "httponly", "partitioned"}


def srcset_urls(value):
    """Devuelve las URL de un srcset según el algoritmo de HTML: la URL llega hasta el primer espacio.

    Una data URI lleva comas adentro («data:image/png;base64,…»), así que no se puede cortar por coma.
    """
    urls, position = [], 0
    while position < len(value):
        while position < len(value) and (value[position].isspace() or value[position] == ","):
            position += 1
        start = position
        while position < len(value) and not value[position].isspace():
            position += 1
        url = value[start:position]
        if not url:
            break
        stripped = url.rstrip(",")
        urls.append(stripped)
        if stripped != url:
            continue  # la coma final cierra el candidato sin descriptores
        depth = 0
        while position < len(value):  # descriptores («2x», «640w») hasta la coma del candidato
            character = value[position]
            depth += character == "("
            depth -= character == ")"
            position += 1
            if character == "," and depth <= 0:
                break
    return urls


class _SrcsetCollector(HTMLParser):
    """Junta los srcset reales de <img> y <source>; un «srcset=» escrito dentro de otro atributo no cuenta."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.values = []

    def handle_starttag(self, tag, attrs):
        if tag in ("img", "source"):
            self.values += [value or "" for name, value in attrs if name == "srcset"]

    handle_startendtag = handle_starttag


def _srcset_problems(location, raw):
    """Informa cada candidato de srcset que no es una imagen incrustada en un formato soportado."""
    problems = []
    collector = _SrcsetCollector()
    collector.feed(raw)
    collector.close()
    for value in collector.values:
        for url in srcset_urls(value):
            if EMBEDDED_IMAGE.match(url):
                continue
            if url.lower().startswith("data:"):
                detail = f"srcset con una data URI de formato no soportado ({url[:30]}…): usá JPEG, PNG, WebP, GIF, AVIF o SVG en base64"
            else:
                detail = f"srcset con un recurso sin incrustar ({url[:60]}): la slide debe ser autocontenida"
            problems.append(Problem(location, detail))
    return problems


class Problem(NamedTuple):
    location: str
    message: str


def _mask(value):
    """Muestra solo el inicio del valor para ubicarlo sin volver a filtrarlo en el log."""
    return f"{value[:4]}…({len(value)} caracteres)"


def _cookie_values(text):
    """Devuelve los valores de cookie de cada header Cookie/Set-Cookie, sin los atributos de Set-Cookie."""
    for match in COOKIE_HEADER.finditer(text):
        for pair in match.group(1).split(";"):
            name, separator, value = pair.strip().partition("=")
            if not separator or name.strip().lower() in COOKIE_ATTRIBUTES:
                continue
            yield value.strip().strip('"').strip()


def _secret_problems(location, texts):
    """Busca secretos en cada vista del HTML (texto visible y atributos como data-curl).

    El mismo valor suele aparecer en el panel visible y en el cURL copiable: se informa una vez.
    """
    problems, seen = [], set()

    def report(label, value):
        if not value or PLACEHOLDER.match(value) or (label, value) in seen:
            return
        seen.add((label, value))
        problems.append(Problem(location, f"posible {label}: {_mask(value)}; usá un placeholder"))

    for text in texts:
        for label, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(text):
                report(label, match.group(1))
        for value in _cookie_values(text):
            report("header Cookie", value)
    return problems


def check_slide(path, expected_index, expected_total):
    """Devuelve los problemas de una slide y su <title>."""
    location = str(path)
    raw = path.read_text(encoding="utf-8")
    without_images = DATA_URI.sub("data:,", raw)
    problems = []
    sections = len(SLIDE_SECTION.findall(raw))
    if sections != 1:
        problems.append(Problem(location, f"se esperaba un lienzo <section data-slide> y hay {sections}"))
    titles = TITLE.findall(raw)
    title = html.unescape(titles[0]).strip() if titles else ""
    if not title:
        problems.append(Problem(location, "falta el <title> o está vacío"))
    counter = COUNTER.search(raw)
    if not counter:
        problems.append(Problem(location, "falta el contador «n / total»"))
    elif (int(counter.group(1)), int(counter.group(2))) != (expected_index, expected_total):
        problems.append(Problem(
            location,
            f"el contador dice {counter.group(1)} / {counter.group(2)} y se esperaba {expected_index} / {expected_total}",
        ))
    # Solo el markup y el CSS que el navegador carga: un ejemplo de payload escapado
    # («&lt;img src=…&gt;» dentro de un panel) es texto, no una dependencia.
    rendered_markup = "\n".join(HTML_TAG.findall(without_images) + STYLE_BLOCK.findall(without_images))
    for label, pattern in RESOURCE_REFERENCES:
        if pattern.search(rendered_markup):
            problems.append(Problem(location, f"{label}: la slide debe ser autocontenida (incrustá el recurso como data URI)"))
    problems += _srcset_problems(location, raw)
    # Texto visible (sin etiquetas, así «<span>X-Api-Key</span>: valor» queda «X-Api-Key: valor»)
    # y HTML completo decodificado (para los atributos, como el cURL de data-curl).
    # <span> y <wbr> son de línea y se quitan sin separar; el resto de las etiquetas deja un salto
    # de línea, así el texto de dos elementos vecinos no se pega (una firma seguida del botón).
    visible_text = html.unescape(HTML_TAG.sub("\n", INLINE_TAG.sub("", without_images)))
    problems += _secret_problems(location, (visible_text, html.unescape(without_images)))
    return problems, title


def check_deck(deck_dir: Path) -> List[Problem]:
    """Verifica la carpeta de un deck y devuelve la lista de problemas (vacía si está listo)."""
    slides_dir = deck_dir / "slides"
    slides = sorted(slides_dir.glob("*.html"))
    if not slides:
        return [Problem(str(slides_dir), "no hay slides *.html")]
    problems, titles = [], []
    for index, slide_path in enumerate(slides, 1):
        slide_problems, title = check_slide(slide_path, index, len(slides))
        problems += slide_problems
        titles.append(title)
    titles_path = deck_dir / "titles.json"
    if titles_path.exists():
        try:
            listed = json.loads(titles_path.read_text(encoding="utf-8"))
        except ValueError as parse_error:
            problems.append(Problem(str(titles_path), f"JSON inválido: {parse_error}"))
        else:
            if listed != titles:
                problems.append(Problem(
                    str(titles_path),
                    f"no coincide con los <title> de las slides: {listed!r} vs {titles!r}",
                ))
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description="Verifica que un deck de demo-tech-deck esté listo para entregar.")
    parser.add_argument("deck_dir", type=Path, help="Carpeta con slides/ y, opcionalmente, titles.json.")
    deck_dir = parser.parse_args(argv).deck_dir
    problems = check_deck(deck_dir)
    for problem in problems:
        print(f"✗ {problem.location}: {problem.message}", file=sys.stderr)
    if problems:
        print(f"check_deck: {len(problems)} problema(s) en {deck_dir}", file=sys.stderr)
        return 1
    count = len(list((deck_dir / "slides").glob("*.html")))
    print(f"✓ check_deck: {count} slides autocontenidas, sin secretos y con títulos consistentes en {deck_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
