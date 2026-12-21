"""Lo que Node trae de fábrica y Python no, para que `gallery.py` y `demo.py` se comporten como sus versiones de Node.

- `parse_arguments`: las reglas y los mensajes de error de `util.parseArgs` de Node en modo estricto (opciones
  largas con valor separado o con `=`, cortas agrupadas, `--` y sin posicionales), así un error de uso dice lo mismo
  en los dos lenguajes.
- `prepare_output`: escribe en UTF-8 y, en la consola de Windows, prende el procesamiento de secuencias VT, que
  libuv prende solo para Node.
"""

import sys
from typing import Dict, List, Mapping, Optional, Sequence

WINDOWS_STANDARD_OUTPUT_HANDLE = -11
WINDOWS_ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004


class ArgumentError(ValueError):
    """Un error de uso, con el mismo texto que daría `parseArgs` de Node."""


def _option_label(name: str, spec: Mapping[str, object]) -> str:
    short = spec.get("short")
    return f"-{short}, --{name}" if short else f"--{name}"


def parse_arguments(argv: Sequence[str], options: Mapping[str, Mapping[str, object]]) -> Dict[str, object]:
    """Los valores de `argv` según `options` (nombre → `{"type": "string" | "boolean", "short": "h", "default": …}`).
    Lanza ArgumentError con el mensaje de `parseArgs` de Node ante el primer error, en el orden de los argumentos."""
    shorts = {str(spec["short"]): name for name, spec in options.items() if spec.get("short")}
    values: Dict[str, object] = {name: spec["default"] for name, spec in options.items() if "default" in spec}
    index = 0
    arguments: List[str] = list(argv)
    while index < len(arguments):
        argument = arguments[index]
        index += 1
        if argument == "--":
            if index < len(arguments):
                raise ArgumentError(f"Unexpected argument '{arguments[index]}'. This command does not take positional arguments")
            break
        if argument.startswith("--"):
            name, has_inline_value, inline_value = argument[2:].partition("=")
            spec = options.get(name)
            if spec is None:
                raise ArgumentError(f"Unknown option '--{name}'")
            if spec["type"] == "boolean":
                if has_inline_value:
                    raise ArgumentError(f"Option '{_option_label(name, spec)}' does not take an argument")
                values[name] = True
                continue
            if has_inline_value:
                values[name] = inline_value
                continue
            if index >= len(arguments):
                raise ArgumentError(f"Option '{_option_label(name, spec)} <value>' argument missing")
            following = arguments[index]
            if following.startswith("-") and following != "-":
                raise ArgumentError(
                    f"Option '{_option_label(name, spec)}' argument is ambiguous.\n"
                    f"Did you forget to specify the option argument for '{_option_label(name, spec)}'?\n"
                    f"To specify an option argument starting with a dash use '{_option_label(name, spec)}=-XYZ'."
                )
            values[name] = following
            index += 1
            continue
        if argument.startswith("-") and argument != "-":
            for short in argument[1:]:
                name = shorts.get(short)
                if name is None:
                    raise ArgumentError(f"Unknown option '-{short}'")
                if options[name]["type"] != "boolean":
                    raise ArgumentError(f"Unknown option '-{short}'")
                values[name] = True
            continue
        raise ArgumentError(f"Unexpected argument '{argument}'. This command does not take positional arguments")
    return values


def _enable_windows_virtual_terminal() -> None:
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.GetStdHandle(WINDOWS_STANDARD_OUTPUT_HANDLE)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | WINDOWS_ENABLE_VIRTUAL_TERMINAL_PROCESSING)
    except (AttributeError, OSError):
        pass  # sin consola de Windows (un pipe, otra plataforma): no hay modo que prender


def prepare_output(*streams) -> None:
    """Deja los streams escribiendo UTF-8 y, en Windows, la consola interpretando colores y movimientos de cursor."""
    for stream in streams or (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8")
            except (ValueError, OSError):
                pass  # un stream ya cerrado o sin buffer de texto: sigue con su codificación
    if sys.platform == "win32":
        _enable_windows_virtual_terminal()


def option_value(values: Mapping[str, object], name: str) -> Optional[str]:
    value = values.get(name)
    return value if isinstance(value, str) else None


def node_error_message(error: OSError, syscall: str, path: str) -> str:
    """El mensaje de un error de sistema como lo arma Node (`ENOENT: no such file or directory, open '<ruta>'`), para
    que un archivo que falta o no se puede leer se informe igual en los dos lenguajes."""
    import errno
    import os

    code = errno.errorcode.get(error.errno or 0)
    if not code:
        return str(error)
    description = os.strerror(error.errno)
    description = description[:1].lower() + description[1:]
    shown_path = os.path.normpath(path) if sys.platform == "win32" else path
    return f"{code}: {description}, {syscall} '{shown_path}'"


def is_terminal(stream) -> bool:
    """Si el stream es una terminal, como `isTTY` de Node. En Windows `isatty()` también da True para `NUL`
    (`> /dev/null` en Git Bash, `> $null` en PowerShell), que es un dispositivo de caracteres pero no una consola:
    ahí se pregunta a la consola, como hace libuv."""
    try:
        if not stream.isatty():
            return False
    except (AttributeError, ValueError, OSError):
        return False
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        import msvcrt

        handle = msvcrt.get_osfhandle(stream.fileno())
        mode = ctypes.c_uint32()
        return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)))  # type: ignore[attr-defined]
    except (AttributeError, OSError, ValueError):
        return False
