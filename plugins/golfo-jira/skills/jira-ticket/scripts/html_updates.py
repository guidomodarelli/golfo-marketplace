"""Edita fragmentos HTML de Jira por posición, sin reserializar los nodos ajenos."""

import copy
from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser

import adf_document as adf
from html_document import markdown_to_html, render_node

NESTED_BLOCKS = {"summary", "p", "h1", "h2", "h3", "h4", "h5", "h6", "img"}
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


@dataclass
class Element:
    tag: str
    start: int
    inner: int
    close: int = 0
    end: int = 0
    text: str = ""
    children: list = field(default_factory=list)

    def as_block(self):
        if self.tag in ("h1", "h2"):
            return adf.heading(int(self.tag[1]), [adf.text_node(self.text)])
        if self.tag == "hr":
            return adf.rule()
        if self.tag == "p":
            return adf.paragraph([adf.text_node(self.text)])
        return {"type": "foreign"}


class Fragment(HTMLParser):
    """Guarda límites exactos incluso si hay comentarios, entidades o atributos."""

    def __init__(self, source):
        super().__init__()
        self.source = source
        self.lines = [0] + [index + 1 for index, char in enumerate(source) if char == "\n"]
        self.root = Element("", 0, 0, len(source), len(source))
        self.stack = [self.root]
        self.panels = 0
        self.expand_errors = []
        self.text_runs = []
        self.feed(source)
        self.close()
        if len(self.stack) != 1:
            raise adf.AdfError("jira-ticket: HTML incompleto, falta cerrar " + self.stack[-1].tag)

    def source_offset(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, attrs):
        start = self.source_offset()
        depth = sum(element.tag == "details" for element in self.stack)
        if tag == "br":
            self.handle_data("\n")
        nested = depth >= adf.MAX_EXPAND_DEPTH
        media = dict(attrs).get("data-type") in {"media", "mediaGroup", "media-group", "mediaSingle", "media-single"}
        unsupported = self.stack[-1].tag == "details" and tag not in NESTED_BLOCKS and not media
        if (depth and tag == "a") or (nested and (unsupported or tag in {"details", "ul", "ol", "pre", "table", "blockquote"})):
            self.expand_errors.append(tag)
        end = start + len(self.get_starttag_text())
        element = Element(tag, start, end, end, end)
        self.stack[-1].children.append(element)
        if (dict(attrs).get("data-type") or "").startswith("panel-"):
            self.panels += 1
        if tag not in VOID:
            self.stack.append(element)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.stack.pop()

    def handle_endtag(self, tag):
        if self.stack[-1].tag != tag:
            raise adf.AdfError(f"jira-ticket: cierre HTML inesperado de {tag}")
        element = self.stack.pop()
        element.close = self.source_offset()
        element.end = self.source.index(">", element.close) + 1

    def handle_data(self, data):
        tags = {element.tag for element in self.stack}
        if "p" in tags and data.strip() and self.stack[-1].tag == "p":
            start = self.source_offset()
            end = self.source.find("<", start)
            self.text_runs.append((start, end, data))
        if self.stack[-1].tag == "details" and data.strip() and sum(item.tag == "details" for item in self.stack) >= adf.MAX_EXPAND_DEPTH:
            self.expand_errors.append("texto sin párrafo")
        if "details" in tags and not tags.intersection({"code", "pre"}) and adf.BARE_URL_REGEX.search(data):
            self.expand_errors.append("URL")
        for element in self.stack[1:]:
            element.text += data

    def validate_body(self):
        if self.panels > adf.MAX_PANELS:
            raise adf.AdfError(f"jira-ticket: usá como máximo {adf.MAX_PANELS} paneles por documento")
        if self.expand_errors:
            raise adf.AdfError(f"jira-ticket: elemento inválido dentro del expand: {self.expand_errors[0]}")

    def patch(self, edits):
        result = self.source
        for start, end, replacement in sorted(edits, reverse=True):
            result = result[:start] + replacement + result[end:]
        Fragment(result).validate_body()
        return result


def section(source, heading, markdown, before):
    fragment = Fragment(source)
    elements = fragment.root.children
    blocks = [element.as_block() for element in elements]
    bounds = adf.section_bounds(blocks, heading)
    body = markdown_to_html(markdown)
    start = end = len(source)
    action = "unchanged"
    if bounds:
        first, following = bounds
        start = elements[first].end if body else elements[first].start
        end = elements[following].start if following < len(elements) else len(source)
        action = "replaced" if body else "removed"
    elif body:
        anchor = adf.section_bounds(blocks, before) if before else None
        if anchor:
            start = end = elements[anchor[0]].start
        body = render_node(adf.heading(adf.SECTION_HEADING_LEVEL, [adf.text_node(heading)])) + body
        action = "created"
    result = fragment.patch([(start, end, body)])
    return {"description": result, "heading": heading, "changed": result != source,
            "action": action if result != source else "unchanged"}


def tracking(source, steps, create, heading, progress_label, update):
    """Proyecta la tabla a ADF para reutilizar el cálculo de estados, notas y progreso."""
    fragment = Fragment(source)
    elements = fragment.root.children
    blocks = [element.as_block() for element in elements]
    bounds = adf.section_bounds(blocks, heading)
    edits = []
    if not bounds:
        result = update(adf.document(blocks), steps, create)
        extra = result["description"]["content"][len(blocks):]
        edits.append((len(source), len(source), "".join(map(render_node, extra))))
    else:
        first, following = bounds
        body = elements[first + 1:following]
        table = next((element for element in body if element.tag == "table"), None)
        progress = next((element for element in body if element.tag == "p" and element.text.startswith(progress_label)), None)
        if table is None:
            result = update(adf.document(blocks[first:following]), steps, create)
            updated_blocks = result["description"]["content"][1:]
            summary = next(block for block in updated_blocks if adf.node_text(block).startswith(progress_label))
            new_table = next(block for block in updated_blocks if block["type"] == "table")
            if progress is None:
                edits.append((elements[first].end, elements[first].end, render_node(summary) + render_node(new_table)))
            else:
                if progress.text != adf.node_text(summary):
                    edits.append((progress.inner, progress.close, "".join(map(render_node, summary["content"]))))
                edits.append((progress.end, progress.end, render_node(new_table)))
        else:
            groups = [group for group in table.children if group.tag in ("thead", "tbody")]
            rows = [row for group in groups or [table] for row in group.children if row.tag == "tr"]
            cells = [[cell for cell in row.children if cell.tag in ("th", "td")] for row in rows]
            projected = adf.table([adf.table_row([adf.table_cell([adf.text_node(cell.text)], cell.tag == "th")
                                                 for cell in row]) for row in cells])
            result = update(adf.document([blocks[first], projected]), steps, create)
            _, summary, updated = result["description"]["content"]
            if progress is None:
                edits.append((table.start, table.start, render_node(summary)))
            elif progress.text != adf.node_text(summary):
                edits.append((progress.inner, progress.close, "".join(map(render_node, summary["content"]))))
            for row, new_row in zip(cells, updated["content"]):
                for cell, new_cell in zip(row, new_row["content"]):
                    if cell.text != adf.node_text(new_cell):
                        edits.append((cell.inner, cell.close, "".join(map(render_node, new_cell["content"]))))
            extra = updated["content"][len(rows):]
            if extra:
                target = next((group for group in groups if group.tag == "tbody"), table)
                additions = "".join(map(render_node, extra))
                if groups and target is table:
                    additions = "<tbody>" + additions + "</tbody>"
                edits.append((target.close, target.close, additions))
    output = fragment.patch(edits)
    return {**result, "format": "html-table", "description": output, "changed": source != output}


def replace_comment_text(body, target, markdown, as_html):
    """Sustituye una coincidencia inequívoca en texto simple de un párrafo."""
    if not isinstance(target, str) or not target.strip() or not isinstance(markdown, str):
        raise adf.AdfError("jira-ticket: indicá target no vacío y markdown para editar el comentario")
    blocks = adf.markdown_to_nodes(markdown)
    if len(blocks) != 1 or blocks[0]["type"] != "paragraph":
        raise adf.AdfError("jira-ticket: el reemplazo debe ser un solo párrafo")
    replacement = blocks[0]["content"]
    mismatch = "jira-ticket: target debe aparecer una sola vez en texto simple de un párrafo"
    if as_html:
        if not isinstance(body, str):
            raise adf.AdfError("jira-ticket: se espera el cuerpo HTML del comentario")
        fragment = Fragment(body)
        matches = [(start, end, text) for start, end, text in fragment.text_runs if target in text]
        if len(matches) != 1 or matches[0][2].count(target) != 1:
            raise adf.AdfError(mismatch)
        start, end, text = matches[0]
        left, _, right = text.partition(target)
        content = escape(left) + "".join(map(render_node, replacement)) + escape(right)
        updated = fragment.patch([(start, end, content)])
    else:

        updated = copy.deepcopy(adf.ensure_document(body))

        def candidates(node):
            for index, child in enumerate(node.get("content", [])):
                if node["type"] == "paragraph" and child["type"] == "text" and not child.get("marks") and target in child["text"]:
                    yield node["content"], index, child["text"]
                yield from candidates(child)

        matches = list(candidates(updated))
        if len(matches) != 1 or matches[0][2].count(target) != 1:
            raise adf.AdfError(mismatch)
        children, index, text = matches[0]
        left, _, right = text.partition(target)
        children[index:index + 1] = ([adf.text_node(left)] if left else []) + replacement + ([adf.text_node(right)] if right else [])
        adf.validate_body(updated)
    return {"body": updated, "changed": updated != body}
