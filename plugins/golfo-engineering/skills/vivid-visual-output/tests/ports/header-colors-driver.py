"""Mitad en Python de `header-colors.test.mjs`: los temas de cada paleta sobre los dos fondos."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "launcher"))
from effects import DEFAULT_THEME  # noqa: E402
from header_colors import reported_background, terminal_background  # noqa: E402
from header_palette import PALETTE_NAMES, palette_theme  # noqa: E402

cases = json.load(sys.stdin)


def plain(theme):
    return {name: value for name, value in theme.items() if name != "adapt"}


json.dump({
    "themes": {background: [plain(palette_theme(name, None, DEFAULT_THEME, background)) for name in PALETTE_NAMES]
               for background in ("dark", "light")},
    "adapted": [palette_theme("oceano", None, DEFAULT_THEME, "light")["adapt"](tuple(color)) for color in cases["colors"]],
    "reported": [reported_background(sequence) for sequence in cases["replies"]],
    "terminal": [terminal_background(env) for env in cases["environments"]],
}, sys.stdout)
