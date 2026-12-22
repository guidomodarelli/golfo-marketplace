"""Prompts interactivos para CLIs en Python 3.8+, sin dependencias. Copiar el paquete `cli_prompts/` al
proyecto y usar `PromptSession`; el resto se exporta para tests y para armar widgets propios."""

from .keys import KEY_SEQUENCES, Key, control_sequence, describe_key, split_keys, windows_key
from .legend import LEGEND_PAIRS, LEGEND_SEPARATOR, layout_legend, legend_pairs, shortcut_columns
from .matching import (MAXIMUM_VISIBLE_OPTIONS, MINIMUM_GROUPED_OPTIONS, MINIMUM_VISIBLE_OPTIONS, Choice, choices_show_icons, display_label,
                       option_groups, option_subgroups, visible_window, window_size)
from .action_menu import MenuAction, MenuSection
from .filtering import FilteredChoices, FilterMatch, edit_distance, filter_choices, filter_match, rank_choices, suggestion_match
from .prompts import (
    DEFAULT_MESSAGES,
    EXIT_INTERRUPTED,
    EXIT_TERMINATED,
    Other,
    PromptSession,
    PromptTerminated,
    PromptUnavailableError,
    Shortcut,
    show_help,
)
from .style import DEFAULT_THEME, Painter, agent_override_variable, detect_color_depth, is_agent_session, prompt_availability
from .terminal_time import TimeField, TimePicker, TimePrompt, TimeSelection, parse_time, time_input, time_label, time_pattern
from .text import normalize_for_match, strip_ansi, truncate_to_width, visible_width
# Al final: `text` y `time` son los constructores de la definición, no el submódulo `text`.
from .command_line import UsageError, command_parts, missing_error, parse_command_line, quote_argument, split_command, usage_document
from .definition import (DefinitionError, choice, define_cli, describe_cli, many, number, path, secret, text, time,
                         toggle, wait_note)
from .definition_help import cli_help
from .clipboard import copy_text
from .command_builder import CommandBuilder
from .interactive_help import open_help
from .parameter_prompts import ask_parameter
from .run_cli import CliError, run_cli
from .argparse_agent import AgentArgumentParser, CommandResult, ParserExit, argparse_schema, run_argparse

__all__ = [
    "MenuAction", "MenuSection", "option_subgroups",
    "AgentArgumentParser", "CommandResult", "ParserExit", "argparse_schema", "run_argparse",
    "CliError", "ask_parameter", "cli_help", "run_cli",
    "UsageError", "command_parts", "missing_error", "parse_command_line", "quote_argument", "split_command", "usage_document",
    "CommandBuilder", "copy_text", "open_help",
    "DefinitionError", "choice", "define_cli", "describe_cli", "many", "number", "path", "secret", "text", "time",
    "toggle", "wait_note",
    "KEY_SEQUENCES", "Key", "control_sequence", "describe_key", "split_keys", "windows_key",
    "LEGEND_PAIRS", "LEGEND_SEPARATOR", "layout_legend", "legend_pairs", "shortcut_columns",
    "MAXIMUM_VISIBLE_OPTIONS", "MINIMUM_GROUPED_OPTIONS", "MINIMUM_VISIBLE_OPTIONS", "Choice", "choices_show_icons", "display_label", "option_groups", "rank_choices",
    "FilteredChoices", "FilterMatch", "edit_distance", "filter_choices", "filter_match", "suggestion_match", "visible_window", "window_size",
    "DEFAULT_MESSAGES", "EXIT_INTERRUPTED", "EXIT_TERMINATED", "Other", "PromptSession", "PromptTerminated",
    "PromptUnavailableError", "Shortcut", "show_help",
    "DEFAULT_THEME", "Painter", "agent_override_variable", "detect_color_depth", "is_agent_session",
    "prompt_availability",
    "TimeField", "TimePicker", "TimePrompt", "TimeSelection", "parse_time", "time_input", "time_label", "time_pattern",
    "normalize_for_match", "strip_ansi", "truncate_to_width", "visible_width",
]
