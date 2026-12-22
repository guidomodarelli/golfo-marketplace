/**
 * El menú de acciones de un CLI: secciones, tareas y una búsqueda en todas las acciones a la vez. Acá se arma qué se ofrece
 * en cada lista; `session.menu` las pregunta. Todo cambio va también en `cli_prompts/action_menu.py`.
 *
 * @module action-menu
 */
export const PATH_SEPARATOR = ' › ';

/**
 * @typedef {object} MenuAction
 * @property {string} value Lo que devuelve el menú al elegirla.
 * @property {string} label
 * @property {string} [task] El tipo de tarea (Crear, Consultar…): junta las acciones contiguas en un subgrupo.
 * @property {string} [description]
 * @property {string} [icon]
 * @property {import('./matching.mjs').Choice[]} [searches] Las opciones de su submenú: elegir una devuelve su valor.
 */

/**
 * @typedef {object} MenuSection
 * @property {string} title
 * @property {MenuAction[]} actions
 * @property {string} [description]
 * @property {string} [icon]
 */

/** @typedef {{ choices: import('./matching.mjs').Choice[], groups: [number, string][], subgroups: [number, string][] }} ActionList */

/**
 * Cada valor identifica una sola acción: es lo que recibe el CLI, venga de la sección o de la búsqueda. El de una acción
 * con submenú no lo recibe nadie, pero la distingue dentro de su sección.
 * @param {MenuSection[]} sections
 */
export function validateSections(sections) {
  const seen = new Set();
  for (const { title, actions } of sections) {
    if (!actions.length) throw new RangeError(`menu: la sección «${title}» no tiene acciones`);
    const siblings = new Set();
    for (const { value, searches = [] } of actions) {
      if (siblings.has(value)) throw new RangeError(`menu: el valor «${value}» se repite`);
      siblings.add(value);
      for (const candidate of searches.length ? searches.map(choice => choice.value) : [value]) {
        if (seen.has(candidate)) throw new RangeError(`menu: el valor «${candidate}» se repite`);
        seen.add(candidate);
      }
    }
  }
}

/** Un título donde cambia el nombre. Los vacíos no llevan. */
const titlesOf = names => names.flatMap((name, position) => (name && name !== names[position - 1] ? [[position, name]] : []));

const actionChoice = ({ value, label, description, icon }) => ({ value, label, description, icon });

/** @param {MenuSection[]} sections */
export const sectionChoices = sections => sections.map(({ title, description, icon }, position) =>
  ({ value: String(position), label: title, description, icon }));

/**
 * Las acciones de una sección, con sus tareas como grupos. Sin una tarea en la primera, van sin títulos.
 * @param {MenuSection} section
 * @returns {ActionList}
 */
export function sectionActions({ actions }) {
  return { choices: actions.map(actionChoice), groups: actions[0].task ? titlesOf(actions.map(({ task = '' }) => task)) : [], subgroups: [] };
}

/**
 * Todas las acciones en una lista: las secciones son grupos y las tareas, subgrupos. Las que tienen submenú van ya
 * resueltas (`Buscar recursos › Por código`), para llegar en un paso.
 * @param {MenuSection[]} sections
 * @returns {ActionList}
 */
export function allActions(sections) {
  const choices = [];
  const groups = [];
  const subgroups = [];
  for (const { title, actions } of sections) {
    const first = choices.length;
    groups.push([first, title]);
    const tasks = [];
    for (const action of actions) {
      const searches = action.searches ?? [];
      const resolved = searches.length ? searches.map(choice => ({
        value: choice.value, label: action.label + PATH_SEPARATOR + (choice.label ?? choice.value),
        description: choice.description || action.description, icon: choice.icon || action.icon,
      })) : [actionChoice(action)];
      tasks.push(...resolved.map(() => action.task ?? ''));
      choices.push(...resolved);
    }
    subgroups.push(...titlesOf(tasks).map(([position, task]) => [first + position, task]));
  }
  return { choices, groups, subgroups };
}
