"""Lee la línea de comandos con la definición del CLI y arma el comando que la reproduce. Junta todos los problemas
para que se corrijan en un intento. Todo cambio va también en `node/command-line.mjs`."""

import re
import sys
from types import SimpleNamespace

from .definition import _as_list, applies, matches, read_value, scope_of, shown_value, value_problem, write_value

SHELLS = ("posix", "powershell", "windows")
SAFE_ARGUMENT = {
    # zsh reemplaza `=nombre` por la ruta de ese programa: un `=` inicial siempre se cita.
    "posix": re.compile(r"(?!=)[A-Za-z0-9_@%+=:,./-]+"),
    "powershell": re.compile(r"[A-Za-z0-9_+=:./\\-]+"),
    # PowerShell lee un `@` inicial como una variable.
    "windows": re.compile(r"(?!@)[A-Za-z0-9_@+=:,./\\-]+"),
}
NEGATIVE_NUMBER = re.compile(r"-[0-9]+")
MAXIMUM_DISTANCE = 2


class UsageError(Exception):
    """Los problemas de uso de una corrida, todos juntos. `code` es el del primero."""

    def __init__(self, problems, *, missing=None, retry_command=None):
        super().__init__("\n".join(problem["message"] for problem in problems))
        self.problems = problems
        self.code = problems[0]["code"]
        self.missing = missing
        self.retry_command = retry_command


def edit_distance(first, second):
    """Distancia de edición que cuenta como uno el intercambio de dos letras vecinas."""
    rows = [[row] + [0] * len(second) for row in range(len(first) + 1)]
    rows[0] = list(range(len(second) + 1))
    for i in range(1, len(first) + 1):
        for j in range(1, len(second) + 1):
            cost = 0 if first[i - 1] == second[j - 1] else 1
            rows[i][j] = min(rows[i - 1][j] + 1, rows[i][j - 1] + 1, rows[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and first[i - 1] == second[j - 2] and first[i - 2] == second[j - 1]:
                rows[i][j] = min(rows[i][j], rows[i - 2][j - 2] + 1)
    return rows[len(first)][len(second)]


def suggest(typed, names):
    """El nombre más parecido, o `None` si ninguno se acerca. Un comienzo que coincide también vale."""
    word = typed.lower()
    if len(word) > 1:
        starts = [name for name in names if name.startswith(word)]
        if len(starts) == 1:
            return starts[0]
    distance = min(MAXIMUM_DISTANCE, len(word) // 2) + 1
    best = None
    for name in names:
        candidate = edit_distance(word, name)
        if candidate < distance:
            best, distance = name, candidate
    return best


def _did_you_mean(typed, names, prefix=""):
    suggestion = suggest(typed, names)
    return {} if suggestion is None else {"suggestion": prefix + suggestion}


def _with_suggestion(message, details):
    return f"{message} ¿Quisiste decir {details['suggestion']}?" if details.get("suggestion") else message


class _TokenReader:
    """Separa flags, valores y posicionales. No convierte ni valida los datos."""

    BUILTINS = {"help": "help", "version": "version", "no-input": "no_input", "json": "json"}

    def __init__(self, definition, argv):
        self.definition, self.scope, self.argv, self.index = definition, definition, argv, 0
        self.command, self.entries, self.positionals, self.builtins, self.problems = None, [], [], set(), []
        options = argv[:argv.index("--")] if "--" in argv else argv
        self.wants_help = "--help" in options or "-h" in options

    def report(self, code, message, **details):
        self.problems.append({"code": code, "message": _with_suggestion(message, details), **details})

    def next_is_value(self):
        if self.index >= len(self.argv):
            return False
        token = self.argv[self.index]
        return not token.startswith("-") or token == "-" or bool(NEGATIVE_NUMBER.fullmatch(token))

    def take(self, item, label, inline):
        if inline is not None:
            self.entries.append((item, inline))
        elif self.next_is_value():
            self.entries.append((item, self.argv[self.index]))
            self.index += 1
        else:
            self.report("missing_value", f"{label} necesita un valor: {label} <{item.argument}>.", flag="--" + item.flag)

    def long(self, token):
        name, separator, rest = token[2:].partition("=")
        inline = rest if separator else None
        params, definition = self.scope.params, self.definition
        if name in self.BUILTINS and (name != "json" or definition.json or self.wants_help):
            if inline is not None and not self.wants_help:
                self.report("invalid_value", f"--{name} no lleva valor.", flag="--" + name)
            self.builtins.add(self.BUILTINS[name])
            return
        item = next((candidate for candidate in params if candidate.flag == name), None)
        if item and item.kind != "toggle":
            self.take(item, "--" + name, inline)
            return
        denied = next((candidate for candidate in params if candidate.kind == "toggle" and "no-" + candidate.flag == name), None)
        if item or denied:
            if inline is not None:
                self.report("invalid_value", f"--{name} no lleva valor.", flag="--" + name)
            self.entries.append((item or denied, bool(item)))
            return
        hidden = next((candidate for candidate in params if candidate.kind == "secret" and candidate.flag == name + "-file"), None)
        if hidden:
            if inline is None and self.next_is_value():
                self.index += 1
            self.report("unknown_flag", f"--{name} no recibe el secreto como argumento, porque queda en el historial. "
                        f"Usá --{hidden.flag} <{hidden.argument}>.", flag="--" + name)
            return
        names = [candidate.flag for candidate in params] + [key for key in self.BUILTINS if key != "json" or definition.json]
        shown = "--" + shown_value(name)
        self.report("unknown_flag", f"No existe {shown}.", flag=shown, **_did_you_mean(name, names, "--"))

    def short(self, token):
        letters = token[1:]
        while letters:
            letter, letters = letters[0], letters[1:]
            if letter in "hV":
                self.builtins.add("help" if letter == "h" else "version")
                continue
            item = next((candidate for candidate in self.scope.params if candidate.short == letter), None)
            if item and item.kind == "toggle":
                self.entries.append((item, True))
            elif item:
                self.take(item, "-" + letter, re.sub(r"^=", "", letters) if letters else None)
                return
            else:
                # El resto puede ser el valor pegado de un secreto: no se muestra.
                shown = "-" + shown_value(letter)
                self.report("unknown_flag", f"No existe {shown}.", flag=shown)
                return

    def read(self):
        while self.index < len(self.argv):
            token = self.argv[self.index]
            self.index += 1
            if token == "--":
                self.positionals += self.argv[self.index:]
                break
            if token.startswith("--"):
                self.long(token)
            elif token.startswith("-") and token != "-":
                self.short(token)
            elif self.definition.commands and self.command is None:
                names = [entry.name for entry in self.definition.commands]
                if token in names:
                    self.command, self.scope = token, scope_of(self.definition, token)
                else:
                    self.report("unknown_command", f"No existe el subcomando «{shown_value(token)}».", **_did_you_mean(token, names))
                    self.command = ""
            else:
                self.positionals.append(token)
        self.command = self.command or None
        return self


def _relation_problems(scope, values, given):
    problems = []

    def flag_of(key):
        return "--" + next(item.flag for item in scope.params if item.key == key)

    for group in scope.conflicts:
        used = [key for key in group if key in given]
        if len(used) > 1:
            problems.append({"code": "conflict", "message": " y ".join(map(flag_of, used)) + " no se pueden usar juntos.",
                             "flag": flag_of(used[1])})
    for item in scope.params:
        if item.key not in given or applies(item, values):
            continue
        # Si el dato del que depende todavía se va a preguntar, no hay contradicción.
        mismatch = next(((key, expected) for key, expected in item.when.items()
                         if values.get(key) is not None and not matches({key: expected}, values)), None)
        if mismatch:
            expected = " o ".join("true" if option is True else "false" if option is False else str(option) for option in _as_list(mismatch[1]))
            problems.append({"code": "not_applicable", "message": f"--{item.flag} solo sirve con {flag_of(mismatch[0])} {expected}.",
                             "flag": "--" + item.flag})
    return problems


def with_defaults(scope, values):
    """Aplica los valores por defecto de lo que corresponde, sin importar el orden de los parámetros. No pisa lo elegido."""
    result, applied = dict(values), True
    # Un valor por defecto puede habilitar otro declarado antes: se repite hasta que no quede ninguno por aplicar.
    while applied:
        applied = False
        for item in scope.params:
            if result.get(item.key) is None and item.default is not None and applies(item, result):
                result[item.key], applied = item.default, True
    return result


def parse_command_line(definition, argv):
    """Devuelve comando, valores, flags dados y problemas. Un secreto aparece en `values` como la ruta de su archivo."""
    tokens = _TokenReader(definition, list(argv)).read()
    scope, problems = tokens.scope, tokens.problems
    result = SimpleNamespace(command=tokens.command, values={}, given=[], problems=[],
                             **{name: name in tokens.builtins for name in _TokenReader.BUILTINS.values()})
    if result.help or result.version:
        return result
    operands = [item for item in scope.params if item.positional]
    for index, typed in enumerate(tokens.positionals):
        if index < len(operands):
            tokens.entries.append((operands[index], typed))
        else:
            problems.append({"code": "unexpected_argument", "message": f"Sobra «{shown_value(typed)}»."})
    typed_values = {}
    for item, typed in tokens.entries:
        typed_values.setdefault(item.key, []).append(typed)
    values, converted = {}, []
    for item in scope.params:
        if item.key not in typed_values:
            continue
        typed, label = typed_values[item.key], "--" + item.flag
        if item.kind != "many" and len(set(typed)) > 1:
            problems.append({"code": "repeated_flag", "message": label + " vino más de una vez con valores distintos.", "flag": label})
            continue
        written = ",".join(typed) if item.kind == "many" else typed[0]
        # Las validaciones que miran otros datos corren después, con todos los valores convertidos.
        value, problem = (written, None) if item.kind == "toggle" else read_value(item, written, custom=False)
        if problem:
            options = None if item.options is None else [option["value"] for option in item.options]
            wrong = written
            if item.kind == "many":
                wrong = next((part.strip() for part in written.split(",") if part.strip() and part.strip() not in options), "")
            hint = _did_you_mean(wrong, options) if options is not None and not item.sensitive and not item.open else {}
            problems.append({"code": "invalid_value", "message": f"{label}: {_with_suggestion(problem, hint)}", "flag": label,
                             **({} if options is None else {"values": options}), **hint})
            continue
        values[item.key] = value
        converted.append(item)
    given = [item.key for item in converted]
    problems += cross_problems(scope, values, given, typed_values)
    result.values, result.given, result.problems = values, given, problems
    return result


def cross_problems(scope, values, given, used=None):
    """Revisa los flags dados contra los demás valores. Se repite después de cada respuesta, cuando hay más datos.

    `given` son las claves con un valor convertido y `used`, las escritas, incluidas las que no se pudieron convertir."""
    problems, complete = [], with_defaults(scope, values)
    for item in scope.params:
        if item.validate and item.kind != "secret" and item.key in given:
            problem = value_problem(item, values[item.key], complete)
            if problem:
                problems.append({"code": "invalid_value", "message": f"--{item.flag}: {problem}", "flag": "--" + item.flag})
    return problems + _relation_problems(scope, complete, given if used is None else used)


def is_excluded(scope, item, values):
    """Un parámetro queda afuera si ya se eligió otro con el que no puede convivir."""
    return excluded_by(scope, item, values) is not None


def excluded_by(scope, item, values):
    """La clave del parámetro elegido que excluye a este, o `None`."""
    params = {candidate.key: candidate for candidate in scope.params}
    others = [key for group in scope.conflicts if item.key in group for key in group if key != item.key]
    return next((key for key in others if values.get(key) is not None and values[key] is not False
                 and values[key] != params[key].default), None)


def missing_parameters(scope, values):
    """Lo que falta para correr sin preguntas, en el orden de la definición."""
    return [item for item in scope.params if applies(item, values) and not is_excluded(scope, item, values)
            and (values.get(item.key) is not True if item.confirms else item.required and values.get(item.key) is None)]


def quote_argument(value, shell=None):
    """Cita un argumento para copiarlo en `posix`, `powershell` o `windows` (sirve en cmd y PowerShell)."""
    shell = shell or ("windows" if sys.platform == "win32" else "posix")
    if shell not in SHELLS:
        raise ValueError("quoteArgument: shell tiene que ser " + ", ".join(SHELLS))
    if SAFE_ARGUMENT[shell].fullmatch(value):
        return value
    if shell == "posix":
        return "'" + value.replace("'", "'\\''") + "'"
    if shell == "powershell":
        # PowerShell también toma las comillas tipográficas como cierre.
        return "'" + re.sub("['\u2018-\u201b]", lambda quote: quote.group() * 2, value) + "'"
    escaped = re.sub(r'(\\*)"', r'\1\1\\"', value)
    return '"' + re.sub(r"(\\+)\Z", r"\1\1", escaped) + '"'


# Entre comillas dobles PowerShell expande `$` y el acento grave, corta en `\"` y, según la versión, pierde el argumento vacío.
POWERSHELL_DIFFERS = re.compile(r'\\"|[$`]|""')
TITLE = "Para repetirlo sin preguntas"


def equivalent_commands(parts, shell=None):
    """`(título, partes)` de cada comando que hay que mostrar. En Windows alcanza uno para los dos shells, salvo que un
    valor lleve algo que PowerShell lee distinto: ahí `--%` le pide que pase el resto tal como está."""
    shell = shell or ("windows" if sys.platform == "win32" else "posix")
    if shell != "windows" or not any(POWERSHELL_DIFFERS.search(part) for part in parts[1:]):
        return [(TITLE + ":", parts)]
    return [(TITLE + " en PowerShell:", [parts[0] + " --%", *parts[1:]]), (TITLE + " en cmd:", parts)]


def command_parts(definition, values, *, command=None, shell=None, placeholders=False, only=None):
    """El comando primero y después un elemento por flag, ya citado. Un secreto preguntado queda como `<ruta>`.
    Con `only` salen solo esas claves, aunque los demás valores decidan qué corresponde."""
    parts = [definition.command + (" " + command if command else "")]
    scope = scope_of(definition, command)
    for item in scope.params:
        if not applies(item, values) or only is not None and item.key not in only:
            continue
        value, label = values.get(item.key), "--" + item.flag
        can_complete = placeholders and not is_excluded(scope, item, values)
        if item.sensitive and value is not None:
            parts.append(f"{label} <{item.argument}>")
        elif item.kind == "secret":
            if value is not None or item.required and not is_excluded(scope, item, values):
                parts.append(f"{label} " + (f"<{item.argument}>" if value is None else quote_argument(value, shell)))
        elif item.kind == "toggle":
            if value is True and item.default is not True or can_complete and item.confirms:
                parts.append(label)
            # Sin valor por defecto, omitirlo lo dejaría sin definir, que no es lo mismo que apagado.
            elif value is False and item.default is not False:
                parts.append("--no-" + item.flag)
        elif value is not None:
            written = write_value(item, value)
            # Un valor que empieza con guion se confundiría con otro flag.
            is_ambiguous = written.startswith("-") and not NEGATIVE_NUMBER.fullmatch(written) and written != "-"
            parts.append(label + ("=" if is_ambiguous else " ") + quote_argument(written, shell))
        elif can_complete and item.required:
            is_closed = item.options is not None and not item.open
            parts.append(f"{label} <{'|'.join(option['value'] for option in item.options) if is_closed else item.argument}>")
    return parts


def missing_error(definition, values, command=None, reason=""):
    """Error de uso por datos faltantes, con todo lo necesario para reintentar."""
    missing = missing_parameters(scope_of(definition, command), values)
    if not missing:
        return None
    names = ["--" + item.flag for item in missing]
    codes = ["confirmation_required" if item.confirms else "secret_missing" if item.kind == "secret" else "missing_flags" for item in missing]
    message = f"Faltan {', '.join(names[:-1])} y {names[-1]}." if len(names) > 1 else f"Falta {names[0]}."
    return UsageError(
        [{"code": codes[0] if len(set(codes)) == 1 else "missing_flags", "message": message + (" " + reason if reason else "")}],
        missing=[{"flag": "--" + item.flag, **({} if item.options is None else {"values": [option["value"] for option in item.options]}),
                  "description": item.description} for item in missing],
        retry_command=" ".join(command_parts(definition, values, command=command, placeholders=True)))


def usage_document(error):
    """Documento de error de `--json`."""
    first = error.problems[0]
    details = {"problems": error.problems} if len(error.problems) > 1 else {
        key: value for key, value in first.items() if key not in ("code", "message")}
    retry = {"missing": error.missing, "retry_command": error.retry_command} if error.missing else {}
    return {"ok": False, "error": {"code": error.code, "message": first["message"], **details, **retry}, "done": [], "resume_command": None}


def split_command(line, shell=None):
    """Separa un comando pegado como lo haría el shell, sin expandir variables ni ejecutar nada."""
    shell = shell or ("windows" if sys.platform == "win32" else "posix")
    is_posix = shell == "posix"
    words, word, quote, index = [], None, "", 0
    while index < len(line):
        character = line[index]
        following = line[index + 1] if index + 1 < len(line) else None
        if quote == "'":
            if character != "'":
                word += character
            elif not is_posix and following == "'":
                word += following
                index += 1
            else:
                quote = ""
        elif shell == "windows" and character == "\\":
            # Antes de una comilla, cada par de barras es una sola y la que sobra la vuelve literal. En el resto son texto.
            end = index
            while line[end:end + 1] == "\\":
                end += 1
            count = end - index
            before_quote = line[end:end + 1] == '"'
            literal_quote = before_quote and count % 2 == 1
            word = (word or "") + "\\" * (count // 2 if before_quote else count) + ('"' if literal_quote else "")
            index = end if literal_quote else end - 1
        elif is_posix and character == "\\" and following is not None and (not quote or following in '"\\$`\n'):
            index += 1
            if following != "\n":
                word = (word or "") + following
        elif shell == "powershell" and not quote and character == "`" and following == "\n":
            index += 1
        elif character == '"':
            quote = "" if quote else '"'
            word = word or ""
        elif character == "'" and not quote:
            quote = "'"
            word = word or ""
        elif not quote and character in " \t\r\n":
            if word is not None:
                words.append(word)
            word = None
        else:
            word = (word or "") + character
        index += 1
    if quote:
        raise UsageError([{"code": "invalid_value", "message": "Falta cerrar una comilla."}])
    return words if word is None else [*words, word]
