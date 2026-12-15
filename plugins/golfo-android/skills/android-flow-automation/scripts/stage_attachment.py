"""Prepare one test document for Android's file picker before consuming a test user."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "edit-android-demo-recording" / "scripts"))
from android_sdk import find_adb

DEVICE_DIRECTORY = "/sdcard/Download/maestro-demo"


def stage_attachment(source, serial):
    """Reserve an empty folder, never replacing a previous run's document."""
    source = source.resolve(strict=True)
    if not source.is_file() or not source.stat().st_size:
        raise ValueError("Se necesita un archivo regular con contenido")
    if not re.fullmatch(r"\.[A-Za-z0-9]+", source.suffix):
        raise ValueError("El adjunto necesita una extensión alfanumérica")
    with source.open("rb") as document:
        digest = hashlib.sha256()
        for chunk in iter(lambda: document.read(1024 * 1024), b""):
            digest.update(chunk)
    name = "adjunto" + source.suffix.lower()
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
    if adb("shell", "sha256sum", destination).split()[:1] != [digest.hexdigest()]:
        raise RuntimeError(f"No se pudo verificar la copia en {destination}")
    return {"device_path": destination, "selector": name.replace(".", "[.]")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", required=True)
    parser.add_argument("file", type=Path)
    options = parser.parse_args()
    try:
        print(json.dumps(stage_attachment(options.file, options.device)))
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        parser.error(f"No se preparó el adjunto ({type(error).__name__}): "
                     + (str(error) if isinstance(error, (ValueError, RuntimeError))
                        else "revisá la ruta, los permisos y la conexión ADB"))
