"""Las copias de los kits de terminal que tiene un proyecto: cuáles quedaron viejas, cómo ponerlas al día e instalarlas.

Reconoce cada módulo por su huella en `kit-history.json`. Uno viejo se reemplaza. Uno que alguien modificó no se toca, y
mientras haya uno así no se escribe nada. La salida es JSON."""

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from collections import namedtuple
from pathlib import Path

from lint_facts import SKIPPED_DIRECTORIES

HISTORY = json.loads((Path(__file__).resolve().parent / "kit-history.json").read_text(encoding="utf-8"))
PLUGIN = Path(__file__).resolve().parents[2]
VISUAL = "skills/vivid-visual-output/scripts"
PROMPTS = "skills/interactive-cli-design/scripts/prompts"
# Módulo que identifica a cada kit, dónde está su versión actual y en qué plugin. `whole`: los módulos se necesitan entre sí.
Kit = namedtuple("Kit", "name anchor sources plugin whole")
KITS = (
    Kit("prompts", "prompts", {".mjs": f"{PROMPTS}/node", ".py": f"{PROMPTS}/python/cli_prompts"}, "golfo-cli", True),
    Kit("launcher", "pinned-header", {".mjs": f"{VISUAL}/launcher", ".py": f"{VISUAL}/launcher"}, "golfo-engineering", True),
    Kit("terminal", "kit", dict.fromkeys((".mjs", ".py", ".sh", ".ps1"), f"{VISUAL}/terminal"), "golfo-engineering", False),
    Kit("emoji", "catalog", dict.fromkeys((".mjs", ".py", ".sh"), f"{VISUAL}/emoji"), "golfo-engineering", False),
)
RUNTIMES = {"node": ".mjs", "python": ".py"}
DATA = ".json"
DIGEST_LENGTH = 12
FILE_MODE = 0o644

# Una carpeta con módulos de un kit. `modified` son los que no coinciden con ninguna versión publicada y `missing`, los que
# faltan en un kit que se copia entero.
Copy = namedtuple("Copy", "kit directory suffixes current outdated modified missing")


def digest(content):
    """Un checkout con autocrlf da la misma huella que uno con LF."""
    return hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest()[:DIGEST_LENGTH]


def module_names(kit, suffixes):
    """Los módulos del kit para esos lenguajes. Si el kit está en otro plugin, los que conoce la historia."""
    sources = [PLUGIN / kit.sources[suffix] for suffix in suffixes]
    is_here = all(source.is_dir() for source in sources)
    return {name for name in HISTORY[kit.name] if Path(name).suffix in (*suffixes, DATA)
            and (not is_here or any((source / name).is_file() for source in sources))}


def read_copy(kit, directory):
    """La copia que hay en una carpeta, o `None`. El ancla sola no alcanza: un proyecto puede tener su propio `kit.py`."""
    versions = HISTORY[kit.name]
    suffixes = [suffix for suffix in kit.sources if any((directory / name).is_file() for name in {kit.anchor + suffix, kit.anchor.replace("-", "_") + suffix})]
    if not suffixes:
        return None
    current, outdated, modified = [], [], []
    for path in sorted(directory.iterdir()):
        if path.name not in versions or path.suffix not in (*suffixes, DATA) or not path.is_file():
            continue
        value = digest(path.read_bytes())
        group = current if value == versions[path.name][-1] else outdated if value in versions[path.name] else modified
        group.append(path.name)
    missing = sorted(module_names(kit, suffixes) - {*current, *outdated, *modified}) if kit.whole else []
    return Copy(kit, directory, suffixes, current, outdated, modified, missing) if current or outdated else None


def find_copies(directories):
    """Un kit que incluye a otro lo reemplaza: los prompts ya traen los módulos del lanzador."""
    copies = []
    for directory in sorted(set(directories)):
        claimed = set()
        for kit in KITS:
            copy = read_copy(kit, directory)
            if copy and not claimed & {*copy.current, *copy.outdated}:
                copies.append(copy)
                claimed |= {*copy.current, *copy.outdated, *copy.modified}
    return copies


def modules_of(kit, suffixes):
    """Los módulos actuales del kit con su contenido."""
    modules = {}
    for suffix in suffixes:
        source = PLUGIN / kit.sources[suffix]
        if not source.is_dir():
            raise ValueError(f"el kit {kit.name} está en el plugin {kit.plugin}: usá su tools/cli-audit/kit.py")
        for path in source.iterdir():
            versions = HISTORY[kit.name].get(path.name)
            if versions and path.suffix in (suffix, DATA):
                modules[path.name] = path.read_bytes()
    return modules


def replace_file(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        pending = Path(temporary.name)
        temporary.write(content)
    try:
        pending.chmod(FILE_MODE if not path.exists() else path.stat().st_mode & 0o777)
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)


def bring_up_to_date(copy, replaced, is_dry_run):
    """Todo o nada: módulos de dos versiones mezclados no andan."""
    modules = modules_of(copy.kit, copy.suffixes)
    conflicts = [name for name in copy.modified if name not in replaced]
    pending = sorted(name for name in modules if name in (*copy.outdated, *copy.missing) or name in replaced and name in copy.modified)
    # Un enlace apunta a un archivo de otro lugar: no se escribe a través de él.
    conflicts += [name for name in pending if (copy.directory / name).is_symlink()]
    if not conflicts and not is_dry_run:
        for name in pending:
            replace_file(copy.directory / name, modules[name])
    is_written = not conflicts and not is_dry_run
    return {"kit": copy.kit.name, "directory": str(copy.directory), "updated": pending if is_written else [],
            "pending": [] if is_written else pending, "conflicts": conflicts}


def install(kit_name, runtime, destination, is_dry_run):
    kit = next(kit for kit in KITS if kit.name == kit_name)
    modules = modules_of(kit, [RUNTIMES[runtime]])
    conflicts = sorted(name for name, content in modules.items() if (destination / name).is_symlink()
                       or (destination / name).exists() and digest((destination / name).read_bytes()) != digest(content))
    pending = sorted(name for name in modules if not (destination / name).exists())
    if conflicts or is_dry_run:
        return {"kit": kit.name, "directory": str(destination), "updated": [], "pending": pending, "conflicts": conflicts}
    destination.mkdir(parents=True, exist_ok=True)
    for name in pending:
        replace_file(destination / name, modules[name])
    return {"kit": kit.name, "directory": str(destination), "updated": pending, "pending": [], "conflicts": []}


def directories_in(paths):
    """Las carpetas de un proyecto, sin dependencias ni salidas de build."""
    for path in paths:
        if not path.exists():
            raise ValueError(f"no existe {path}")
        if path.is_file():
            yield path.parent
            continue
        for directory, children, _ in os.walk(path):
            children[:] = [child for child in children if child not in SKIPPED_DIRECTORIES]
            yield Path(directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest="action", required=True, metavar="acción")
    check = actions.add_parser("check", help="decir qué copias quedaron viejas o incompletas")
    update = actions.add_parser("update", help="poner al día las copias viejas o incompletas")
    for action in (check, update):
        action.add_argument("paths", nargs="+", type=Path, metavar="ruta", help="carpetas o archivos del proyecto")
    update.add_argument("--replace", action="append", default=[], metavar="MÓDULO", help="pisar este módulo aunque esté modificado; repetible")
    new = actions.add_parser("install", help="copiar un kit en un proyecto")
    new.add_argument("kit", choices=[kit.name for kit in KITS if kit.whole])
    new.add_argument("runtime", choices=RUNTIMES)
    new.add_argument("destination", type=Path, metavar="destino")
    for action in (update, new):
        action.add_argument("--dry-run", action="store_true", help="mostrar los cambios sin escribir")
    options = parser.parse_args()
    try:
        if options.action == "install":
            results = [install(options.kit, options.runtime, options.destination, options.dry_run)]
        else:
            copies = find_copies(directories_in(options.paths))
            if options.action == "check":
                results = [{"kit": copy.kit.name, "directory": str(copy.directory), "current": len(copy.current), "outdated": copy.outdated,
                            "missing": copy.missing, "modified": copy.modified} for copy in copies]
                is_behind = any(copy.outdated or copy.missing for copy in copies)
                print(json.dumps({"ok": not is_behind, "copies": results}, ensure_ascii=False))
                return int(is_behind)
            results = [bring_up_to_date(copy, options.replace, options.dry_run) for copy in copies
                       if copy.outdated or copy.missing or set(copy.modified) & set(options.replace)]
    except (OSError, ValueError) as error:
        print(json.dumps({"ok": False, "error": f"kit {options.action}: {error}"}, ensure_ascii=False))
        return 2
    is_blocked = any(result["conflicts"] for result in results)
    print(json.dumps({"ok": not is_blocked, "copies": results}, ensure_ascii=False))
    return int(is_blocked)


if __name__ == "__main__":
    sys.exit(main())
