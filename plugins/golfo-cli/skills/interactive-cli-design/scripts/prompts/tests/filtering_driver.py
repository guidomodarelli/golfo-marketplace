"""Mitad en Python de `filtering-parity.test.mjs`: lee los casos por stdin y devuelve lo que muestra el filtro."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from cli_prompts.filtering import edit_distance, filter_choices  # noqa: E402
from cli_prompts.matching import Choice  # noqa: E402
from cli_prompts.terminal_keyboard import console_sequence, editing_labels, split_sequences  # noqa: E402
from cli_prompts.terminal_text import edited_text, highlight_characters  # noqa: E402


def filtered(case):
    found = filter_choices([Choice(*choice) for choice in case["choices"]], case["query"], groups=case.get("groups", []),
                           subgroups=case.get("subgroups", []), recent=case.get("recent", []))
    return {"indexes": found.indexes, "matches": found.matches, "groups": found.groups, "subgroups": found.subgroups,
            "characters": [[index, sorted(positions)] for index, positions in found.characters.items()]}


cases = json.load(sys.stdin)
json.dump({
    "filtered": [filtered(case) for case in cases["filtered"]],
    "distances": [edit_distance(*pair) for pair in cases["distances"]],
    "edited": [edited_text(*pair) for pair in cases["edited"]],
    "marked": [highlight_characters(text, set(positions), mark) for text, positions, mark in cases["marked"]],
    "labels": [editing_labels(platform) for platform in cases["platforms"]],
    "console": [console_sequence(sequence) for sequence in cases["console"]],
    "split": [split_sequences(data) for data in cases["split"]],
}, sys.stdout)
