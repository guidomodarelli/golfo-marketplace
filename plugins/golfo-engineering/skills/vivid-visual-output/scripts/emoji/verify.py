#!/usr/bin/env python3
"""Verificador de emojis en etiquetas de salida para Python: la versión de verify.mjs, con las mismas reglas
(references/terminal.md, «Emojis»):

- ``all-or-none``: en un grupo, todas las etiquetas llevan emoji o ninguna.
- ``variation-selector``: sin U+FE0F.
- ``single-grapheme``: el emoji es un solo grapheme.
- ``wide-presentation``: se dibuja como emoji (ancho 2) sin U+FE0F: Emoji_Presentation o una bandera.
- ``emoji-alone``: el emoji va junto a una palabra, con letras o dígitos.
- ``inconsistent-emoji``: el mismo valor lleva el mismo emoji en todos los grupos.

Como CLI: ``python3 verify.py grupos.json`` (o por stdin), con el JSON de verify.mjs. Sale con 0 sin hallazgos, 1 con
hallazgos y 2 si la entrada no es válida. Como módulo: ``verify_groups([{"name": "entornos", "labels": ["🧪 test"]}])``
devuelve la lista de hallazgos ``{"rule", "group", "label", "detail"}``. Python 3.9 o más nuevo, sin dependencias.

Paridad: escribe los mismos bytes que verify.mjs. Un cambio de comportamiento acá va también en las otras versiones y
en tests/emoji-parity.test.mjs (references/terminal.md, «Paridad entre lenguajes»).
"""

import json
import os
import re
import sys
from decimal import Decimal

SCRIPT_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIRECTORY not in sys.path:
    # Con `python -I` (o -P) el directorio del script no entra solo a sys.path.
    sys.path.insert(0, SCRIPT_DIRECTORY)

import catalog  # noqa: E402
import catalog_data  # noqa: E402

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2

VARIATION_SELECTOR_16 = 0xFE0F
ZERO_WIDTH_JOINER = 0x200D
CARRIAGE_RETURN = 0x0D
LINE_FEED = 0x0A
REPLACEMENT_CHARACTER = "�"
SURROGATE = re.compile("[\ud800-\udfff]")
INVALID_JSON_MESSAGE = "emoji/verify: la entrada no es JSON válido."
GROUPS_SHAPE_MESSAGE = (
    'emoji/verify: se espera { "groups": [{ "name": "...", "labels": ["🧪 test", ...] }] } o el array de grupos.'
)
HELP_TEXT = (
    "Uso: python3 verify.py [grupos.json]   (sin archivo, lee stdin)\n"
    "Sale con 0 sin hallazgos, 1 con hallazgos y 2 si la entrada no es válida.\n"
)


class InputError(Exception):
    """Entrada del CLI que no se puede leer o no tiene la forma esperada; el mensaje es el que ve la persona."""


def graphemes(code_points):
    """Los índices de inicio de cada grapheme de CODE_POINTS, como Intl.Segmenter.

    Corta antes y después de un control (salvo CR LF); junta las marcas y modificadores (Extend), el ZWJ, las SpacingMark
    con lo anterior y los Prepend con lo que sigue; el ZWJ con el pictográfico que sigue solo si antes del ZWJ hubo un
    pictográfico (con Extend en el medio, la regla GB11), y las banderas de a pares. No aplica las reglas de Hangul
    (GB6-GB8) ni la de conjuntos índicos (GB9c): nunca juntan un pictográfico, así que no cambian el prefijo de emoji ni
    sus hallazgos.
    """
    starts = []
    regional_run = 0
    # 1: pictográfico seguido de Extend; 2: además un ZWJ al final. Solo el 2 junta el pictográfico que sigue.
    pictographic_sequence = 0
    for index, code_point in enumerate(code_points):
        is_pictographic = not catalog.is_regional_indicator(code_point) and catalog.in_table("PICTOGRAPHIC", code_point)
        is_extend = catalog.in_table("EXTEND", code_point)
        joins = False
        if index > 0:
            previous = code_points[index - 1]
            if previous == CARRIAGE_RETURN and code_point == LINE_FEED:
                joins = True
            elif catalog.in_table("CONTROL", previous) or catalog.in_table("CONTROL", code_point):
                joins = False
            elif code_point == ZERO_WIDTH_JOINER or is_extend or catalog.in_table("SPACING_MARK", code_point):
                joins = True
            elif catalog.in_table("PREPEND", previous):
                joins = True
            elif previous == ZERO_WIDTH_JOINER and pictographic_sequence == 2 and is_pictographic:
                joins = True
            elif catalog.is_regional_indicator(code_point) and catalog.is_regional_indicator(previous):
                joins = regional_run % 2 == 1
        regional_run = regional_run + 1 if catalog.is_regional_indicator(code_point) else 0
        if is_pictographic:
            pictographic_sequence = 1
        elif code_point == ZERO_WIDTH_JOINER and pictographic_sequence == 1:
            pictographic_sequence = 2
        elif not (pictographic_sequence == 1 and is_extend):
            pictographic_sequence = 0
        if not joins:
            starts.append(index)
    return starts


def segments(text):
    """Los graphemes de TEXT, como strings."""
    starts = graphemes([ord(character) for character in text])
    return [text[start:end] for start, end in zip(starts, starts[1:] + [len(text)])]


def has_pictographic(text):
    """True si TEXT tiene un pictográfico o un indicador regional."""
    return any(catalog.in_table("PICTOGRAPHIC", ord(character)) for character in text)


def is_all_whitespace(text):
    """True si TEXT no está vacío y es todo espacio en blanco de JavaScript (``/^\\s+$/u``)."""
    return bool(text) and all(catalog.is_whitespace(ord(character)) for character in text)


def has_word_character(text):
    """True si TEXT tiene una letra o un dígito (``\\p{L}`` o ``\\p{N}``)."""
    return any(catalog.in_table("WORD", ord(character)) for character in text)


def split_label(label):
    """Separa una etiqueta en ``(emoji, texto)``; emoji es None si no empieza con uno. El emoji es todo el prefijo
    pictográfico, con los espacios entre emojis («🧪🚨» o «🧪 🚨»), para que single-grapheme vea el segundo emoji."""
    value = str(label)
    prefix_length = 0
    for segment in segments(value):
        if not has_pictographic(segment) and not is_all_whitespace(segment):
            break
        prefix_length += len(segment)
    emoji = catalog.js_trim(value[:prefix_length])
    if not emoji:
        return None, catalog.js_trim(value)
    return emoji, catalog.js_trim(value[prefix_length:])


def emoji_issues(emoji):
    """Hallazgos del emoji suelto (sin contexto de grupo): FE0F, un solo grapheme y presentación ancha. Devuelve pares
    ``(regla, detalle)``."""
    issues = []
    if chr(VARIATION_SELECTOR_16) in emoji:
        issues.append(("variation-selector", "lleva U+FE0F"))
    visible = [segment for segment in segments(emoji) if not is_all_whitespace(segment)]
    if len(visible) != 1:
        issues.append(("single-grapheme", f"{len(visible)} graphemes"))
    bare = [ord(character) for character in emoji if ord(character) != VARIATION_SELECTOR_16]
    is_flag = len(bare) == 2 and all(catalog.is_regional_indicator(code_point) for code_point in bare)
    is_wide = bool(bare) and catalog.in_table("PRESENTATION", bare[0])
    if not is_flag and not is_wide:
        issues.append(("wide-presentation", "sin U+FE0F se dibuja como texto, de ancho 1"))
    return issues


def js_number_to_string(number):
    """``String(número)`` de JavaScript: «5», «100000», «1e+21», «0.000015»."""
    number = float(number)
    if number != number:
        return "NaN"
    if number in (float("inf"), float("-inf")):
        return "Infinity" if number > 0 else "-Infinity"
    if number == 0:
        return "0"
    sign = "-" if number < 0 else ""
    # repr da los dígitos más cortos que vuelven al mismo número, los mismos que elige JavaScript.
    _, digit_tuple, exponent = Decimal(repr(abs(number))).normalize().as_tuple()
    digits = "".join(str(digit) for digit in digit_tuple)
    length = len(digits)
    point = length + exponent  # el número es 0.DIGITS x 10^point
    if length <= point <= 21:
        return sign + digits + "0" * (point - length)
    if 0 < point <= 21:
        return sign + digits[:point] + "." + digits[point:]
    if -6 < point <= 0:
        return sign + "0." + "0" * -point + digits
    power = point - 1
    mantissa = digits if length == 1 else digits[0] + "." + digits[1:]
    return f"{sign}{mantissa}e{'+' if power >= 0 else '-'}{abs(power)}"


def js_string(value):
    """``String(valor)`` de JavaScript para un valor de JSON."""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        return js_number_to_string(value)
    if isinstance(value, list):
        return ",".join("" if item is None else js_string(item) for item in value)
    return "[object Object]"


def verify_groups(groups):
    """Verifica grupos de etiquetas (``{"name": ..., "labels": [...]}``). Devuelve la lista de hallazgos
    ``{"rule", "group", "label", "detail"}``; vacía si todo cumple."""
    findings = []
    emoji_by_text = {}

    def add(rule, group, label, detail):
        findings.append({"rule": rule, "group": group, "label": label, "detail": detail})

    for group_index, group in enumerate(groups):
        name = group.get("name")
        name = f"grupo {group_index + 1}" if name is None else js_string(name)
        parts = [(label, *split_label(label)) for label in group["labels"]]
        with_emoji = [part for part in parts if part[1]]
        if 0 < len(with_emoji) < len(parts):
            missing = ", ".join(label for label, emoji, _ in parts if not emoji)
            add("all-or-none", name, missing, f"{len(with_emoji)} de {len(parts)} llevan emoji")
        for label, emoji, text in with_emoji:
            for rule, detail in emoji_issues(emoji):
                add(rule, name, label, detail)
            # Sin letras ni dígitos tampoco hay palabra: «🧪 ✓» o un emoji seguido de puntuación.
            if not has_word_character(text):
                add("emoji-alone", name, label, "el emoji va sin palabra")
            key = catalog.js_lower(text)
            if not key:
                continue
            seen = emoji_by_text.get(key)
            if seen is None:
                emoji_by_text[key] = (emoji, name)
            elif seen[0] != emoji:
                add("inconsistent-emoji", name, label, f"en «{seen[1]}» es {seen[0]}")
    return findings


def verify_catalog():
    """Aplica las reglas del emoji suelto a cada emoji del catálogo. Vacía si el catálogo cumple."""
    return [
        {"rule": rule, "group": f"catálogo:{category}", "label": emoji, "detail": detail}
        for category, emoji in catalog_data.CATALOG_ENTRIES
        for rule, detail in emoji_issues(emoji)
    ]


def _reject_constant(constant):
    raise ValueError(f"constante no válida en JSON: {constant}")


def _well_formed(value):
    """VALUE con cada surrogate suelto como U+FFFD, como queda un string de JavaScript al escribirlo en UTF-8."""
    if isinstance(value, str):
        return SURROGATE.sub(REPLACEMENT_CHARACTER, value)
    if isinstance(value, list):
        return [_well_formed(item) for item in value]
    if isinstance(value, dict):
        return {_well_formed(key): _well_formed(item) for key, item in value.items()}
    return value


def parse_groups_input(text):
    """Normaliza la entrada del CLI a una lista de grupos, o lanza InputError con la forma que se espera."""
    try:
        # NaN e Infinity no son JSON; los números van como float, igual que en JavaScript (sin el tope de dígitos de int).
        data = json.loads(text, parse_constant=_reject_constant, parse_int=float)
    except (ValueError, RecursionError) as error:
        # Sin el detalle del parser, que cambia de un lenguaje a otro: el mensaje es el mismo byte a byte en todas las
        # versiones. El detalle queda en __cause__.
        raise InputError(INVALID_JSON_MESSAGE) from error
    groups = data if isinstance(data, list) else data.get("groups") if isinstance(data, dict) else None
    valid = isinstance(groups, list) and all(
        isinstance(group, dict)
        and isinstance(group.get("labels"), list)
        and all(isinstance(label, str) for label in group["labels"])
        for group in groups
    )
    if not valid:
        raise InputError(GROUPS_SHAPE_MESSAGE)
    return _well_formed(groups)


def paint(is_tty, code, text):
    """Color con TTY o con FORCE_COLOR (distinto de 0), salvo NO_COLOR o TERM=dumb: la misma regla en cada versión."""
    force_color = os.environ.get("FORCE_COLOR", "")
    color = (is_tty or (force_color and force_color != "0")) and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"
    return f"\x1b[{code}m{text}\x1b[0m" if color else text


def _write(stream, text):
    stream.buffer.write(text.encode("utf-8"))


def read_input(file):
    """Los bytes de FILE (o de stdin, sin archivo) decodificados como UTF-8, con un U+FFFD por cada secuencia inválida."""
    try:
        if file is None:
            data = sys.stdin.buffer.read()
        else:
            with open(file, "rb") as handle:
                data = handle.read()
    except OSError as error:
        raise InputError(f"emoji/verify: no se puede leer «{'stdin' if file is None else file}».") from error
    return data.decode("utf-8", errors="replace")


def main(argv):
    """El CLI: lee el JSON de grupos, escribe los hallazgos y devuelve el código de salida."""
    file = argv[0] if argv else None
    if file in ("--help", "-h"):
        _write(sys.stdout, HELP_TEXT)
        return EXIT_OK
    try:
        groups = parse_groups_input(read_input(file))
    except InputError as error:
        _write(sys.stderr, f"{paint(sys.stderr.isatty(), 31, '✖')} {error}\n")
        return EXIT_USAGE
    findings = verify_catalog() + verify_groups(groups)
    stdout_tty = sys.stdout.isatty()
    if not findings:
        _write(sys.stdout, f"{paint(stdout_tty, 32, '✔')} {len(groups)} grupo(s) sin hallazgos de emojis\n")
        return EXIT_OK
    lines = [
        f"{paint(stdout_tty, 31, '✖')} {finding['rule']} · {finding['group']} · «{finding['label']}»: {finding['detail']}\n"
        for finding in findings
    ]
    lines.append(f"{paint(stdout_tty, 31, f'{len(findings)} hallazgo(s)')}\n")
    _write(sys.stdout, "".join(lines))
    return EXIT_FINDINGS


if __name__ == "__main__":
    status = main(sys.argv[1:])
    sys.stdout.flush()
    sys.exit(status)
