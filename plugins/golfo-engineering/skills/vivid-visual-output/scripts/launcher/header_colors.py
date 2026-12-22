"""Ajusta los colores del encabezado al fondo de la terminal, para que cualquier paleta se lea con cualquier efecto y
fuente. Funciones puras. Todo cambio va también en `header-colors.mjs`."""

import re
from functools import lru_cache

if __package__:
    from .effects import DEFAULT_THEME, gradient_color, gradient_stops, mix
else:
    from effects import DEFAULT_THEME, gradient_color, gradient_stops, mix

# `fade` es hacia dónde se apaga un color, `ink` hacia dónde se enciende y `reference`, el fondo contra el que se mide: el
# gris de los temas habituales, no el negro o el blanco puros, que darían más contraste del que hay.
BACKGROUNDS = {
    "dark": {"fade": (0, 0, 0), "ink": (255, 255, 255), "reference": (30, 30, 46)},
    "light": {"fade": (255, 255, 255), "ink": (18, 22, 30), "reference": (239, 241, 245)},
}
# WCAG: 4,5 para texto y 3 para letras grandes. Un color apagado por un efecto dura un instante y le alcanza con menos.
TEXT_CONTRAST = 4.5
DIMMED_CONTRAST = 2.5
# Cuánto se apaga la luz en los efectos que respiran.
DIMMED_RATIO = 0.55
_STEPS = 20
# Un destello se nota si se aparta esta distancia, en algún canal, de la mitad del degradado.
_GLOW_DISTANCE = 70
_GLOW_SAMPLES = 9
_LIGHT_ANSI_COLORS = (7, 9, 10, 11, 12, 13, 14, 15)


def terminal_background(env):
    """`light` o `dark`. Manda `VIVID_BACKGROUND`; si no está, vale `COLORFGBG`, que escriben algunas terminales
    (Konsole, rxvt). Sin ninguna, se supone oscuro."""
    requested = env.get("VIVID_BACKGROUND")
    if requested in BACKGROUNDS:
        return requested
    color = re.search(r";([0-9]+)$", env.get("COLORFGBG") or "")
    return "light" if color and int(color.group(1)) in _LIGHT_ANSI_COLORS else "dark"


# OSC 11: la terminal contesta su color de fondo como si fuera una tecla. Las que no lo tienen no contestan.
BACKGROUND_QUERY = "\x1b]11;?\x07"
_BACKGROUND_REPLY = re.compile(r"\x1b\]11;rgba?:([0-9a-fA-F]{1,4})/([0-9a-fA-F]{1,4})/([0-9a-fA-F]{1,4})")


def reported_background(sequence):
    """`light` o `dark` según la respuesta de la terminal, o `None` si la secuencia es otra cosa."""
    reply = _BACKGROUND_REPLY.match(sequence)
    if not reply:
        return None
    color = [int(channel, 16) * 255 / (16 ** len(channel) - 1) for channel in reply.groups()]
    contrasts = {name: contrast_ratio(color, ground["ink"]) for name, ground in BACKGROUNDS.items()}
    return "light" if contrasts["light"] > contrasts["dark"] else "dark"


def _luminance(rgb):
    red, green, blue = (channel / 255 / 12.92 if channel / 255 <= 0.03928 else ((channel / 255 + 0.055) / 1.055) ** 2.4 for channel in rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(first, second):
    """Contraste WCAG entre dos colores, de 1 a 21."""
    lighter, darker = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def legible(rgb, background, minimum=TEXT_CONTRAST):
    """El color más parecido que se lee sobre ese fondo. Primero cambia la luz y conserva el tono; recién después lo mezcla
    con la tinta."""
    ground = BACKGROUNDS[background]
    peak = max(rgb)
    vivid = mix((0, 0, 0), rgb, 255 / peak) if background == "dark" and peak else tuple(rgb)
    for source, target in ((tuple(rgb), vivid), (vivid, ground["ink"])):
        for step in range(_STEPS + 1):
            candidate = mix(source, target, step / _STEPS)
            if contrast_ratio(candidate, ground["reference"]) >= minimum:
                return candidate
    return ground["ink"]


def _glow(gradient, highlight, ground, background):
    """La luz de los efectos. Sobre un degradado casi del mismo color que el destello, pasa a ser una sombra."""
    samples = [gradient_color(gradient, index / (_GLOW_SAMPLES - 1)) for index in range(_GLOW_SAMPLES)]
    close = sum(1 for color in samples if max(abs(channel - highlight[index]) for index, channel in enumerate(color)) < _GLOW_DISTANCE)
    if close * 2 <= _GLOW_SAMPLES:
        return highlight
    return legible(mix(ground["fade"], gradient[0], 0.45), background, DIMMED_CONTRAST)


def readable_theme(theme, background="dark"):
    """El mismo tema con cada color legible sobre el fondo: degradado, luz de los efectos, brasas y textos."""
    theme = {**DEFAULT_THEME, **theme}
    ground = BACKGROUNDS[background]
    gradient = [legible(stop, background) for stop in gradient_stops(theme)]
    highlight = legible(theme["highlight"], background) if background == "dark" else ground["ink"]
    # Una captura trae miles de celdas con unos pocos colores.
    adapt = lru_cache(maxsize=None)(lambda color: legible(color, background, DIMMED_CONTRAST))
    return {
        **theme, "adapt": adapt, "background": background, "fade": ground["fade"], "ink": ground["ink"],
        "gradient": gradient, "key": theme["highlight"], "highlight": highlight, "glow": _glow(gradient, highlight, ground, background),
        "dimmed": [legible(mix(ground["fade"], stop, DIMMED_RATIO), background, DIMMED_CONTRAST) for stop in gradient],
        "accent": legible(theme["accent"], background), "muted": legible(theme["muted"], background),
        "ember": [legible(color, background) for color in theme["ember"]],
    }
