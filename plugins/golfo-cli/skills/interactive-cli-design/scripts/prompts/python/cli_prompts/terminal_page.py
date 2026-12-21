"""Presenta una salida inmediata con el mismo encabezado fijo que una sesión de preguntas."""

import os
import sys

if __package__:
    from .terminal_env import is_agent_session
    from .terminal_ui import AppTitle, Paragraph, Stack, TerminalUI
else:
    from terminal_env import is_agent_session
    from terminal_ui import AppTitle, Paragraph, Stack, TerminalUI


def print_page(component, *, name, version, description, stream=None, ui=None, agent=None, **options):
    """Muestra ayuda o un informe corto y deja una copia quieta en el historial."""
    stream = stream or sys.stdout
    ui = ui or TerminalUI()
    agent = is_agent_session(name) if agent is None else agent
    try:
        width = min(80, os.get_terminal_size(stream.fileno()).columns or 80)
    except (OSError, ValueError, AttributeError):
        width = 80
    header = None
    if not agent and stream.isatty():
        if __package__:
            from .pinned_header import create_pinned_header, launcher_config_file
        else:
            from pinned_header import create_pinned_header, launcher_config_file
        options.setdefault("config_file", launcher_config_file(name, os.environ.get("VIVID_LAUNCHER_CONFIG_DIR")))
        header = create_pinned_header(name, version, description, stream=stream, **options)
    try:
        if header and header.pin():
            header.print(ui.text(component, width) + "\n")
        else:
            title = None if agent else AppTitle(name, version)
            stream.write(ui.text(Stack(title, Paragraph(description), component), width) + "\n")
    finally:
        if header:
            header.unpin()
