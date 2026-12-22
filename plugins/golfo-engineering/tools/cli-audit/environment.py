"""El entorno de cada corrida: sin señales de agente cuando hay que probar las preguntas y con una configuración descartable."""

AGENT_SIGNALS = ("AI_AGENT", "CLAUDECODE", "HERMES_AGENT")
AGENT_PREFIXES = ("CODEX_",)
CONFIGURATION_VARIABLES = ("VIVID_LAUNCHER_CONFIG_DIR", "XDG_CONFIG_HOME", "APPDATA")


def agent_free(environment):
    """Corrido desde un agente, el CLI heredaría sus señales y no preguntaría nada."""
    return {name: value for name, value in environment.items() if name not in AGENT_SIGNALS and not name.startswith(AGENT_PREFIXES)}


def isolated_configuration(environment, directory):
    """Un CLI puede guardar preferencias, siempre adentro de `directory`."""
    writable = {name: value for name, value in environment.items() if name != "GOLFO_LAUNCHER_READ_ONLY"}
    return {**writable, **dict.fromkeys(CONFIGURATION_VARIABLES, str(directory))}
