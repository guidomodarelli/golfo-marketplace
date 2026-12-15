"""Prepare one test document for Android's file picker before consuming a test user."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "edit-android-demo-recording" / "scripts"))
from android_sdk import find_adb

DEVICE_DIRECTORY = "/sdcard/Download/maestro-demo"
ATTACHMENT_STEM = "adjunto"
ATTACHMENT_PATTERN = ATTACHMENT_STEM + ".*"


def document_digest(source):
    """Validate the file before creating any local or remote copy."""
    if not source.is_file() or not source.stat().st_size:
        raise ValueError("Se necesita un archivo regular con contenido")
    if not re.fullmatch(r"\.[A-Za-z0-9]+", source.suffix):
        raise ValueError("El adjunto necesita una extensión alfanumérica")
    with source.open("rb") as document:
        digest = hashlib.sha256()
        for chunk in iter(lambda: document.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scenario_attachment(directory, source=None):
    """Keep one local document beside the flow, independent of its original path."""
    directory = directory.resolve()
    existing = list(directory.glob(ATTACHMENT_PATTERN))
    if len(existing) > 1 or any(item.is_symlink() for item in existing):
        raise ValueError("El escenario requiere un solo adjunto local sin enlaces")
    replay = source is None
    if replay:
        if not existing:
            raise ValueError("Falta el adjunto del escenario. Indicá el archivo original")
        source = existing[0]
    digest = document_digest(source)
    target = directory / (ATTACHMENT_STEM + source.suffix.lower())
    if existing and (target != existing[0] or (not replay and document_digest(target) != digest)):
        raise ValueError("El escenario ya tiene otro adjunto. Usá otra carpeta")
    directory.mkdir(parents=True, exist_ok=True)
    ignore = directory / ".gitignore"
    rule = "/" + ATTACHMENT_PATTERN
    if ignore.is_symlink() or (ignore.exists() and ignore.read_text().splitlines()[-1:] != [rule]):
        raise ValueError(f"Revisá el .gitignore del escenario y dejá {rule} al final")
    if not ignore.exists():
        with ignore.open("x", encoding="utf-8") as rules:
            rules.write(rule + "\n")
    if not existing:
        with source.open("rb") as document, open(
                target, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)) as output:
            try:
                shutil.copyfileobj(document, output)
                output.flush()
                if document_digest(target) != digest:
                    raise ValueError("La copia local difiere del original")
            except (OSError, ValueError):
                output.close()
                target.unlink()
                raise
    return target


def stage_attachment(source, serial):
    """Reserve an empty folder, never replacing a previous run's document."""
    source = source.resolve(strict=True)
    digest = document_digest(source)
    name = ATTACHMENT_STEM + source.suffix.lower()
    destination = f"{DEVICE_DIRECTORY}/{name}"

    executable = find_adb()
    if not executable:
        raise RuntimeError("Instalá Android Platform-Tools o configurá ADB")

    def adb(*arguments):
        result = subprocess.run([executable, "-s", serial, *arguments], capture_output=True,
                                text=True, timeout=120)
        if result.returncode:
            operation = arguments[1] if arguments[0] == "shell" else arguments[0]
            raise RuntimeError(f"Falló adb {operation} ({result.returncode}). "
                               f"Revisá el dispositivo y {DEVICE_DIRECTORY} antes de reintentar")
        return result.stdout

    adb("shell", "mkdir", DEVICE_DIRECTORY)
    adb("push", str(source), destination)
    if adb("shell", "sha256sum", destination).split()[:1] != [digest]:
        raise RuntimeError(f"No se pudo verificar la copia en {destination}")
    return {"device_path": destination, "selector": name.replace(".", "[.]")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", required=True)
    parser.add_argument("--scenario-dir", required=True, type=Path)
    parser.add_argument("file", type=Path, nargs="?")
    options = parser.parse_args()
    try:
        attachment = scenario_attachment(options.scenario_dir, options.file)
        print(json.dumps(stage_attachment(attachment, options.device)))
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        parser.error(f"No se preparó el adjunto ({type(error).__name__}): "
                     + (str(error) if isinstance(error, (ValueError, RuntimeError))
                        else "revisá la ruta, los permisos y la conexión ADB"))
