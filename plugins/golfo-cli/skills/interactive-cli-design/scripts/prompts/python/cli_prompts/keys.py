"""Teclas de una terminal: separa cada lectura en teclas y les pone nombre, igual que `keys.mjs`.

Una lectura puede traer varias teclas (Abajo y Enter, un texto pegado) o cortar una secuencia a la mitad: lo
incompleto vuelve en `rest` para la lectura siguiente. En Windows, `msvcrt.getwch()` entrega las teclas
especiales en dos partes (`\\xe0` o `\\x00` y un código): `windows_key` las traduce a los mismos nombres.
"""

import json
from pathlib import Path
import re
import sys
from typing import List, NamedTuple, Tuple

HEADER_CONTROLS = json.loads(Path(__file__).with_name("header-controls.json").read_text(encoding="utf-8"))

KEY_SEQUENCES = {
    "up": ("\x1b[A", "\x1bOA"),
    "down": ("\x1b[B", "\x1bOB"),
    "right": ("\x1b[C", "\x1bOC"),
    "left": ("\x1b[D", "\x1bOD"),
    "pageUp": ("\x1b[5~",),
    "pageDown": ("\x1b[6~",),
    "f5": ("\x1b[15~", "\x1b[[E"),
    "home": ("\x1b[H", "\x1bOH", "\x1b[1~"),
    "end": ("\x1b[F", "\x1bOF", "\x1b[4~"),
    "delete": ("\x1b[3~",),
    "enter": ("\r", "\n"),
    "backspace": ("\x7f", "\b"),
    "escape": ("\x1b",),
    "space": (" ",),
    "tab": ("\t",),
    "interrupt": ("\x03",),
    "clearLine": ("\x15",),
    "f1": ("\x1bOP", "\x1b[11~", "\x1b[[A"),
    **{action["key"].lower(): (action["sequence"],) for action in HEADER_CONTROLS["actions"]},
    'ctrl+k': ('\x0b',),
    'ctrl+l': ('\x0c',),
    "f2": ("\x1bOQ", "\x1b[12~", "\x1b[[B"),
    "f3": ("\x1bOR", "\x1b[13~", "\x1b[[C"),
    "f4": ("\x1bOS", "\x1b[14~", "\x1b[[D"),
    "shift+left": ("\x1b[1;2D",),
    "shift+right": ("\x1b[1;2C",),
    "shift+f4": ("\x1b[1;2S", "\x1b[14;2~", "\x1bO2S"),
    "ctrl+f2": ("\x1b[1;5Q", "\x1b[12;5~", "\x1bO5Q"),
    "ctrl+f4": ("\x1b[1;5S", "\x1b[14;5~", "\x1bO5S"),
    "shift+f2": ("\x1b[1;2Q", "\x1b[12;2~", "\x1bO2Q"),
}
if sys.platform == "darwin":
    KEY_SEQUENCES["f1"] += ("\x18",)  # Control+X, salir del índice o volver al menú.

NAME_BY_SEQUENCE = {sequence: name for name, sequences in KEY_SEQUENCES.items() for sequence in sequences}

WINDOWS_EXTENDED_KEY_PREFIXES = ("\x00", "\xe0")
WINDOWS_EXTENDED_KEYS = {
    "H": "up", "P": "down", "M": "right", "K": "left", "I": "pageUp", "Q": "pageDown", "?": "f5", "G": "home", "O": "end", "S": "delete",
    "W": "shift+f4", "_": "ctrl+f2", "a": "ctrl+f4",
    ";": "f1", "<": "f2", "=": "f3", ">": "f4", "U": "shift+f2",
}

KEY_TOKENIZER = re.compile(r"\x1b\[\[[A-E]|\x1b\[[0-9;?]*[@-~]|\x1bO[0-9]?[A-Za-z]|\x1b|.", re.DOTALL)
INCOMPLETE_SEQUENCE_AT_END = re.compile(r"\x1b(?:\[\[?|\[[0-9;?]+|O[0-9]?)?\Z")
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")


class Key(NamedTuple):
    """`name`: de `KEY_SEQUENCES`, `character` si es texto imprimible o `unknown`. `text`: lo que suma a un texto."""

    name: str
    sequence: str
    text: str


def describe_key(sequence: str) -> Key:
    """Nombra una tecla ya separada."""
    name = NAME_BY_SEQUENCE.get(sequence)
    if name:
        return Key(name, sequence, " " if name == "space" else "")
    if not sequence.startswith("\x1b") and not CONTROL_CHARACTERS.search(sequence):
        return Key("character", sequence, sequence)
    return Key("unknown", sequence, "")


def split_keys(data: str, flush: bool = False) -> Tuple[List[Key], str]:
    """Separa un bloque en teclas; lo que al final puede ser una secuencia cortada vuelve como resto."""
    rest = ""
    if not flush:
        incomplete = INCOMPLETE_SEQUENCE_AT_END.search(data)
        if incomplete:
            rest = incomplete.group(0)
            data = data[: incomplete.start()]
    return [describe_key(token) for token in KEY_TOKENIZER.findall(data)], rest


def windows_key(prefix: str, code: str) -> Key:
    """Tecla especial de `msvcrt` (`\\xe0` + `H` es Arriba). Las que no tienen nombre vuelven como `unknown`."""
    name = WINDOWS_EXTENDED_KEYS.get(code, "unknown")
    return Key(name, prefix + code, "")
