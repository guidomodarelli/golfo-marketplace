"""Linter estático para CLIs en Node, Python, bash, zsh y PowerShell. Lee el código sin ejecutarlo, para usarlo en el editor o antes de commitear."""

import argparse
import ast
import json
import re
import sys
from collections import namedtuple
from pathlib import Path

from kit import find_copies
from lint_facts import CAPABILITY_VARIABLES, CONFIRMATIONS, HOLE, RULES, SKIPPED_DIRECTORIES, STATUS, TEMPORARY, Facts, Finding, normalized
from lint_shell import read_powershell, read_shell

NAVIGATION_KEYS = {"navigationKeys", "navigation_keys"}
ESCAPED_CONTROL = re.compile(r"\\(?:x([0-9a-fA-F]{2})|u00([0-9a-fA-F]{2})|([rntb]))")
ESCAPED_LETTERS = {"r": "\r", "n": "\n", "t": "\t", "b": "\b"}
JAVASCRIPT = {".js", ".mjs", ".cjs", ".ts", ".mts", ".cts"}
PROMPTS = {"select", "multiselect", "text", "secret", "confirm", "time", "typedConfirmation", "typed_confirmation"}
SESSIONS = {"session", "prompts", "prompt"}
RAW_PROMPTS = {"input", "getpass", "getpass.getpass", "rl.question", "readline.question"}
PYTHON_REQUESTS = {"requests.get", "requests.post", "requests.put", "requests.patch", "requests.delete", "requests.head", "requests.request",
                   "urllib.request.urlopen", "request.urlopen", "urlopen"}
KIT_SESSIONS = {"PromptSession", "createPromptSession", "promptUI", "prompt_ui", "run_cli", "runCli"}
HTTP_ERRORS = re.compile(r"(?:^|\.)(?:HTTPError|URLError|HTTPStatusError|RequestException|requests\.\w+|httpx\.\w+)$")
# El pedido no llegó a salir: repetirlo no puede duplicar nada.
UNSENT_ERRORS = {"ConnectionRefusedError", "ConnectTimeout", "ConnectError"}
# Una lectura del estado real antes de repetir un POST.
READING = re.compile(r"^(?:get|find|read|fetch|list|exists|has|check|search|load|query|lookup|was|is)(?:[A-Z_]|$)")
RESPONSE_READERS = {"get", "getenv", "read", "json", "text", "isinstance", "is_transient", "isTransient"}
CLACK_PROMPTS = {"select", "multiselect", "text", "password", "confirm", "autocomplete", "groupMultiselect"}
SHELL_SUFFIXES = {".sh", ".bash", ".zsh"}
POWERSHELL_SUFFIXES = {".ps1", ".psm1"}
UNREAD_SUFFIXES = {".go", ".rs", ".tsx", ".jsx"}
SHEBANG = re.compile(r"#!.*\b(bash|zsh|sh|python3?|node|pwsh)\b")
SHEBANG_BYTES = 200
BLOCK_KEYWORDS = {"if", "for", "while", "switch", "catch", "with", "await"}
ENTRY_POINT = "main"
COLLECTION_MEMBERS = {"map", "filter", "length", "forEach", "find", "some", "every", "includes", "join", "push", "slice", "reduce", "entries", "keys",
                      "values", "items", "get", "copy", "update", "pop", "flat", "flatMap", "sort", "at", "indexOf", "next", "size", "has"}


# ── Python ──────────────────────────────────────────────────────────────────────────────────────────────────────
def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = dotted(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


def text_of(node):
    """El texto literal de una expresión, con cada valor interpolado como un hueco."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) else HOLE for part in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return text_of(node.left) + (text_of(node.right) if isinstance(node.op, ast.Add) else "")
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        return text_of(node.func.value)
    return ""


def python_keys(node):
    """Los textos de una tupla de teclas o los valores de un diccionario, sin sus claves."""
    items = node.values if isinstance(node, ast.Dict) else node.elts if isinstance(node, (ast.Tuple, ast.List)) else [node]
    return [item for item in items if isinstance(item, ast.Constant) and isinstance(item.value, str)]


def caught_names(handler, full=False):
    """Las excepciones que atrapa un `except`. Sin tipo atrapa todas y no nombra ninguna conocida."""
    types = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type] if handler.type else []
    return {dotted(item) if full else dotted(item).split(".")[-1] for item in types} or {"*"}


def is_post(call):
    name = dotted(call.func)
    method = next((text_of(keyword.value) for keyword in call.keywords if keyword.arg == "method"), "")
    return name in ("requests.post", "httpx.post", "session.post", "client.post") or method.upper() == "POST" \
        or name.split(".")[-1] == "request" and bool(call.args) and text_of(call.args[0]).upper() == "POST"


class PythonReader(ast.NodeVisitor):
    def __init__(self, facts, tree):
        self.facts, self.depth, self.is_entry = facts, 0, False
        # Resultado de argparse: solo esas variables se leen como flags.
        self.parsed = {target.id for node in ast.walk(tree) if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
                       and dotted(node.value.func).endswith(".parse_args") for target in node.targets if isinstance(target, ast.Name)}
        # `set_defaults` agrega atributos que no son flags, como la función de cada subcomando.
        self.defaults = {keyword.arg for node in ast.walk(tree) if isinstance(node, ast.Call) and dotted(node.func).split(".")[-1] == "set_defaults"
                         for keyword in node.keywords}
        self.values = {"values"} if any(isinstance(node, ast.Call) and dotted(node.func).split(".")[-1] == "define_cli" for node in ast.walk(tree)) else set()

    def visit_FunctionDef(self, node):
        # En `main()` salir es lo mismo que devolver el código: no queda una sesión de otra función sin cerrar.
        outer, self.is_entry = self.is_entry, not self.depth and getattr(node, "name", None) == ENTRY_POINT
        self.depth += 1
        self.generic_visit(node)
        self.depth -= 1
        self.is_entry = outer

    visit_AsyncFunctionDef = visit_Lambda = visit_FunctionDef

    def visit_Raise(self, node):
        raised = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
        if self.depth and not self.is_entry and isinstance(raised, ast.Name) and raised.id == "SystemExit":
            self.facts.add("LINT002", node.lineno, "raise SystemExit")
        self.generic_visit(node)

    def visit_Constant(self, node):
        if isinstance(node.value, str):
            self.facts.mention(node.value)
            self.facts.message(node.value, node.lineno)

    def visit_JoinedStr(self, node):
        self.facts.message(text_of(node), node.lineno)
        self.generic_visit(node)

    def visit_Name(self, node):
        self.facts.mention(node.id)
        self.facts.has_session = self.facts.has_session or node.id in KIT_SESSIONS

    def presence(self, test):
        """`if os.environ.get("CI")` o `"CI" in os.environ`, sin mirar el valor."""
        for node in test.values if isinstance(test, ast.BoolOp) else [test.operand] if isinstance(test, ast.UnaryOp) else [test]:
            name = ""
            if isinstance(node, ast.Call) and dotted(node.func) in ("os.environ.get", "os.getenv", "environ.get", "getenv") and node.args:
                name = text_of(node.args[0])
            elif isinstance(node, ast.Subscript) and dotted(node.value) in ("os.environ", "environ"):
                name = text_of(node.slice)
            elif isinstance(node, ast.Compare) and isinstance(node.ops[0], (ast.In, ast.NotIn)) and dotted(node.comparators[0]) in ("os.environ", "environ"):
                name = text_of(node.left)
            if name in CAPABILITY_VARIABLES:
                self.facts.add("LINT009", node.lineno, name)

    def visit_If(self, node):
        self.presence(node.test)
        self.generic_visit(node)

    visit_IfExp = visit_If

    def visit_While(self, node):
        self.presence(node.test)
        self.repeated_post(node)
        self.generic_visit(node)

    def visit_For(self, node):
        self.repeated_post(node)
        self.generic_visit(node)

    def repeated_post(self, loop):
        """Un POST dentro de un `try` que atrapa el error y sigue en el mismo ciclo, sin ninguna lectura del estado real."""
        calls = [node for node in ast.walk(loop) if isinstance(node, ast.Call)]
        if any(READING.match(name) and name not in RESPONSE_READERS for name in (dotted(call.func).split(".")[-1] for call in calls)) \
                or any(dotted(call.func) == "requests.get" for call in calls):
            return
        for attempt in (node for node in ast.walk(loop) if isinstance(node, ast.Try)):
            post = next((node for part in attempt.body for node in ast.walk(part) if isinstance(node, ast.Call) and is_post(node)), None)
            repeats = [handler for handler in attempt.handlers if not isinstance(handler.body[-1], (ast.Raise, ast.Return, ast.Break))
                       and not caught_names(handler) <= UNSENT_ERRORS]
            if post and repeats:
                self.facts.add("LINT011", post.lineno, dotted(post.func))

    def visit_ExceptHandler(self, node):
        if node.name and any(HTTP_ERRORS.search(name) for name in caught_names(node, full=True)):
            for inner in ast.walk(node):
                shown = [inner.value] if isinstance(inner, ast.FormattedValue) else inner.args[:1] if isinstance(inner, ast.Call) and dotted(inner.func) in ("str", "repr", "print") else []
                if any(isinstance(value, ast.Name) and value.id == node.name for value in shown):
                    self.facts.add("LINT012", inner.lineno, node.name)
        self.generic_visit(node)

    def visit_Attribute(self, node):
        self.facts.mention(node.attr)
        if isinstance(node.value, ast.Name) and node.value.id in self.parsed and node.attr not in self.defaults:
            self.facts.reads.append((node.attr, node.lineno))
        self.generic_visit(node)

    def visit_Subscript(self, node):
        if isinstance(node.value, ast.Name) and node.value.id in self.values and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
            self.facts.reads.append((node.slice.value, node.lineno))
        self.generic_visit(node)

    def visit_Call(self, node):
        facts, name = self.facts, dotted(node.func)
        last, keywords = name.split(".")[-1], {keyword.arg: keyword.value for keyword in node.keywords}
        if last == "add_argument":
            flags = [argument.value for argument in node.args if isinstance(argument, ast.Constant) and isinstance(argument.value, str)]
            chosen = next((flag for flag in flags if flag.startswith("--")), flags[0] if flags else "")
            destination = keywords.get("dest")
            action = keywords.get("action")
            if chosen and not (isinstance(action, ast.Constant) and action.value in ("help", "version")):
                facts.declare(destination.value if isinstance(destination, ast.Constant) else chosen.lstrip("-"), node.lineno)
        params = keywords.get("params")
        # Un `params=` con valores literales es una consulta HTTP (requests, clientes REST), no una definición de flags.
        builds_definition = isinstance(params, ast.Dict) and any(isinstance(value, ast.Call) for value in params.values)
        if last in ("define_cli", "command") or builds_definition:
            for key, value in zip(params.keys, params.values) if isinstance(params, ast.Dict) else ():
                if isinstance(key, ast.Constant):
                    confirms = isinstance(value, ast.Call) and any(keyword.arg == "confirms" for keyword in value.keywords)
                    facts.declare(key.value, key.lineno, confirms)
        registered = [keywords[key] for key in NAVIGATION_KEYS & keywords.keys()]
        if last == "Shortcut":
            registered += [keywords["keys"]] if "keys" in keywords else node.args[:1]
        for constant in (item for value in registered for item in python_keys(value)):
            facts.shortcut(constant.value, constant.lineno)
        if self.depth and not self.is_entry and name in ("sys.exit", "os._exit", "exit", "quit"):
            facts.add("LINT002", node.lineno, name)
        if name == "vars" or any(keyword.arg is None and dotted(keyword.value) in self.values for keyword in node.keywords):
            facts.passes_all = True
        output = dotted(keywords["file"]) if "file" in keywords else "sys.stdout"
        if (name == "print" and output == "sys.stdout" or name == "sys.stdout.write") and node.args and STATUS.match(text_of(node.args[0])):
            facts.add("LINT003", node.lineno, name)
        if name in ("os.remove", "os.unlink", "os.rmdir", "shutil.rmtree") or last == "unlink" and isinstance(node.func, ast.Attribute):
            if not TEMPORARY.search(ast.dump(node)):
                facts.deletions.append((node.lineno, name))
        if last in PROMPTS and name.split(".")[-2:-1] and name.split(".")[-2] in SESSIONS and "flag" not in keywords:
            # `flag` también es posicional: quinto en select, tercero o quinto en el resto.
            if not any(re.match(r"--[a-z]", text_of(argument)) for argument in node.args) and None not in keywords:
                facts.add("LINT006", node.lineno, name)
        if name == "bool" and node.args:
            self.presence(node.args[0])
        # En urlopen, timeout también es el tercer argumento.
        if name in PYTHON_REQUESTS and "timeout" not in keywords and None not in keywords and not (last == "urlopen" and len(node.args) > 2):
            facts.add("LINT008", node.lineno, name)
        if last in ("ask", "unsafe_ask") and isinstance(node.func, ast.Attribute) and dotted(getattr(node.func.value, "func", None)).startswith("questionary."):
            facts.cancellable.append((node.lineno, dotted(node.func.value.func)) if last == "ask" else None)
        if name in RAW_PROMPTS:
            facts.raw_prompts.append((node.lineno, name))
        if name == "values.get" and self.values and node.args and isinstance(node.args[0], ast.Constant):
            facts.reads.append((str(node.args[0].value), node.lineno))
        self.generic_visit(node)


def read_python(facts, source):
    tree = ast.parse(source)
    PythonReader(facts, tree).visit(tree)
    checks_none = any(isinstance(node, ast.Compare) and any(isinstance(side, ast.Constant) and side.value is None for side in node.comparators)
                      for node in ast.walk(tree))
    for line, name in () if checks_none else filter(None, facts.cancellable):
        facts.add("LINT014", line, name)
    for number, line in enumerate(source.splitlines(), 1):
        if "#" in line:
            facts.comment(line[line.index("#"):], number)


# ── JavaScript y TypeScript ─────────────────────────────────────────────────────────────────────────────────────
Token = namedtuple("Token", "kind value line")
OPERATOR_BEFORE_REGEX = {"return", "typeof", "case", "in", "of", "await", "yield", "delete", "void", "else", "do"}
PAIRS = {"(": ")", "[": "]", "{": "}"}


def tokenize(source, facts, line=1):
    """Nombres, textos y signos. Los comentarios solo aportan excepciones y un template deja huecos en su texto."""
    return scan(source, 0, line, facts)[0]


def scan(source, index, line, facts, interpolation=False):
    """Lee desde `index` hasta el final o, dentro de un template, hasta la llave que cierra la interpolación.

    Devuelve los tokens, la posición siguiente y la línea. Una llave dentro de un texto, un comentario o una expresión
    regular no cierra nada, porque ya se leyó con ellos."""
    tokens, depth = [], 0
    while index < len(source):
        character = source[index]
        if interpolation and character in "{}":
            if character == "}" and depth == 0:
                return tokens, index + 1, line
            depth += 1 if character == "{" else -1
        start = line
        if character == "\n":
            line += 1
            index += 1
        elif character.isspace():
            index += 1
        elif source.startswith(("//", "/*", "#!"), index):
            closing = "*/" if source.startswith("/*", index) else "\n"
            end = source.find(closing, index)
            end = len(source) if end < 0 else end + (2 if closing == "*/" else 0)
            comment = source[index:end]
            line += comment.count("\n")
            facts.comment(comment, line)
            index = end
        elif character in "'\"":
            end = index + 1
            while end < len(source) and source[end] not in (character, "\n"):
                end += 2 if source[end] == "\\" else 1
            tokens.append(Token("text", source[index + 1:end], start))
            index = end + 1
        elif character == "`":
            index, line, text, inner = read_template(source, index + 1, line, facts)
            tokens += [Token("text", text, start), *inner]
        elif character.isalpha() or character in "_$#":
            end = index + 1
            while end < len(source) and (source[end].isalnum() or source[end] in "_$"):
                end += 1
            tokens.append(Token("name", source[index:end], start))
            index = end
        elif character == "/" and (not tokens or tokens[-1].kind == "sign" and tokens[-1].value not in (")", "]", "}")
                                   or tokens[-1].kind == "name" and tokens[-1].value in OPERATOR_BEFORE_REGEX):
            index, in_class = index + 1, False
            while index < len(source) and source[index] != "\n" and (source[index] != "/" or in_class):
                in_class = source[index] == "[" or in_class and source[index] != "]"
                index += 2 if source[index] == "\\" else 1
            index += 1
            tokens.append(Token("regex", "", start))
        elif character.isdigit():
            end = re.compile(r"[\w.]+").match(source, index).end()
            tokens.append(Token("number", source[index:end], start))
            index = end
        else:
            width = 3 if source.startswith("...", index) else 2 if source.startswith(("=>", "?."), index) else 1
            tokens.append(Token("sign", source[index:index + width], start))
            index += width
    return tokens, index, line


def read_template(source, index, line, facts):
    text, inner = "", []
    while index < len(source) and source[index] != "`":
        if source.startswith("${", index):
            found, index, line = scan(source, index + 2, line, facts, interpolation=True)
            inner += found
            text += HOLE
            continue
        width = 2 if source[index] == "\\" else 1
        line += source.count("\n", index, index + width)
        text += source[index:index + width]
        index += width
    return index + 1, line, text, inner


def closing(tokens, start):
    """Posición del cierre que corresponde a la apertura en `start`."""
    depth = 0
    for index in range(start, len(tokens)):
        if tokens[index].kind == "sign":
            depth += (tokens[index].value in PAIRS) - (tokens[index].value in PAIRS.values())
            if depth == 0:
                return index
    return len(tokens) - 1


def object_entries(tokens, start):
    """Claves de primer nivel del objeto que abre en `start`, con los tokens de su valor."""
    end, index, entries = closing(tokens, start), start + 1, []
    while index < end:
        first = index
        while index < end and not (tokens[index].kind == "sign" and tokens[index].value == ","):
            index = closing(tokens, index) + 1 if tokens[index].kind == "sign" and tokens[index].value in PAIRS else index + 1
        if first < index:
            entries.append((tokens[first], tokens[first + 1:index]))
        index += 1
    return entries


def is_sign(tokens, index, value):
    return 0 <= index < len(tokens) and tokens[index].kind == "sign" and tokens[index].value == value


def unescaped(text):
    """El tokenizador conserva los escapes como están escritos."""
    return ESCAPED_CONTROL.sub(lambda match: ESCAPED_LETTERS[match[3]] if match[3] else chr(int(match[1] or match[2], 16)), text).replace("\\\\", "\\")


def javascript_keys(tokens, index):
    """Textos de `navigationKeys: { … }`, o de `keys: [ … ]` cuando el mismo objeto declara una `action`."""
    if not is_sign(tokens, index + 1, ":") or index + 2 >= len(tokens):
        return []
    if tokens[index].value == "keys":
        opening = index - 1
        while opening >= 0 and not (is_sign(tokens, opening, "{") and closing(tokens, opening) > index):
            opening -= 1
        if opening < 0 or not any(key.value == "action" for key, _ in object_entries(tokens, opening)):
            return []
    elif tokens[index].value not in NAVIGATION_KEYS:
        return []
    end = closing(tokens, index + 2) if tokens[index + 2].value in PAIRS else index + 2
    return [token for token in tokens[index + 2:end + 1] if token.kind == "text"]


def opens_function(tokens, index):
    """Si la llave abre el cuerpo de una función, un método o una flecha, y no un bloque ni un objeto."""
    if is_sign(tokens, index - 1, "=>"):
        return True
    if not is_sign(tokens, index - 1, ")"):
        return False
    opening = index - 1
    while opening >= 0 and not (is_sign(tokens, opening, "(") and closing(tokens, opening) == index - 1):
        opening -= 1
    return opening > 0 and tokens[opening - 1].value not in BLOCK_KEYWORDS


def read_javascript(facts, source):
    tokens = tokenize(source, facts)
    names = {token.value for token in tokens if token.kind == "name"}
    facts.has_session = bool(names & KIT_SESSIONS)
    # Importado, recibido o definido en el archivo: puede traer su propio límite.
    declares_fetch = any(token.value == "fetch" and not is_sign(tokens, index - 1, ".")
                         and (not is_sign(tokens, index + 1, "(") or index and tokens[index - 1].value == "function") for index, token in enumerate(tokens))
    uses_clack = any(token.kind == "text" and token.value == "@clack/prompts" for token in tokens) and "isCancel" not in names and "group" not in names
    has_values = bool(names & {"defineCli", "parseArgs"})
    depth = 0
    statement, outer, start_of_statement, is_entry = "", "", 0, False
    functions = []  # profundidad de cada función abierta
    for index, token in enumerate(tokens):
        previous = tokens[index - 1] if index else None
        if depth == 0 and (previous is None or previous.value in (";", "}") or previous.line < token.line and previous.kind != "sign"):
            statement, start_of_statement = token.value, index
        if token.kind == "sign":
            if token.value == "{" and depth == 0:
                outer = statement
                # `function main(`, `async function main(` y `const main =`.
                is_entry = any(item.value == ENTRY_POINT for item in tokens[start_of_statement:start_of_statement + 3])
            if token.value == "{" and opens_function(tokens, index):
                functions.append(depth)
            depth += (token.value in PAIRS) - (token.value in PAIRS.values())
            if functions and token.value == "}" and depth <= functions[-1]:
                functions.pop()
            continue
        if token.kind == "text":
            facts.mention(token.value)
            facts.message(token.value, token.line)
            continue
        if token.kind != "name":
            continue
        facts.mention(token.value)
        for key in javascript_keys(tokens, index):
            facts.shortcut(unescaped(key.value), key.line)
        chain = token.value
        start = index
        while start >= 2 and tokens[start - 1].value in (".", "?.") and tokens[start - 2].kind == "name":
            start -= 2
            chain = tokens[start].value + "." + chain
        if token.value in CAPABILITY_VARIABLES and chain == f"process.env.{token.value}" and is_presence(tokens, start, index):
            facts.add("LINT009", token.line, token.value)
        if token.value in ("params", "options") and is_sign(tokens, index + 1, ":") and is_sign(tokens, index + 2, "{") and has_values:
            if token.value == "params" or "parseArgs" in names:
                for key, value in object_entries(tokens, index + 2):
                    if key.kind in ("name", "text"):
                        facts.declare(key.value, key.line, any(item.value == "confirms" for item in value))
        if token.value == "values" and has_values and not is_sign(tokens, index - 1, ".") or chain == "parsed.values":
            read_values(facts, tokens, index)
        if not is_sign(tokens, index + 1, "("):
            continue
        arguments = tokens[index + 2:closing(tokens, index + 1)]
        first_text = arguments[0].value if arguments and arguments[0].kind == "text" else ""
        if chain == "process.exit" and depth and not (is_entry and len(functions) < 2) and outer in ("function", "async", "const", "let", "var", "class", "export"):
            facts.add("LINT002", token.line, chain)
        if chain in ("console.log", "console.info", "process.stdout.write") and STATUS.match(first_text):
            facts.add("LINT003", token.line, chain)
        if chain in ("fetch", "globalThis.fetch") and not declares_fetch and not has_limit(arguments):
            facts.add("LINT008", token.line, chain)
        if token.value in ("rm", "rmSync", "rmdirSync", "unlink", "unlinkSync", "rmdir") and (previous is None or previous.value not in ("function", "async")):
            if not any(TEMPORARY.search(argument.value) for argument in arguments):
                facts.deletions.append((token.line, chain))
        if token.value in ("option", "requiredOption") and first_text.startswith("-"):
            flag = re.search(r"--(?:no-)?([\w-]+)", first_text)
            if flag:
                facts.declare(flag[1], token.line)
        if token.value in PROMPTS and chain.split(".")[-2:-1] and chain.split(".")[-2] in SESSIONS:
            if arguments[:1] and arguments[0].value == "{" and not any(argument.value in ("flag", "...") for argument in arguments):
                facts.add("LINT006", token.line, chain)
        if uses_clack and token.value in CLACK_PROMPTS and is_sign(arguments, 0, "{") and chain.split(".")[-2:-1] in ([], ["p"], ["clack"], ["prompts"]):
            facts.add("LINT014", token.line, chain)
        if token.value in ("for", "while"):
            repeated_post(facts, tokens, index)
        if chain in RAW_PROMPTS and chain != "input":
            facts.raw_prompts.append((token.line, chain))
    if "commander" in {token.value for token in tokens if token.kind == "text"}:
        facts.passes_all = True  # commander entrega las opciones con nombres que elige cada acción


def catch_blocks(body):
    """Dónde abre el bloque de cada `catch`. `promesa.catch(manejador)` es una llamada y no tiene bloque propio."""
    for position, token in enumerate(body):
        if token.value == "catch" and token.kind == "name" and is_sign(body, position - 1, "}"):
            opening = closing(body, position + 1) + 1 if is_sign(body, position + 1, "(") else position + 1
            if is_sign(body, opening, "{"):
                yield opening


def repeated_post(facts, tokens, index):
    """Un `fetch` con POST dentro de un ciclo que atrapa el error y sigue, sin leer antes el estado real."""
    opening = closing(tokens, index + 1) + 1
    if not is_sign(tokens, opening, "{"):
        return
    body = tokens[opening:closing(tokens, opening) + 1]
    called = {token.value for position, token in enumerate(body) if token.kind == "name" and is_sign(body, position + 1, "(")}
    if any(READING.match(name) and name not in RESPONSE_READERS | {"fetch"} for name in called):
        return
    catches = list(catch_blocks(body))
    for position, token in enumerate(body):
        if token.value != "fetch" or not is_sign(body, position + 1, "("):
            continue
        arguments = body[position + 2:closing(body, position + 1)]
        posts = any(argument.value == "method" and arguments[place + 2].value == "POST" for place, argument in enumerate(arguments[:-2]))
        start = next((place for place in catches if place > position), None)
        if posts and start is not None:
            if not {"throw", "return", "break"} & {item.value for item in body[start:closing(body, start)]}:
                facts.add("LINT011", token.line, "fetch")


def is_presence(tokens, start, end):
    """`Boolean(process.env.CI)`, `!process.env.CI` o `if (process.env.CI)`: la variable sola, sin comparar su valor."""
    before, after = start - 1, end + 1
    if is_sign(tokens, before, "!"):
        return True
    return is_sign(tokens, before, "(") and is_sign(tokens, after, ")") and before > 0 and tokens[before - 1].value in ("if", "Boolean")


def has_limit(arguments):
    """Un `signal`, o unas opciones armadas en otro lado que no se pueden leer acá."""
    if any(argument.value in ("signal", "...") for argument in arguments):
        return True
    depth = 0
    for index, argument in enumerate(arguments):
        if argument.kind == "sign":
            depth += (argument.value in PAIRS) - (argument.value in PAIRS.values())
            if argument.value == "," and depth == 0:
                return index + 1 < len(arguments) and arguments[index + 1].kind == "name"
    return False


def read_values(facts, tokens, index):
    if is_sign(tokens, index - 1, "..."):
        facts.passes_all = True
    entries = []
    if is_sign(tokens, index + 1, ".") or is_sign(tokens, index + 1, "?."):
        entries = [tokens[index + 2]]
    elif is_sign(tokens, index + 1, "[") and tokens[index + 2].kind == "text":
        entries = [tokens[index + 2]]
    elif is_sign(tokens, index + 1, ":") and is_sign(tokens, index + 2, "{"):
        entries = [key for key, _ in object_entries(tokens, index + 2) if key.kind == "name"]
    elif is_sign(tokens, index - 1, "=") and is_sign(tokens, index - 2, "}"):
        start = index - 2
        while start > 0 and closing(tokens, start) != index - 2:
            start -= 1
        entries = [key for key, _ in object_entries(tokens, start) if key.kind == "name"]
    facts.reads += [(entry.value, entry.line) for entry in entries if entry.value not in COLLECTION_MEMBERS]


# ── Relaciones y salida ─────────────────────────────────────────────────────────────────────────────────────────
def relate(all_facts):
    """Compara lo declarado con lo usado entre todos los archivos de la misma invocación."""
    declared = {key: (facts, name, line) for facts in all_facts for key, (name, line) in facts.declared.items()}
    confirming = {key for facts in all_facts for key in facts.confirming}
    if declared:
        for facts in all_facts:
            # Sin una declaración literal en el mismo archivo no se sabe qué flags existen.
            for name, line in facts.reads if facts.declared else ():
                if normalized(name) not in declared:
                    facts.add("LINT001", line, f"{name} se lee y no está declarado")
        if not any(facts.passes_all for facts in all_facts):
            for key, (facts, name, line) in declared.items():
                if key not in confirming and sum(other.mentions.get(key, 0) for other in all_facts) < 2:
                    facts.add("LINT001", line, f"{name} está declarado y no se usa")
        if not confirming and not CONFIRMATIONS & declared.keys():
            for facts in all_facts:
                for line, name in facts.deletions:
                    facts.add("LINT005", line, name)
    else:
        for facts in all_facts:
            for line, name in () if facts.has_session else facts.raw_prompts:
                facts.add("LINT006", line, name)


def reader_of(path):
    """El lector que corresponde a la extensión o, en un ejecutable sin extensión, a su primera línea."""
    if path.suffix == ".py":
        return read_python
    if path.suffix in JAVASCRIPT:
        return read_javascript
    if path.suffix in SHELL_SUFFIXES:
        return read_shell
    if path.suffix in POWERSHELL_SUFFIXES:
        return read_powershell
    if path.suffix:
        return None
    with path.open("rb") as file:
        match = SHEBANG.match(file.read(SHEBANG_BYTES).split(b"\n")[0].decode("utf-8", "replace"))
    return {"python": read_python, "python3": read_python, "node": read_javascript, "pwsh": read_powershell}.get(match[1], read_shell) if match else None


def source_files(paths):
    """Devuelve los archivos que sabe leer y los que quedaron afuera."""
    files, unchecked = [], []
    for path in paths:
        if not path.exists():
            raise ValueError(f"no existe {path}")
        candidates = [path] if path.is_file() else sorted(item for item in path.rglob("*") if item.is_file()
                                                          and not SKIPPED_DIRECTORIES & set(item.relative_to(path).parts))
        for item in candidates:
            if reader_of(item):
                files.append(item)
            elif item.suffix in UNREAD_SUFFIXES or path.is_file():
                unchecked.append(str(item))
    return files, unchecked


def read_kits(files):
    """Los módulos de un kit no son código del proyecto: se revisa si están al día y no con las demás reglas."""
    findings, unchecked, modules = [], [], set()
    for copy in find_copies(path.parent for path in files):
        modules |= {copy.directory / name for name in (*copy.current, *copy.outdated, *copy.modified)}
        unchecked += [str(copy.directory / name) for name in copy.modified]
        if copy.outdated or copy.missing:
            total = len(copy.current) + len(copy.outdated) + len(copy.modified)
            changed = (f", {len(copy.missing)} ausentes" if copy.missing else "") + (f", {len(copy.modified)} modificados" if copy.modified else "")
            findings.append(Finding("LINT016", str(copy.directory), 1, f"{copy.kit.name}: {len(copy.outdated)} de {total} módulos viejos{changed}"))
    return findings, unchecked, modules


def lint(paths):
    files, unchecked = source_files(paths)
    kit_findings, modified, modules = read_kits(files)
    files = [path for path in files if path not in modules]
    unchecked += modified
    all_facts = []
    for path in files:
        facts = Facts(str(path))
        try:
            source = path.read_text(encoding="utf-8")
            reader_of(path)(facts, source)
        except (SyntaxError, UnicodeDecodeError) as error:
            raise ValueError(f"no pude leer {path}: {error}") from error
        facts.finish()
        all_facts.append(facts)
    relate(all_facts)
    findings = [finding for facts in all_facts for finding in facts.findings if finding.line not in facts.exceptions.get(finding.rule, ())]
    return sorted({*findings, *kit_findings}, key=lambda item: (item.file, item.line, item.rule)), [str(path) for path in files], unchecked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path, metavar="archivo", help="archivos o carpetas del mismo CLI")
    parser.add_argument("--rules", action="store_true", help="listar las reglas disponibles")
    parser.add_argument("--json", action="store_true", help="escribir el resultado en JSON")
    options = parser.parse_args()
    if options.rules:
        print(json.dumps(RULES, ensure_ascii=False, indent=2))
        return 0
    if not options.paths:
        parser.error("indicá al menos un archivo o una carpeta")
    try:
        findings, files, unchecked = lint(options.paths)
    except ValueError as error:
        print(f"cli-lint: {error}", file=sys.stderr)
        return 2
    if options.json:
        print(json.dumps({"schemaVersion": 1, "files": files, "unchecked": unchecked, "findings": [
            {**finding._asdict(), "severity": "error", "message": RULES[finding.rule][0], "fix": RULES[finding.rule][1]} for finding in findings]}, ensure_ascii=False))
    else:
        for finding in findings:
            message, fix = RULES[finding.rule]
            print(f"{finding.file}:{finding.line} {finding.rule} {message}{f' ({finding.detail})' if finding.detail else ''}. {fix}")
        print(f"{len(files)} archivos · {len(findings)} hallazgos · {len(unchecked)} sin evaluar")
    return int(bool(findings))


if __name__ == "__main__":
    sys.exit(main())
