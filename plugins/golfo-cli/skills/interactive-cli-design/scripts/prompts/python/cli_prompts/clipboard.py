"""Copia texto al portapapeles del sistema o, por SSH y si no hay una herramienta, al de la terminal (OSC 52).
Todo cambio va también en `node/clipboard.mjs`."""

import base64
import os
import subprocess
import sys

TIMEOUT_SECONDS = 2


def clipboard_commands(platform, env):
    """Programas que copian lo que reciben por stdin, en el orden en que conviene probarlos."""
    if env.get("SSH_CONNECTION") or env.get("SSH_TTY"):
        return []
    if platform == "win32":
        return [["clip.exe"]]
    if platform == "darwin":
        return [["pbcopy"]]
    commands = [["wl-copy"]] if env.get("WAYLAND_DISPLAY") else []
    if env.get("DISPLAY"):
        commands += [["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]]
    return commands + ([["clip.exe"]] if env.get("WSL_DISTRO_NAME") else [])


def copy_text(text, write, *, platform=sys.platform, env=None):
    """Devuelve `system` o `terminal`. Con `terminal` no hay forma de saber si el emulador lo aceptó."""
    for command in clipboard_commands(platform, os.environ if env is None else env):
        # clip.exe solo respeta los acentos en UTF-16 con BOM.
        payload = ("\ufeff" + text).encode("utf-16-le") if command[0] == "clip.exe" else text.encode("utf-8")
        try:
            result = subprocess.run(command, input=payload, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    timeout=TIMEOUT_SECONDS, check=False)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            return "system"
    write("\x1b]52;c;" + base64.b64encode(text.encode("utf-8")).decode("ascii") + "\x07")
    return "terminal"
