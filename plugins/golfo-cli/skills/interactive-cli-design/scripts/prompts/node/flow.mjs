import { detailPanel } from './terminal-controls.mjs';
import { promptUI } from './terminal-ui.mjs';
import { controlSequence, describeKey } from './keys.mjs';
export { pageSize } from './terminal-controls.mjs';

/** Los dos comandos de la captura, en el orden en que se ofrecen. El ícono lo pone {@link navigationCommands}. */
export const COMMANDS = Object.freeze({
  back: { value: ':atras', label: 'Volver atrás' },
  menu: { value: ':menu', label: 'Volver al menú principal' },
});
/** Nerd Fonts (nf-fa-arrow_left y nf-fa-home) y su respaldo. Son roles fijos de la interfaz, no valores: sin emoji. */
const NAVIGATION_ICONS = Object.freeze({ back: ['\uf060', '←'], menu: ['\uf015', '⌂'] });
export const DEFAULT_NAVIGATION_KEYS = Object.freeze({ back: 'ctrl+a', menu: 'ctrl+s' });
/** Como la búsqueda en el historial de la shell. Solo se activa con `session.menu`. */
const DEFAULT_SEARCH_KEY = 'ctrl+r';
export const SEARCH_COMMAND = ':buscar';

/**
 * Las opciones de navegación, con el ícono de la fuente o, con `NERD_FONT=0`, el respaldo.
 * @param {NodeJS.ProcessEnv} env
 * @returns {{ value: string, label: string, icon: string }[]}
 */
export function navigationCommands(env) {
  const variant = env.NERD_FONT === '0' ? 1 : 0;
  return Object.entries(COMMANDS).map(([name, command]) => ({ ...command, icon: NAVIGATION_ICONS[name][variant] }));
}

/**
 * Asocia cada tecla de navegación con su comando. Falla al abrir la sesión si una no se puede usar o ya tiene dueño.
 * @param {{ back?: string, menu?: string, search?: string }} [keys] Lo que cambia el proyecto.
 * @param {{ keys: string[] }[]} [shortcuts] Atajos globales ya registrados.
 * @returns {Map<string, { value: string, label: string, key: string }>} Por secuencia.
 */
export function navigationByKey(keys = {}, shortcuts = []) {
  const unknown = Object.keys(keys).find(name => !Object.hasOwn(COMMANDS, name) && name !== 'search');
  if (unknown) throw new TypeError(`navigationKeys: «${unknown}» no existe. Usá back, menu o search`);
  const taken = takenKeys(shortcuts);
  const navigation = new Map();
  for (const [name, command] of Object.entries(COMMANDS)) {
    const key = keys[name] ?? DEFAULT_NAVIGATION_KEYS[name];
    const sequence = controlSequence(key);
    if (navigation.has(sequence) || taken.has(sequence) || taken.has(describeKey(sequence).name)) {
      throw new TypeError(`navigationKeys: ${key} ya tiene otra acción. Elegí otra tecla para «${command.label}»`);
    }
    navigation.set(sequence, { ...command, key: 'Ctrl+' + key.slice(-1).toUpperCase() });
  }
  return navigation;
}

const takenKeys = shortcuts => new Set(shortcuts.flatMap(shortcut => shortcut.keys));

/**
 * La secuencia y el nombre de la tecla que busca en todas las acciones. Falla si ya tiene dueño.
 * @param {{ search?: string }} [keys]
 * @param {{ keys: string[] }[]} shortcuts
 * @param {Map<string, object>} navigation
 * @returns {{ sequence: string, key: string }}
 */
export function searchKey(keys = {}, shortcuts, navigation) {
  const key = keys.search ?? DEFAULT_SEARCH_KEY;
  const sequence = controlSequence(key);
  const taken = takenKeys(shortcuts);
  if (navigation.has(sequence) || taken.has(sequence) || taken.has(describeKey(sequence).name)) {
    throw new TypeError(`navigationKeys: ${key} ya tiene otra acción. Elegí otra tecla para buscar en todo (search)`);
  }
  return { sequence, key: 'Ctrl+' + key.slice(-1).toUpperCase() };
}

export class Navigate extends Error {}

/** El llamador ejecuta después de capturar. undefined termina la captura. */
export async function capture(state, nextStep, print) {
  const answers = [];
  state.history = [];
  try {
    for (;;) {
      state.navigable = answers.length > 0;
      state.pendingSummary = '';
      try {
        const answer = await nextStep([...answers]);
        if (answer === undefined) {
          const summaries = state.history.filter(Boolean).join('\n');
          if (summaries) print(summaries + '\n');
          return answers;
        }
        answers.push(answer);
        state.history.push(state.pendingSummary);
      } catch (error) {
        if (!(error instanceof Navigate)) throw error;
        state.searchRequested = error.message === SEARCH_COMMAND;
        answers.splice(error.message === COMMANDS.back.value ? -1 : 0);
        state.history.length = answers.length;
      }
    }
  } finally {
    state.navigable = state.searchRequested = false;
    state.searchShortcut = null;
    state.history = null;
    state.pendingSummary = '';
  }
}


/** Conserva la API del flujo. El panel recibe el espacio de su leyenda en este uso. */
export function panel(background, title, body, offset, columns, rows, painter) {
  return detailPanel(promptUI(painter), background, { title, body, offset, columns, rows, footerGap: 1 });
}
