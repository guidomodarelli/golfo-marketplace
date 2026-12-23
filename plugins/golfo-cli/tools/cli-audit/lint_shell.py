"""Lectores de bash, zsh y PowerShell para el linter estático. Miran cada orden sin ejecutarla."""

import re
from collections import namedtuple

from lint_facts import CAPABILITY_VARIABLES, CONFIRMATIONS, HOLE, STATUS, TEMPORARY, normalized

Command = namedtuple("Command", "text line")
CAPABILITIES = "|".join(sorted(CAPABILITY_VARIABLES))
FLAG = r"--([a-z][\w-]*)"
# Un valor interpolado: `$name`, `${name:-x}` o `$(orden)`.
INTERPOLATION = re.compile(r"\$\{[^{}]*\}|\$\([^()]*\)|\$[A-Za-z_]\w*|\$env:\w+|%[sd]")
PAINT = re.compile(r"(?:\\(?:033|e|x1b)|`e|\x1b)\[[\d;]*m", re.IGNORECASE)
HERE_DOCUMENT = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_]\w*)\1")
QUOTED = re.compile(r"""\$?'((?:[^'])*)'|"((?:[^"\\`]|[\\`].)*)\"""", re.DOTALL)
# Ocupa el lugar de un texto: no es una letra ni un separador de órdenes.
LITERAL_FILLER = "\ufffd"

SHELL_PRESENCE = re.compile(r"(?:\[\[?\s+(?:!\s+)?(?:-[nz]\s+)?\"?\$(?:\{)?(" + CAPABILITIES + r")(?::?-)?\}?\"?\s+\]\]?|\$\{(" + CAPABILITIES + r"):?\+)")
SHELL_WIDTH = re.compile(r"(?:\$\(|`)\s*tput\s+(?:cols|lines)")
SHELL_TERMINAL = r"\[\[?\s+(?:!\s+)?-t\s+1\s"
SHELL_FUNCTION = re.compile(r"^[ \t]*(?:function\s+)?([\w-]+)\s*\(\)\s*[{(](.*?)^[ \t]*[})]([^\n]*)$", re.DOTALL | re.MULTILINE)
SHELL_START = r"(?:^|[;&|({!]|\b(?:if|then|do|else|while|until|exec|time)\b)\s*(?:\w+=\S*\s+)*"
SHELL_REQUEST = re.compile(SHELL_START + r"(curl|wget)\s([^|;]*)")
SHELL_LIMIT = re.compile(r"--max-time|--timeout|(?:^|\s)-[a-zA-Z]*[mT]\s*[\d\"$]|\$@|\[[@*]\]|--(?:version|help)\b")
SHELL_SECRET = re.compile(r"(?:-H|--header|-u|--user|--oauth2-bearer)[\s=]*[\"'](?:[^\"']*(?:authorization|api-key|token)[^\"']*:[^\"']*\$|[^\"':@]*:\$|\$\w*(?:token|secret|pass))", re.IGNORECASE)
SHELL_OUTPUT = re.compile(SHELL_START + r"(echo|printf)\s+(?:-\w+\s+|--\s+)*(.*)", re.DOTALL)
SHELL_REMOVAL = re.compile(SHELL_START + r"rm\s+((?:-\w+\s+)*-\w*[rR]\w*\s+[^;&|]*)")
SHELL_GUM = re.compile(r"\b(\w+)=\"?\$\(\s*gum\s+(?:choose|input|filter|write|file)\b")
SHELL_PROMPT = re.compile(SHELL_START + r"(read\s+(?:-\w+\s+)*-\w*[ps]\w*|gum\s+(?:choose|input|filter|write|file|confirm)\b)")
SHELL_HIDDEN = re.compile(r"\[\?25l|\btput\s+civis\b")
SHELL_RESTORES = re.compile(r"\btrap\s.*\bEXIT\b")

# `& "orden"` o `. "orden"`: el texto que sigue es la orden.
POWERSHELL_CALL = re.compile(r"(?:(?<!&)&|(?:^|[;{(|=])\s*\.)\s*\Z")
POWERSHELL_PRESENCE = re.compile(r"(?:\bif\s*\(\s*(?:-not\s+|!\s*)?|[^\w)]!\s*|-not\s+)\$env:(" + CAPABILITIES + r")\s*(?:\)|-and|-or|$)|Test-Path\s+['\"]?env:\\?(" + CAPABILITIES + r")\b", re.IGNORECASE)
POWERSHELL_REQUEST = re.compile(r"\b(Invoke-RestMethod|Invoke-WebRequest|irm|iwr)\b([^|;]*)", re.IGNORECASE)
POWERSHELL_LIMIT = re.compile(r"-(?:TimeoutSec|OperationTimeoutSeconds|ConnectionTimeoutSeconds)\b|(?:^|\s)@\w+", re.IGNORECASE)
POWERSHELL_OUTPUT = re.compile(r"(?:^|[;{(]\s*)(Write-Output|echo)\s+(.*)", re.IGNORECASE | re.DOTALL)
POWERSHELL_REMOVAL = re.compile(r"\bRemove-Item\b([^;|]*-Recurse[^;|]*)", re.IGNORECASE)
POWERSHELL_HIDDEN = re.compile(r"CursorVisible\s*=\s*\$false|\[\?25l", re.IGNORECASE)
POWERSHELL_CONFIRMATIONS = {*CONFIRMATIONS, "whatif"}


def strip_comments(source, facts, escape):
    """Deja las órdenes con sus líneas y sin comentarios ni documentos incrustados. Los comentarios aportan excepciones."""
    lines, ending, quote, in_block = [], None, "", False
    for number, line in enumerate(source.split("\n"), 1):
        if ending is not None:
            ending = None if line.strip().strip("'\"@") == ending and (ending or line.strip()[:2] in ("'@", '"@')) else ending
            lines.append("")
            continue
        if in_block or escape == "`" and not quote and line.lstrip().startswith("<#"):
            in_block = "#>" not in line
            lines.append("")
            continue
        index = 0
        while index < len(line):
            character = line[index]
            if character == escape and quote != "'":
                index += 2
                continue
            if quote:
                quote = "" if character == quote else quote
            elif character in "'\"":
                quote = character
            elif character == "#" and (index == 0 or line[index - 1] in " \t;"):
                facts.comment(line[index:], number)
                line = line[:index]
                break
            index += 1
        if escape == "`" and line.rstrip().endswith(("@'", '@"')):
            ending, quote, line = "", "", line.rstrip()[:-2] + "''"
        elif escape == "\\" and not quote:
            opening = HERE_DOCUMENT.search(line)
            ending = opening[2] if opening and "((" not in line else None
        lines.append(line)
    return lines


def commands(lines, escape):
    """Une cada orden partida en varios renglones con su primera línea: por la barra final o por comillas sin cerrar."""
    found, pending, start = [], "", 1
    for number, line in enumerate(lines, 1):
        start = start if pending else number
        text = pending + line
        bare = re.sub(r"\\." if escape == "\\" else "`.", "", text)
        without_quotes = QUOTED.sub("", bare)
        if line.endswith(escape) and line[:-1].strip():
            pending = text[:-1] + " "
        elif '"' in without_quotes or "'" in without_quotes:
            pending = text + "\n"
        else:
            found.append(Command(text, start))
            pending = ""
    return found + ([Command(pending, start)] if pending else [])


def mask_literals(text, escape):
    """Tapa los textos entre comillas sin cambiar las posiciones: nombrar una orden no es correrla.

    Lo que va dentro de `$(…)` se ejecuta y queda a la vista, igual que el nombre que sigue a `&` en PowerShell."""
    masked, contexts, index = [], [], 0  # cada contexto abierto: `"` es un texto y `(`, código
    while index < len(text):
        character, start = text[index], index
        index += 1
        is_text = bool(contexts) and contexts[-1] == '"'
        if character == escape:
            index += 1
        elif is_text and text.startswith("$(", start):
            index += 1
            contexts.append("(")
            is_text = False
        elif character == '"':
            if not is_text and escape == "`" and POWERSHELL_CALL.search(text, 0, start):
                index = end_of_literal(text, index, character)
            elif is_text:
                contexts.pop()
            else:
                contexts.append(character)
                is_text = True
        elif not is_text and character == "'":
            index = end_of_literal(text, index, character)
            is_text = escape != "`" or not POWERSHELL_CALL.search(text, 0, start)
        elif not is_text and character == "(":
            contexts.append(character)
        elif not is_text and character == ")" and contexts:
            contexts.pop()
        piece = text[start:index]
        masked.append(re.sub(r"[^\n]", LITERAL_FILLER, piece) if is_text else piece)
    return "".join(masked)


def end_of_literal(text, index, quote):
    end = text.find(quote, index)
    return len(text) if end < 0 else end + 1


def message_of(arguments):
    """El primer texto que imprime una orden, con los valores interpolados como huecos."""
    match = QUOTED.match(arguments.strip())
    text = (match[1] if match[1] is not None else match[2]) if match else re.split(r"[;&|>)]", arguments)[0].strip()
    return INTERPOLATION.sub(HOLE, PAINT.sub("", text))


def unconfirmed(facts, flags, confirmations):
    return bool(flags) and not confirmations & {normalized(flag) for flag in flags}


def compares_value(text, name):
    """Mirar si la variable existe está bien cuando la misma orden también compara su valor."""
    return re.search(r"\$(?:env:|\{)?" + name + r"\b[^\s\]]*\s+(?:!?==?|=~|-(?:eq|ne|in|notin|match)\b)", text, re.IGNORECASE)


def read_shell(facts, source):
    """Órdenes de bash y zsh. Un flag es lo que acepta el `case` del script."""
    lines = strip_comments(source, facts, "\\")
    clean = "\n".join(lines)
    flags = {name for pattern in re.findall(r"^\s*([^()\n]*--[^()\n]*)\)", clean, re.MULTILINE) for name in re.findall(FLAG, pattern)}
    temporary = {name for name, value in re.findall(r"\b(\w+)=([^\n]*)", clean) if "mktemp" in value or TEMPORARY.search(value)}
    functions = SHELL_FUNCTION.findall(clean)
    asks_terminal = {name for name, body, _ in functions if re.search(SHELL_TERMINAL, body)}
    # `mostrar() { … } >&2` y las que se llaman con `>&2` escriben todo en stderr.
    to_error = set()
    for match in SHELL_FUNCTION.finditer(clean):
        if ">&2" in match[3] or re.search(r"\bexec\s+>&2", match[2]):
            to_error.update(range(clean.count("\n", 0, match.start()) + 1, clean.count("\n", 0, match.end()) + 2))
    stops_on_error = re.search(r"^\s*set\s+(?:-\w*e|-o\s+errexit)", clean, re.MULTILINE)
    can_delete = not unconfirmed(facts, flags, CONFIRMATIONS)
    hidden = None
    for text, line in commands(lines, "\\"):
        for match in SHELL_PRESENCE.finditer(text):
            if not compares_value(text, match[1] or match[2]):
                facts.add("LINT009", line, match[1] or match[2])
        if SHELL_WIDTH.search(text):
            facts.add("LINT009", line, "$(tput cols)")
        if re.search(r"\$\([^()]*" + SHELL_TERMINAL, text) or any(re.search(r"\$\(\s*" + re.escape(name) + r"\b", text) for name in asks_terminal):
            facts.add("LINT009", line, "[ -t 1 ] dentro de $(…)")
        executable = mask_literals(text, "\\")
        for match in SHELL_REQUEST.finditer(executable):
            arguments = text[slice(*match.span(2))]
            if not SHELL_LIMIT.search(arguments):
                facts.add("LINT008", line, match[1])
            if SHELL_SECRET.search(arguments):
                facts.add("LINT015", line, match[1])
        output = SHELL_OUTPUT.search(text)
        if output:
            message = message_of(output[2])
            facts.message(message, line)
            is_redirected = re.search(r">\s*(?:&2|/dev/(?:tty|stderr)|[\"$\w./])|\|", QUOTED.sub('"', output[2])) or "$(" in text[:output.start(1)]
            if not is_redirected and line not in to_error and STATUS.match(message):
                facts.add("LINT003", line, output[1])
        removal = SHELL_REMOVAL.search(executable)
        target = text[slice(*removal.span(1))] if removal else ""
        if removal and not can_delete and not TEMPORARY.search(target) and not any(re.search(r"\$\{?" + name + r"\b", target) for name in temporary):
            facts.add("LINT005", line, "rm -r")
        if SHELL_GUM.search(text) and "||" not in text and not stops_on_error and not re.match(r"\s*(?:if|while|until)\b", text):
            facts.add("LINT014", line, SHELL_GUM.search(text)[1])
        prompt = SHELL_PROMPT.search(executable)
        if prompt and not flags:
            facts.add("LINT006", line, " ".join(prompt[1].split()[:2]))
        if hidden is None and SHELL_HIDDEN.search(text):
            hidden = line
    if hidden and not SHELL_RESTORES.search(clean):
        facts.add("LINT013", hidden)


def read_powershell(facts, source):
    """Órdenes de PowerShell. Un flag es un parámetro del `param` del script."""
    lines = strip_comments(source, facts, "`")
    clean = "\n".join(lines)
    parameters = re.match(r"\s*(?:using\s[^\n]*\n\s*|\[CmdletBinding[^\]]*\]\s*)*param\s*\((.*?)^\s*\)", clean, re.DOTALL | re.MULTILINE | re.IGNORECASE)
    flags = re.findall(r"\$(\w+)", parameters[1]) if parameters else []
    if re.search(r"SupportsShouldProcess", source, re.IGNORECASE):
        flags.append("WhatIf")
    temporary = {name for name, value in re.findall(r"\$(\w+)\s*=([^\n]*)", clean) if TEMPORARY.search(value)}
    hidden = None
    for text, line in commands(lines, "`"):
        for match in POWERSHELL_PRESENCE.finditer(text):
            if not compares_value(text, match[1] or match[2]):
                facts.add("LINT009", line, (match[1] or match[2]).upper())
        executable = mask_literals(text, "`")
        for match in POWERSHELL_REQUEST.finditer(executable):
            if not POWERSHELL_LIMIT.search(match[2]) and not text.lstrip().lower().startswith(("function", "set-alias")):
                facts.add("LINT008", line, match[1])
        if re.search(r"\bWrite-Host\b", executable, re.IGNORECASE):
            facts.add("LINT003", line, "Write-Host")
        output = POWERSHELL_OUTPUT.search(text)
        if output:
            message = message_of(output[2])
            facts.message(message, line)
            if STATUS.match(message):
                facts.add("LINT003", line, output[1])
        removal = POWERSHELL_REMOVAL.search(executable)
        target = text[slice(*removal.span(1))] if removal else ""
        if removal and unconfirmed(facts, flags, POWERSHELL_CONFIRMATIONS) and not TEMPORARY.search(target) \
                and not any(re.search(r"\$" + name + r"\b", target, re.IGNORECASE) for name in temporary):
            facts.add("LINT005", line, "Remove-Item")
        if re.search(r"\bRead-Host\b", executable, re.IGNORECASE) and not flags:
            facts.add("LINT006", line, "Read-Host")
        if hidden is None and POWERSHELL_HIDDEN.search(text):
            hidden = line
    if hidden and not re.search(r"\bfinally\b", clean, re.IGNORECASE):
        facts.add("LINT013", hidden)
