"""El CLI usado por un agente o un script: señales, errores que se corrigen en un intento, `--json` y salida sin sorpresas.

Igual que en `contract.py`, cada corrida lleva un error de uso, pide la ayuda o se corta en la primera pregunta."""

import json
import os
from pathlib import Path
import re
import tempfile
import time

from environment import agent_free, isolated_configuration
from pty_harness import PTY_UNAVAILABLE_REASON, PtyProcess, strip_ansi

USAGE, INTERRUPTED, TERMINATED = 2, 130, 143
POLL = 0.05
SIGNALS = (("CLAUDECODE", "1"), ("CODEX_SESSION_ID", "cli-audit"), ("HERMES_AGENT", "true"), ("CI", "true"))
EXTERNAL_PROGRAMS = ("PAGER", "GIT_PAGER", "MANPAGER", "EDITOR", "VISUAL", "BROWSER")
HELP_EXIT_CODES = ("0", "2", "130", "143")
TRACE = re.compile(r"Traceback \(most recent|^\s+at .+:\d+:\d+\)?$|^goroutine \d+ \[|^Exception in thread", re.M)
# «Corré tool --help» o el renglón de uso que argparse y otros parsers escriben con cada error.
# El resumen de uso de argparse, con los renglones sangrados que lo siguen.
USAGE_SUMMARY = re.compile(r"^[ \t]*(?:usage|uso):.*(?:\n[ \t]+\S.*)*", re.I | re.M)
HELP_POINTER = re.compile(r"(?<![\w-])--help(?![\w-])|^(?:usage|uso):", re.I | re.M)
CANCELLATION = re.compile(r"cancelad|cancell?ed|interrump|interrupted|aborted", re.I)
# Emojis y el área privada donde viven los íconos de Nerd Fonts. ✓, ✗ y → son texto.
DECORATION = re.compile("[\U0001f000-\U0001faff\u2705\u2728\u274c\u2b50\ufe0f\ue000-\uf8ff\U000f0000-\U0010fffd]")
SNAKE_CASE = re.compile(r"[a-z][a-z0-9]*(_[a-z0-9]+)*")


def closed_list(flag):
    return [option["value"] for option in flag.get("values", [])]


def names_value(text, value):
    return re.search(r"(?<![\w-])" + re.escape(value) + r"(?![\w-])", text) is not None


def files_under(directory):
    return {str(path.relative_to(directory)) for path in Path(directory).rglob("*")}


def cancelled_cleanly(text):
    """Un solo aviso y ninguna traza después de Ctrl+C."""
    return TRACE.search(text) is None and sum(bool(CANCELLATION.search(line)) for line in text.splitlines()) == 1


def without_usage(text):
    """El resumen de uso nombra todos los flags, pero no es un comando para reintentar."""
    return USAGE_SUMMARY.sub("", text)


class ScriptedUse:
    """Casos que se suman a los de `Contract`, con sus mismos entornos y su misma forma de devolver resultados."""

    def __init__(self, contract, unknown_flag, names_flag, agent_variable):
        self.contract, self.schema, self.options = contract, contract.schema, contract.options
        self.unknown_flag, self.names_flag = unknown_flag, names_flag
        self.override = agent_variable(contract.schema["name"])
        self.neutral = agent_free({name: value for name, value in contract.human.items() if name != self.override})

    def flags_named(self, path, flags):
        required = self.contract.required(flags)
        return [flag for flag in flags if flag["flag"] in required]

    def wait_for_question(self, process):
        """La leyenda de una pregunta nombra Enter."""
        deadline = time.monotonic() + self.options.timeout
        while "Enter" not in process.visible and process.is_running and time.monotonic() < deadline:
            time.sleep(POLL)
        return "Enter" in process.visible

    def asks_a_person(self, path):
        """Si no pregunta ni en una terminal común, lo dice CLI062 y las demás reglas de preguntas no se evalúan."""
        process = self.contract.process(*path)
        try:
            return self.wait_for_question(process)
        finally:
            process.close()

    # Ayuda y errores de uso
    def help_sections(self):
        output = self.contract.run("--help")[1]
        codes = re.search(r"^\s*(?:C[oó]digos? de salida|Salida|Exit (?:codes?|status))\b(.*)", output, re.I | re.M | re.S)
        listed = codes and all(re.search(rf"(?<!\d){code}(?!\d)", codes[1]) for code in HELP_EXIT_CODES)
        missing = [name for name, found in (("ejemplo", re.search(r"^\s*(?:Ejemplo|Example)", output, re.I | re.M)),
                                            ("códigos de salida " + ", ".join(HELP_EXIT_CODES), listed)) if not found]
        return [("CLI110", not missing, "ayuda", " y ".join(missing) or None),
                ("VIS053", DECORATION.search(output) is None, "ayuda", None)]

    def help_after_an_error(self, path):
        status, output, _ = self.contract.run(*path, self.unknown_flag, "--help")
        return [("CLI111", status == 0 and self.names_flag(output, "--help"), f"{self.unknown_flag} --help", status)]

    def usage_error(self, path):
        _, _, error = self.contract.run(*path, *self.contract.no_input, self.unknown_flag)
        return [("CLI116", TRACE.search(error) is None and bool(HELP_POINTER.search(error)), self.unknown_flag, None),
                ("VIS053", DECORATION.search(error) is None, self.unknown_flag, None)]

    def abbreviation(self, path, flags):
        """`--toke` por `--token`. El flag desconocido asegura el error aunque el CLI acepte la abreviatura."""
        names = {flag["flag"] for flag in flags}
        flag = next((flag for flag in flags if len(flag["flag"]) > 4 and not flag.get("positional") and flag["flag"][:-1] not in names), None)
        if flag is None:
            return []
        short = flag["flag"][:-1]
        value = [] if flag["type"] == "toggle" else [(closed_list(flag) or ["1"])[0]]
        status, _, error = self.contract.run(*path, *self.contract.no_input, short, *value, self.unknown_flag)
        found = [("CLI115", status == USAGE and self.names_flag(error, short), short, status)]
        clustered = re.search(r"^\s+(-[A-Za-z][\w-]+)", self.contract.run(*path, "--help")[1], re.M)
        return [*found, ("CLI115", clustered is None, "ayuda", clustered and clustered[1])]

    def missing_in_one_try(self, path, flags):
        """Con el error alcanza para corregir: los valores de cada faltante y un comando para completar."""
        required = self.flags_named(path, flags)
        if not required:
            return []
        _, _, error = self.contract.run(*path, *self.contract.no_input)
        unexplained = [flag["flag"] for flag in required if not all(names_value(error, value) for value in closed_list(flag))]
        valued = [flag["flag"] for flag in required if flag["type"] != "toggle"]
        retry = [line for line in without_usage(error).splitlines() if all(self.names_flag(line, flag["flag"]) for flag in required)
                 and all(re.search(re.escape(flag) + r"[ =][^\s,-]", line) for flag in valued)]
        # Con solo interruptores, el comando y la lista de faltantes se escriben igual.
        problem = ", ".join(unexplained) or (None if retry or not valued else "sin comando para reintentar")
        return [("CLI119", problem is None, "faltantes", problem)]

    # `--json`
    def json_shape(self, path, flags):
        if not self.schema.get("json"):
            return []
        found = [self.error_shape(path, [self.unknown_flag], ())]
        required = [flag["flag"] for flag in self.flags_named(path, flags)]
        if required:
            missing = self.error_shape(path, [], required)
            # Si el otro error tampoco es JSON, CLI009 ya lo dice.
            found.append(missing or found[0] and ("CLI120", False, "--json sin los obligatorios", "no es JSON"))
        return [result for result in found if result]

    def error_shape(self, path, arguments, required):
        plain_status = self.contract.run(*path, *self.contract.no_input, *arguments)[0]
        status, output, _ = self.contract.run(*path, "--json", *arguments)
        try:
            document = json.loads(output)
        except json.JSONDecodeError:
            return None
        error = document.get("error") if isinstance(document, dict) else None
        if not isinstance(error, dict):
            return "CLI120", False, "--json con un error", "error"
        code, allowed = error.get("code"), self.schema.get("error_codes") or self.schema.get("errorCodes")
        codes = [entry.get("code") if isinstance(entry, dict) else entry for entry in allowed] if allowed else None
        entries = error.get("missing") if isinstance(error.get("missing"), list) else []
        missing = [entry.get("flag") if isinstance(entry, dict) else None for entry in entries]
        problems = (("ok", document.get("ok") is not False),
                    ("error.code", not isinstance(code, str) or not SNAKE_CASE.fullmatch(code) or codes is not None and code not in codes),
                    ("error.missing", not all(isinstance(flag, str) for flag in missing) or any(flag not in missing for flag in required)),
                    ("error.retry_command", bool(required) and not all(self.names_flag(str(error.get("retry_command")), flag) for flag in required)),
                    ("código de salida distinto sin --json", status != plain_status))
        failed = ", ".join(name for name, broken in problems if broken)
        return "CLI120", not failed, "--json sin los obligatorios" if required else "--json con un error", failed or None

    # Señales de agente
    def signal_cases(self, flags):
        if not self.contract.required(flags) or PTY_UNAVAILABLE_REASON:
            return []
        cases = [(name, {name: value}, []) for name, value in (*SIGNALS, (self.override, "1"))]
        return [*cases, *([("--no-input", {}, self.contract.no_input)] if self.contract.no_input else [])]

    def signal_prevents_questions(self, path, name, variables, arguments):
        process = self.contract.process(*path, *arguments, env={**self.neutral, **variables})
        try:
            status = process.wait(self.options.timeout)
        except AssertionError:
            return [("CLI118", False, name, "pregunta")]
        finally:
            process.close()
        return [("CLI118", status == USAGE, name, status)]

    def override_restores_questions(self, path, flags):
        """Quien abre una terminal desde un agente puede pedir el modo interactivo."""
        if not self.contract.required(flags) or PTY_UNAVAILABLE_REASON:
            return []
        process = self.contract.process(*path, env={**self.neutral, "AI_AGENT": "1", self.override: "0"})
        try:
            asked = self.wait_for_question(process)
            return [("CLI118", asked, f"{self.override}=0", None)] if asked or self.asks_a_person(path) else []
        finally:
            process.close()

    def opens_nothing(self, path, flags):
        """Un paginador o un editor dejaría esperando al agente. Cada programa es un centinela que anota si lo llaman."""
        if PTY_UNAVAILABLE_REASON or os.name == "nt":
            return []
        with tempfile.TemporaryDirectory() as directory:
            sentinel, called = Path(directory) / "centinela", Path(directory) / "llamado"
            sentinel.write_text(f'#!/bin/sh\necho "$0" >> "{called}"\n', encoding="utf-8")
            sentinel.chmod(0o700)
            environment = {**self.contract.agent, **dict.fromkeys(EXTERNAL_PROGRAMS, str(sentinel))}
            for arguments in (["--help"], [] if self.contract.required(flags) else ["--version"]):
                process = self.contract.process(*path, *arguments, env=environment)
                try:
                    process.wait(self.options.timeout)
                except AssertionError:
                    return [("CLI124", False, "modo agente", "no terminó")]
                finally:
                    process.close()
            return [("CLI124", not called.exists(), "modo agente", None)]

    # Cancelación
    def cancels_without_a_trace(self, path, flags):
        """Con stdout a un archivo: pregunta igual, no lo ensucia y Ctrl+C dos veces no deja nada."""
        if not self.contract.required(flags) or PTY_UNAVAILABLE_REASON or os.name == "nt":
            return []
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryFile() as output:
            before = set(os.listdir())
            environment = {**isolated_configuration(self.contract.human, directory), "PYTHONDONTWRITEBYTECODE": "1"}
            process = PtyProcess([*self.contract.command, *path], env=environment, rows=self.options.rows, columns=self.options.columns, stdout=output)
            try:
                asked = self.wait_for_question(process)
                if not asked:
                    return [("CLI113", False, "stdout a un archivo", "no preguntó")] if self.asks_a_person(path) else []
                start = len(process.raw)
                process.send("ctrl_c", "ctrl_c", pause=0.01)
                status = process.wait(self.options.timeout)
                written = output.seek(0, os.SEEK_END)
                created = sorted(files_under(directory) | set(os.listdir()) - before)
                return [("CLI113", not written, "stdout a un archivo", written or None),
                        ("CLI126", status == INTERRUPTED and cancelled_cleanly(strip_ansi(process.raw[start:])), "Ctrl+C dos veces", status),
                        ("CLI127", not created, "Ctrl+C", ", ".join(created[:3]) or None)]
            except OSError:
                return []  # terminó entre las dos teclas: no se pudo probar la segunda
            except AssertionError:
                return [("CLI011", False, "Ctrl+C dos veces", None)]
            finally:
                process.close()

    def terminates(self, path, flags):
        if not self.contract.required(flags) or PTY_UNAVAILABLE_REASON or os.name == "nt":
            return []
        process = self.contract.process(*path)
        try:
            if not self.wait_for_question(process):
                return []  # CLI062 ya lo dice
            process.terminate()
            status = process.wait(self.options.timeout)
            restored = process.raw.rfind("\x1b[?25l") <= process.raw.rfind("\x1b[?25h")
            return [("CLI125", status == TERMINATED and restored, "SIGTERM", status if status != TERMINATED else None if restored else "cursor oculto")]
        except AssertionError:
            return [("CLI011", False, "SIGTERM", None)]
        finally:
            process.close()

    def cases(self):
        yield self.help_sections, ()
        for path, flags in self.contract.scopes():
            for method in (self.help_after_an_error, self.usage_error):
                yield method, (path,)
            for method in (self.abbreviation, self.missing_in_one_try, self.json_shape, self.override_restores_questions,
                           self.opens_nothing, self.cancels_without_a_trace, self.terminates):
                yield method, (path, flags)
            for case in self.signal_cases(flags):
                yield self.signal_prevents_questions, (path, *case)
