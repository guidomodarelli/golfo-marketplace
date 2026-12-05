"""Driver de paridad del teclado de Python (tests/launcher-parity.test.mjs). Lee de stdin un JSON con una lista de
entradas crudas y escribe en stdout, por cada una, cómo la parte `split_keys` (teclas completas y resto) y si cada
tecla es imprimible (`is_printable_key`). Las mismas entradas pasan por `splitKeys` e `isPrintableKey` de Node, y los
dos JSON tienen que coincidir.

Python 3.9 o más nuevo.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts", "launcher"))

from keyboard import is_printable_key, split_keys  # noqa: E402


def describe(raw_input):
    keys, rest = split_keys(raw_input)
    return {"keys": keys, "rest": rest, "printable": [is_printable_key(key) for key in keys]}


if __name__ == "__main__":
    inputs = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    sys.stdout.buffer.write(json.dumps([describe(raw_input) for raw_input in inputs], ensure_ascii=True).encode("utf-8"))
