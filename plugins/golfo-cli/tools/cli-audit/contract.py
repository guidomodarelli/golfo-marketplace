"""Pruebas que salen del esquema de `--help --json`, sin escribir un caso por flag.

Cada invocación lleva un error de uso a propósito, pide la ayuda o se corta con Ctrl+C en la primera pregunta. Un CLI que
no valida antes de actuar podría ejecutar algo igual: correlo contra datos de prueba."""

from concurrent.futures import ThreadPoolExecutor
import json
import re
import subprocess
import time

from scripted import ScriptedUse
from strict import StrictUse
from rules import has_unbreakable_overflow, visible_width
from pty_harness import PTY_UNAVAILABLE_REASON, PtyProcess, ScreenEmulator, strip_ansi

UNKNOWN_FLAG = "--cli-audit-desconocido"
INVALID_VALUE = "cli-audit invalido"
BUILDER_TITLE = "Armá tu comando"
WORKERS = 6
SETTLE = 0.2
USAGE = 2
HELP_COLUMNS = 80
# Tipos cuyo valor inválido se puede deducir. Una lista abierta o un texto acepta casi todo.
CLOSED_TYPES = ("choice", "many", "number", "time")
TERMINAL = {"TERM": "xterm-256color", "COLORTERM": "truecolor"}


def load_schema(command, env, timeout):
    """Lee el esquema. Falla con un motivo accionable si el CLI no lo ofrece."""
    result = subprocess.run([*command, "--help", "--json"], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    try:
        schema = json.loads(result.stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        schema = None
    if result.returncode or not isinstance(schema, dict):
        raise ValueError("--all necesita el esquema de --help --json. Definí el CLI con defineCli o exportá ese documento")
    return schema


def is_complete(schema):
    scopes = [schema, *schema.get("commands", [])]
    return bool(schema.get("name") and schema.get("version")) and all(
        isinstance(scope.get("flags"), list) and all(flag.get("flag") and flag.get("type") for flag in scope["flags"]) for scope in scopes)


def shown_flag(flag):
    """El nombre que muestran la ayuda y el armador: un interruptor activo por defecto figura con el que lo apaga."""
    return "--no-" + flag["flag"][2:] if flag["type"] == "toggle" and flag.get("default") is True else flag["flag"]


def names_flag(text, flag):
    """El flag entero: `--site` no está en `--site-id`."""
    return re.search(r"(?<![\w-])" + re.escape(flag) + r"(?![\w-])", text) is not None


def agent_variable(name):
    return re.sub(r"[^A-Z0-9]+", "_", name.upper()) + "_AGENT"


class Contract:
    def __init__(self, options, env, schema):
        self.command, self.options, self.schema = options.command, options, schema
        clean = {key: value for key, value in env.items() if key not in ("NO_COLOR", "FORCE_COLOR", "CI")}
        self.human = {**clean, **TERMINAL, agent_variable(schema["name"]): "0"}
        self.agent = {**clean, **TERMINAL, "AI_AGENT": "1"}
        self.agent.pop(agent_variable(schema["name"]), None)
        # El esquema no lista los flags que agrega el kit, así que se lee de la ayuda. Un CLI que no lo tiene lo rechaza.
        self.no_input = ["--no-input"] if names_flag(self.run("--help")[1], "--no-input") else []

    def run(self, *arguments):
        # argparse y otros parsers cortan la ayuda según COLUMNS, también por pipe.
        environment = {**self.human, "COLUMNS": str(HELP_COLUMNS)}
        result = subprocess.run([*self.command, *arguments], env=environment, stdin=subprocess.DEVNULL, capture_output=True, timeout=self.options.timeout)
        return result.returncode, result.stdout.decode("utf-8", errors="replace"), result.stderr.decode("utf-8", errors="replace")

    def process(self, *arguments, env=None):
        return PtyProcess([*self.command, *arguments], env=env or self.human, rows=self.options.rows, columns=self.options.columns)

    def scopes(self):
        """Raíz y subcomandos. Cada uno hereda los flags generales."""
        common = self.schema["flags"]
        if not self.schema.get("commands"):
            return [([], common)]
        return [([entry["name"]], [*common, *entry["flags"]]) for entry in self.schema["commands"]]

    @staticmethod
    def required(flags):
        return [flag["flag"] for flag in flags if flag.get("required") and not flag.get("when") and "default" not in flag and not flag.get("positional")]

    # Cada caso devuelve una lista de (regla, pasó, paso, dato). Una lista vacía deja la regla sin evaluar.
    def help_names_flags(self, path, flags):
        status, output, _ = self.run(*path, "--help")
        missing = [shown_flag(flag) for flag in flags if not names_flag(output, shown_flag(flag)) and not self.shows_positional_choices(flag, output)]
        return [("CLI010", status == 0, "ayuda", status), ("CLI057", not missing, "ayuda", ", ".join(missing) or None),
                ("VIS001", "\x1b" not in output, "ayuda", None), *self.help_width(output)]

    @staticmethod
    def help_width(output):
        wide = next(((row, visible_width(line)) for row, line in enumerate(output.expandtabs(8).splitlines(), 1)
                     if visible_width(line) > HELP_COLUMNS and not has_unbreakable_overflow(line, HELP_COLUMNS)), None)
        return [("VIS002", wide is None, "ayuda" if wide is None else f"ayuda, renglón {wide[0]}", wide and wide[1])]

    @staticmethod
    def shows_positional_choices(flag, output):
        """`argparse` muestra un posicional con opciones como `{BR,AR}`, sin su nombre."""
        return bool(flag.get("positional") and flag.get("values")) and "{" + ",".join(option["value"] for option in flag["values"]) + "}" in output

    def version(self):
        status, output, _ = self.run("--version")
        return [("CLI058", status == 0 and self.schema["version"] in output, "--version", output.strip()[:40])]

    def unknown_flag(self, path):
        status, output, error = self.run(*path, *self.no_input, UNKNOWN_FLAG)
        return [("CLI059", status == USAGE and not output and UNKNOWN_FLAG in error, UNKNOWN_FLAG, status)]

    def json_error(self, path):
        if not self.schema.get("json"):
            return []
        status, output, _ = self.run(*path, "--json", UNKNOWN_FLAG)
        try:
            document = json.loads(output)
        except json.JSONDecodeError:
            document = None
        error = document.get("error") if isinstance(document, dict) else None
        message = error.get("message") if isinstance(error, dict) else None
        # Que no sea JSON, que salga con otro código y que no diga la causa se corrigen en lugares distintos.
        found = [("CLI009", isinstance(document, dict), "--json con un error", None), ("CLI010", status == USAGE, "--json con un error", status)]
        if isinstance(document, dict):
            found.append(("CLI070", isinstance(message, str) and UNKNOWN_FLAG in message and "stderr" not in message, "--json con un error", None))
        return found

    def missing_flags(self, path, flags):
        required = self.required(flags)
        if not required:
            return []
        status, output, error = self.run(*path, *self.no_input)
        unnamed = [flag for flag in required if not names_flag(error, flag)]
        return [("CLI060", status == USAGE and not output and not unnamed, "faltantes", ", ".join(unnamed) or status)]

    def invalid_value(self, path, flag):
        status, output, error = self.run(*path, *self.no_input, flag["flag"], INVALID_VALUE)
        values = [option["value"] for option in flag.get("values", [])]
        explained = names_flag(error, flag["flag"]) and (not values or values[0] in error)
        return [("CLI061", status == USAGE and not output and explained, flag["flag"], status)]

    def agent_never_asks(self, path, flags):
        if not self.required(flags) or PTY_UNAVAILABLE_REASON:
            return []
        process = self.process(*path, env=self.agent)
        try:
            status = process.wait(self.options.timeout)
        except AssertionError:
            return [("CLI011", False, "modo agente", None)]
        finally:
            process.close()
        return [("CLI011", True, "modo agente", None), ("CLI010", status == USAGE, "modo agente", status), ("VIS001", "\x1b" not in process.raw, "modo agente", None)]

    def asks_and_cancels(self, path, flags):
        if not self.required(flags) or PTY_UNAVAILABLE_REASON:
            return []
        process = self.process(*path)
        try:
            deadline = time.monotonic() + self.options.timeout
            # La leyenda de una pregunta nombra Enter. Antes de verla no hay nada que cancelar.
            while "Enter" not in process.visible and time.monotonic() < deadline and process.exit_code is None:
                time.sleep(SETTLE / 4)
            asked = "Enter" in process.visible
            if not asked:
                return [("CLI062", False, "primera pregunta", None)]
            process.send("ctrl_c")
            status = process.wait(self.options.timeout)
            # Quien no lo oculta no tiene nada que restaurar.
            hidden, shown = process.raw.rfind("\x1b[?25l"), process.raw.rfind("\x1b[?25h")
            return [("CLI062", True, "primera pregunta", None), ("CLI008", status == 130, "Ctrl+C", status),
                    ("VIS003", hidden <= shown, "Ctrl+C", None)]
        except AssertionError:
            return [("CLI011", False, "Ctrl+C", None)]
        finally:
            process.close()

    def builder(self):
        if PTY_UNAVAILABLE_REASON:
            return []
        process = self.process("--help")
        try:
            process.expect(BUILDER_TITLE, self.options.timeout)
        except AssertionError:
            process.close()
            return []
        try:
            found = []
            inspect_builder(process, lambda *result: found.append((*result, None)), self.schema, self.options.timeout)
            return found
        finally:
            process.close()

    def cases(self):
        yield self.version, ()
        yield self.builder, ()
        for path, flags in self.scopes():
            yield self.help_names_flags, (path, flags)
            yield self.unknown_flag, (path,)
            yield self.json_error, (path,)
            yield self.missing_flags, (path, flags)
            yield self.agent_never_asks, (path, flags)
            yield self.asks_and_cancels, (path, flags)
            for flag in flags:
                if flag["type"] in CLOSED_TYPES and not flag.get("open") and not flag.get("when") and not flag.get("positional"):
                    yield self.invalid_value, (path, flag)
        yield from ScriptedUse(self, UNKNOWN_FLAG, names_flag, agent_variable).cases()
        yield from StrictUse(self, UNKNOWN_FLAG, names_flag, agent_variable, BUILDER_TITLE).cases()


def viewport(process):
    return ScreenEmulator(process.rows, process.columns).feed(process.raw).viewport()


def inspect_builder(process, check, schema=None, timeout=5):
    """Suma un interruptor, lo deshace, lo vuelve a sumar y sale. Los interruptores no abren un control que completar."""
    flags = schema["flags"] if schema else [{"flag": flag, "type": "toggle"} for flag in re.findall(r"◯ .*?(--(?:yes|force|dry-run))\b", viewport(process))]
    toggle = next((shown_flag(flag) for flag in flags if flag["type"] == "toggle" and not flag.get("when")), None)
    listed = len(re.findall(r"[◯◉].*--", viewport(process)))
    if toggle:
        process.type_text("/" + toggle.lstrip("-"))
        process.send("enter", pause=SETTLE)
        filtered = len(re.findall(r"[◯◉].*--", viewport(process)))
        check("CLI065", 0 < filtered <= listed and toggle in viewport(process), "buscar")
        process.send("space", pause=SETTLE)
        command = [line for line in viewport(process).splitlines() if toggle in line and not re.search(r"[◯◉]", line)]
        check("CLI063", "1 flag" in viewport(process) and command, toggle)
        process.type_text("u")
        process.settle(SETTLE)
        check("CLI064", "0 flags" in viewport(process), "deshacer")
        process.send("space", pause=SETTLE)
        process.send("escape", pause=SETTLE)
    process.send("escape", pause=SETTLE)
    try:
        status = process.wait(timeout)
    except AssertionError:
        check("CLI011", False, "salir")
        return
    last = strip_ansi(process.raw).strip().splitlines()[-1:]
    check("CLI066", status == 0 and (not toggle or bool(last) and toggle in last[0]), "salir")


# Qué fila de «Revisión antes de entregar» acredita cada regla. El resto se comprueba con su perfil o a mano.
REVIEW = {
    "R1": (("CLI059", "CLI060", "CLI061", "CLI119"), "sin terminal falla con todos los flags que faltan"),
    "R3": (("CLI008", "CLI062", "VIS003"), "pregunta lo que falta y Ctrl+C sale con 130"),
    "R6": (("CLI057", "CLI058", "VIS001", "VIS002"), "ayuda completa, plana por pipe y de hasta 80 columnas"),
    "R10": (("CLI011", "CLI118"), "un agente nunca recibe una pregunta"),
}
MANUAL = {"R2": "comparar teclas y flags", "R4": "perfiles choices, radio o checklist", "R5": "respuestas en una línea", "R7": "cierre de un lote",
          "R8": "esperas y reintentos", "R9": "error de permisos", "R11": "perfil launcher"}


def review(report):
    """Filas R1 a R11: `passed`, `failed` o `unchecked`, con qué falta para completarlas."""
    failed = {item["rule"] for item in report.findings}
    rows = []
    for number in range(1, 12):
        row = f"R{number}"
        rules, description = REVIEW.get(row, ((), MANUAL.get(row)))
        status = "failed" if failed & set(rules) else "passed" if rules and set(rules) <= report.checked else "unchecked"
        rows.append({"row": row, "status": status, "detail": description})
    return rows


def audit_contract(report, options, env):
    schema = load_schema(options.command, env, options.timeout)
    report.check("CLI067", is_complete(schema), "esquema")
    if report.findings:
        return
    contract = Contract(options, env, schema)
    cases = list(contract.cases())

    def safely(case):
        method, arguments = case
        try:
            return method(*arguments)
        except subprocess.TimeoutExpired:
            return [("CLI011", False, method.__name__, None)]

    # Los casos son independientes. Los resultados se anotan en orden para que el informe no cambie entre corridas.
    with ThreadPoolExecutor(WORKERS) as pool:
        for results in pool.map(safely, cases):
            for rule, passed, step, actual in results:
                report.check(rule, passed, step, actual=actual)
