"""Driver de paridad de la versión de Python (tests/emoji-parity.test.mjs). Lee un caso por línea, con los campos
separados por U+001F y un último campo «.» que marca el final, y escribe una línea por caso con el resultado:

  emojiFor␟valor␟categoría␟.          -> ok␟emoji, none o error
  flagForCountryCode␟código␟.         -> ok␟bandera o none
  decorateGroup␟categoría␟1|0␟v1…␟.   -> decorated|plain␟etiqueta1…
  splitLabel␟etiqueta␟.               -> ok␟emoji␟texto o none␟texto
  verifyGroups␟json␟.                 -> findings␟rule␞group␞label␞detail… (␞ = U+001E)
  codePoints␟texto␟.                  -> sus code points en hexadecimal, separados por espacios
  encode␟code point hexadecimal␟.     -> el carácter

Python 3.9 o más nuevo: lo corre la CI con el python3 de cada runner.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts", "emoji"))

import catalog  # noqa: E402
import verify  # noqa: E402

FIELD = "\x1f"
RECORD = "\x1e"


def run_case(fields):
    """El resultado de un caso, como los campos de la línea de salida."""
    command = fields[0]
    if command == "emojiFor":
        try:
            emoji = catalog.emoji_for(fields[1], fields[2] or None)
        except ValueError:
            return ["error"]
        return ["ok", emoji] if emoji else ["none"]
    if command == "flagForCountryCode":
        flag = catalog.flag_for_country_code(fields[1])
        return ["ok", flag] if flag else ["none"]
    if command == "decorateGroup":
        decorated, labels = catalog.decorate_group(fields[3:-1], category=fields[1] or None, color=fields[2] != "0")
        return ["decorated" if decorated else "plain", *labels]
    if command == "splitLabel":
        emoji, text = verify.split_label(fields[1])
        return ["ok", emoji, text] if emoji else ["none", text]
    if command == "verifyGroups":
        findings = verify.verify_groups(verify.parse_groups_input(fields[1]))
        return ["findings", *(RECORD.join(finding[key] for key in ("rule", "group", "label", "detail")) for finding in findings)]
    if command == "codePoints":
        return [" ".join(f"{ord(character):X}" for character in fields[1])]
    if command == "encode":
        return [chr(int(fields[1], 16))]
    return ["unknown"]


def main():
    output = []
    for raw_line in sys.stdin.buffer.read().split(b"\n"):
        if not raw_line:
            continue
        output.append(FIELD.join(run_case(raw_line.decode("utf-8", errors="replace").split(FIELD))) + "\n")
    sys.stdout.buffer.write("".join(output).encode("utf-8"))


if __name__ == "__main__":
    main()
