"""El menú de acciones de un CLI: secciones, tareas y una búsqueda en todas las acciones a la vez. Acá se arma qué se ofrece
en cada lista; `PromptSession.menu` las pregunta. Todo cambio va también en `action-menu.mjs`."""

from typing import List, NamedTuple, Sequence, Tuple

from .matching import Choice

PATH_SEPARATOR = " › "


class MenuAction(NamedTuple):
    """`task` es el tipo de tarea (Crear, Consultar…) y junta las acciones contiguas en un subgrupo. `searches` son las
    opciones de su submenú: elegir una devuelve el valor de esa opción."""

    value: str
    label: str
    task: str = ""
    description: str = ""
    icon: str = ""
    searches: Sequence[Choice] = ()


class MenuSection(NamedTuple):
    title: str
    actions: Sequence[MenuAction]
    description: str = ""
    icon: str = ""


class ActionList(NamedTuple):
    choices: List[Choice]
    groups: List[Tuple[int, str]]
    subgroups: List[Tuple[int, str]]


def validate_sections(sections):
    """Cada valor identifica una sola acción: es lo que recibe el CLI, venga de la sección o de la búsqueda. El de una
    acción con submenú no lo recibe nadie, pero la distingue dentro de su sección."""
    seen = set()
    for section in sections:
        if not section.actions:
            raise ValueError(f"menu: la sección «{section.title}» no tiene acciones")
        siblings = set()
        for action in section.actions:
            if action.value in siblings:
                raise ValueError(f"menu: el valor «{action.value}» se repite")
            siblings.add(action.value)
            for value in [choice.value for choice in action.searches] or [action.value]:
                if value in seen:
                    raise ValueError(f"menu: el valor «{value}» se repite")
                seen.add(value)


def _titles(names):
    """Un título donde cambia el nombre. Los vacíos no llevan."""
    return [(position, name) for position, name in enumerate(names) if name and (position == 0 or name != names[position - 1])]


def section_choices(sections) -> List[Choice]:
    return [Choice(str(position), section.title, section.description, section.icon) for position, section in enumerate(sections)]


def section_actions(section) -> ActionList:
    """Las acciones de una sección, con sus tareas como grupos. Sin una tarea en la primera, van sin títulos."""
    choices = [Choice(action.value, action.label, action.description, action.icon) for action in section.actions]
    groups = _titles([action.task for action in section.actions])
    return ActionList(choices, groups if section.actions[0].task else [], [])


def all_actions(sections) -> ActionList:
    """Todas las acciones en una lista: las secciones son grupos y las tareas, subgrupos. Las que tienen submenú van ya
    resueltas (`Buscar recursos › Por código`), para llegar en un paso."""
    choices, groups, tasks = [], [], []
    for section in sections:
        groups.append((len(choices), section.title))
        section_tasks = []
        for action in section.actions:
            resolved = [Choice(choice.value, action.label + PATH_SEPARATOR + choice.shown_label, choice.description or action.description,
                               choice.icon or action.icon) for choice in action.searches]
            resolved = resolved or [Choice(action.value, action.label, action.description, action.icon)]
            section_tasks += [action.task] * len(resolved)
            choices += resolved
        first = len(choices) - len(section_tasks)
        tasks += [(first + position, task) for position, task in _titles(section_tasks)]
    return ActionList(choices, groups, tasks)
