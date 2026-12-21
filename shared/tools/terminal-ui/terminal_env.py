"""Señales de CI y de agente comunes a las sesiones de terminal."""

import os
import re
from typing import Mapping

AGENT_ENVIRONMENT_SIGNALS = (
    ("AI_AGENT", None),
    ("CLAUDECODE", "1"),
    ("CODEX_SESSION_ID", None),
    ("CODEX_THREAD_ID", None),
    ("HERMES_AGENT", "true"),
)
TRUTHY_FLAGS = ("1", "true")
FALSY_FLAGS = ("0", "false")


def agent_override_variable(tool_name: str) -> str:
    """`release-status` → `RELEASE_STATUS_AGENT`."""
    return re.sub(r"[^A-Z0-9]+", "_", tool_name.upper()) + "_AGENT"


def is_agent_session(tool_name: str, environment: Mapping[str, str] = os.environ) -> bool:
    """Si corre bajo un agente (Claude Code, Codex, Hermes), aunque haya pseudoconsola. `<TOOL>_AGENT` manda."""
    override = environment.get(agent_override_variable(tool_name), "").strip().lower()
    if override in FALSY_FLAGS:
        return False
    if override in TRUTHY_FLAGS:
        return True
    for name, expected in AGENT_ENVIRONMENT_SIGNALS:
        value = environment.get(name, "").strip().lower()
        if value and (expected is None or value == expected):
            return True
    return False


def is_continuous_integration(environment: Mapping[str, str]) -> bool:
    value = environment.get("CI", "").strip().lower()
    return bool(value) and value not in FALSY_FLAGS
