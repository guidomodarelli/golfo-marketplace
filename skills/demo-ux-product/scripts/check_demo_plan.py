"""Verifica un plan de demo escrito con assets/demo-plan-template.md antes del ensayo o del vivo.

Uso: python3 -B -I scripts/check_demo_plan.py <plan.md>

Comprueba:
- la ficha tiene sus seis campos (Objetivo, Operación, Build y ambiente, Cuenta de prueba,
  Evidencia, Contingencia) con un valor real, sin placeholders como <...> ni «TODO»;
- hay al menos un recorrido y cada uno tiene un estado válido: verificado en prueba,
  fixture aislado, evidencia previa o pendiente;
- un recorrido verificado o con evidencia previa identifica su procedencia con una fecha
  (AAAA-MM-DD) o una versión; uno con fixture aislado declara qué se simuló;
- todo recorrido que se va a mostrar (no pendiente) tiene contingencia;
- el guion tiene Apertura y Cierre, y la apertura dura entre 30 y 60 segundos si indica el tiempo.

Sale con 0 si el plan está completo y con 1 si encontró problemas (uno por línea en stderr).
Al terminar resume qué se puede mostrar en vivo y qué queda pendiente.
Solo usa la librería estándar de Python (3.9 o posterior).
"""
import argparse
from pathlib import Path
import re
import sys
from typing import Dict, List, NamedTuple

FICHA_FIELDS = ("Objetivo", "Operación", "Build y ambiente", "Cuenta de prueba", "Evidencia", "Contingencia")
VERIFIED = "verificado en prueba"
FIXTURE = "fixture aislado"
PREVIOUS = "evidencia previa"
PENDING = "pendiente"
ROUTE_STATES = (VERIFIED, FIXTURE, PREVIOUS, PENDING)
REQUIRED_MOMENTS = ("Apertura", "Cierre")
OPENING_SECONDS = (30, 60)
PLACEHOLDER = re.compile(r"<[^>]*>|\bTODO\b|\bTBD\b|^\s*(?:-|—|\.\.\.|…)?\s*$", re.I)
PROVENANCE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b(?:v|versi[oó]n\s*|build\s*)?\d+\.\d+(?:\.\d+)?\b", re.I)
SECONDS = re.compile(r"(\d+)\s*(s|seg|segundos|min|minutos?)\b", re.I)


class Problem(NamedTuple):
    section: str
    message: str


# Índice de la columna «Tiempo» en la tabla del guion (Momento | Qué mostrar | Tiempo).
GUION_TIME_COLUMN = 2


def _sections(text):
    """Separa el Markdown en secciones `## Título` -> líneas."""
    sections: Dict[str, List[str]] = {}
    current = None
    for line in text.splitlines():
        heading = re.match(r"^##\s+(.+?)\s*$", line)
        if heading:
            current = heading.group(1).strip()
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    return sections


def _table(lines):
    """Devuelve las filas de la primera tabla Markdown como listas de celdas, sin encabezado."""
    rows = [line.strip() for line in lines if line.strip().startswith("|")]
    cells = [[cell.strip() for cell in row.strip("|").split("|")] for row in rows]
    body = [row for row in cells[1:] if not all(re.fullmatch(r":?-{3,}:?", cell) for cell in row)]
    return body


def _is_placeholder(value):
    return bool(PLACEHOLDER.search(value))


def _opening_seconds(value):
    match = SECONDS.search(value)
    if not match:
        return None
    amount = int(match.group(1))
    return amount * 60 if match.group(2).lower().startswith("min") else amount


def check_plan(text):
    """Devuelve (problemas, recorridos por estado) de un plan de demo en Markdown."""
    sections = _sections(text)
    problems: List[Problem] = []
    by_state: Dict[str, List[str]] = {state: [] for state in ROUTE_STATES}

    ficha = {row[0]: row[1] if len(row) > 1 else "" for row in _table(sections.get("Ficha", []))}
    if "Ficha" not in sections:
        problems.append(Problem("Ficha", "falta la sección «## Ficha»"))
    for field in FICHA_FIELDS:
        if field not in ficha:
            problems.append(Problem("Ficha", f"falta el campo «{field}»"))
        elif _is_placeholder(ficha[field]):
            problems.append(Problem("Ficha", f"el campo «{field}» está vacío o es un placeholder"))

    routes = _table(sections.get("Recorridos", []))
    if not routes:
        problems.append(Problem("Recorridos", "no hay recorridos: listá al menos uno con su estado"))
    for row in routes:
        name, state, evidence, contingency = (row + ["", "", "", ""])[:4]
        label = name or "(sin nombre)"
        normalized = state.strip().lower()
        if normalized not in ROUTE_STATES:
            problems.append(Problem(
                "Recorridos",
                f"«{label}»: estado «{state}» no válido (usar {', '.join(ROUTE_STATES)})",
            ))
            continue
        by_state[normalized].append(label)
        if normalized in (VERIFIED, PREVIOUS) and not PROVENANCE.search(evidence):
            problems.append(Problem("Recorridos", f"«{label}»: la evidencia necesita fecha (AAAA-MM-DD) o versión"))
        if normalized == FIXTURE and _is_placeholder(evidence):
            problems.append(Problem("Recorridos", f"«{label}»: declará qué dependencia se simuló y para qué cuenta"))
        if normalized != PENDING and _is_placeholder(contingency):
            problems.append(Problem("Recorridos", f"«{label}»: falta la contingencia para mostrarlo"))

    moments = {row[0]: row for row in _table(sections.get("Guion", []))}
    for moment in REQUIRED_MOMENTS:
        if moment not in moments:
            problems.append(Problem("Guion", f"falta el momento «{moment}»"))
    if "Apertura" in moments:
        # Solo la columna «Tiempo» (Momento | Qué mostrar | Tiempo): la narración puede nombrar
        # otras duraciones («reservar en 5 segundos») que no son el largo de la apertura.
        opening_row = moments["Apertura"]
        seconds = _opening_seconds(opening_row[GUION_TIME_COLUMN]) if len(opening_row) > GUION_TIME_COLUMN else None
        low, high = OPENING_SECONDS
        if seconds is None:
            problems.append(Problem("Guion", "la apertura no declara su duración en la columna «Tiempo» (por ejemplo «45 s»)"))
        elif not low <= seconds <= high:
            problems.append(Problem("Guion", f"la apertura dura {seconds} s; dejala entre {low} y {high} s"))
    return problems, by_state


def main(argv=None):
    parser = argparse.ArgumentParser(description="Verifica un plan de demo de UX y producto.")
    parser.add_argument("plan", type=Path, help="Plan en Markdown copiado de assets/demo-plan-template.md.")
    plan_path = parser.parse_args(argv).plan
    try:
        text = plan_path.read_text(encoding="utf-8")
    except OSError as read_error:
        print(f"✗ check_demo_plan: no se pudo leer {plan_path}: {read_error.strerror}", file=sys.stderr)
        return 1
    problems, by_state = check_plan(text)
    for problem in problems:
        print(f"✗ {plan_path} [{problem.section}]: {problem.message}", file=sys.stderr)
    live = by_state[VERIFIED] + by_state[FIXTURE]
    print(f"En vivo: {', '.join(live) or 'ninguno'}")
    print(f"Con evidencia previa: {', '.join(by_state[PREVIOUS]) or 'ninguno'}")
    print(f"Pendiente: {', '.join(by_state[PENDING]) or 'nada'}")
    if problems:
        print(f"check_demo_plan: {len(problems)} problema(s) en {plan_path}", file=sys.stderr)
        return 1
    print(f"✓ check_demo_plan: plan completo en {plan_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
