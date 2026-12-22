"""Nombre de cada tecla, igual que `keys.mjs`. La lectura y la separación en secuencias viven en `terminal_keyboard.py`."""

import json
from pathlib import Path
import re
import sys
from typing import List, NamedTuple, Tuple

from .terminal_keyboard import EDITING_SEQUENCES, split_sequences, windows_sequence

HEADER_CONTROLS = json.loads(Path(__file__).with_name("header-controls.json").read_text(encoding="utf-8"))
UNAVAILABLE_CONTROL_KEYS = {key: reason for group in json.loads(Path(__file__).with_name("control-keys.json").read_text(encoding="utf-8")).values()
                            for key, reason in group.items()}
CONTROL_KEY = re.compile(r"ctrl\+([a-z\[\\])", re.IGNORECASE | re.ASCII)
CONTROL_MASK = 0x1F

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
    **EDITING_SEQUENCES,  # backspace, deleteWord y clearLine
    "escape": ("\x1b",),
    "space": (" ",),
    "tab": ("\t",),
    "interrupt": ("\x03",),
    "f1": ("\x1bOP", "\x1b[11~", "\x1b[[A"),
    **{action["key"].lower(): (action["sequence"],) for action in HEADER_CONTROLS["actions"]},
    'ctrl+a': ('\x01',),
    'ctrl+s': ('\x13',),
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

CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")


def control_sequence(key: str) -> str:
    """El byte que manda un atajo como `ctrl+t`. Rechaza los que la terminal no distingue de otra tecla, los que son una
    señal y los que el kit usa al editar (`control-keys.json`)."""
    match = CONTROL_KEY.fullmatch(key)
    if not match:
        raise TypeError(f"control_sequence: «{key}» no es un atajo de Control, como ctrl+t")
    letter = match.group(1).upper()
    reason = UNAVAILABLE_CONTROL_KEYS.get(f"Ctrl+{letter}")
    if reason:
        raise TypeError(f"control_sequence: Ctrl+{letter} no se puede usar como atajo: {reason}")
    return chr(ord(letter) & CONTROL_MASK)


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
    """Separa un bloque en teclas. Lo que al final puede ser una secuencia cortada vuelve como resto."""
    sequences, rest = split_sequences(data, flush)
    return [describe_key(sequence) for sequence in sequences], rest


def windows_key(prefix: str, code: str) -> Key:
    """Tecla especial de `msvcrt` (`\\xe0` + `H` es Arriba). Las que no tienen nombre vuelven como `unknown`."""
    return describe_key(windows_sequence(prefix, code) or "\x1b" + prefix + code)
