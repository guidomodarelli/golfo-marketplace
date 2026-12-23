"""Componentes para diapositivas de demo técnica (1280x720): panel de pedido HTTP,
panel de respuesta con estado, JSON resaltado, botón «Copiar cURL» y marco de diapositiva.

Uso: importar el módulo, llamar a `configure(...)` una vez, declarar cada diapositiva con `Slide(...)`
y escribir el deck con `write_deck(...)`. Solo usa la librería estándar de Python (3.9 o posterior). Los errores de entrada se informan con
`ValueError` y un mensaje que nombra la función y el valor rechazado.
"""
import base64
from datetime import datetime
import html
import json
import re
import shlex
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import deck_stage  # noqa: E402
from deck_blocks import (  # noqa: E402,F401  (los bloques comunes son parte de esta API)
    callout, card, chips, code, columns, distance, drawing, emblem, esc, focus_lines, invalid, stack,
)

HTTP_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
EVIDENCE_LABELS = {"real": "Ejemplo real", "contract": "Contrato"}
FLOW_TONES = ("ok", "warn", "bad")
CAPTURE_ENVIRONMENTS = ("dev", "lab", "qa", "release", "staging", "test")
CAPTURE_FIELDS = ("status", "method", "environment", "captured_at", "body_retained", "body_received")
BLOCKED_STATUSES = (401, 403)
JPEG_SIGNATURE = b"\xff\xd8\xff"
URL_PATTERN = re.compile(r"(https?://[^/?#\s]+)(/[^?#\s]*)?(\?[^#\s]*)?$")


def _invalid(function_name, problem, value):
    return invalid(f"deck_components.{function_name}", problem, value)


def _require_method(function_name, method):
    if method not in HTTP_METHODS:
        raise _invalid(function_name, f"método HTTP no admitido (usar {', '.join(HTTP_METHODS)})", method)


class FlowStep(NamedTuple):
    title: str
    service: str
    endpoint: str


class FlowOutcome(NamedTuple):
    tone: str
    title: str
    description: str
    screen: str
    is_new: bool = False


class ScreenControl(NamedTuple):
    number: int
    title: str
    description: str
    primary: bool = False
    description_html: str = ""


class Endpoint(NamedTuple):
    step: str
    action: str
    method: str
    path: str
    service: str
    evidence: str
    focus: bool = False


class DataLink(NamedTuple):
    """Un dato que viaja entre pasos: de dónde sale y qué pedido o decisión alimenta."""

    value: str
    source: str
    target: str
    note: str = ""
    focus: bool = False


class Track(NamedTuple):
    path: str
    kind: str
    description: str
    is_new: bool = False
    description_html: str = ""
    focus: bool = False


# Se fijan con configure(); los valores por defecto evitan errores si se olvida llamarla.
TOTAL = 1
BLOB = ""
BRAND = "DEMO"
ACCENT = ""
# Las láminas técnicas pasan enteras: con menos cambio que seguir, el paso es más corto que en las otras presentaciones.
PACE = ":root{--travel-time:600ms}"


def configure(total, blob_base, brand="DEMO", accent=""):
    """Configura el marco del deck una vez.

    total: cantidad de diapositivas, para el contador «n / total».
    blob_base: prefijo HTTPS de las fuentes que arma `link` (p. ej. la URL blob de un commit), o "".
    brand: texto de la marca al pie de la lámina.
    accent: color de marca (#RRGGBB) del que salen la portada y los acentos. Vacío usa el azul del sistema.
    """
    global TOTAL, BLOB, BRAND, ACCENT
    if type(total) is not int or total <= 0:
        raise _invalid("configure", "total debe ser un entero positivo", total)
    TOTAL, BLOB, BRAND, ACCENT = total, blob_base, brand, accent and deck_stage.readable_accent(accent)


FORMAT_GUIDE = """<!-- DEMO_TECH_DECK_FORMAT_GUIDE
Láminas claras dentro de un espacio 3D oscuro. Lienzo 1280x720, texto #0B1220, un solo color de marca.
Estructura: título, contenido y fuentes en la lámina; marca, recorrido y contador al pie.
Endpoints: panel de pedido HTTP (método, URL, headers, body, botón Copiar cURL) y panel de respuesta con estado.
Etiquetas: REAL = respaldado por una captura HTTP; CONTRATO = tomado del código y sus tests.
Conservar el español, la densidad y estos componentes en las diapositivas nuevas.
END_DEMO_TECH_DECK_FORMAT_GUIDE -->"""

SCRIPT = """(function(){
  function legacyCopy(text){var area=document.createElement('textarea');area.value=text;area.style.position='fixed';area.style.opacity='0';document.body.appendChild(area);area.select();var ok=false;try{ok=document.execCommand('copy');}catch(copyError){ok=false;}area.remove();return ok;}
  function copyText(text){
    if(navigator.clipboard&&navigator.clipboard.writeText){return navigator.clipboard.writeText(text).then(function(){return true;},function(){return legacyCopy(text);});}
    return Promise.resolve(legacyCopy(text));
  }
  document.addEventListener('click',function(event){
    var button=event.target.closest('[data-curl]');if(!button){return;}
    copyText(button.getAttribute('data-curl')).then(function(ok){
      var original=button.getAttribute('data-label')||button.textContent;button.setAttribute('data-label',original);
      button.textContent=ok?'Copiado ✓':'Seleccioná y copiá';button.classList.toggle('done',ok);
      setTimeout(function(){button.textContent=original;button.classList.remove('done');},1800);
    });
  });
})();"""


def _new_label(is_new):
    return '<span class="tag pr">Nuevo</span>' if is_new else ""


def _path_label(path):
    return f'<span class="path">{esc(path)}</span>'


def _endpoint_code(endpoint):
    """Separa «MÉTODO /ruta» para que solo la ruta viaje entre láminas. Otro texto queda como código simple."""
    method, separator, path = endpoint.partition(" ")
    if not separator or method not in HTTP_METHODS:
        return code(endpoint)
    return f'<code>{method} {_path_label(path)}</code>'


def route_art(method, path):
    """Portada con la ruta principal en grande, cortada por el borde."""
    _require_method("route_art", method)
    if not path.startswith("/"):
        raise _invalid("route_art", "la ruta empieza con «/»", path)
    return f'<div class="banner"><small>{method}</small>{_path_label(path)}</div>'


def _row(*classes):
    """Abre una fila con las clases activas."""
    names = " ".join(name for name in classes if name)
    return f'<tr class="{names}">' if names else "<tr>"


def flow_overview(steps, decision, outcomes, *, legend=True):
    """Muestra FlowStep en orden y bifurcaciones FlowOutcome. Tonos: ok, warn, bad."""
    logical_steps = []
    for number, step in enumerate(steps, 1):
        logical_steps.append(
            f'<div class="step"><span class="num">{number}</span><div>'
            f'<span class="tag logic">Paso lógico</span><h3>{esc(step.title)}</h3>'
            f'<div class="svc">{esc(step.service)}</div>{_endpoint_code(step.endpoint)}</div></div>'
        )
    branches = []
    for outcome in outcomes:
        if outcome.tone not in FLOW_TONES:
            raise _invalid("flow_overview", "tono no admitido (usar ok, warn o bad)", outcome.tone)
        branches.append(
            f'<div class="out {outcome.tone}"><div class="outhead">'
            f'<b>{esc(outcome.title)}</b>{_new_label(outcome.is_new)}</div>'
            f'<p>{esc(outcome.description)}</p><div class="visual">'
            f'<span class="tag visual">Paso visual</span> {esc(outcome.screen)}</div></div>'
        )
    arrows = '<span class="arrow" aria-hidden="true"></span>'.join(logical_steps)
    guide = (
        '<div class="legend"><span class="tag logic">Paso lógico</span> prepara, decide o consulta '
        '<span class="tag visual">Paso visual</span> pantalla o redirección</div>'
        if legend else ""
    )
    return (
        f'<div class="body-flow"><div class="steps">{arrows}</div>'
        f'<span class="decision">{esc(decision)}</span><div class="outs">{"".join(branches)}</div>{guide}</div>'
    )


def annotated_screen(screenshot, controls, *, thumbnails=(), context=""):
    """Compone una captura de device_screenshot() y sus ScreenControl numerados."""
    actions = []
    for control in controls:
        primary = " main" if control.primary else ""
        description = control.description_html or esc(control.description)
        actions.append(
            f'<div class="exit{primary}"><span class="n">{esc(str(control.number))}</span>'
            f'<div><h2>{esc(control.title)}</h2><p>{description}</p></div></div>'
        )
    side = f'<div class="side">{"".join(thumbnails)}</div>' if thumbnails else ""
    variant = "" if thumbnails else " no-thumbnails"
    note = callout(context) if context else ""
    return (
        f'<div class="stage-shot{variant}">{screenshot}'
        f'<div class="exits">{"".join(actions)}{note}</div>{side}</div>'
    )


def endpoint_map(endpoints):
    """Tabla de Endpoint con método, ruta, servicio y evidencia real o de contrato."""
    rows = []
    for entry in endpoints:
        _require_method("endpoint_map", entry.method)
        if entry.evidence not in EVIDENCE_LABELS:
            raise _invalid("endpoint_map", "evidencia no admitida (usar real o contract)", entry.evidence)
        rows.append(
            f'{_row(entry.focus and "focus")}<td>{esc(entry.step)}</td><td><b>{esc(entry.action)}</b></td>'
            f'<td class="ep mono"><span class="m {entry.method}">{entry.method}</span>{_path_label(entry.path)}</td>'
            f'<td>{esc(entry.service)}</td><td><span class="tag {entry.evidence}">'
            f'{EVIDENCE_LABELS[entry.evidence]}</span></td></tr>'
        )
    return (
        '<table class="deck-table endpoint-map"><thead><tr><th scope="col">Paso</th>'
        '<th scope="col">Qué hace</th><th scope="col">Endpoint</th>'
        '<th scope="col">Servicio</th><th scope="col">Evidencia</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table>'
    )


def telemetry_table(tracks):
    """Tabla de Track, con etiqueta «Nuevo» cuando is_new está activo."""
    rows = []
    for track in tracks:
        description = track.description_html or esc(track.description)
        rows.append(
            f'{_row(track.is_new and "new", track.focus and "focus")}<td class="mono">{esc(track.path)}</td><td>{esc(track.kind)}</td>'
            f'<td>{description}</td><td>{_new_label(track.is_new)}</td></tr>'
        )
    return (
        '<table class="deck-table track-table"><thead><tr><th scope="col">Track</th>'
        '<th scope="col">Tipo</th><th scope="col">Cuándo y qué envía</th>'
        '<th scope="col">Cambio</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table>'
    )


def data_flow(links):
    """Tabla de DataLink: cada parámetro relevante, de dónde sale y qué llamada o decisión alimenta."""
    if not links:
        raise _invalid("data_flow", "se necesita al menos un DataLink", links)
    rows = []
    for link_entry in links:
        note = f'<div class="flow-note">{esc(link_entry.note)}</div>' if link_entry.note else ""
        rows.append(
            f'{_row(link_entry.focus and "focus")}<td class="mono">{esc(link_entry.value)}</td><td>{esc(link_entry.source)}</td>'
            f'<td>{esc(link_entry.target)}{note}</td></tr>'
        )
    return (
        '<table class="deck-table track-table data-flow"><thead><tr><th scope="col">Dato</th>'
        '<th scope="col">Sale de</th><th scope="col">Alimenta</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table>'
    )


def highlight_json(text):
    """Colorea JSON ya formateado (claves, textos, números, booleanos) sin alterar su contenido."""
    token = re.compile(r'("(?:\\.|[^"\\])*")(\s*:)?|\b(true|false|null)\b|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|(//[^\n]*)')
    result, position = [], 0
    for match in token.finditer(text):
        result.append(esc(text[position:match.start()]))
        string, colon, literal, number, comment = match.groups()
        if string is not None and colon:
            result.append(f'<span class="k">{esc(string)}</span>{esc(colon)}')
        elif string is not None:
            result.append(f'<span class="s">{esc(string)}</span>')
        elif literal:
            result.append(f'<span class="b">{literal}</span>')
        elif number:
            result.append(f'<span class="n">{number}</span>')
        else:
            result.append(f'<span class="c">{esc(comment)}</span>')
        position = match.end()
    result.append(esc(text[position:]))
    return "".join(result)


def _focused_json(function_name, text, focus):
    """JSON coloreado. `focus` nombra las claves cuyas líneas se explican; el resto se apaga."""
    lines, wanted = text.split("\n"), set()
    for name in focus:
        found = {number for number, line in enumerate(lines, 1) if f"{json.dumps(name, ensure_ascii=False)}:" in line}
        if not found:
            raise _invalid(function_name, "focus nombra una clave que no está en el JSON", name)
        wanted |= found
    # Con una clave por línea se destaca el dato. pretty(valor, inline_limit=0) abre los objetos cortos.
    return focus_lines(function_name, highlight_json(text).split("\n"), wanted)


def pretty(value, indent=0, inline_limit=64):
    """JSON legible: los objetos y listas cortos van en una línea, el resto uno por renglón."""
    pad = "  " * indent
    if isinstance(value, dict):
        flat = json.dumps(value, ensure_ascii=False)
        if len(flat) <= inline_limit:
            return flat
        # Releer el JSON aplica la conversión de claves de json.dumps (200 -> "200", None -> "null").
        normalized = json.loads(flat)
        inner = ",\n".join(f'{pad}  {json.dumps(key, ensure_ascii=False)}: {pretty(item, indent + 1, inline_limit)}' for key, item in normalized.items())
        return "{\n" + inner + "\n" + pad + "}"
    if isinstance(value, list):
        flat = json.dumps(value, ensure_ascii=False)
        if len(flat) <= inline_limit:
            return flat
        inner = ",\n".join(f"{pad}  {pretty(item, indent + 1, inline_limit)}" for item in value)
        return "[\n" + inner + "\n" + pad + "]"
    return json.dumps(value, ensure_ascii=False)


def split_url(url):
    """Separa host, ruta y query para colorearlos; acepta URLs http(s) sin ruta."""
    match = URL_PATTERN.match(url)
    if not match:
        raise _invalid("split_url", "se esperaba una URL http(s) absoluta", url)
    host, path, query = match.group(1), match.group(2) or "", match.group(3) or ""
    soft = lambda text: esc(text).replace("/", "/<wbr>").replace("&amp;", "&amp;<wbr>")
    return f'<span class="h">{esc(host)}</span><span class="p">{soft(path)}</span><span class="q">{soft(query)}</span>'


def curl_text(method, url, headers, body):
    """Genera un cURL para shells POSIX; nunca realiza la llamada."""
    _require_method("curl_text", method)
    # curl necesita --head para HEAD: con -X HEAD espera un cuerpo y la llamada se cuelga.
    method_flag = "--head" if method == "HEAD" else f"-X {method}"
    parts = [f"curl -sS {method_flag} {shlex.quote(url)}"]
    parts += [f"  -H {shlex.quote(f'{name}: {value}')}" for name, value in headers]
    if body:
        parts.append(f"  -d {shlex.quote(body)}")
    return " \\\n".join(parts)


def request_panel(method, url, headers, body=None, curl=None, label="Copiar cURL", *, focus=()):
    """Muestra un pedido autorizado para difusión y un comando cURL copiable. `focus` nombra claves del body."""
    _require_method("request_panel", method)
    headers = tuple(headers)
    curl = curl or curl_text(method, url, headers, body)
    header_lines = "\n".join(f'<span class="hk">{esc(name)}</span>: {esc(value)}' for name, value in headers)
    sections = f'<div class="sec">Headers</div><pre>{header_lines}</pre>' if headers else ""
    if body:
        sections += f'<div class="sec">Body · JSON</div><pre>{_focused_json("request_panel", body, focus)}</pre>'
    return (
        '<div class="api"><div class="bar">'
        f'<span class="m {method}">{method}</span><span class="url mono">{split_url(url)}</span>'
        f'<button class="copy" type="button" data-curl="{html.escape(curl)}">{esc(label)}</button></div>{sections}</div>'
    )


def _parse_capture(capture):
    """Valida los metadatos sanitizados de una captura HTTP y devuelve (status, method, environment, fecha)."""
    if not isinstance(capture, dict):
        raise _invalid("response_panel", "un panel REAL necesita los metadatos de la captura", capture)
    missing = [field for field in CAPTURE_FIELDS if field not in capture]
    if missing:
        raise _invalid("response_panel", "faltan campos en la captura REAL", missing)
    code = capture["status"]
    if type(code) is not int or not 100 <= code <= 599:
        raise _invalid("response_panel", "status de la captura fuera de 100-599", code)
    _require_method("response_panel", capture["method"])
    if capture["environment"] not in CAPTURE_ENVIRONMENTS:
        raise _invalid("response_panel", f"entorno no admitido (usar {', '.join(CAPTURE_ENVIRONMENTS)})",
                       capture["environment"])
    raw_date = capture["captured_at"]
    try:
        # Python 3.9 y 3.10 no aceptan el sufijo «Z» de ISO 8601 en fromisoformat.
        captured_at = datetime.fromisoformat(re.sub(r"[Zz]$", "+00:00", raw_date))
    except (TypeError, ValueError) as parse_error:
        raise _invalid("response_panel", "captured_at no es ISO 8601", raw_date) from parse_error
    if captured_at.utcoffset() is None:
        raise _invalid("response_panel", "captured_at necesita zona horaria", raw_date)
    return code, capture["method"], capture["environment"], captured_at


def _status_kind(status):
    """Color del estado: vacío, error (4xx/5xx o sin código) u ok."""
    if status == "empty":
        return "empty"
    match = re.match(r"(?:HTTP\s+)?([1-5])\d\d\b", status)
    return "ok" if match and match.group(1) in "123" else "err"


def response_panel(status, meta, text, source, extra="", *, capture=None, focus=()):
    """Panel de respuesta. source="real" deriva estado y rótulo de `capture`; "contract" usa `status`.

    Un 401/403 observado se rotula «Intento bloqueado» y no se inventa la respuesta esperada.
    `extra` admite HTML de confianza que va entre la barra y el cuerpo. `focus` nombra las claves que se explican.
    """
    source_label = "Contrato · código o fixture"
    if source == "real":
        code, method, environment, captured_at = _parse_capture(capture)
        status = f"HTTP {code}"
        label = "Intento bloqueado" if code in BLOCKED_STATUSES else "Real"
        source_label = f"{label} · {method} · {environment} · {captured_at.date()}"
        if not capture["body_retained"]:
            text = "Cuerpo omitido de la captura." if capture["body_received"] else "Sin cuerpo."
    elif source != "contract":
        raise _invalid("response_panel", "evidencia no admitida (usar real o contract)", source)
    kind = _status_kind(status)
    return (
        f'<div class="api"><div class="bar"><span class="st {kind}">{esc(status if status != "empty" else "sin respuesta")}</span>'
        f'<span class="meta">{esc(meta)}</span><span class="sp"></span><span class="src {source}">{source_label}</span></div>'
        f'{extra}<pre>{_focused_json("response_panel", text, focus)}</pre></div>'
    )


def link(path, label, line=None):
    """Construye un enlace HTTPS a una fuente previamente verificada."""
    anchor = f"#L{line}" if line else ""
    href = f"{BLOB}{path}{anchor}"
    if not href.startswith("https://"):
        raise _invalid("link", "la fuente necesita una URL HTTPS (configurar blob_base o pasar una URL completa)", href)
    return f'<a href="{html.escape(href)}" target="_blank" rel="noopener">{esc(label)}</a>'


class Slide(NamedTuple):
    """Una diapositiva del deck.

    `tone="bold"` es para portadas y admite `art`, como route_art().
    """

    kicker: str
    title: str
    lead: str
    body: str
    sources: tuple = ()
    tone: str = "paper"
    art: str = ""


def _sheet(entry):
    return deck_stage.Sheet(title=entry.title, lead=entry.lead, body=entry.body, kicker=entry.kicker,
                            tone=entry.tone, sources=tuple(entry.sources), art=entry.art)


def slide(index, kicker, title, lead, body, sources, *, tone="paper", art=""):
    """Arma el HTML autocontenido de una diapositiva suelta a partir de fragmentos HTML confiables."""
    return deck_stage.standalone(_sheet(Slide(kicker, title, lead, body, sources, tone=tone, art=art)), index, TOTAL,
                                 brand=BRAND, guide=FORMAT_GUIDE, css=(PACE,), scripts=(SCRIPT,), accent=ACCENT)


def write_deck(output, slides):
    """Escribe `deck.html` (el deck navegable), `slides/` (una diapositiva por archivo) y `titles.json`."""
    slides, output = list(slides), Path(output)
    if len(slides) != TOTAL:
        raise _invalid("write_deck", f"configure() anunció {TOTAL} diapositivas y llegaron", len(slides))
    document = deck_stage.document(map(_sheet, slides), brand=BRAND, guide=FORMAT_GUIDE, css=(PACE,), scripts=(SCRIPT,), accent=ACCENT)
    folder = output / "slides"
    folder.mkdir(parents=True, exist_ok=True)
    (output / "deck.html").write_text(document, encoding="utf-8")
    for number, entry in enumerate(slides, 1):
        rendered = slide(number, entry.kicker, entry.title, entry.lead, entry.body, entry.sources, tone=entry.tone, art=entry.art)
        (folder / f"slide-{number:02d}.html").write_text(rendered, encoding="utf-8")
    titles = json.dumps([entry.title for entry in slides], ensure_ascii=False, indent=2)
    (output / "titles.json").write_text(titles + "\n", encoding="utf-8")


def device_screenshot(jpeg_path, display_width, dots=(), caption=""):
    """Captura JPEG local incrustada como data URI, para que la slide no dependa de archivos externos.

    dots: (número, fracción_x, fracción_y) con fracciones de 0 a 1 sobre la imagen, para numerar controles.
    caption: texto bajo la captura (decir de dónde salió: emulador, build, datos).
    """
    if type(display_width) is not int or display_width <= 0:
        raise _invalid("device_screenshot", "el ancho debe ser un entero positivo", display_width)
    dots = tuple(dots)
    for dot in dots:
        _, horizontal, vertical = dot
        if not 0 <= horizontal <= 1 or not 0 <= vertical <= 1:
            raise _invalid("device_screenshot", "las coordenadas del punto deben estar entre 0 y 1", dot)
    image_bytes = Path(jpeg_path).read_bytes()
    if not image_bytes.startswith(JPEG_SIGNATURE):
        raise _invalid("device_screenshot", "la captura debe ser un JPEG", str(jpeg_path))
    encoded = base64.b64encode(image_bytes).decode("ascii")
    markers = "".join(f'<span class="dot" style="left:{fx * 100:.1f}%;top:{fy * 100:.1f}%">{esc(str(number))}</span>' for number, fx, fy in dots)
    return (
        f'<figure class="shot" style="width:{display_width}px"><div class="frame">'
        f'<img alt="{html.escape(caption)}" src="data:image/jpeg;base64,{encoded}">{markers}</div>'
        f'<figcaption>{esc(caption)}</figcaption></figure>'
    )
