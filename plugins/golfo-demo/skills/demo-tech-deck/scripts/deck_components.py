"""Componentes para diapositivas de demo técnica (1280x720): panel de pedido HTTP,
panel de respuesta con estado, JSON resaltado, botón «Copiar cURL» y marco de diapositiva.

Uso: importar el módulo, llamar a `configure(...)` una vez y armar cada diapositiva con `slide(...)`.
Solo usa la librería estándar de Python (3.9 o posterior). Los errores de entrada se informan con
`ValueError` y un mensaje que nombra la función y el valor rechazado.
"""
import base64
from datetime import datetime
import html
import json
import re
import shlex
from pathlib import Path
from typing import NamedTuple

HTTP_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
EVIDENCE_LABELS = {"real": "Ejemplo real", "contract": "Contrato"}
FLOW_TONES = ("ok", "warn", "bad")
CAPTURE_ENVIRONMENTS = ("dev", "lab", "qa", "release", "staging", "test")
CAPTURE_FIELDS = ("status", "method", "environment", "captured_at", "body_retained", "body_received")
BLOCKED_STATUSES = (401, 403)
JPEG_SIGNATURE = b"\xff\xd8\xff"
URL_PATTERN = re.compile(r"(https?://[^/?#\s]+)(/[^?#\s]*)?(\?[^#\s]*)?$")


def _invalid(function_name, problem, value):
    """Arma el ValueError común: función, problema y valor rechazado (truncado)."""
    shown = repr(value)
    if len(shown) > 80:
        shown = shown[:77] + "..."
    return ValueError(f"deck_components.{function_name}: {problem}: {shown}")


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


class DataLink(NamedTuple):
    """Un dato que viaja entre pasos: de dónde sale y qué pedido o decisión alimenta."""

    value: str
    source: str
    target: str
    note: str = ""


class Track(NamedTuple):
    path: str
    kind: str
    description: str
    is_new: bool = False
    description_html: str = ""


# Se fijan con configure(); los valores por defecto evitan errores si se olvida llamarla.
TOTAL = 1
BLOB = ""
BRAND = "DEMO"


def configure(total, blob_base, brand="DEMO"):
    """Configura el marco del deck una vez.

    total: cantidad de diapositivas, para el contador «n / total».
    blob_base: prefijo HTTPS de las fuentes que arma `link` (p. ej. la URL blob de un commit), o "".
    brand: texto de la marca en la barra superior.
    """
    global TOTAL, BLOB, BRAND
    if type(total) is not int or total <= 0:
        raise _invalid("configure", "total debe ser un entero positivo", total)
    TOTAL, BLOB, BRAND = total, blob_base, brand


FORMAT_GUIDE = """<!-- DEMO_TECH_DECK_FORMAT_GUIDE
Tema claro. Lienzo 1280x720, fondo claro #F6F8FC, texto #0F172A, acento azul #1D4ED8.
Estructura: barra superior con marca y contador, título, contenido y pie con fuentes.
Endpoints: panel de pedido HTTP (método, URL, headers, body, botón Copiar cURL) y panel de respuesta con estado.
Etiquetas: REAL = respaldado por una captura HTTP; CONTRATO = tomado del código y sus tests.
Conservar el español, la densidad y estos componentes en las diapositivas nuevas.
END_DEMO_TECH_DECK_FORMAT_GUIDE -->"""

CSS = """
*{box-sizing:border-box}
html,body{margin:0;background:#E9EEF5;color:#0F172A;font-family:"Proxima Nova",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
.slide{position:relative;width:1280px;height:720px;overflow:hidden;background:linear-gradient(180deg,#FFFFFF 0,#F4F7FB 100%);padding:0 52px 22px;display:flex;flex-direction:column}
.slide:before{content:"";position:absolute;left:0;right:0;top:0;height:7px;background:linear-gradient(90deg,#1D4ED8,#6D28D9 55%,#DB2777)}
.top{display:flex;justify-content:space-between;align-items:center;padding:19px 0 6px;font-size:13px;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:#64748B}
.brand{display:flex;gap:10px;align-items:center}
.brand b{background:#1D4ED8;color:#fff;padding:4px 10px;border-radius:999px;letter-spacing:.08em}
.count{font-variant-numeric:tabular-nums}
h1{font-size:34px;line-height:1.08;letter-spacing:-.03em;margin:0 0 3px;color:#0B1220}
.lead{font-size:16px;line-height:1.3;color:#475569;margin:0 0 10px}
.body{flex:1;min-height:0;display:flex;flex-direction:column;gap:12px}
footer{display:flex;gap:16px;align-items:center;border-top:1px solid #DCE3EE;padding-top:9px;margin-top:10px;font-size:13px;color:#64748B}
footer a{color:#1D4ED8;text-underline-offset:3px;font-weight:600}
code,.mono{font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace}
.card{background:#fff;border:1px solid #DCE3EE;border-radius:14px;padding:16px 18px;box-shadow:0 1px 2px rgba(15,23,42,.05)}
.card h2{font-size:18px;margin:0 0 6px;color:#0B1220}
.card p{margin:0;font-size:15px;line-height:1.38;color:#334155}
.tag{display:inline-block;white-space:nowrap;font-size:12px;font-weight:800;letter-spacing:.06em;text-transform:uppercase;padding:3px 9px;border-radius:999px}
.tag.logic{background:#DBEAFE;color:#1E40AF}.tag.visual{background:#EDE9FE;color:#5B21B6}
.tag.real{background:#DCFCE7;color:#166534}.tag.contract{background:#FEF3C7;color:#92400E}.tag.pr{background:#FCE7F3;color:#9D174D}
.cols{display:grid;gap:14px;min-height:0}
.c2{grid-template-columns:1fr 1fr}
.api{display:flex;flex-direction:column;min-width:0;border-radius:12px;overflow:hidden;background:#0B1220;box-shadow:0 6px 18px rgba(15,23,42,.18)}
.bar{display:flex;align-items:center;gap:10px;padding:9px 12px;background:#111B30;border-bottom:1px solid #22304D}
.m{font-size:12px;font-weight:900;letter-spacing:.05em;padding:4px 9px;border-radius:6px;color:#fff;flex:none}
.m.GET{background:#16A34A}.m.POST{background:#2563EB}.m.PUT{background:#7C3AED}.m.PATCH{background:#D97706}.m.DELETE{background:#DC2626}.m.HEAD,.m.OPTIONS{background:#475569}
.url{flex:1;min-width:0;font-size:13px;line-height:1.35;color:#E2E8F0;overflow-wrap:break-word}
.url .h{color:#7C8CA8}.url .p{color:#F8FAFC;font-weight:700}.url .q{color:#7DD3FC}
.copy{flex:none;font:700 12px/1 -apple-system,"Segoe UI",sans-serif;color:#E2E8F0;background:#1E2B47;border:1px solid #33456B;border-radius:7px;padding:7px 10px;cursor:pointer}
.copy:hover{background:#2A3A5E}.copy.done{background:#166534;border-color:#22C55E}
.sec{padding:6px 12px 1px;font-size:12px;font-weight:800;letter-spacing:.09em;text-transform:uppercase;color:#7C8CA8}
pre{margin:0;padding:3px 12px 9px;font-size:13px;line-height:1.42;color:#D7E0F0;white-space:pre-wrap;overflow-wrap:anywhere;user-select:text;-webkit-user-select:text;font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace}
.k{color:#7DD3FC}.s{color:#86EFAC}.n{color:#FCD34D}.b{color:#F9A8D4}.c{color:#7C8CA8}.hk{color:#C4B5FD}
.st{font-size:12px;font-weight:900;padding:4px 9px;border-radius:6px;flex:none}
.st.ok{background:#14532D;color:#BBF7D0}.st.err{background:#7F1D1D;color:#FECACA}.st.empty{background:#334155;color:#E2E8F0}
.meta{font-size:12px;color:#94A3B8;flex:none}
.sp{flex:1}
.src{font-size:12px;font-weight:800;letter-spacing:.05em;text-transform:uppercase;flex:none;padding:3px 8px;border-radius:999px}
.src.real{background:#14532D;color:#BBF7D0}.src.contract{background:#78350F;color:#FDE68A}
.note{font-size:14px;line-height:1.38;color:#334155;background:#EEF4FF;border-left:4px solid #1D4ED8;border-radius:0 10px 10px 0;padding:9px 14px}
.note.warn{background:#FFF7E6;border-color:#D97706}
.note b{color:#0B1220}
.chips{display:flex;gap:10px;flex-wrap:wrap}
.chip{background:#fff;border:1px solid #CBD5E1;border-radius:10px;padding:7px 11px;font-size:14px;color:#1E293B}
.chip code{color:#1D4ED8;font-weight:700}
.shot{margin:0;display:flex;flex-direction:column;gap:6px;align-items:center}
.shot .frame{position:relative;width:100%;border:6px solid #0B1220;border-radius:24px;overflow:hidden;box-shadow:0 12px 26px rgba(15,23,42,.26);background:#fff}
.shot img{display:block;width:100%;height:auto}
.shot figcaption{font-size:12px;font-weight:700;color:#475569;text-align:center;line-height:1.3}
.dot{position:absolute;width:24px;height:24px;margin:-12px 0 0 -12px;border-radius:50%;background:#DB2777;color:#fff;font-weight:900;font-size:14px;display:flex;align-items:center;justify-content:center;box-shadow:0 0 0 4px rgba(219,39,119,.25)}
.deck-stack{display:flex;flex-direction:column;gap:12px;min-width:0}
.deck-stack.compact{gap:8px}
.deck-stack h2.stack-title{margin:0;font-size:18px}
.stack-title span{color:#64748B;font-weight:600;font-size:15px}
.cols.offset{grid-template-columns:1fr 1.05fr}
.body-flow{display:flex;flex-direction:column;gap:20px}
.steps{display:flex;align-items:stretch;gap:8px;margin-top:6px}
.step{flex:1;min-width:0;display:flex;gap:12px;background:#fff;border:1px solid #DCE3EE;border-radius:14px;padding:18px 16px;box-shadow:0 1px 2px rgba(15,23,42,.05)}
.step h3{margin:8px 0 3px;font-size:20px;line-height:1.15}
.step .svc{font-size:15px;color:#64748B;margin-bottom:7px}
.step code{font-size:13px;color:#1D4ED8;overflow-wrap:anywhere}
.num{flex:none;width:34px;height:34px;border-radius:50%;background:#1D4ED8;color:#fff;font-weight:900;font-size:17px;display:flex;align-items:center;justify-content:center}
.arrow{align-self:center;font-size:30px;color:#94A3B8;font-weight:300}
.decision{align-self:center;background:#0B1220;color:#fff;border-radius:999px;padding:11px 26px;font-size:19px;font-weight:800}
.outs{display:grid;grid-auto-columns:minmax(0,1fr);grid-auto-flow:column;gap:14px}
.out{background:#fff;border-radius:14px;padding:20px;border:1px solid #DCE3EE;border-top:6px solid #16A34A;box-shadow:0 1px 2px rgba(15,23,42,.05)}
.out.warn{border-top-color:#D97706;background:#FFFBF2}
.out.bad{border-top-color:#DC2626}
.outhead{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:21px;margin-bottom:8px}
.out p{margin:0 0 16px;font-size:16px;line-height:1.4;color:#334155}
.out .visual{font-size:16px;font-weight:700;color:#0B1220}
.legend{font-size:14px;color:#475569;display:flex;gap:16px;align-items:center}
.stage{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:28px;align-items:start}
.stage.no-thumbnails{grid-template-columns:auto minmax(0,1fr)}
.exits,.side{display:flex;flex-direction:column;gap:12px}
.side{gap:14px}
.exit{display:flex;gap:14px;background:#fff;border:1px solid #DCE3EE;border-radius:14px;padding:14px 16px;box-shadow:0 1px 2px rgba(15,23,42,.05)}
.exit .n{flex:none;width:28px;height:28px;border-radius:50%;background:#DB2777;color:#fff;font-weight:900;font-size:14px;display:flex;align-items:center;justify-content:center}
.exit h2{font-size:18px;margin:0 0 4px}
.exit p{margin:0;font-size:15px;line-height:1.38;color:#334155}
.exit code{color:#1D4ED8;font-weight:700;font-size:14px}
.exit.main{background:#F2F7FF;border-color:#93B4F5}
.deck-table{width:100%;border-collapse:separate}
.deck-table th{font-size:12px;letter-spacing:.09em;text-transform:uppercase;color:#64748B;text-align:left}
.deck-table td{background:#fff;border-block:1px solid #DCE3EE;vertical-align:middle}
.deck-table td:first-child{border-left:1px solid #DCE3EE}
.deck-table td:last-child{border-right:1px solid #DCE3EE}
.endpoint-map{border-spacing:0 4px;font-size:15px}
.endpoint-map th{padding:0 12px 2px}
.endpoint-map td{padding:6px 12px}
.endpoint-map td:first-child{border-radius:10px 0 0 10px;width:44px;font-weight:900;color:#1D4ED8;text-align:center}
.endpoint-map td:nth-child(2){width:330px}
.endpoint-map td:last-child{border-radius:0 10px 10px 0;width:140px}
.endpoint-map .ep{font-size:13px;overflow-wrap:anywhere}
.endpoint-map .m{padding:3px 8px;margin-right:8px}
.track-table{border-spacing:0 9px;font-size:18px}
.track-table th{padding:0 14px 2px}
.track-table td{padding:17px 16px}
.track-table td:first-child{border-radius:12px 0 0 12px;font-size:15px;font-weight:700;color:#1E293B;overflow-wrap:anywhere}
.track-table td:last-child{border-radius:0 12px 12px 0}
.track-table tr.new td{background:#FFF1F7;border-color:#F9A8D4}
.track-table tr.new td:first-child{border-left:6px solid #DB2777}
.track-table td code{font-size:15px}
.data-flow .flow-note{margin-top:4px;font-size:14px;color:#64748B}
"""

SCRIPT = """<script>
(function(){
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
})();
</script>"""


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
    """Tarjeta con título escapado y un bloque compuesto por otros componentes."""
    return f'<div class="card"><h2>{esc(title)}</h2>{body_html}</div>'


def chips(*labels, html_labels=()):
    """Grupo de chips. html_labels admite fragmentos confiables como code()."""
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


def _new_label(is_new):
    return '<span class="tag pr">Nuevo</span>' if is_new else ""


def flow_overview(steps, decision, outcomes, *, legend=True):
    """Muestra FlowStep en orden y bifurcaciones FlowOutcome. Tonos: ok, warn, bad."""
    logical_steps = []
    for number, step in enumerate(steps, 1):
        logical_steps.append(
            f'<div class="step"><span class="num">{number}</span><div>'
            f'<span class="tag logic">Paso lógico</span><h3>{esc(step.title)}</h3>'
            f'<div class="svc">{esc(step.service)}</div>{code(step.endpoint)}</div></div>'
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
    arrows = '<span class="arrow" aria-hidden="true">›</span>'.join(logical_steps)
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
        f'<div class="stage{variant}">{screenshot}'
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
            f'<tr><td>{esc(entry.step)}</td><td><b>{esc(entry.action)}</b></td>'
            f'<td class="ep mono"><span class="m {entry.method}">{entry.method}</span>{esc(entry.path)}</td>'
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
        variant = ' class="new"' if track.is_new else ""
        description = track.description_html or esc(track.description)
        rows.append(
            f'<tr{variant}><td class="mono">{esc(track.path)}</td><td>{esc(track.kind)}</td>'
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
            f'<tr><td class="mono">{esc(link_entry.value)}</td><td>{esc(link_entry.source)}</td>'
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


def request_panel(method, url, headers, body=None, curl=None, label="Copiar cURL"):
    """Muestra un pedido autorizado para difusión y un comando cURL copiable."""
    _require_method("request_panel", method)
    headers = tuple(headers)
    curl = curl or curl_text(method, url, headers, body)
    header_lines = "\n".join(f'<span class="hk">{esc(name)}</span>: {esc(value)}' for name, value in headers)
    sections = f'<div class="sec">Headers</div><pre>{header_lines}</pre>' if headers else ""
    if body:
        sections += f'<div class="sec">Body · JSON</div><pre>{highlight_json(body)}</pre>'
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


def response_panel(status, meta, text, source, extra="", *, capture=None):
    """Panel de respuesta. source="real" deriva estado y rótulo de `capture`; "contract" usa `status`.

    Un 401/403 observado se rotula «Intento bloqueado» y no se inventa la respuesta esperada.
    `extra` admite HTML de confianza que va entre la barra y el cuerpo.
    """
    source_label = "◐ Contrato · código o fixture"
    if source == "real":
        code, method, environment, captured_at = _parse_capture(capture)
        status = f"HTTP {code}"
        label = "Intento bloqueado" if code in BLOCKED_STATUSES else "Real"
        source_label = f"● {label} · {method} · {environment} · {captured_at.date()}"
        if not capture["body_retained"]:
            text = "Cuerpo omitido de la captura." if capture["body_received"] else "Sin cuerpo."
    elif source != "contract":
        raise _invalid("response_panel", "evidencia no admitida (usar real o contract)", source)
    kind = _status_kind(status)
    return (
        f'<div class="api"><div class="bar"><span class="st {kind}">{esc(status if status != "empty" else "sin respuesta")}</span>'
        f'<span class="meta">{esc(meta)}</span><span class="sp"></span><span class="src {source}">{source_label}</span></div>'
        f'{extra}<pre>{highlight_json(text)}</pre></div>'
    )


def link(path, label, line=None):
    """Construye un enlace HTTPS a una fuente previamente verificada."""
    anchor = f"#L{line}" if line else ""
    href = f"{BLOB}{path}{anchor}"
    if not href.startswith("https://"):
        raise _invalid("link", "la fuente necesita una URL HTTPS (configurar blob_base o pasar una URL completa)", href)
    return f'<a href="{html.escape(href)}" target="_blank" rel="noopener">{esc(label)}</a>'


def slide(index, kicker, title, lead, body, sources):
    """Arma el HTML autocontenido a partir de fragmentos HTML confiables."""
    footer = "".join(sources)
    footer = f'<footer aria-label="Fuentes"><span>Fuentes</span>{footer}</footer>' if footer else ""
    return f"""<!doctype html>
<html lang="es" data-theme="light">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title><style>{CSS}</style></head>
<body>
<section class="slide" data-slide aria-labelledby="titulo">
{FORMAT_GUIDE}
<div class="top"><div class="brand"><b>{esc(BRAND)}</b><span>{esc(kicker)}</span></div><span class="count">{index} / {TOTAL}</span></div>
<header><h1 id="titulo">{esc(title)}</h1><p class="lead">{lead}</p></header>
<div class="body">{body}</div>
{footer}
</section>
{SCRIPT}
</body></html>
"""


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
