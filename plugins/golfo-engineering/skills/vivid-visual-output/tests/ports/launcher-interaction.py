"""Recorridos de punta a punta en una terminal y un HOME aislados para ambos lenguajes."""

import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "cli-audit"))
from pty_harness import PtyProcess  # noqa: E402


def gallery(process, directory):
    process.expect("siguiente")
    process.send("m", "v")
    process.expect("Todavía no marcaste favoritos")
    process.send("v", "/", "zzzz")
    process.expect("Sin resultados")
    process.send("escape", "f", "v")
    process.expect("solo favoritos")
    # Cambiar solo el alto tiene que provocar otro cuadro con el mismo filtro y foco.
    previous = len(process.visible)
    process.resize(rows=16, columns=100)
    process.expect("❯ ★ chispas", after=previous)
    process.send("v", "/", "brill")
    process.expect("1 resultado")
    process.send("enter")
    process.expect("Una franja clara")
    process.send("e")
    assert process.wait() == 0
    assert "Elegiste brillo" in process.visible
    assert "Tus favoritos" in process.visible
    assert json.loads((directory / "selection.json").read_text()) == {"effect": "brillo"}
    saved = directory / ".cache" / "vivid-visual-output" / "launcher-favorites.json"
    assert json.loads(saved.read_text()) == {"favorites": ["chispas"]}


def demo(process):
    process.expect("¿En qué entorno publico?")
    process.send("down", "\x05")
    process.expect("Efectos")
    process.send("zzzz")
    process.expect("Sin resultados")
    previous = len(process.visible)
    process.resize(rows=32, columns=54)
    process.expect("Sin resultados", after=previous)
    process.send("escape")
    assert "❯ 📦 release" in process.screen()
    assert "Sin resultados" not in process.screen()
    process.send("down", "enter")
    process.expect("Confirmación obligatoria")
    process.send("mal", "enter")
    process.expect("La confirmación no coincide")
    process.send("PROD!", "enter")
    process.expect("¿Publico en prod?")
    assert "PROD!" not in process.raw
    process.send("s")
    assert process.wait() == 0
    assert "[3/3] Publicar en prod" in process.visible
    assert "✔ Listo" in process.visible


def time_picker(process):
    process.expect("[ 2 h ] [ 15 m ]")
    assert "Elegí la hora de inicio y la duración de la pausa." in process.screen()
    process.send("right", "E", "4", "\x05")
    process.expect("Efectos")
    process.send("escape", pause=0.25)
    process.send("\x06", "down")
    process.expect("Fuentes")
    process.send("escape", pause=0.25)
    assert "[ 2 h ] [ 4▏ m ]" in process.screen()
    process.send("\x10", "nord", "enter")
    process.expect("guardado")
    process.send("5", "enter")
    assert "[ 2 h ] [ 45 m ]" in process.screen()
    process.send("enter")
    process.expect("[ 15 m ] [ 30 s ]")
    process.send("down", "right", "e", "60", "enter")
    process.expect("Ingresá segundos de 0 a 59.")
    process.send("backspace", "backspace", "5", "enter", "enter")
    assert process.wait() == 0
    assert "Hora de inicio › 2 h 45 m" in process.visible
    assert "Duración de la pausa › 14 m 5 s" in process.visible


def main(runtime, name, mode):
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        suffix = "mjs" if name.endswith(".mjs") else "py"
        env = {key: value for key, value in os.environ.items()
               if key not in ("NO_COLOR", "FORCE_COLOR", "CI", "AI_AGENT", "CLAUDECODE",
                              "CODEX_SESSION_ID", "CODEX_THREAD_ID", "HERMES_AGENT")}
        env.update(HOME=temporary, VIVID_LAUNCHER_CONFIG_DIR=temporary, TERM="xterm-256color",
                   COLORTERM="truecolor", TOOL_AGENT="0", RELEASE_STATUS_AGENT="0", GALLERY_AGENT="0")
        if mode == "plain":
            env["NO_COLOR"] = "1"
        is_demo = name.endswith("demo." + suffix)
        flags = ["--name", "demo", "--fast"] if is_demo else ["--name", "demo", "--output", str(directory / "selection.json")]
        if mode == "time":
            flags.append("--time")
        if mode.startswith("help"):
            flags = ["--help"]
            if mode == "help-agent":
                env.update(TOOL_AGENT="1", RELEASE_STATUS_AGENT="1", GALLERY_AGENT="1")
            if mode == "help-ci":
                env["CI"] = "1"
        process = PtyProcess([runtime, name, *flags], env=env, rows=40, columns=100)
        try:
            if mode.startswith("help"):
                assert process.wait() == 0
                assert ("--output" if name.endswith("gallery." + suffix) else "--fast") in process.visible
                if mode == "help":
                    assert all(key in process.visible for key in ("Ctrl+E", "Ctrl+P", "Ctrl+F"))
                    assert process.raw.count("\x1b[?1049h") == process.raw.count("\x1b[?1049l") == 1
                    assert process.raw.rfind("\x1b[?25h") > process.raw.rfind("\x1b[?25l") >= 0
                else:
                    assert "\x1b" not in process.raw
                    assert not any(key in process.visible for key in ("Ctrl+E", "Ctrl+P", "Ctrl+F"))
                    assert "Efectos" not in process.visible and "Paletas" not in process.visible
            elif mode == "plain":
                assert process.wait() == (0 if is_demo else 2)
                assert "\x1b" not in process.raw
                assert "terminal interactiva" in process.visible
                assert not (directory / "selection.json").exists()
            else:
                if mode == "time":
                    time_picker(process)
                elif is_demo:
                    demo(process)
                else:
                    gallery(process, directory)
                assert process.raw.rfind("\x1b[?25h") > process.raw.rfind("\x1b[?25l") >= 0
                assert process.raw.rfind("\x1b[?1049l") > process.raw.rfind("\x1b[?1049h") >= 0
        except BaseException:
            print(process.visible[-1700:], file=sys.stderr)
            raise
        finally:
            process.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
