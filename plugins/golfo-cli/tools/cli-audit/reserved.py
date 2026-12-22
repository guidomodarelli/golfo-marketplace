"""Atajos con un significado fijo. `control-keys.json` tiene los que el kit rechaza; acá se suman los que solo valen para lo suyo."""

import re

# El significado que cada combinación puede anunciar en la leyenda. `None`: ninguno, porque puede no llegar al programa.
MEANINGS = {
    "C": r"cancel|salir|cort|interrump|cop", "Z": r"suspend|segundo plano", "\\": r"termin", "D": r"fin|termin|listo|enviar",
    "U": r"vac|limpi|borr", "W": r"palabra|borr", "R": r"busc", "A": r"volver|atr[aá]s|tod[oa]s?|marc|anterior",
    "S": r"men[uú]|principal|inicio|volver", "Q": None, "B": None, "E": r"efecto", "P": r"palet", "F": r"fuente",
}
REASONS = {"Q": "puede quedar en la terminal si el control de flujo sigue prendido", "B": "es el prefijo de tmux"}
SHORTCUT = re.compile(r"(?<!\S)(?:Ctrl\+|⌃)(?P<key>[A-Z\\])\s+(?P<label>[^\W\d_][^\n]*?)(?=\s{2,}|\s*$)")


def reserved_shortcuts(report, lines, step):
    """Un atajo reservado que anuncia otra acción."""
    for row, line in enumerate(lines):
        for match in SHORTCUT.finditer(line):
            if match["key"] not in MEANINGS:
                continue
            meaning = MEANINGS[match["key"]]
            is_expected = meaning is not None and re.search(meaning, match["label"], re.I) is not None
            report.check("CLI099", is_expected, step, row + 1, f"Ctrl+{match['key']} {match['label'][:30]}")
