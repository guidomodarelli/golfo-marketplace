"""Más casos de `--all`: secretos por argumento, números, archivo de configuración, armador y ayuda para agentes.

Igual que en `contract.py`, cada caso devuelve una lista de (regla, pasó, paso, dato)."""

import json
from pathlib import Path
import re
import secrets
import tempfile

from pty_harness import PTY_UNAVAILABLE_REASON, PtyProcess

USAGE = 2
SECRET_SOURCE = re.compile(r"-(?:file|path|stdin|env)$")
CONFIG_FLAG = "--config"
# `isdigit()` de Python acepta el primero e `int()`, `Number()` o `parseFloat()` aceptan los otros de alguna forma.
NOT_A_NUMBER = ("²", "1e3")
IDENTIFIER_FLAG = re.compile(r"(?:^--|-)id$")
NOT_AN_IDENTIFIER = ("0", "-1")
FEW_ROWS = 12
SETTLE = 0.2
POSITION = re.compile(r"\b(?:l[ií]nea|line|rengl[oó]n)\D{0,3}(\d+).*?\b(?:col\w*)\D{0,3}(\d+)|:(\d+):(\d+)", re.I | re.S)
NOT_AN_OBJECT = re.compile(r"objeto|object|diccionario|mapping|lista|array", re.I)
VALID_NUMBER, NEVER_A_NUMBER = "2", "cli-audit"
BROKEN_JSON, BROKEN_LINE = '{\n  "cli_audit": ,\n}\n', 2


class StrictUse:
    def __init__(self, contract, unknown_flag, names_flag, agent_variable, builder_title):
        self.contract, self.schema, self.options = contract, contract.schema, contract.options
        self.unknown_flag, self.names_flag, self.builder_title = unknown_flag, names_flag, builder_title
        self.override = agent_variable(contract.schema["name"])

    def rejected(self, path, *arguments):
        status, output, error = self.contract.run(*path, *self.contract.no_input, *arguments)
        return status, output, error

    # Secretos y números
    def secret_by_value(self, path, flag):
        """Un argumento queda en `ps` y en el historial, y un error que lo repite lo deja además en la pantalla."""
        name = flag["flag"]
        if flag["type"] == "secret" and not SECRET_SOURCE.search(name):
            return [("CLI104", False, name, "recibe el valor")]
        shown = SECRET_SOURCE.sub("", name)
        canary = "cli-audit-" + secrets.token_hex(8)
        for arguments in ([shown, canary], [f"{shown}={canary}"]):
            status, output, error = self.rejected(path, *arguments, self.unknown_flag)
            if status != USAGE or canary in output + error:
                return [("CLI104", False, shown, status if status != USAGE else "muestra el valor")]
        return [("CLI104", True, shown, None)]

    def strict_number(self, path, flag):
        values = (*NOT_A_NUMBER, *(NOT_AN_IDENTIFIER if IDENTIFIER_FLAG.search(flag["flag"]) else ()))

        def explanation(value):
            """Los renglones que nombran el flag, sin el valor: así se compara con lo que dice de un número válido."""
            # El flag que no existe corta la corrida antes de la acción, también si el CLI acepta el valor.
            status, output, error = self.rejected(path, f"{flag['flag']}={value}", self.unknown_flag)
            named = {line.replace(value, "N").replace(VALID_NUMBER, "N") for line in error.splitlines() if self.names_flag(line, flag["flag"])}
            return status == USAGE and not output, named

        _, usual = explanation(VALID_NUMBER)
        if not explanation(NEVER_A_NUMBER)[1] - usual:
            return []  # nombra solo el flag que no existe: sin ejecutar la acción no se sabe si aceptó el número
        # Salir con 2 no alcanza: puede ser por otro flag que falta, y el comando para reintentar repite este.
        accepted = [value for value, (is_usage_error, named) in ((value, explanation(value)) for value in values) if not is_usage_error or not named - usual]
        return [("CLI107", not accepted, flag["flag"], " ".join(accepted) or None)]

    # Archivo de configuración
    def configuration(self, path, flags):
        if not any(flag["flag"] == CONFIG_FLAG for flag in flags):
            return []
        secret = next((flag for flag in flags if flag["type"] == "secret"), None)
        required = self.contract.required(flags)
        canary = "cli-audit-" + secrets.token_hex(8)
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "config.json"

            def run_with(text):
                source.write_text(text, encoding="utf-8")
                return self.rejected(path, CONFIG_FLAG, str(source))

            status, _, error = run_with(BROKEN_JSON)
            position = POSITION.search(error)
            line = position and int(position[1] or position[3])
            found = [("CLI117", status == USAGE and line == BROKEN_LINE, "JSON roto", status if status != USAGE else "sin línea y columna" if line is None else line)]
            status, _, error = run_with("[1]")
            # Salir con 2 no alcanza: puede ser por los flags que faltan.
            found.append(("CLI117", status == USAGE and NOT_AN_OBJECT.search(error) is not None, "una lista en vez de un objeto", status))
            if required:
                names = [name.lstrip("-") for name in required]
                status, _, error = run_with(json.dumps({key: None for name in names for key in (name, name.replace("-", "_"))}))
                ignored = status == USAGE and all(self.names_flag(error, flag) for flag in required)
                found.append(("CLI117", ignored, "null cuenta como ausente", status))
            if secret:
                key = SECRET_SOURCE.sub("", secret["flag"]).lstrip("-").replace("-", "_")
                status, output, error = run_with(json.dumps({key: canary}))
                explained = status == USAGE and canary not in output + error and self.names_flag(error, secret["flag"])
                found.append(("CLI117", explained, "secreto en el archivo", "muestra el valor" if canary in output + error else status))
        return found

    # Ayuda
    def agent_section(self):
        """Lo que un agente necesita para no adivinar: la variable que fuerza el modo y los códigos de error."""
        output = self.contract.run("--help")[1]
        words = " ".join(output.split())
        wanted = [self.override]
        if self.schema.get("json"):
            wanted += [code if isinstance(code, str) else code.get("code") for code in self.schema.get("error_codes") or self.schema.get("errorCodes") or ()]
        missing = [name for name in wanted if not re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", words)]
        return [("CLI149", not missing, "ayuda", ", ".join(missing[:4]) or None)]

    def open_help(self, rows):
        return PtyProcess([*self.contract.command, "--help"], env={**self.contract.human, "LINES": str(rows)}, rows=rows, columns=self.options.columns)

    def builder_limits(self):
        """Un flag que no combina sigue a la vista con el motivo. Con pocas filas no hay lugar para el armador."""
        if PTY_UNAVAILABLE_REASON:
            return []
        process = self.open_help(self.options.rows)
        found = []
        try:
            try:
                process.expect(self.builder_title, self.options.timeout)
            except AssertionError:
                return []  # este CLI no tiene armador
            flag = next((flag for flag in self.schema["flags"] if flag.get("when") and not any("default" in other for other in self.schema["flags"]
                                                                                               if other["flag"] in flag["when"])), None)
            if flag:
                process.type_text("/" + flag["flag"].lstrip("-"))
                process.send("enter", "space", pause=SETTLE)
                screen = process.snapshot().viewport()
                shown = [line for line in screen.splitlines() if self.names_flag(line, flag["flag"])]
                explained = any(self.names_flag(line, other) for line in shown for other in flag["when"])
                found.append(("CLI112", explained and "0 flags" in screen, flag["flag"], None if explained else "sin motivo"))
        finally:
            process.close()
        small = self.open_help(FEW_ROWS)
        try:
            status = small.wait(self.options.timeout)
            found.append(("CLI112", status == 0 and self.builder_title not in small.visible, f"{FEW_ROWS} filas", status))
        except AssertionError:
            found.append(("CLI112", False, f"{FEW_ROWS} filas", "sigue abierto"))
        finally:
            small.close()
        return found

    def cases(self):
        yield self.agent_section, ()
        yield self.builder_limits, ()
        for path, flags in self.contract.scopes():
            yield self.configuration, (path, flags)
            for flag in flags:
                if flag["type"] == "secret" or flag.get("secret"):
                    yield self.secret_by_value, (path, flag)
                if flag["type"] == "number" and not flag.get("when") and not flag.get("positional"):
                    yield self.strict_number, (path, flag)
