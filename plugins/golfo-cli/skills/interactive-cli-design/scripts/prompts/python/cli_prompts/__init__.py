"""Prompts interactivos para CLIs en Python 3.8+, sin dependencias. Copiar el paquete `cli_prompts/` al
proyecto y usar `PromptSession`; el resto se exporta para tests y para armar widgets propios."""

from .keys import KEY_SEQUENCES, Key, describe_key, split_keys, windows_key
from .legend import LEGEND_PAIRS, LEGEND_SEPARATOR, layout_legend, legend_pairs, shortcut_columns
from .matching import (MAXIMUM_VISIBLE_OPTIONS, MINIMUM_VISIBLE_OPTIONS, Choice, choices_show_icons, display_label,
                       rank_choices, visible_window, window_size)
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

__all__ = [
    "KEY_SEQUENCES", "Key", "describe_key", "split_keys", "windows_key",
    "LEGEND_PAIRS", "LEGEND_SEPARATOR", "layout_legend", "legend_pairs", "shortcut_columns",
    "MAXIMUM_VISIBLE_OPTIONS", "MINIMUM_VISIBLE_OPTIONS", "Choice", "choices_show_icons", "display_label", "rank_choices", "visible_window", "window_size",
    "DEFAULT_MESSAGES", "EXIT_INTERRUPTED", "EXIT_TERMINATED", "Other", "PromptSession", "PromptTerminated",
    "PromptUnavailableError", "Shortcut", "show_help",
    "DEFAULT_THEME", "Painter", "agent_override_variable", "detect_color_depth", "is_agent_session",
    "prompt_availability",
    "TimeField", "TimePicker", "TimePrompt", "TimeSelection", "parse_time", "time_input", "time_label", "time_pattern",
    "normalize_for_match", "strip_ansi", "truncate_to_width", "visible_width",
]
