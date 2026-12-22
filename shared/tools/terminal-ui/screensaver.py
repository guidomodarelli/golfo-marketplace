"""Motor opcional de Omarchy. Solo intercambia texto por pipes, nunca controla la terminal."""

import re
import shutil
import subprocess
import threading

MAX_BYTES = 12 * 1024 * 1024
TIMEOUT_SECONDS = 0.75
FRAME_INTERVAL_MS = 40
MAX_FRAMES = 300
ENGINE = shutil.which("ttfx")


def screensaver_names():
    """Consulta los efectos del motor local. Sin él se conserva el catálogo propio."""
    if not ENGINE:
        return []
    try:
        result = subprocess.run([ENGINE, "--help"], capture_output=True, timeout=TIMEOUT_SECONDS, check=True)
    except (OSError, subprocess.SubprocessError):
        return []
    return [name for name in re.findall(r"^  ([a-z]+) +", result.stdout.decode("utf-8"), re.M) if name != "help"]


def _capture(arguments, text):
    """Acota tanto los bytes como el tiempo para efectos que usan el reloj de pared."""
    with subprocess.Popen(arguments, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        timer = threading.Timer(TIMEOUT_SECONDS, process.kill)
        timer.start()
        try:
            process.stdin.write(text.encode("utf-8"))
            process.stdin.close()
            data = process.stdout.read(MAX_BYTES)
        finally:
            timer.cancel()
            if process.poll() is None:
                process.kill()
            process.wait()
        return data


# ttfx empieza abajo a la izquierda. Separamos la luz del efecto del color de cada celda.
NEUTRAL = 128
NEUTRAL_HEX = "808080"
TOKEN = re.compile(r"\x1b\[([0-9;]*)m|.")
GRAY = re.compile(r"38;2;(\d+);\1;\1")
# Este efecto deja casi todo el texto a oscuras: con un piso de luz, lo que queda fuera del foco también se lee.
MINIMUM_LIGHT = {"spotlights": 84}
OWN_COLOR = re.compile(r"38;2;(\d+);(\d+);(\d+)")


def _tint(line, palette, fade, ink, adapt, minimum_light=0):
    column = 0

    def paint(token):
        nonlocal column
        codes = token[1]
        if codes is None:
            column += 1
            return token[0]
        match = GRAY.fullmatch(codes)
        own_color = None if match else OWN_COLOR.fullmatch(codes)
        if own_color:
            return f"\x1b[38;2;{';'.join(map(str, adapt(tuple(map(int, own_color.groups())))))}m"
        if not match or column >= len(palette):
            return token[0]
        light = max(minimum_light, int(match[1]))
        channels = [int(0.5 + (off + (channel - off) * light / NEUTRAL if light <= NEUTRAL else
                              channel + (full - channel) * (light - NEUTRAL) / (255 - NEUTRAL)))
                    for channel, off, full in zip(palette[column], fade, ink)]
        return f"\x1b[38;2;{';'.join(map(str, channels))}m"

    return TOKEN.sub(paint, line)


def screensaver_animation(name, text, rows, columns, color_at, *, fade=(0, 0, 0), ink=(255, 255, 255), adapt=tuple):
    """Devuelve una función de tiempo a filas. Solo admite SGR y texto dentro del lienzo. La luz del efecto va de `fade`, el
    fondo, a `ink`. `adapt` ajusta los colores que trae el efecto (el fuego, los rayos)."""
    arguments = [ENGINE, "--frame-rate", "0", "--seed", "1", "--ignore-terminal-dimensions", "--no-eol", "--no-restore-cursor",
                 "--canvas-width", str(columns), "--canvas-height", str(rows), "--anchor-text", "c", name]
    # La dirección del color es independiente del movimiento del efecto.
    gradient_option = "--text-gradient" if name == "synthgrid" else "--final-gradient"
    arguments.extend([f"{gradient_option}-stops", NEUTRAL_HEX, NEUTRAL_HEX])
    palette = [[color_at((column / max(1, columns - 1) + row / max(1, rows - 1)) / 2)
                for column in range(columns)] for row in range(rows)]
    try:
        data = _capture(arguments, text)
    except OSError:
        return None
    marker = f"\x1b8\x1b7\x1b[{rows}A".encode()
    offsets = [match.start() for match in re.finditer(re.escape(marker), data)]
    if len(data) < MAX_BYTES:
        offsets.append(len(data))
    if len(offsets) < 2:
        return None
    count = min(MAX_FRAMES, len(offsets) - 1)

    def frame(time):
        index = int(time // FRAME_INTERVAL_MS % count) * (len(offsets) - 1) // count
        lines = data[offsets[index] + len(marker):offsets[index + 1]].decode("utf-8", errors="replace").split("\n")
        if len(lines) != rows:
            return None
        for line in lines:
            plain = re.sub(r"\x1b\[[0-9;]*m", "", line)
            if re.search(r"[\x00-\x1f\x7f-\x9f]", plain) or len(plain) > columns:
                return None
        return [_tint(line, palette[row], fade, ink, adapt, MINIMUM_LIGHT.get(name, 0)) for row, line in enumerate(lines)]

    return frame
