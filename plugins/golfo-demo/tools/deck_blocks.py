"""Bloques declarativos que comparten las presentaciones de golfo-demo.

Cada función recibe datos y devuelve un fragmento HTML. El texto se escapa; los parámetros terminados en `_html` y
los fragmentos que componen `columns` y `stack` son HTML de confianza. Los errores nombran el bloque y el valor.
Solo usa la librería estándar de Python (3.9 o posterior).
"""
import base64
import html
from pathlib import Path

from deck_stage import automatic_key, keep  # noqa: F401  (keep es parte de esta API)

IMAGE_SIGNATURES = ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"))
MAX_LAYERS = 5


def invalid(block, problem, value):
    """Arma el ValueError común: bloque, problema y valor rechazado (truncado)."""
    shown = repr(value)
    if len(shown) > 80:
        shown = shown[:77] + "..."
    return ValueError(f"{block}: {problem}: {shown}")


def _require_items(block, items, limit=None):
    items = list(items)
    if not items:
        raise invalid(block, "se necesita al menos un elemento", items)
    if limit and len(items) > limit:
        raise invalid(block, f"admite hasta {limit} elementos para que se lean", len(items))
    return items


def esc(text):
    return html.escape(text, quote=False)


def code(value):
    """Envuelve texto escapado en código en línea."""
    return f'<code>{esc(value)}</code>'


def callout(text="", *, warning=False, body_html=""):
    """Nota informativa o de advertencia. body_html admite fragmentos confiables."""
    style = "note warn" if warning else "note"
    return f'<aside class="{style}">{body_html or esc(text)}</aside>'


def card(title, body_html):
    """Bloque con título escapado y contenido compuesto por otros componentes. No dibuja un recuadro."""
    return f'<div class="card"><h2>{esc(title)}</h2>{body_html}</div>'


def chips(*labels, html_labels=()):
    """Grupo de etiquetas. html_labels admite fragmentos confiables como code()."""
    items = (*map(esc, labels), *html_labels)
    cells = "".join(f'<span class="chip">{item}</span>' for item in items)
    return f'<div class="chips">{cells}</div>'


def columns(left, right, *, wide_right=False):
    """Compone dos columnas con fragmentos HTML de la biblioteca."""
    variant = " offset" if wide_right else ""
    return f'<div class="cols c2{variant}">{left}{right}</div>'


def stack(*fragments, title="", subtitle="", compact=False):
    """Apila fragmentos con un encabezado opcional y espaciado regular o compacto."""
    variant = " compact" if compact else ""
    detail = f' <span>{esc(subtitle)}</span>' if title and subtitle else ""
    heading = f'<h2 class="stack-title">{esc(title)}{detail}</h2>' if title else ""
    return f'<div class="deck-stack{variant}">{heading}{"".join(fragments)}</div>'


def image_uri(path):
    """Lee un PNG o JPEG local y lo devuelve como data URI, para que la presentación no dependa del archivo."""
    data = Path(path).read_bytes()
    for signature, mime in IMAGE_SIGNATURES:
        if data.startswith(signature):
            return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
    raise ValueError(f"Captura inválida en {path}. Usá PNG o JPEG.")


def figure(path, alt, caption=""):
    """Imagen local incrustada. La misma imagen en dos láminas se transforma con continuidad."""
    if not alt.strip():
        raise invalid("figure", "falta el texto alternativo que describe la imagen", str(path))
    note = f"<figcaption>{esc(caption)}</figcaption>" if caption else ""
    key = automatic_key("shot", Path(path).read_bytes())
    return f'<figure class="picture"><img alt="{html.escape(alt)}" src="{image_uri(path)}"{key}>{note}</figure>'


def drawing(svg, alt=""):
    """Dibujo SVG hecho para el tema. `svg` es HTML de confianza. Sin `alt` es decorativo."""
    if not svg.lstrip().startswith("<svg"):
        raise invalid("drawing", "se esperaba un elemento <svg>", svg)
    access = f'role="img" aria-label="{html.escape(alt)}"' if alt.strip() else 'aria-hidden="true"'
    return f'<div class="drawing" {access}>{svg}</div>'


def emblem(text):
    """Número o signo gigante para el `art` de una portada sin imagen."""
    if not 1 <= len(text.strip()) <= 3:
        raise invalid("emblem", "usá de 1 a 3 caracteres: se lee como una forma", text)
    return f'<div class="emblem">{esc(text.strip())}</div>'


def distance(start_html, end_html, label):
    """Dos dibujos separados por una línea con lo que hay entre ellos: una distancia, un plazo, un costo."""
    return f'<div class="distance">{start_html}<span>{esc(label)}</span>{end_html}</div>'


def focus_lines(block, lines, wanted):
    """Envuelve las líneas elegidas, numeradas desde uno. Las demás se apagan por CSS."""
    lines, wanted = list(lines), set(wanted)
    unknown = sorted(number for number in wanted if type(number) is not int or not 1 <= number <= len(lines))
    if unknown:
        raise invalid(block, f"focus admite líneas de 1 a {len(lines)}", unknown)
    # El salto va dentro del bloque resaltado: uno afuera agregaría un renglón vacío.
    return "".join(f'<span class="focus">{line}\n</span>' if number in wanted else line + "\n"
                   for number, line in enumerate(lines, 1)).rstrip("\n")


def points(items):
    """Lista de ideas: cada elemento es (título, detalle)."""
    rows = "".join(f"<li><h2>{esc(title)}</h2><p>{esc(detail)}</p></li>"
                   for title, detail in _require_items("points", items, 4))
    return f'<ol class="points">{rows}</ol>'


def metric(value, label, note=""):
    """Un dato que sostiene la lámina entera, con su lectura al lado."""
    detail = f'<p class="metric-note">{esc(note)}</p>' if note else ""
    return f'<div class="metric"><strong>{esc(value)}</strong><div><p>{esc(label)}</p>{detail}</div></div>'


def bars(rows, *, unit="", highlight=()):
    """Barras desde cero: cada fila es (nombre, número). `highlight` lista los nombres que importan.

    Una barra con el mismo nombre en dos láminas cambia de largo a la vista, así se nota el cambio de escala.
    """
    rows = _require_items("bars", rows, 7)
    for name, value in rows:
        if type(value) not in (int, float) or value < 0:
            raise invalid("bars", f"{name!r} necesita un número mayor o igual a cero", value)
    unknown = set(highlight) - {name for name, _ in rows}
    if unknown:
        raise invalid("bars", "highlight nombra filas que no existen", sorted(unknown))
    largest = max(value for _, value in rows) or 1
    cells = []
    for name, value in rows:
        variant = " strong" if name in highlight else ""
        shown = f"{value:g}".replace(".", ",") + (f" {unit}" if unit else "")
        cells.append(
            f'<li class="bar-row{variant}"><span>{esc(name)}</span><span class="bar-track">'
            f'<i class="bar-fill" data-morph-kind="stretch" style="width:{value / largest * 100:.2f}%"{automatic_key("bar", name)}></i>'
            f'<b>{esc(shown)}</b></span></li>'
        )
    return f'<ul class="bars">{"".join(cells)}</ul>'


def timeline(steps):
    """Pasos en orden sobre una línea: cada uno es (momento, qué pasa)."""
    cells = "".join(f"<li><b>{esc(moment)}</b><p>{esc(event)}</p></li>"
                    for moment, event in _require_items("timeline", steps, 5))
    return f'<div class="timeline"><i aria-hidden="true"></i><ol>{cells}</ol></div>'


def layers(items):
    """Capas de afuera hacia adentro o de arriba hacia abajo: cada una es (nombre, detalle).

    Los planos se separan en 3D para mostrar que están apilados. Los nombres quedan de frente, en el mismo orden.
    """
    items = _require_items("layers", items, MAX_LAYERS)
    planes = "".join(f'<i style="--level:{len(items) - 1 - position};--tone:{position}"></i>'
                     for position in range(len(items)))
    names = "".join(f'<li style="--tone:{position}"><h2>{esc(name)}</h2><p>{esc(detail)}</p></li>'
                    for position, (name, detail) in enumerate(items))
    return (f'<div class="layers" style="--count:{len(items)}"><div class="planes" aria-hidden="true"><div>{planes}</div></div>'
            f"<ol>{names}</ol></div>")


def table(headers, rows, *, focus=None):
    """Tabla de texto con una línea entre filas. `focus` es el número de la fila que se explica."""
    headers, rows = _require_items("table", headers), _require_items("table", rows)
    for row in rows:
        if len(row) != len(headers):
            raise invalid("table", f"cada fila necesita {len(headers)} celdas", row)
    if focus is not None and (type(focus) is not int or not 1 <= focus <= len(rows)):
        raise invalid("table", f"focus admite una fila de 1 a {len(rows)}", focus)
    head = "".join(f'<th scope="col">{esc(header)}</th>' for header in headers)
    body = "".join(('<tr class="focus">' if number == focus else "<tr>") + "".join(f"<td>{esc(cell)}</td>" for cell in row) + "</tr>"
                   for number, row in enumerate(rows, 1))
    return f'<table class="deck-table"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def quote(text, source):
    """Cita textual. La fuente es obligatoria."""
    if not source.strip():
        raise invalid("quote", "falta la fuente de la cita", text)
    return f'<figure class="quote"><blockquote>{esc(text)}</blockquote><figcaption>{esc(source)}</figcaption></figure>'


def code_block(text, label="", *, focus=()):
    """Código en un panel oscuro. `focus` lista los números de las líneas que se explican."""
    bar = f'<div class="bar"><span class="meta">{esc(label)}</span></div>' if label else ""
    return f'<div class="api">{bar}<pre>{focus_lines("code_block", esc(text).split(chr(10)), focus)}</pre></div>'
