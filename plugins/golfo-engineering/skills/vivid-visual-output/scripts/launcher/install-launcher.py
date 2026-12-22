"""Copia componentes del lanzador sin sobrescribir cambios locales. Imprime un informe JSON para agentes."""

import argparse
import json
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
MODULES = {
    "node": ("effects.mjs", "header-canvas.mjs", "header-motion.mjs", "header-palette.mjs", "header-colors.mjs", "picker.mjs", "launcher-ui.mjs", "live-session.mjs",
             "terminal-ui.mjs", "terminal-controls.mjs", "terminal-time.mjs", "terminal-env.mjs", "terminal-page.mjs", "terminal-reports.mjs", "terminal-text.mjs",
             "screensaver.mjs", "terminal-keyboard.mjs", "keyboard.mjs", "pinned-header.mjs"),
    "python": ("effects.py", "header_canvas.py", "header_motion.py", "header_palette.py", "header_colors.py", "picker.py", "launcher_ui.py", "live_session.py",
               "terminal_ui.py", "terminal_controls.py", "terminal_time.py", "terminal_env.py", "terminal_page.py", "terminal_reports.py", "terminal_text.py",
               "screensaver.py", "terminal_keyboard.py", "keyboard.py", "pinned_header.py", "console.py"),
}
SHARED = ("omarchy.json", "header-motion.json", "palettes.json", "display-font.json", "header-controls.json", "time-units.json")


def install(runtime: str, destination: Path, dry_run: bool) -> int:
    """Comprueba el conjunto completo antes de crear el primer archivo."""
    files = {name: (SOURCE / name).read_bytes() for name in (*MODULES[runtime], *SHARED)}
    missing, conflicts = [], []
    for name, content in files.items():
        target = destination / name
        if target.is_symlink():
            conflicts.append(name)
        elif not target.exists():
            missing.append(name)
        elif not target.is_file() or target.read_bytes() != content:
            conflicts.append(name)
    if not dry_run and not conflicts and missing:
        destination.mkdir(parents=True, exist_ok=True)
        for name in missing:
            with (destination / name).open("xb") as output:
                output.write(files[name])
    print(json.dumps({"runtime": runtime, "destination": str(destination), "dryRun": dry_run,
                      "created": [] if dry_run or conflicts else missing, "missing": missing if dry_run or conflicts else [],
                      "conflicts": conflicts}, ensure_ascii=False))
    return int(bool(conflicts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", choices=MODULES)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="mostrar los archivos faltantes sin escribir")
    options = parser.parse_args()
    try:
        sys.exit(install(options.runtime, options.destination, options.dry_run))
    except OSError as error:
        print(json.dumps({"error": f"No pude instalar el lanzador en {options.destination}: {error}"}), file=sys.stderr)
        sys.exit(1)
