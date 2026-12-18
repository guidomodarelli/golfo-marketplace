"""Serializa únicamente los nodos generados por el compilador de Markdown de Jira."""

import datetime as dt
from html import escape
from urllib.parse import urlsplit

import adf_document as adf

TAGS = {
    "paragraph": "p", "strong": "strong", "em": "em", "code": "code",
    "blockquote": "blockquote", "orderedList": "ol", "bulletList": "ul",
    "listItem": "li", "tableRow": "tr", "tableHeader": "th", "tableCell": "td",
}
LINK_SCHEMES = {"", "https", "http", "mailto"}


def _text(node: dict) -> str:
    content = escape(node["text"])
    for mark in reversed(node.get("marks", [])):
        kind = mark["type"]
        if kind == "link":
            href = mark["attrs"]["href"]
            try:
                scheme = urlsplit(href).scheme
            except ValueError as error:
                raise adf.AdfError("jira-ticket: URL inválida en el enlace HTML") from error
            if scheme not in LINK_SCHEMES:
                raise adf.AdfError("jira-ticket: usá un enlace relativo, HTTP, HTTPS o mailto en HTML")
            content = f'<a href="{escape(href)}">{content}</a>'
        else:
            tag = TAGS[kind]
            content = f"<{tag}>{content}</{tag}>"
    return content


def render_node(node: dict) -> str:
    kind = node["type"]
    attrs = node.get("attrs", {})
    children = node.get("content", [])
    if kind == "text":
        return _text(node)
    if kind == "table":
        header, *rows = children
        body = "".join(map(render_node, rows))
        return f"<table><thead>{render_node(header)}</thead><tbody>{body}</tbody></table>"
    content = "".join(map(render_node, children))
    if kind == "doc":
        return content
    if kind == "rule":
        return "<hr>"
    if kind == "hardBreak":
        return "<br>"
    if kind == "codeBlock":
        language = escape(attrs.get("language", ""))
        attribute = f' class="language-{language}"' if language else ""
        return f"<pre><code{attribute}>{content}</code></pre>"
    if kind == "panel":
        return f'<div data-type="panel-{attrs["panelType"]}">{content}</div>'
    if kind == "status":
        return f'<span data-type="status" data-color="{attrs["color"]}">{escape(attrs["text"])}</span>'
    if kind == "date":
        day = dt.date(1970, 1, 1) + dt.timedelta(milliseconds=int(attrs["timestamp"]))
        return f'<time datetime="{day}">{day}</time>'
    if kind in ("expand", "nestedExpand"):
        attribute = ' data-type="nested-expand"' if kind == "nestedExpand" else ""
        return f'<details{attribute}><summary>{escape(attrs["title"])}</summary>{content}</details>'
    if kind == "decisionList":
        return f'<ul data-type="decision-list">{content}</ul>'
    if kind == "decisionItem":
        return f'<li data-type="decision-item" data-state="{attrs["state"]}">{content}</li>'
    tag = f'h{attrs["level"]}' if kind == "heading" else TAGS[kind]
    return f"<{tag}>{content}</{tag}>"


def markdown_to_html(markdown: str) -> str:
    """Compila antes de emitir para compartir validaciones y evitar salidas parciales."""
    return render_node(adf.markdown_to_document(markdown))
