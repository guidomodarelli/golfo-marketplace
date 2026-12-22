"""Efectos del lanzador: el wordmark en medios bloques, sus tamaños y las animaciones de la galería.

Versión de Python de `effects.mjs`, con paridad exacta: con el mismo `random` (por ejemplo, `seeded_random(semilla)`
y `createSeededRandom(semilla)` en Node) cada cuadro sale byte por byte igual. Lo verifica
`tests/launcher-parity.test.mjs`. Lo usan `gallery.py` (para elegir) y `pinned_header.py` (para el encabezado fijo).
También lo usa la sesión de prompts. Python sin dependencias obligatorias.

La galería ofrece también los efectos de ttfx cuando está instalado.
"""

if __package__:
    from .header_motion import MOTIONS, light_pattern
    from .screensaver import screensaver_animation, screensaver_names
else:
    from header_motion import MOTIONS, light_pattern
    from screensaver import screensaver_animation, screensaver_names

import math
import random as random_module
import re
from dataclasses import dataclass
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

ESCAPE = "\x1b["
RESET = f"{ESCAPE}0m"
# Un cuadro cada 40 ms: fluido sin cargar la terminal.
FRAME_MS = 40
# El encabezado usa el ancho de la terminal hasta este tope.
MAXIMUM_HEADER_COLUMNS = 120
# Debajo de este ancho el wordmark queda en 2 filas (tamaño 1).
MINIMUM_COLUMNS_FOR_LARGE = 80
LARGEST_SIZE = 3
FALLBACK_COLUMNS = 80

Rgb = Tuple[int, int, int]
Random = Callable[[], float]

# El degradé del wordmark por defecto: un arcoíris, de rojo a violeta, en diagonal.
RAINBOW_GRADIENT: Tuple[Rgb, ...] = (
    (255, 95, 95), (255, 165, 70), (250, 220, 90), (110, 215, 120), (80, 200, 230), (110, 140, 255), (190, 120, 255),
)

# Tema por defecto. El degradé del wordmark es `gradient`, una lista de 2 o más colores (r, g, b) que se recorre en
# diagonal (por defecto, el arcoíris); `gradientFrom` y `gradientTo` siguen valiendo para un degradé de dos colores.
# Cada proyecto pasa sus colores (paso «Fijar el carácter» de la skill) con `create_theme`, que completa el resto.
DEFAULT_THEME: Mapping[str, object] = {
    "gradient": RAINBOW_GRADIENT,
    "gradientFrom": RAINBOW_GRADIENT[0],
    "gradientTo": RAINBOW_GRADIENT[-1],
    "highlight": (236, 246, 255),
    "accent": (94, 196, 182),
    "muted": (138, 147, 166),
    "ember": ((255, 196, 120), (255, 140, 90), (240, 90, 80)),
}


def create_theme(overrides: Optional[Mapping[str, object]] = None) -> Dict[str, object]:
    """Tema del proyecto: los colores que pasa, completados con los del tema por defecto. Con `gradientFrom` o
    `gradientTo` y sin `gradient`, el degradé es de esos dos colores, no el arcoíris."""
    overrides = overrides or {}
    theme = {**DEFAULT_THEME, **overrides}
    if not overrides.get("gradient") and (overrides.get("gradientFrom") or overrides.get("gradientTo")):
        theme["gradient"] = (theme["gradientFrom"], theme["gradientTo"])
    return theme


def gradient_stops(theme: Mapping[str, object]) -> Sequence[Sequence[int]]:
    """Los colores del degradé de un tema: `gradient`, o si no `gradientFrom` y `gradientTo`."""
    stops = theme.get("gradient")
    return stops if stops else (theme["gradientFrom"], theme["gradientTo"])  # type: ignore[return-value]


# Fuente de bloques de 2 filas, la misma de los kits de terminal.md. Cada celda son 2 píxeles de alto.
WORDMARK_FONT: Mapping[str, Tuple[str, str]] = {
    "a": ("▄▀█", "█▀█"), "b": ("█▄▄", "█▄█"), "c": ("█▀▀", "█▄▄"), "d": ("█▀▄", "█▄▀"), "e": ("█▀▀", "██▄"),
    "f": ("█▀▀", "█▀ "), "g": ("█▀▀", "█▄█"), "h": ("█ █", "█▀█"), "i": ("█", "█"), "j": ("  █", "█▄█"),
    "k": ("█▄▀", "█ █"), "l": ("█  ", "█▄▄"), "m": ("█▀▄▀█", "█ ▀ █"), "n": ("█▄ █", "█ ▀█"), "o": ("█▀█", "█▄█"),
    "p": ("█▀█", "█▀▀"), "q": ("█▀█", "▀▀█"), "r": ("█▀█", "█▀▄"), "s": ("█▀", "▄█"), "t": ("▀█▀", " █ "),
    "u": ("█ █", "█▄█"), "v": ("█ █", "▀▄▀"), "w": ("█ █ █", "▀▄▀▄▀"), "x": ("▀▄▀", "█ █"), "y": ("█▄█", " █ "),
    "z": ("▀█", "█▄"), "0": ("█▀█", "█▄█"), "1": ("▄█", " █"), "2": ("▀█", "█▄"), "3": ("▀▀█", "▄██"),
    "4": ("█ █", "▀▀█"), "5": ("█▀", "▄█"), "6": ("█▄▄", "█▄█"), "7": ("▀▀█", "  █"), "8": ("███", "█▄█"),
    "9": ("█▀█", "▀▀█"), "-": ("▄▄", "  "), "_": ("  ", "▄▄"), ".": (" ", "▄"), " ": ("  ", "  "),
}


def _lower(text: str) -> str:
    """Minúsculas como `toLowerCase` de JavaScript para la fuente (que solo tiene ASCII)."""
    return text.lower()


def can_draw_wordmark(name: str) -> bool:
    """True si el nombre se puede dibujar con la fuente (letras, dígitos, `-`, `_`, `.` y espacios)."""
    return len(name) > 0 and all(character in WORDMARK_FONT for character in _lower(name))


def wordmark_bitmap(name: str, size: int) -> List[List[bool]]:
    """Mapa de píxeles del nombre (True = lleno), escalado `size` veces en los dos ejes."""
    glyphs = [WORDMARK_FONT.get(character, WORDMARK_FONT[" "]) for character in _lower(name)]
    rows = [" ".join(glyph[row] for glyph in glyphs) for row in (0, 1)]
    base: List[List[bool]] = []
    for row in rows:
        base.append([cell in ("▀", "█") for cell in row])
        base.append([cell in ("▄", "█") for cell in row])
    scaled: List[List[bool]] = []
    for pixel_row in base:
        wide = [pixel for pixel in pixel_row for _ in range(size)]
        scaled.extend(wide for _ in range(size))
    return scaled


def js_round(value: float) -> int:
    """`Math.round` de JavaScript: la mitad sube siempre (el `round` de Python redondea al par)."""
    return math.floor(value + 0.5)


def _clamp(value: float) -> int:
    return max(0, min(255, js_round(value)))


def mix(source: Sequence[float], target: Sequence[float], ratio: float) -> Rgb:
    """Mezcla dos colores: 0 da `source` y 1 da `target`."""
    return tuple(_clamp(channel + (target[index] - channel) * ratio) for index, channel in enumerate(source))  # type: ignore[return-value]


def _fade(theme: Mapping[str, object], rgb: Sequence[float], light: float) -> Rgb:
    """Apaga un color hacia el fondo de la terminal: 0 es el fondo y 1, el color entero."""
    return mix(theme.get("fade", (0, 0, 0)), rgb, light)  # type: ignore[arg-type]


def _glow(theme: Mapping[str, object]) -> Sequence[int]:
    """La luz de los efectos. `readable_theme` elige una que se note sobre el degradado."""
    return theme.get("glow", theme["highlight"])  # type: ignore[return-value]


def foreground(rgb: Sequence[int]) -> str:
    return f"{ESCAPE}38;2;{';'.join(str(channel) for channel in rgb)}m"


def _background(rgb: Sequence[int]) -> str:
    return f"{ESCAPE}48;2;{';'.join(str(channel) for channel in rgb)}m"


@dataclass(frozen=True)
class Canvas:
    """Lienzo: el wordmark con un margen alrededor para las partículas. `cell_rows` y `cell_columns` son lo que
    ocupa en la terminal."""

    bitmap: Tuple[Tuple[bool, ...], ...]
    margin_rows: int
    margin_columns: int
    size: int = 1
    glyphs: Tuple[str, ...] = ()

    @property
    def pixel_height(self) -> int:
        return len(self.bitmap)

    @property
    def pixel_width(self) -> int:
        return len(self.bitmap[0])

    @property
    def cell_rows(self) -> int:
        return self.pixel_height // 2 + self.margin_rows * 2

    @property
    def cell_columns(self) -> int:
        return self.pixel_width + self.margin_columns * 2

    def lit(self, x: int, y: int) -> bool:
        return 0 <= y < self.pixel_height and 0 <= x < self.pixel_width and self.bitmap[y][x]


def create_canvas(bitmap: Sequence[Sequence[bool]], margin_rows: int, margin_columns: int, size: int = 1) -> Canvas:
    return Canvas(tuple(tuple(row) for row in bitmap), margin_rows, margin_columns, size)


PixelColor = Callable[[int, int], Optional[Rgb]]
Particle = Optional[Tuple[str, Rgb]]


def render_frame(canvas: Canvas, pixel_color: PixelColor, particle_at: Callable[[int, int], Particle] = lambda column, row: None) -> List[str]:
    """Pinta un cuadro: `pixel_color(x, y)` da el color de un píxel lleno (o None para apagarlo) y
    `particle_at(columna, fila)` la partícula de una celda vacía (`(glifo, rgb)` o None). Una línea por fila."""
    lines = []
    for row in range(canvas.cell_rows):
        cells = []
        for column in range(canvas.cell_columns):
            x = column - canvas.margin_columns
            top_y = (row - canvas.margin_rows) * 2
            top = pixel_color(x, top_y) if canvas.lit(x, top_y) else None
            bottom = pixel_color(x, top_y + 1) if canvas.lit(x, top_y + 1) else None
            if canvas.glyphs and (top or bottom):
                glyph = canvas.glyphs[row - canvas.margin_rows][x]
                cells.append(f"{foreground(mix(top, bottom, 0.5) if top and bottom else top or bottom)}{glyph}{RESET}")
            elif top and bottom:
                cells.append(f"{foreground(top)}█{RESET}" if tuple(top) == tuple(bottom) else f"{foreground(top)}{_background(bottom)}▀{RESET}")
            elif top:
                cells.append(f"{foreground(top)}▀{RESET}")
            elif bottom:
                cells.append(f"{foreground(bottom)}▄{RESET}")
            else:
                particle = particle_at(column, row)
                cells.append(f"{foreground(particle[1])}{particle[0]}{RESET}" if particle else " ")
        lines.append("".join(cells))
    return lines


def gradient_color(stops: Sequence[Sequence[int]], ratio: float) -> Rgb:
    """El color en `ratio` (de 0 a 1) de un degradé de varios colores, repartidos en tramos iguales."""
    segment = max(0, min(1, ratio)) * (len(stops) - 1)
    index = min(math.floor(segment), len(stops) - 2)
    return mix(stops[index], stops[index + 1], segment - index)


def _gradient_at(canvas: Canvas, stops: Sequence[Sequence[int]], x: int, y: int) -> Rgb:
    return gradient_color(stops, (x / max(1, canvas.pixel_width - 1) + y / max(1, canvas.pixel_height - 1)) / 2)


class Animation:
    """`frame(milisegundos)` devuelve las líneas del cuadro en ese momento."""

    def __init__(self, frame: Callable[[float], List[str]]):
        self.frame = frame


# ── Efectos ──────────────────────────────────────────────────────────────────────────────────────────────────────
# Cada efecto declara su margen (filas, columnas) y `create(canvas, theme, random)` devuelve una `Animation`.
# `quieto` es el degradé sin animación: el estado final de todos, y lo que se dibuja sin animación posible.


def _create_still(canvas: Canvas, theme, random: Random) -> Animation:
    return Animation(lambda time=0: render_frame(canvas, lambda x, y: _gradient_at(canvas, gradient_stops(theme), x, y)))


def _create_sparks(canvas: Canvas, theme, random: Random) -> Animation:
    sparks: Dict[Tuple[int, int], float] = {}
    state = {"stars": []}

    def frame(time: float) -> List[str]:
        if random() < 0.9:
            x = math.floor(random() * canvas.pixel_width)
            y = math.floor(random() * canvas.pixel_height)
            if canvas.lit(x, y):
                sparks[(x, y)] = time
        if random() < 0.35:
            column = math.floor(random() * canvas.cell_columns)
            row = math.floor(random() * canvas.cell_rows)
            state["stars"].append({"column": column, "row": row, "born": time})
        state["stars"] = [star for star in state["stars"] if time - star["born"] < 700]
        star_age = {(star["column"], star["row"]): (time - star["born"]) / 700 for star in state["stars"]}

        def pixel(x: int, y: int) -> Rgb:
            spark_time = sparks.get((x, y))
            glow = 0 if spark_time is None else max(0, 1 - (time - spark_time) / 450)
            if glow == 0:
                sparks.pop((x, y), None)
            return mix(_gradient_at(canvas, gradient_stops(theme), x, y), _glow(theme), glow)

        def particle(column: int, row: int) -> Particle:
            age = star_age.get((column, row))
            if age is None:
                return None
            glyph = "·" if age < 0.25 else "✦" if age < 0.5 else "✧" if age < 0.75 else "·"
            return glyph, mix(_glow(theme), gradient_stops(theme)[-1], age)

        return render_frame(canvas, pixel, particle)

    return Animation(frame)


def _create_embers(canvas: Canvas, theme, random: Random) -> Animation:
    state = {"embers": []}

    def frame(time: float) -> List[str]:
        for _ in range(2):
            if random() < 0.7:
                column = random() * canvas.cell_columns
                speed = 0.08 + random() * 0.12
                drift = (random() - 0.5) * 0.12
                state["embers"].append({"column": column, "row": canvas.cell_rows - 0.01, "speed": speed, "drift": drift, "born": time})
        for ember in state["embers"]:
            ember["row"] -= ember["speed"]
            ember["column"] += ember["drift"]
        state["embers"] = [ember for ember in state["embers"] if ember["row"] >= 0 and time - ember["born"] < 2600]
        ember_at = {(js_round(ember["column"]), math.floor(ember["row"])): ember for ember in state["embers"]}
        flicker = (math.sin(time / 90) + 1) / 2

        def particle(column: int, row: int) -> Particle:
            ember = ember_at.get((column, row))
            if not ember:
                return None
            life = 1 - ember["row"] / canvas.cell_rows
            glyph = "•" if life < 0.3 else "∙" if life < 0.7 else "·"
            rgb = theme["ember"][0] if life < 0.4 else theme["ember"][1] if life < 0.75 else theme["ember"][2]
            return glyph, _fade(theme, rgb, 1 - life * 0.6)

        return render_frame(
            canvas,
            lambda x, y: mix(_gradient_at(canvas, gradient_stops(theme), x, y), theme["ember"][0], (y / canvas.pixel_height) * 0.25 * flicker),
            particle,
        )

    return Animation(frame)


def _create_stars(canvas: Canvas, theme, random: Random) -> Animation:
    stars = []
    for _ in range(js_round(canvas.cell_columns * canvas.cell_rows * 0.06)):
        column = random() * canvas.cell_columns
        row = math.floor(random() * canvas.cell_rows)
        depth = 0.3 + random() * 0.7
        stars.append({"column": column, "row": row, "depth": depth})

    def frame(time: float = 0) -> List[str]:
        for star in stars:
            star["column"] -= star["depth"] * 0.9
            if star["column"] < 0:
                star["column"] += canvas.cell_columns
                star["row"] = math.floor(random() * canvas.cell_rows)
        star_at = {(math.floor(star["column"]), star["row"]): star for star in stars}

        def particle(column: int, row: int) -> Particle:
            star = star_at.get((column, row))
            if not star:
                return None
            glyph = "✦" if star["depth"] > 0.75 else "•" if star["depth"] > 0.5 else "·"
            return glyph, _fade(theme, _glow(theme), 0.35 + star["depth"] * 0.6)

        return render_frame(canvas, lambda x, y: _gradient_at(canvas, gradient_stops(theme), x, y), particle)

    return Animation(frame)


def _create_appearance(canvas: Canvas, theme, random: Random) -> Animation:
    delays = [x * 14 + random() * 120 for x in range(canvas.pixel_width)]
    cycle_ms = len(delays) * 14 + 2600  # cae, brilla y vuelve a caer

    def frame(elapsed: float) -> List[str]:
        def pixel(x: int, y: int) -> Optional[Rgb]:
            time = math.fmod(elapsed, cycle_ms)
            progress = (time - delays[x]) / 260
            if progress < 0:
                return None
            if y > progress * canvas.pixel_height * 1.3:
                return None
            fresh = max(0, 1 - (time - delays[x] - 260) / 500)
            return mix(_gradient_at(canvas, gradient_stops(theme), x, y), _glow(theme), min(1, fresh))

        return render_frame(canvas, pixel)

    return Animation(frame)


def _create_scanner(canvas: Canvas, theme, random: Random) -> Animation:
    def frame(time: float) -> List[str]:
        position = math.fmod(time / 18, canvas.pixel_width + 20) - 10

        def pixel(x: int, y: int) -> Optional[Rgb]:
            distance = abs(x - position)
            if distance < 1:
                return tuple(_glow(theme))  # type: ignore[return-value]
            if distance < 4 and random() < 0.25:
                return None
            trail = max(0, 1 - (position - x) / 14) if x < position else 0
            return mix(_gradient_at(canvas, gradient_stops(theme), x, y), theme["accent"], trail * 0.6)

        return render_frame(canvas, pixel)

    return Animation(frame)


def _create_wave(canvas: Canvas, theme, random: Random) -> Animation:
    def frame(time: float) -> List[str]:
        def pixel(x: int, y: int) -> Rgb:
            crest = ((math.sin(x / 5 - time / 180) + 1) / 2) * canvas.pixel_height
            closeness = max(0, 1 - abs(y - crest) / (canvas.pixel_height * 0.45))
            return mix(_gradient_at(canvas, gradient_stops(theme), x, y), _glow(theme), closeness * 0.8)

        return render_frame(canvas, pixel)

    return Animation(frame)


def _create_shimmer(canvas: Canvas, theme, random: Random) -> Animation:
    span = canvas.pixel_width + canvas.pixel_height
    band = 7 * max(1, canvas.pixel_height / 4)
    cycle = (span + band * 2) * 1.6

    def frame(time: float) -> List[str]:
        center = math.fmod((time / FRAME_MS) * 2 * (canvas.pixel_height / 4), cycle) - band

        def pixel(x: int, y: int) -> Rgb:
            closeness = max(0, 1 - abs(x + y - center) / band)
            return mix(_gradient_at(canvas, gradient_stops(theme), x, y), _glow(theme), closeness ** 2)

        return render_frame(canvas, pixel)

    return Animation(frame)


@dataclass(frozen=True)
class Effect:
    description: str
    create: Callable[[Canvas, Mapping[str, object], Random], Animation]
    margin: Tuple[int, int] = (0, 0)


NATIVE_NAMES = screensaver_names()


def _native_effect(name: str) -> Effect:
    """El motor recibe la máscara del nombre sin márgenes ni ANSI."""
    def create(canvas, theme, random):
        still = _create_still(canvas, theme, random).frame(0)
        rows = still[canvas.margin_rows:canvas.margin_rows + canvas.pixel_height // 2]
        text = "\n".join(strip_vt_control_characters(row)[canvas.margin_columns:canvas.margin_columns + canvas.pixel_width] for row in rows)
        native = screensaver_animation(name, text, canvas.cell_rows, canvas.cell_columns, lambda ratio: gradient_color(gradient_stops(theme), ratio),
                                       fade=theme.get("fade", (0, 0, 0)), ink=theme.get("ink", (255, 255, 255)), adapt=theme.get("adapt", tuple))
        return Animation(lambda time: (native(time) if native else None) or still)

    return Effect("Salvapantallas de Omarchy", create, (2, 4))


def _motion_effect(motion):
    """Precalcula el color base y comparte el reloj del lanzador con el resto de efectos."""
    def create(canvas, theme, random):
        sample = light_pattern(motion, canvas.pixel_width, canvas.pixel_height)
        def colors(stops):
            return [[_gradient_at(canvas, stops, x, y) for x in range(canvas.pixel_width)] for y in range(canvas.pixel_height)]

        base = colors(gradient_stops(theme))
        dimmed = colors(theme.get("dimmed") or [_fade(theme, stop, 0.55) for stop in gradient_stops(theme)])

        def frame(time):
            intensity = sample(time)

            def paint(x, y):
                light = intensity(x, y)
                color = base[y][x]
                if motion["mode"] == "breathe":
                    return mix(dimmed[y][x], color, light)
                if motion["mode"] == "flow":
                    return mix(color, gradient_color(gradient_stops(theme), light), 0.72)
                return mix(color, _glow(theme), light * 0.85)

            return render_frame(canvas, paint)
        return Animation(frame)
    return Effect(motion["description"], create)


EFFECTS: Mapping[str, Effect] = {
    **{name: _motion_effect(motion) for name, motion in MOTIONS.items()},
    **{name: _native_effect(name) for name in NATIVE_NAMES},
    "quieto": Effect("Sin animación: solo el degradé", _create_still),
    "chispas": Effect("Destellos sueltos sobre las letras y estrellitas alrededor", _create_sparks, (1, 3)),
    "brasas": Effect("Brasas que suben desde abajo y se apagan", _create_embers, (2, 3)),
    "estrellas": Effect("Un campo de estrellas pasa por detrás", _create_stars, (1, 4)),
    "aparicion": Effect("Las letras caen columna por columna y después brillan", _create_appearance),
    "escaner": Effect("Una línea de escaneo recorre las letras con interferencia", _create_scanner),
    "ola": Effect("Una ola de luz sube y baja por las letras", _create_wave),
    "brillo": Effect("Una franja clara cruza en diagonal (el de los kits)", _create_shimmer),
}

# Los efectos que se ofrecen, en el orden de la galería y de Ctrl+E.
LAUNCHER_EFFECTS: Tuple[str, ...] = ("chispas", "brasas", "estrellas", "aparicion", "escaner", "ola", "brillo", *MOTIONS, *NATIVE_NAMES)

# El margen más grande entre los efectos ofrecidos, en filas y en columnas: con él, todos ocupan el mismo lienzo y
# cambiar de efecto no mueve el wordmark ni de alto ni de costado.
UNIFORM_MARGIN_ROWS = max(EFFECTS[effect_name].margin[0] for effect_name in LAUNCHER_EFFECTS)
UNIFORM_MARGIN_COLUMNS = max(EFFECTS[effect_name].margin[1] for effect_name in LAUNCHER_EFFECTS)


def header_width(terminal_columns: Optional[int]) -> int:
    """Ancho del encabezado: el de la terminal (80 si no se sabe), con tope en MAXIMUM_HEADER_COLUMNS."""
    return min(terminal_columns or FALLBACK_COLUMNS, MAXIMUM_HEADER_COLUMNS)


def fitting_canvas(name: str, effect_name: str, terminal_columns: Optional[int] = None, requested_size: int = LARGEST_SIZE,
                   uniform_rows: bool = False, compact: bool = False, uniform_size: Optional[bool] = None) -> Optional[Canvas]:
    """El lienzo más grande (hasta `requested_size`) que entra en el ancho del encabezado. Debajo de 80 columnas queda
    en tamaño 1 (2 filas). Con `uniform_size`, todos los efectos usan el mismo lienzo (mismo alto y mismo ancho, con el
    wordmark en el mismo lugar): para el encabezado fijo con F2 y para la galería. `uniform_rows` es su nombre anterior.
    Con `compact`, sin filas de margen de partículas: para el lanzador de arranque, que queda en 2 filas.
    Devuelve None si ni el tamaño 1 entra: ahí va la línea de texto del lanzador."""
    width = header_width(terminal_columns)
    uniform = uniform_rows if uniform_size is None else uniform_size
    effect_margin_rows, own_margin_columns = EFFECTS[effect_name].margin
    margin_rows = 0 if compact else UNIFORM_MARGIN_ROWS if uniform else effect_margin_rows
    effect_margin_columns = UNIFORM_MARGIN_COLUMNS if uniform else own_margin_columns
    largest_allowed = 1 if width < MINIMUM_COLUMNS_FOR_LARGE else min(requested_size, LARGEST_SIZE)
    for size in range(largest_allowed, 0, -1):
        for margin_columns in (effect_margin_columns, 0):
            canvas = create_canvas(wordmark_bitmap(name, size), margin_rows, margin_columns, size)
            if canvas.cell_columns <= width:
                return canvas
    return None


def create_animation(effect_name: str, canvas: Canvas, theme: Optional[Mapping[str, object]] = None,
                     random: Optional[Random] = None) -> Animation:
    """La animación de un efecto sobre un lienzo, con el tema del proyecto. `random` reemplaza a `random.random`:
    con `seeded_random` los cuadros se repiten, y así los compara el test de paridad con la versión de Node."""
    effect = EFFECTS.get(effect_name)
    if effect is None:
        raise ValueError(f"launcher/effects:create_animation: efecto desconocido «{effect_name}». Efectos: {', '.join(LAUNCHER_EFFECTS)}.")
    return effect.create(canvas, theme if theme is not None else DEFAULT_THEME, random or random_module.random)


_UINT32 = 0xFFFFFFFF


def _imul(left: int, right: int) -> int:
    """`Math.imul` sin signo: el producto de 32 bits."""
    return (left * right) & _UINT32


def seeded_random(seed: int) -> Random:
    """Números pseudoaleatorios en [0, 1) a partir de una semilla (mulberry32): la misma serie que
    `createSeededRandom` de Node."""
    state = [seed & _UINT32]

    def next_value() -> float:
        state[0] = (state[0] + 0x6D2B79F5) & _UINT32
        current = state[0]
        mixed = _imul(current ^ (current >> 15), 1 | current)
        mixed = ((mixed + _imul(mixed ^ (mixed >> 7), 61 | mixed)) & _UINT32) ^ mixed
        return ((mixed ^ (mixed >> 14)) & _UINT32) / 4294967296

    return next_value


# Escapes de terminal, como `stripVTControlCharacters` de Node: CSI (`ESC [`, o el byte 0x9B), OSC terminado en BEL
# o en ST, y los de un carácter (`ESC 7`, `ESC 8`, `ESC (B`...).
_VT_CONTROL = re.compile(
    r"[\x1b\x9b][\[\]()#;?]*(?:(?:(?:(?:;[-a-zA-Z\d/#&.:=?%@~_]+)*|[a-zA-Z\d]+(?:;[-a-zA-Z\d/#&.:=?%@~_]*)*)?"
    r"(?:\x07|\x1b\\|\x9c))|(?:(?:\d{1,4}(?:;\d{0,4})*)?[\dA-PR-TZcf-nq-uy=><~]))"
)


def strip_vt_control_characters(text: str) -> str:
    return _VT_CONTROL.sub("", text)


def visible_width(text: str) -> int:
    """Columnas que ocupa un texto en la terminal, sin contar los escapes de color ni de cursor (un code point =
    una columna, como `visibleWidth` de Node)."""
    return len(strip_vt_control_characters(text))


def physical_rows(lines: Sequence[str], columns: Optional[int]) -> int:
    """Filas físicas que ocupan unas líneas en una terminal de `columns` columnas: una línea más ancha se parte en
    varias. Quien redibuja una pregunta en su lugar sube esta cantidad de filas, no la cantidad de líneas."""
    width = max(1, columns or FALLBACK_COLUMNS)
    return sum(max(1, math.ceil(visible_width(line) / width)) for line in lines)
