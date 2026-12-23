"""Linter de comportamiento para CLIs existentes. Ejecuta únicamente la orden indicada, sin shell."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from tables import fixed_table
from choices import choices
from contract import BUILDER_TITLE, audit_contract, inspect_builder, review
from controls import CONTROL_PROFILES, inspect_control
from environment import agent_free, isolated_configuration
from fields import FIELD_PROFILES, FieldAudit, inspect_parity, plain_hint, text_below
from header_style import inspect_persistence, inspect_small, single_header
from legibility import NARROW, inspect_accessible, inspect_contrast, inspect_emojis, inspect_redirected, load_catalog
from listing import read_list
from menus import MenuAudit, inspect_recent, inspect_short
from appearance import inspect_appearance
from network import NETWORK_PROFILES, WRITING_PROFILES, Session, inspect_confirmation, inspect_gates, inspect_network
from outcome import inspect_cancel, inspect_empty, inspect_equivalent, program_length
from pointer import MOUSE_OFF, inspect_mouse, inspect_mouse_off
from printed import PrintedAudit
from pty_harness import KEYS, PTY_UNAVAILABLE_REASON, SEPARATES_STDOUT, PtyProcess, ScreenEmulator, strip_ansi
from real_terminal import inspect_width
from remote import TestServer, inspect_remote
from reserved import reserved_shortcuts
from search import inspect_search
from session import SessionAudit, inspect_break, inspect_hangup, inspect_ignored_interrupt, inspect_restored
from waiting import inspect_deadline, inspect_speed, inspect_wait
from rules import BEGIN, BOX, HEADER_CONTROLS, RULES, Report, checklist, custom_keys, focused, launcher, machine, plain, preserved_marks, terminal, toggled

MENU_PROFILES = ("answer", "back", "search-all", "multiselect", "detail", "loop", "numbered", "short", "recent")
INTERACTIVE_PROFILES = ("checklist", "launcher", "prompt256", "no-color", "keys", "choices", "menu", "rating", "builder", "cancel", "equivalent", "session", *CONTROL_PROFILES, *MENU_PROFILES,
                        "parity", "mouse", "style", "waiting", "contrast", "redirected", "accessible", "decline")
# Confirman una respuesta: solo con --answer, sobre datos de prueba.
ANSWERING_PROFILES = ("answer", "loop", "recent", "equivalent", "remote", "parity", *WRITING_PROFILES)
SERVER_PROFILES = ("remote", "decline", *NETWORK_PROFILES)
# Miran un estilo que hay que dibujar o corren más de una vez: una captura no alcanza.
PRINTED_PROFILES = {"help": PrintedAudit.help, "report": PrintedAudit.printed, "batch": PrintedAudit.batch}
PLAIN_PROFILES = ("pipe", "json", "ci", "dumb", "agent", "table", "empty", "appearance", "remote", "deadline", "speed", "width", *PRINTED_PROFILES, *NETWORK_PROFILES)
REQUIRED_OPTIONS = {"parity": ("flag", "value"), "optional": ("optional",), "live": ("responses", "match"), "existing": ("responses",)}
INTERACTIVE_COLUMNS = 100
PLAIN_COLUMNS = 80
PROFILES = (*INTERACTIVE_PROFILES, *PLAIN_PROFILES)
SETTLE = 0.18
ANIMATION_SAMPLE = 0.45
COUNTDOWN_SAMPLE = 1.1
MODE_TIMEOUT = 1.5
MODE_POLL = 0.05
EDITOR_TIMEOUT = 5
# Con qué arranca el encabezado del kit si el proyecto no declara ni guardó otra cosa, en el orden en que se ve.
INITIAL_DEFAULTS = {"effect": "brillo", "palette": "tokyo-night", "font": "original", "mode": "manual"}
HEADER_CHOICE = re.compile(r"· (\S+)")
LAUNCHER_FILE = "launcher.json"


def screen(process):
    """Solo el área visible, sin historial ni prompts ya borrados."""
    return ScreenEmulator(process.rows, process.columns).feed(process.raw).viewport()


def rating(report, snapshot):
    """Solo cuenta la escala completa en orden. No confundir íconos sueltos con la puntuación."""
    match = next((line.strip().replace(" ", "") for line in snapshot.splitlines()
                  if re.fullmatch(r"[★☆ ]+", line) and "★" in line), "")
    valid = len(match) == 5 and re.fullmatch(r"★+☆*", match)
    report.check("CLI021", valid, "estrellas")
    return match.count("★") if valid else None


def inspect_rating(report, process):
    value = rating(report, screen(process))
    for key, delta in (("left", -1), ("right", 1), ("left", -1)):
        if value is None:
            return
        process.send(key, pause=SETTLE)
        expected = min(5, max(1, value + delta))
        value = rating(report, screen(process))
        report.check("CLI022", value == expected, key)
    if value is not None:
        offset = len(process.raw)
        process.send("enter", pause=SETTLE)
        report.check("CLI023", f"{value}/5" in strip_ansi(process.raw[offset:]), "confirmar")


def inspect_choices(report, process, accent):
    """Prueba el desplazamiento sin aceptar ninguna opción."""
    def snapshot():
        return ScreenEmulator(process.rows, process.columns).feed(process.raw)
    state = choices(report, snapshot(), "opciones", accent)
    if not state:
        return
    for key, direction in (("page_down", 1), ("page_up", -1)):
        position, total, count = state
        process.send(key, pause=SETTLE)
        state = choices(report, snapshot(), key, accent)
        # Los títulos de grupo ocupan filas: una página muestra más o menos opciones según dónde caiga.
        moved = (state[0] - position) * direction if state else 0
        at_edge = position == (total if direction > 0 else 1)
        report.check("CLI019", state and state[1] == total and (moved == 0 if at_edge else 1 <= moved <= count), key)
        if not state:
            return


def inspect_list(report, process):
    current = ScreenEmulator(process.rows, process.columns).feed(process.raw)
    initial = before = current.viewport()
    checklist(report, current)
    if len(focused(before)) != 1:
        return
    for step in ("alternar", "restaurar"):
        process.send("space", pause=SETTLE)
        after = screen(process)
        toggled(report, before, after, step)
        before = after
    def options_only(snapshot):
        return [line for line in snapshot.splitlines() if BOX.match(line)]
    report.check("CLI014", options_only(initial) == options_only(before), "restaurar")
    if len(options_only(before)) > 1:
        process.send("down", pause=SETTLE)
        after = screen(process)
        report.check("CLI006", len(focused(after)) == 1 and focused(after) != focused(before)
                     and preserved_marks(before, after), "mover")


def mode_state(snapshot, label):
    match = re.search(r"(?<![\w+])" + re.escape(label) + r" +(manual|auto)(?: +(\d+)s)?", snapshot)
    if not match:
        return "", None
    return match[1], int(match[2]) if match[2] else None


def wait_for_mode(process, label, expected):
    """Esperar el redibujo sin reenviar el atajo, que volvería al modo inicial."""
    deadline = time.monotonic() + MODE_TIMEOUT
    while True:
        snapshot = screen(process)
        mode, seconds = mode_state(snapshot, label)
        if mode == expected and (mode == "manual" or seconds is not None):
            return snapshot, mode, seconds
        if time.monotonic() >= deadline:
            return snapshot, mode, seconds
        time.sleep(MODE_POLL)


def shows(process, text):
    """Espera el texto en la pantalla: abrir el editor de colores lleva más que una pausa en una máquina ocupada."""
    deadline = time.monotonic() + EDITOR_TIMEOUT
    while text not in screen(process):
        if time.monotonic() >= deadline:
            return False
        time.sleep(MODE_POLL)
    return True


def inspect_header(report, process, prompt, initial_mode, expected_effect, expected_palette, expected_font):
    time.sleep(ANIMATION_SAMPLE)
    raw = process.raw
    current = ScreenEmulator(process.rows, process.columns).feed(raw)

    before = current.viewport()
    launcher(report, raw, current, current)
    if HEADER_CONTROLS["detailColumns"] <= process.columns < HEADER_CONTROLS["sideColumns"]:
        line = next((line for line in before.splitlines() if "Ctrl+E" in line), "")
        expected = (expected_effect, expected_palette, expected_font)
        shown = HEADER_CHOICE.findall(line)
        report.check("VIS023", all(f" {value} " in line for value in expected), "inicio",
                     actual=" ".join(f"--initial-{kind} {value}" for kind, value in zip(INITIAL_DEFAULTS, shown)))
        report.check("VIS018", line.endswith(initial_mode), "inicio")
    for action in HEADER_CONTROLS["actions"]:
        title = action["title"]
        process.send(action["sequence"], pause=SETTLE)
        opened = screen(process)
        title_row = next((line for line in opened.splitlines() if title in line and "│" in line), "")
        border = next((line for line in opened.splitlines() if "╭─" in line and "╮" in line), "")
        inset = border and border.index("╭") >= 2 and border.index("╮") < process.columns - 2
        report.check("VIS022", inset and "╰" in opened and "╯" in opened and title_row.count("│") >= 2, title)
        process.send("down", pause=SETTLE)
        preview = screen(process)
        if action["kind"] == "palette":
            # Nunca enviar Enter. Una prueba de la vista previa no debe persistir preferencias.
            editor = bool(title_row and shows(process, "Tab"))
            if editor:
                process.send("\t", pause=SETTLE)
                editor = shows(process, "Personalizada")
            if editor:
                sample = "#5cf #fb8"
                process.send(sample, pause=SETTLE)
                editor = shows(process, sample)
            report.check("VIS038", editor, title)
        process.send("escape", pause=SETTLE)
        restored = screen(process)
        report.check("VIS021", title_row and preview != opened and "╭─" not in restored and prompt in restored, title)
        report.check("VIS011", prompt in restored, title)


def open_question(report, options, env, rows=None, stdout=None, ignores_interrupt=False):
    """Recorre los pasos hasta la pregunta de `--at`. Devuelve el proceso, o `None` si no llegó."""
    rows = rows or options.rows
    process = PtyProcess(options.command, env={**env, "LINES": str(rows)}, rows=rows, columns=options.columns, stdout=stdout, ignores_interrupt=ignores_interrupt)
    is_ready = False
    options.lists_before = 0
    try:
        offset = 0
        for number, (prompt, key) in enumerate(options.step, 1):
            try:
                offset = process.expect(prompt, options.timeout, after=offset)
            except AssertionError:
                report.check("CLI012", False, f"paso {number}")
                return None
            process.settle(SETTLE)
            options.lists_before = options.lists_before + 1 if read_list(process, prompt).items else 0
            process.send(key)
        try:
            process.expect(options.at, options.timeout, after=offset)
        except AssertionError:
            report.check("CLI012", False, "pregunta")
            return None
        process.settle(SETTLE)
        is_ready = options.at in screen(process)
        report.check("CLI012", is_ready, "pregunta")
        return process if is_ready else None
    finally:
        if not is_ready:
            process.close()


def inspect_menu(report, process, options):
    audit = MenuAudit(report, process, options, SETTLE)
    {"answer": audit.answer, "back": audit.back, "search-all": audit.search_all, "multiselect": audit.multiselect,
     "detail": audit.detail, "loop": audit.loop, "numbered": audit.numbered}[options.profile]()


def interactive(report, options, env):
    if PTY_UNAVAILABLE_REASON:
        raise ValueError(PTY_UNAVAILABLE_REASON)
    if options.profile == "short":
        inspect_short(report, lambda rows: open_question(report, options, env, rows), options)
        return
    if options.profile == "recent":
        with tempfile.TemporaryDirectory() as directory:
            writable = isolated_configuration(env, directory)
            agent = {**writable, "AI_AGENT": "1"}
            inspect_recent(report, lambda: open_question(report, options, writable), options, Path(directory), SETTLE,
                           lambda: subprocess.run(options.command, env=agent, stdin=subprocess.DEVNULL, capture_output=True, timeout=options.timeout).returncode)
        return
    if options.profile == "style":
        with tempfile.TemporaryDirectory() as directory:
            writable = isolated_configuration(env, directory)
            inspect_persistence(report, lambda: open_question(report, options, writable), Path(directory), SETTLE)
        inspect_small(report, lambda rows, columns: PtyProcess(options.command, env={**env, "LINES": str(rows), "COLUMNS": str(columns)}, rows=rows, columns=columns))
        return
    if options.profile == "contrast":
        inspect_contrast(report, lambda **variables: open_question(report, options, {**env, **variables}))
        return
    if options.profile == "decline":
        inspect_confirmation(report, options, env, lambda environment: open_question(report, options, environment))
        return
    if options.profile == "redirected":
        with tempfile.TemporaryFile() as output:
            process = open_question(report, options, env, stdout=output)
            if process is not None:
                try:
                    inspect_redirected(report, process, options.columns)
                    process.send("ctrl_c")
                finally:
                    process.close()
        return
    if options.profile == "accessible":
        name, _, value = options.accessible_env.partition("=")
        env = {**env, name: value or "1"}
    if options.profile == "equivalent":
        with tempfile.TemporaryFile() as output:
            process = open_question(report, options, env, stdout=output)
            if process is not None:
                try:
                    inspect_equivalent(report, process, options, env, output if SEPARATES_STDOUT else None)
                    terminal(report, process.raw, process.rows)
                finally:
                    process.close()
        return
    process = open_question(report, options, env)
    if process is None:
        return
    try:
        if options.profile in ("session", "keys", "choices", "menu"):
            reserved_shortcuts(report, screen(process).splitlines(), "leyenda")
        if options.profile in ("choices", "menu") and (catalog := load_catalog(options.emoji_catalog)):
            inspect_emojis(report, read_list(process, options.at), catalog)
        if options.profile == "session":
            SessionAudit(report, process, options, SETTLE).inspect()
        if options.profile == "accessible":
            inspect_accessible(report, process, options.at)
        if options.profile == "waiting":
            inspect_wait(report, process, options, env)
            terminal(report, process.raw, process.rows)
            return
        if options.profile == "parity":
            inspect_parity(report, process, options, env, SETTLE)
        if options.profile == "mouse":
            inspect_mouse(report, process, options, SETTLE)
            unaided = open_question(report, options, {**env, **MOUSE_OFF})
            if unaided is not None:
                try:
                    inspect_mouse_off(report, unaided)
                finally:
                    unaided.close()
            if not process.is_running and not options.answer:
                terminal(report, process.raw, process.rows)  # el clic cerró la pregunta: no queda nada que cancelar
                return
        if options.profile == "cancel":
            inspect_cancel(report, process, options)
            terminal(report, process.raw, process.rows)
            return
        if options.profile == "search":
            inspect_search(report, process, options, SETTLE)
        elif options.profile in MENU_PROFILES:
            inspect_menu(report, process, options)
        elif options.profile in CONTROL_PROFILES:
            instructions = text_below(process, options.at)
            inspect_control(report, process, options, SETTLE)
            if options.profile in FIELD_PROFILES:
                FieldAudit(report, process, options, SETTLE, instructions).inspect()
        elif options.profile == "rating":
            inspect_rating(report, process)
        elif options.profile in ("choices", "menu"):
            inspect_choices(report, process, options.accent)
            audit = MenuAudit(report, process, options, SETTLE)
            audit.inspect_window()
            if options.tinted:
                audit.inspect_tint()
            if options.profile == "menu":
                audit.inspect_path()
        elif options.profile == "checklist":
            inspect_list(report, process)
        elif options.profile == "launcher":
            inspect_header(report, process, options.at, options.initial_mode, options.initial_effect, options.initial_palette,
                           options.initial_font)
            single_header(report, process)
        elif options.profile == "keys":
            custom_keys(report, ScreenEmulator(process.rows, process.columns).feed(process.raw), options.key)
        elif options.profile == "no-color":
            plain(report, process.raw, options.columns, "NO_COLOR")
            if options.hint:
                plain_hint(report, process, options)
        elif options.profile == "builder":
            inspect_builder(process, report.check, timeout=options.timeout)  # sale con Esc y entrega el comando
            terminal(report, process.raw, process.rows)
            return
        if options.answer and not process.is_running:
            # La respuesta era la última: el CLI ya terminó y no hay nada que cancelar.
            report.check("CLI010", process.wait(options.timeout) == options.exit, "salida", actual=process.exit_code)
            terminal(report, process.raw, process.rows)
            return
        menu = options.profile == "menu"
        exit_key = "ctrl_c"
        if menu:
            shortcut = re.search(r"(?<!\S)(F1|⌃X)\s+salir", screen(process))
            report.check("CLI020", shortcut, "leyenda")
            exit_key = "\x18" if shortcut and shortcut[1] == "⌃X" else "f1"
        process.send(exit_key)
        try:
            report.check("CLI020" if menu else "CLI008", process.wait(options.timeout) == (0 if menu else 130),
                         "salir" if menu else "cancelar", actual=process.exit_code)
        except AssertionError:
            report.check("CLI011", False, "cancelar")
        terminal(report, process.raw, process.rows)
        if options.profile == "session" and sys.platform != "win32":
            inspect_restored(report, process)
            again = open_question(report, options, env)
            if again is not None:
                try:
                    inspect_hangup(report, again, options.timeout)
                finally:
                    again.close()
            inspect_ignored_interrupt(report, open_question(report, options, env, ignores_interrupt=True), options.timeout)
        elif options.profile == "session":
            inspect_break(report, open_question(report, options, env), options.timeout)
    finally:
        process.close()


def drawn(report, options, env):
    """Lo que el CLI escribe en una terminal: la pantalla de la pregunta de `--at` o, sin ella, la corrida entera."""
    if options.at:
        process = open_question(report, options, env)
        if process is None:
            return ""
        try:
            text = process.snapshot().viewport()
            process.send("ctrl_c")
            return text
        finally:
            process.close()
    process = PtyProcess(options.command, env=env, rows=options.rows, columns=options.columns)
    try:
        report.check("CLI010", process.wait(options.timeout) == options.exit, "salida", actual=process.exit_code)
        return process.raw
    finally:
        process.close()


def execute(report, options):
    env = dict(os.environ, COLUMNS=str(options.columns), LINES=str(options.rows), GOLFO_LAUNCHER_READ_ONLY="1")
    if options.all:
        audit_contract(report, options, env)
        return
    if options.profile in INTERACTIVE_PROFILES:
        env = agent_free(env)
        env.update(TERM="xterm-256color", COLORTERM="truecolor")
        for variable in ("NO_COLOR", "FORCE_COLOR", "CI"):
            env.pop(variable, None)
        if options.profile in ("no-color", "numbered"):
            env["NO_COLOR"] = "1"
        if options.profile == "prompt256":
            env.pop("COLORTERM")
            env["FORCE_COLOR"] = "2"
        interactive(report, options, env)
        return
    if options.profile == "empty":
        inspect_empty(report, options, env)
        return
    if options.profile == "remote":
        inspect_remote(report, options, agent_free(env))
        if not report.findings:  # sin un ensayo confiable tampoco se prueban los frenos
            with TestServer() as server:
                inspect_gates(report, Session(server, options, agent_free(env)))
        return
    if options.profile in NETWORK_PROFILES:
        inspect_network(report, options, agent_free(env))
        return
    if options.profile in PRINTED_PROFILES:
        if PTY_UNAVAILABLE_REASON:
            raise ValueError(PTY_UNAVAILABLE_REASON)
        PRINTED_PROFILES[options.profile](PrintedAudit(report, options, agent_free(env), options.command[:program_length(options.command)]))
        return
    if options.profile == "width":
        if PTY_UNAVAILABLE_REASON:
            raise ValueError(PTY_UNAVAILABLE_REASON)
        inspect_width(report, drawn(report, options, agent_free(env)))
        return
    if options.profile == "deadline":
        inspect_deadline(report, options, env)
        return
    if options.profile == "speed":
        inspect_speed(report, options, env, options.command[:program_length(options.command)])
        return
    if options.profile == "appearance":
        if PTY_UNAVAILABLE_REASON:
            raise ValueError(PTY_UNAVAILABLE_REASON)
        inspect_appearance(report, options, agent_free(env))
        return
    if options.profile in ("ci", "dumb", "agent"):
        env.update({"ci": {"CI": "1"}, "dumb": {"TERM": "dumb"}, "agent": {"AI_AGENT": "1"}}[options.profile])
        if PTY_UNAVAILABLE_REASON:
            raise ValueError(PTY_UNAVAILABLE_REASON)
        process = PtyProcess(options.command, env=env, rows=options.rows, columns=options.columns)
        try:
            status = process.wait(options.timeout)
            # Un agente lee una línea por paso, sin cortes: ahí no hay ancho que respetar.
            plain(report, process.raw, None if options.profile == "agent" else options.columns, options.profile)
        finally:
            process.close()
    else:
        result = subprocess.run(options.command, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=options.timeout)
        status = result.returncode
        output = result.stdout.decode("utf-8", errors="replace")
        if options.profile == "table":
            fixed_table(report, output)
        elif options.profile == "json":
            machine(report, output)
        else:
            plain(report, output, options.columns, "stdout")
        plain(report, result.stderr.decode("utf-8", errors="replace"), options.columns, "stderr")
    report.check("CLI010", status == options.exit, "salida", actual=status)


def initial_values(options):
    """Valores esperados del encabezado: lo pasado por flag, el JSON del lanzador y, por último, los del kit.

    El JSON es el de `--initial-from` o, si existe, el `launcher.json` de `VIVID_LAUNCHER_CONFIG_DIR`. El encabezado ignora
    ese último cuando está roto y arranca con los valores del kit, así que acá también se ignora."""
    directory = os.environ.get("VIVID_LAUNCHER_CONFIG_DIR")
    source = options.initial_from or (Path(directory) / LAUNCHER_FILE if directory else None)
    saved = {}
    if source and (options.initial_from or source.is_file()):
        try:
            saved = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            if options.initial_from:
                raise ValueError(f"no pude leer los valores iniciales de {source.name}: {type(error).__name__}") from error
        if not isinstance(saved, dict):
            if options.initial_from:
                raise ValueError(f"{source.name} tiene que ser un objeto con effect, palette, font o mode")
            saved = {}
    for kind, default in INITIAL_DEFAULTS.items():
        setattr(options, f"initial_{kind}", getattr(options, f"initial_{kind}") or str(saved.get(kind) or default))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # en Windows, un pipe usa la página de códigos local
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--all", action="store_true", help="generar las pruebas desde el esquema de --help --json")
    parser.add_argument("--rules", action="store_true", help="listar las reglas disponibles")
    parser.add_argument("--capture", type=Path, help="leer una captura UTF-8 sin ejecutar un proceso")
    parser.add_argument("--accent", help="color del foco en choices o menu, como #5EC4B6")
    parser.add_argument("--initial-palette", help="paleta con la que arranca el proyecto (tokyo-night)")
    parser.add_argument("--initial-font", help="fuente con la que arranca el proyecto (original)")
    parser.add_argument("--initial-effect", help="efecto con el que arranca el proyecto (brillo)")
    parser.add_argument("--initial-mode", choices=("auto", "manual"), help="modo esperado del encabezado (manual)")
    parser.add_argument("--initial-from", type=Path, metavar="LAUNCHER.JSON", help="leer del JSON del lanzador los valores iniciales que no se pasen")
    parser.add_argument("--key", action="append", default=[], help="etiqueta visible para el perfil keys (repetible)")
    parser.add_argument("--at", help="texto de la pregunta donde probar")
    parser.add_argument("--hint", help="placeholder esperado en el campo vacío")
    parser.add_argument("--query", help="texto de prueba para filtrar")
    parser.add_argument("--match", help="etiqueta que debe coincidir")
    parser.add_argument("--absent", help="opción que --query tiene que ocultar (search)")
    parser.add_argument("--first", help="opción que --query tiene que dejar con el foco (search)")
    parser.add_argument("--typo", help="consulta con un error de tipeo que tiene que sugerir --match (search)")
    parser.add_argument("--minimum", type=int, default=0, help="cuántas marcas exige la pregunta (multiselect)")
    parser.add_argument("--tinted", metavar="OPCIÓN", help="opción cuyo color es parte del dato (choices, menu)")
    parser.add_argument("--back-to", metavar="PREGUNTA", help="paso al que vuelve Ctrl+A, si no es el último --step (back)")
    parser.add_argument("--answer", action="store_true", help="confirmar con Enter. Solo con datos de prueba: el CLI puede actuar")
    parser.add_argument("--server-env", metavar="VARIABLE", help="variable de donde el CLI lee la dirección de su API (remote)")
    parser.add_argument("--secret-env", metavar="VARIABLE", help="variable de donde lee su secreto: recibe uno de prueba (remote)")
    parser.add_argument("--confirm-flag", metavar="FLAG", help="flag de la orden que confirma la acción: se prueba sin él (remote)")
    parser.add_argument("--responses", type=Path, metavar="JSON", help='qué contesta el servidor, como {"GET /items": []} (live, existing, decline)')
    parser.add_argument("--optional", metavar="RUTA", help="ruta de la API de un paso opcional, que contesta 403 (optional)")
    parser.add_argument("--record-flag", metavar="FLAG", default="--output-dir", help="flag con la carpeta del registro (record)")
    parser.add_argument("--flag", help="flag equivalente a la pregunta (parity)")
    parser.add_argument("--value", help="valor que se prueba en el flag y en la pregunta (parity)")
    parser.add_argument("--limit-flag", metavar="FLAG", default="--timeout", help="flag con el tope en segundos (deadline)")
    parser.add_argument("--budget", type=float, default=0.3, help="segundos que puede tardar de más que --version (speed)")
    parser.add_argument("--heartbeat", type=float, default=20, help="segundos entre renglones de una espera sin terminal (waiting)")
    parser.add_argument("--still-env", metavar="VARIABLE=VALOR", help="preferencia de movimiento reducido del CLI (waiting)")
    parser.add_argument("--accessible-env", metavar="VARIABLE=VALOR", default="NO_COLOR=1", help="lo que activa el modo sin redibujado (accessible)")
    parser.add_argument("--emoji-catalog", type=Path, metavar="CARPETA", help="carpeta scripts/emoji de vivid-visual-output (choices, menu)")
    parser.add_argument("--step", nargs=2, action="append", default=[], metavar=("PREGUNTA", "TECLA"))
    parser.add_argument("--columns", type=int, help="ancho (100; 80 en salida plana)")
    parser.add_argument("--rows", type=int, default=40)
    parser.add_argument("--timeout", type=float, default=5)
    parser.add_argument("--exit", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    if options.rules:
        print(json.dumps(RULES, ensure_ascii=False, indent=2))
        return 0
    if options.command[:1] == ["--"]:
        options.command = options.command[1:]
    if options.all and (options.profile or options.capture or not options.command):
        parser.error("--all va solo con -- comando")
    if options.profile == "builder" and not options.at:
        options.at = BUILDER_TITLE
    if not options.all and not options.profile or bool(options.command) == bool(options.capture):
        parser.error("indicá --all o --profile y una sola fuente, --capture archivo o -- comando")
    if options.columns is None and options.profile == "redirected":
        options.columns = NARROW
    if options.columns is None:
        options.columns = PLAIN_COLUMNS if options.profile in PLAIN_PROFILES else INTERACTIVE_COLUMNS
    if not (1 <= options.columns <= 1000 and 1 <= options.rows <= 500 and 0 < options.timeout <= 120):
        parser.error("usá 1–1000 columnas, 1–500 filas y un plazo de hasta 120 segundos")
    if options.accent is not None:
        if options.profile not in ("choices", "menu") or not re.fullmatch(r"#[0-9a-fA-F]{6}", options.accent):
            parser.error("--accent requiere choices o menu y un valor #RRGGBB")
        options.accent = tuple(bytes.fromhex(options.accent[1:]))
    if options.capture and options.profile in (*CONTROL_PROFILES, *MENU_PROFILES, "prompt256", "builder", "cancel", "equivalent", "empty", "session", "appearance", "remote", "deadline", "speed", "parity", "mouse", "style", "waiting",
                                                "contrast", "redirected", "accessible", "decline", *PRINTED_PROFILES, *NETWORK_PROFILES):
        parser.error(f"{options.profile} requiere una terminal real")
    if options.profile == "placeholder" and not options.hint:
        parser.error("placeholder requiere --hint")
    if options.profile == "search" and not (options.match and (options.query or "").strip()):
        parser.error("search requiere --query y --match")
    if options.profile == "multiselect" and not (options.query or "").strip():
        parser.error("multiselect requiere --query, un texto que filtre la lista")
    if options.query and not options.query.isprintable():
        parser.error("--query lleva solo texto, sin teclas")
    if options.profile in ANSWERING_PROFILES and not options.answer:
        action = "ejecuta la acción" if options.profile in SERVER_PROFILES else "manda Enter y el CLI puede actuar"
        parser.error(f"{options.profile} {action}. Corrélo sobre datos de prueba y sumá --answer")
    if options.profile in SERVER_PROFILES and not options.server_env:
        parser.error(f"{options.profile} requiere --server-env con la variable que lleva la dirección de la API")
    for profile, needed in REQUIRED_OPTIONS.items():
        missing = [name for name in needed if getattr(options, name) is None]
        if options.profile == profile and missing:
            parser.error(f"{profile} requiere " + " y ".join(f"--{name}" for name in missing))
    if options.profile == "back" and not options.step:
        parser.error("back necesita al menos un --step: vuelve de --at a la pregunta anterior")
    if options.back_to and options.back_to not in [question for question, _ in options.step]:
        parser.error("--back-to tiene que ser la pregunta de uno de los --step")
    if options.key and options.profile != "keys":
        parser.error("--key solo corresponde al perfil keys")
    if options.profile == "keys" and (not options.key or any(not key.strip() for key in options.key)):
        parser.error("keys necesita al menos una etiqueta --key")
    if options.command and options.profile in INTERACTIVE_PROFILES and not options.at:
        parser.error("indicá --at con la pregunta esperada")
    if any(key not in KEYS or not prompt for prompt, key in options.step):
        parser.error("cada paso necesita texto y una tecla de " + ", ".join(KEYS))
    report = Report(options.profile or "all")
    try:
        if options.capture:
            raw = options.capture.read_bytes().decode("utf-8")
            if options.profile == "table":
                fixed_table(report, raw)
            elif options.profile == "rating":
                rating(report, ScreenEmulator(options.rows, options.columns).feed(raw).viewport())
            elif options.profile in ("choices", "menu"):
                choices(report, ScreenEmulator(options.rows, options.columns).feed(raw), "captura", options.accent)
            elif options.profile == "checklist":
                checklist(report, ScreenEmulator(options.rows, options.columns).feed(raw))
            elif options.profile == "launcher":
                launcher(report, raw, ScreenEmulator(options.rows, options.columns).feed(raw))
            elif options.profile == "keys":
                custom_keys(report, ScreenEmulator(options.rows, options.columns).feed(raw), options.key)
            elif options.profile == "json":
                machine(report, raw)
            elif options.profile == "width":
                inspect_width(report, raw)
            else:
                plain(report, raw, options.columns, "captura")
        else:
            if options.profile == "launcher":
                initial_values(options)
            execute(report, options)
    except (subprocess.TimeoutExpired, AssertionError):
        report.check("CLI011", False, "ejecución")
    except (ValueError, OSError) as error:
        print(json.dumps({"error": f"No pude ejecutar la verificación: {error}"}), file=sys.stderr)
        return 2
    result = report.result()
    if options.all:
        result["review"] = review(report)
    if options.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        for item in report.findings:
            row = f" fila {item['row']}" if item["row"] else ""
            print(f"{item['rule']} [{item['step']}{row}] {item['message']}. {item['fix']}")
        for item in result.get("review", ()):
            print({"passed": "✓", "failed": "✗", "unchecked": "·"}[item["status"]], item["row"], item["detail"])
        print(f"{len(result['passed'])} reglas aprobadas · {len(report.findings)} hallazgos · {len(result['unchecked'])} sin evaluar")
    return int(bool(report.findings))


if __name__ == "__main__":
    sys.exit(main())
