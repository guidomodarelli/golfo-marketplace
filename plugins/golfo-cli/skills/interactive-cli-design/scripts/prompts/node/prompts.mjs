import { createMouse, mouseAvailable, wheelKey } from './mouse.mjs';
import { allActions, sectionActions, sectionChoices, validateSections } from './action-menu.mjs';
import { capture, Navigate, navigationByKey, navigationCommands, pageSize, panel, searchKey, SEARCH_COMMAND } from './flow.mjs';
/**
 * Sesión de prompts para un CLI: confirm, select con filtro y ventana, multiselect con filtro y mínimo, opción
 * «✎ Otro…», input, secreto, confirmación escribiendo el nombre y menú numerado de respaldo.
 *
 * Contrato (`interactive-cli-design`, `references/native-prompts.md`):
 * - dibuja en stderr y deja `✓ pregunta › respuesta` al responder;
 * - nunca pregunta sin terminal, en CI, con `TERM=dumb`, bajo un agente o con `--no-input`: lanza
 *   `PromptUnavailableError` para que el CLI salga con 2 nombrando el flag;
 * - una sola sesión de teclado en modo crudo para toda la corrida, con atajos globales que valen durante los
 *   pasos y dentro de cada pregunta;
 * - Ctrl+C borra la pregunta abierta, restaura cursor y modo, avisa y sale con 130 (SIGTERM, con 143).
 *
 * @module prompts
 */
import { createPinnedHeader, launcherConfigFile } from './pinned-header.mjs';
import { exitAfterOutput, printPage } from './terminal-page.mjs';
import { parseTime, TimePrompt, TimeSelection, timeInput, timeLabel, timePattern } from './terminal-time.mjs';
import { createKeyboard } from './keyboard.mjs';
import { describeKey } from './keys.mjs';
import { Answer, EmptyState, Feedback, Inline, Legend, Lines, Notice, Option, Paragraph, promptUI, Question, Stack, Text, Wrap } from './terminal-ui.mjs';
import { Confirmation, ConfirmButtons, ConfirmLegend, History, IconLabel, InputGuide, InputLabel, ListHeading,
  NumberedList, confirmButtonAt, Prompt, selectionPage, TextPrompt } from './terminal-controls.mjs';
import { legendPairs } from './legend.mjs';
import { filterChoices, SUGGESTIONS_TITLE } from './filtering.mjs';
import { choicesShowIcons, displayLabel, MINIMUM_VISIBLE_OPTIONS, optionGroups, optionSubgroups, shownCharacters } from './matching.mjs';
import { terminalBackground } from './header-colors.mjs';
import { createRecentChoices } from './recent-choices.mjs';
import { createPainter, DEFAULT_THEME, detectColorDepth, promptAvailability, themeForBackground } from './style.mjs';
import { editedText, visibleWidth } from './text.mjs';

export const EXIT_INTERRUPTED = 130;
export const EXIT_TERMINATED = 143;
const ignoreInterrupt = () => {};
const ESCAPE = '\x1b[';
const HIDE_CURSOR = `${ESCAPE}?25l`;
const SHOW_CURSOR = `${ESCAPE}?25h`;
const CLEAR_TO_END = `${ESCAPE}0J`;
const moveUp = (lines) => (lines > 0 ? `${ESCAPE}${lines}A` : '');
const DEFAULT_COLUMNS = 80;
// A 46 columnas, un menú de captura con dos opciones, navegación y leyendas usa 13 filas y el cursor otra.
const MINIMUM_PROMPT_ROWS = 14;
const OTHER_VALUE = Symbol('other');
/** «Volver atrás» en el menú numerado de una lista auxiliar. */
const LEAVE_VALUE = ':volver';
const YES_ANSWERS = new Set(['s', 'si', 'sí', 'y', 'yes']);
const BACK_PAIR = ['Esc', 'volver'];
const NO_ANSWERS = new Set(['n', 'no']);
const SECRET_SUMMARY = '••••••';

/** Textos fijos de los prompts. Pasar `messages` a la sesión para cambiarlos. */
export const DEFAULT_MESSAGES = Object.freeze({
  interrupted: 'Cancelado: no se cambió nada.',
  terminated: 'Terminado: no se cambió nada.',
  yes: 'sí',
  no: 'no',
  none: 'ninguna',
  marked: (count) => `${count} ${count === 1 ? 'marcada' : 'marcadas'}`,
  searchAll: 'Buscar en todo',
  back: 'Volver atrás',
  suggestions: SUGGESTIONS_TITLE,
  recentUnsaved: (path, reason) => `No pude recordar la opción elegida en ${path} (${reason}).`,
  noMatches: 'nada coincide. Probá con otro filtro.',
  noMatchesWithOther: (query) => `nada coincide. Podés usar «${query}» como otro valor.`,
  otherLabel: 'Otro…',
  otherDescription: 'escribir un valor',
  answerYesOrNo: 'Respondé s o n.',
  markAtLeast: (minimum) => `Marcá al menos ${minimum}.`,
  numberInRange: (total) => `Elegí un número entre 1 y ${total}.`,
  numbersInRange: (total) => `Usá números entre 1 y ${total}, separados por coma.`,
  numberPrompt: (total) => `Número [1-${total}]: `,
  numbersPrompt: 'Números separados por coma (vacío: ninguna): ',
  numbersPromptKeep: 'Números separados por coma (vacío: como está; 0: ninguna): ',
  currentMark: '(elegida)',
  otherPrompt: 'Valor',
  defaultMark: '(por defecto)',
  usesDefault: (value) => `Enter usa ${value}`,
  typedHint: (expected) => `Escribí «${expected}» para confirmar`,
  typedMismatch: (expected) => `No coincide: escribí «${expected}».`,
  blockers: {
    'no-input': 'se pasó --no-input',
    'not-a-terminal': 'stdin o stderr no es una terminal',
    ci: 'corre en CI',
    'dumb-terminal': 'la terminal es TERM=dumb',
    agent: 'corre bajo un agente',
  },
});

/** Se lanza al pedir un prompt cuando no se puede preguntar. El CLI sale con 2 y nombra `flag`. */
export class PromptUnavailableError extends Error {
  /**
   * @param {string} question
   * @param {import('./style.mjs').PromptBlocker} reason
   * @param {{ flag?: string, description?: string }} [details]
   */
  constructor(question, reason, { flag, description } = {}) {
    super(`PromptSession: no puedo preguntar «${question}»: ${description ?? reason}${flag ? `; pasá ${flag}` : ''}`);
    this.name = 'PromptUnavailableError';
    this.reason = reason;
    this.flag = flag;
  }
}

/**
 * @typedef {object} Shortcut Atajo que vale en toda la corrida, también dentro de una pregunta.
 * @property {string[]} keys Nombres de tecla (`'f2'`) o secuencias crudas.
 * @property {[string, string]} [legend] Par de la leyenda (`['F2', 'acento']`).
 * @property {(session: PromptSession) => void} action Si dibuja, guarda y restaura el cursor (`ESC 7` / `ESC 8`).
 */

/**
 * @typedef {object} PromptSession
 * @property {'rich' | 'plain' | 'none'} mode `rich`: flechas y redibujo; `plain`: sin color, menú numerado y
 *   renglones que no se borran; `none`: no se puede preguntar.
 * @property {boolean} canPrompt
 * @property {import('./style.mjs').PromptBlocker | null} blocker Por qué no se puede preguntar.
 * @property {string | null} blockerDescription Lo mismo en palabras, para el error de exit 2.
 * @property {import('./style.mjs').Painter} painter Pintor del tema actual, para el resto de la salida.
 * @property {number} columns
 * @property {(step: (answers: unknown[]) => unknown) => Promise<unknown[]>} capture
 * @property {(options: { message: string, defaultValue?: boolean, flag?: string, transient?: boolean, destructive?: boolean }) => Promise<boolean>} confirm
 * @property {(options: SelectOptions) => Promise<string>} select
 * @property {(options: MultiselectOptions) => Promise<string[]>} multiselect
 * @property {(options: { message: string, initial: import('./terminal-time.mjs').TimeValue, flag?: string }) => Promise<import('./terminal-time.mjs').TimeValue>} time
 * @property {(options: { message: string, sections: import('./action-menu.mjs').MenuSection[], flag?: string }) => Promise<string>} menu
 * @property {(step: () => Promise<unknown>) => Promise<unknown>} nested Preguntas auxiliares: Esc vuelve y no queda resumen.
 * @property {(options: { message: string, view: (frame: object) => object, handleKey: (key: object) => unknown }) => Promise<unknown>} custom
 * @property {(component: object) => void} print Agrega una vista al historial del encabezado.
 * @property {(component: object|null) => void} live Reemplaza la vista temporal de un paso.
 * @property {(options: TextOptions) => Promise<string>} text
 * @property {(options: TextOptions) => Promise<string>} secret
 * @property {(options: { message: string, expected: string, flag?: string }) => Promise<true>} typedConfirmation
 * @property {(theme: object) => void} setTheme Cambia el tema y redibuja la pregunta abierta.
 * @property {() => void} redraw
 * @property {() => void} close Restaura la terminal. Llamarlo al terminar, también si falla.
 */

/**
 * @typedef {object} SelectOptions
 * @property {Record<string, string>} [details] Valores que abren una consulta sin cerrar el menú.
 * @property {boolean} [transient] Omitir el resumen de una decisión auxiliar.
 * @property {string} message
 * @property {import('./matching.mjs').Choice[]} choices
 * @property {[number, string][]} [groups] Títulos no elegibles: posición de la primera opción de cada grupo y su texto.
 *   Siguen a la vista al desplazarse y al filtrar, y se omiten con menos de seis opciones.
 * @property {[number, string][]} [subgroups] Títulos de segundo nivel dentro de cada grupo, con las mismas reglas.
 * @property {string} [defaultValue] Resaltado al abrir; en el menú numerado, lo que elige Enter vacío.
 * @property {{ placeholder?: string, validate?: (value: string) => string | undefined }} [other] Suma «✎ Otro…»
 *   al final; `validate` es la misma función que valida el flag.
 * @property {string} [flag] Flag equivalente, para el error sin terminal.
 */

/**
 * @typedef {object} MultiselectOptions
 * @property {string} message
 * @property {import('./matching.mjs').Choice[]} choices
 * @property {string[]} [defaultValue] Marcas iniciales.
 * @property {number} [minimum] Marcas mínimas para confirmar (0: vacío vale).
 * @property {string} [flag]
 */

/**
 * @typedef {object} TextOptions
 * @property {boolean} [local] Validar texto al editar solo si validate es una función pura.
 * @property {string} message
 * @property {string} [placeholder]
 * @property {string} [defaultValue] Lo que vale Enter con el campo vacío.
 * @property {string} [initialValue] Texto que ya está escrito al abrir.
 * @property {(value: string) => string | undefined} [validate] Devuelve el error, o nada si vale.
 * @property {string} [flag]
 */

/**
 * Prints a declarative help page on stdout with the same header as the command.
 * @param {object} component - Help content without a second title.
 * @param {object} options - Tool identity and optional output stream.
 * @returns {void}
 */
export function showHelp(component, { toolName, version, description, shortName, effect, font, palette, output = process.stdout }) {
  const ui = promptUI(createPainter(detectColorDepth(output, { toolName })));
  printPage(component, { name: toolName, version, description, shortName, effect, font, palette, stream: output, ui, fixedHeader: true });
}

/**
 * Crea la sesión de prompts y, si se puede preguntar, toma el teclado en modo crudo hasta `close()`.
 * @param {object} options
 * @param {string} options.toolName Nombre del CLI: decide `<TOOL>_AGENT`.
 * @param {string} [options.version] Versión real del CLI para el encabezado.
 * @param {string} [options.description] Descripción breve del comando.
 * @param {string} [options.effect] Efecto inicial del título.
 * @param {string} [options.font] Fuente del encabezado. Si se omite usa la preferencia guardada.
 * @param {string|string[]} [options.palette] Nombre de paleta o lista de colores hexadecimales del título.
 * @param {string} [options.shortName] Nombre que entra en terminales angostas.
 * @param {boolean} [options.noInput] Valor de `--no-input`.
 * @param {Shortcut[]} [options.shortcuts]
 * @param {{ back?: string, menu?: string, search?: string }} [options.navigationKeys] Teclas de la captura, como `{ back: 'ctrl+t' }`.
 * @param {boolean} [options.mouse] Con `false` no toma el mouse. También lo apaga `PROMPT_MOUSE=0`.
 * @param {{live: (lines: string[]) => void, print: (text: string) => void}} [options.surface] Superficie compartida con los modales del encabezado.
 * @param {(key: string) => boolean} [options.interceptKey] Consume teclas mientras se usa un selector del encabezado.
 * @param {object} [options.theme] Tema con la forma de `DEFAULT_THEME` (el carácter del proyecto).
 * @param {boolean} [options.fixedHeader] Con `false`, una línea de presentación en lugar del encabezado, para una corrida sin preguntas.
 * @param {boolean} [options.presentation] Con `false`, ni encabezado ni línea de presentación: el CLI ya se presentó con su lanzador.
 * @param {number} [options.reservedRows] Filas ocupadas arriba (un encabezado fijo), para la ventana.
 * @param {() => string | void} [options.onInterrupt] Antes de salir con 130 o 143: limpia y puede devolver el
 *   aviso (por ejemplo, qué quedó hecho si ya hubo efectos).
 * @param {Partial<typeof DEFAULT_MESSAGES>} [options.messages]
 * @param {NodeJS.ReadStream} [options.input]
 * @param {NodeJS.WriteStream} [options.output]
 * @param {NodeJS.ProcessEnv} [options.env]
 * @param {(code: number) => never} [options.exit]
 * @returns {PromptSession}
 */
export function createPromptSession({
  toolName,
  version,
  description = toolName,
  shortName,
  effect,
  font,
  palette,
  noInput = false,
  shortcuts = [],
  navigationKeys,
  mouse: wantsMouse = true,
  interceptKey,
  surface = interceptKey?.surface,
  theme = DEFAULT_THEME,
  reservedRows = 0,
  fixedHeader = true,
  presentation = true,
  onInterrupt,
  messages: customMessages = {},
  input = process.stdin,
  output = process.stderr,
  env = process.env,
  exit = exitAfterOutput,
}) {
  if (!toolName) throw new TypeError('createPromptSession: falta toolName, que decide la variable <TOOL>_AGENT');
  const messages = { ...DEFAULT_MESSAGES, ...customMessages, blockers: { ...DEFAULT_MESSAGES.blockers, ...customMessages.blockers } };
  const availability = promptAvailability({ toolName, noInput, input, output, env });
  const depth = detectColorDepth(output, { toolName, env });
  const background = terminalBackground(env);
  let painter = createPainter(depth, themeForBackground(theme, background));
  const mode = !availability.allowed ? 'none' : painter.plain ? 'plain' : 'rich';
  // Una superficie del llamador ya administra su encabezado y conserva su ciclo de vida.
  const ownsHeader = !surface && !reservedRows && !interceptKey && presentation;
  const configFile = launcherConfigFile(toolName, { env, overrideDirectory: env.VIVID_LAUNCHER_CONFIG_DIR });
  const recentChoices = createRecentChoices(mode === 'rich' ? configFile : null, { readOnly: env.GOLFO_LAUNCHER_READ_ONLY === '1' });
  const header = mode === 'rich' && ownsHeader && fixedHeader ? createPinnedHeader({
    name: toolName, shortName, version, description, effect, font, palette, stream: output, env, minimumScrollRows: MINIMUM_PROMPT_ROWS,
    configFile,
  }) : null;
  if (header) {
    surface = header.handlePickerKey.surface;
    interceptKey = header.handlePickerKey;
    shortcuts = [...header.shortcuts, ...shortcuts];
  }
  const navigation = navigationByKey(navigationKeys, shortcuts);
  const state = { nested: false, activePrompt: null, drawnLines: 0, hasLiveStep: false, closed: false, interrupting: false,
    // `searchShortcut` existe mientras se puede buscar en todas las acciones.
    searchShortcut: null, searchRequested: false };
  const write = (text) => output.write(text);
  const mouse = createMouse({ enabled: wantsMouse && mode === 'rich' && mouseAvailable(env), write });
  const columns = () => (output.isTTY && output.columns ? output.columns : DEFAULT_COLUMNS);
  const legendShortcuts = shortcuts.filter((shortcut) => shortcut.legend).map((shortcut) => shortcut.legend);

  // ── Dibujo en el lugar ──────────────────────────────────────────────────────────────────────────────────────
  const backToPromptStart = () => (state.drawnLines > 0 ? `\r${moveUp(state.drawnLines - 1)}` : '\r');
  const fitLines = lines => promptUI(painter).render(Lines(lines, { clip: true }), Math.max(1, columns() - 1));
  function draw(lines) {
    // Pintar antes de borrar el sobrante evita un cuadro vacío entre pulsaciones.
    const visible = fitLines(lines);
    if (surface) surface.live(visible, () => fitLines(state.activePrompt?.render() ?? []));
    else write(`${backToPromptStart()}${visible.join(`${ESCAPE}K\n`)}${CLEAR_TO_END}`);
    state.drawnLines = lines.length;
  }
  function erasePrompt() {
    if (surface) surface.live([]);
    else if (state.drawnLines > 0) write(`${backToPromptStart()}${CLEAR_TO_END}`);
    state.drawnLines = 0;
    state.hasLiveStep = false;
  }
  function redraw() {
    if (mode === 'rich' && state.activePrompt?.render) draw(state.activePrompt.render());
  }

  const renderView = component => promptUI(painter).render(component, Math.max(4, columns() - 1));
  const renderLine = component => renderView(component).join('\n');
  function print(component) {
    const text = renderLine(component) + '\n';
    if (surface) surface.print(text);
    else write(text);
  }
  function live(component) {
    if (component == null) return erasePrompt();
    if (mode !== 'rich') return print(component);
    const render = () => renderView(component);
    state.hasLiveStep = true;
    if (surface) surface.live(render(), render);
    else draw(render());
  }
  const answeredLine = (message, answer) => renderLine(Answer(message, answer, painter));
  /** Filas libres para la pregunta. Debajo del encabezado fijo el bloque no termina en un salto y usa hasta la última. */
  const available = () => Math.max(1, (output.rows || 24) - (surface?.rows || (surface ? 1 : reservedRows + 1)));
  const commands = navigationCommands(env);
  const isCommand = value => state.navigable && commands.some(command => command.value === value);
  function navigationLegend(canSearch = true) {
    const actions = state.navigable ? [...navigation.values()].map(({ key, label }) => [key, label]) : [];
    if (state.searchShortcut && canSearch) actions.push([state.searchShortcut.key, messages.searchAll]);
    return actions.length ? Legend(actions, { gap: 3, margin: { top: 1 } }) : null;
  }
  function legend(legendState, before = 0) {
    const back = state.nested && legendState.canLeave !== false ? [BACK_PAIR] : [];
    const shown = [...back, ...legendShortcuts];
    const pairs = legendPairs({ ...legendState, shortcuts: [] }).filter(([key]) => !back.length || key !== BACK_PAIR[0]);
    const controls = legendState.kind === 'confirm'
      ? ConfirmLegend(legendState.defaultYes, { yes: messages.yes, no: messages.no, extra: shown, gap: 3 })
      : Legend([...pairs, ...shown], { gap: 3 });
    return Stack([controls, navigationLegend(legendState.canLeave !== false)], { margin: { top: before } });
  }

  // ── Teclado ─────────────────────────────────────────────────────────────────────────────────────────────────
  function dispatchKey(key) {
    const wheel = wheelKey(key.sequence);
    if (wheel) return dispatchKey(describeKey(wheel));
    if (key.name === 'interrupt') return interrupt(EXIT_INTERRUPTED);
    if (interceptKey?.(key.sequence)) return undefined;
    const shortcut = shortcuts.find((candidate) => candidate.keys.includes(key.name) || candidate.keys.includes(key.sequence));
    if (shortcut) {
      shortcut.action(session);
      redraw();
      return undefined;
    }
    return state.activePrompt?.handleKey(key);
  }
  const keyboard = mode === 'none' ? null : createKeyboard({ input, onKey: dispatchKey, onEnd: () => interrupt(EXIT_INTERRUPTED),
    onStart: () => header?.queryBackground() });

  function restoreTerminal(farewell = '') {
    try {
      mouse.track(false);
      header?.unpin();
      if (mode === 'rich') write(SHOW_CURSOR);
      if (farewell) write(farewell);
    } finally {
      // Al final: fuera del modo crudo, otro Ctrl+C descarta lo que la terminal todavía no mostró.
      keyboard?.stop();
    }
  }

  function interrupt(code) {
    if (state.interrupting) return; // desde el segundo Ctrl+C: ignorarlo mientras se cierra
    state.interrupting = true;
    // `close()` saca el handler de la sesión, y sin ninguno la señal mata el proceso antes de salir con su código.
    if (!process.listeners('SIGINT').includes(ignoreInterrupt)) process.on('SIGINT', ignoreInterrupt);
    const notice = onInterrupt?.();
    // También el paso en curso: su spinner quedaría congelado encima del aviso.
    if ((state.activePrompt || state.hasLiveStep) && mode === 'rich') erasePrompt();
    else write('\n');
    state.activePrompt = null;
    const fallback = code === EXIT_TERMINATED ? messages.terminated : messages.interrupted;
    close(`${renderLine(Notice(typeof notice === 'string' && notice ? notice : fallback))}\n`);
    exit(code);
  }

  const onSigint = () => interrupt(EXIT_INTERRUPTED);
  const onSigterm = () => interrupt(EXIT_TERMINATED);
  const onExit = () => restoreTerminal();

  function close(farewell) {
    if (state.closed) return;
    state.closed = true;
    restoreTerminal(farewell);
    process.off('SIGINT', onSigint);
    process.off('SIGTERM', onSigterm);
    if (process.platform === 'win32') process.off('SIGBREAK', onSigint);
    process.off('exit', onExit);
    output.off?.('resize', redraw);
  }

  // ── Ejecución de una pregunta ───────────────────────────────────────────────────────────────────────────────
  function ensureCanPrompt(message, flag) {
    if (mode === 'none') {
      throw new PromptUnavailableError(message, availability.reason, { flag, description: messages.blockers[availability.reason] });
    }
    if (state.closed) throw new Error(`PromptSession: la sesión ya se cerró; no puedo preguntar «${message}»`);
    if (state.activePrompt) throw new Error(`PromptSession: ya hay una pregunta abierta; no puedo abrir «${message}» a la vez`);
  }

  /**
   * Pregunta con redibujo: `render()` da las líneas y `handleKey` devuelve `{ value, summary }` al terminar.
   * `handleClick(line, column)` hace lo mismo con un clic, en coordenadas de la pregunta, mientras `canClick()`.
   */
  function runRich({ render: renderPrompt, handleKey, handleClick, canClick = () => Boolean(handleClick), activeOverlay = () => null, canLeave = () => false }) {
    let lineCount = 0;
    // La misma región contiene las respuestas vigentes y la pregunta, incluso tras un resize.
    function render() {
      const lines = renderPrompt();
      lineCount = lines.length;
      const background = renderView(History(state.history ?? [], Lines(lines), available()));
      const overlay = activeOverlay();
      return overlay ? overlay(background) : background;
    }
    function show() {
      draw(render());
      mouse.track(canClick());
    }
    return new Promise((resolve, reject) => {
      state.activePrompt = {
        render,
        handleKey(key) {
          const click = mouse.read(key.sequence, lineCount);
          if (click && (click.line === undefined || !canClick() || activeOverlay())) return undefined;
          let command = state.navigable ? navigation.get(key.sequence)?.value : undefined;
          if (state.searchShortcut?.sequence === key.sequence && canLeave()) command = SEARCH_COMMAND;
          if (command && !activeOverlay()) {
            state.activePrompt = null;
            mouse.track(false);
            erasePrompt();
            return reject(new Navigate(command));
          }
          const isLeaving = state.nested && key.name === 'escape' && canLeave();
          const outcome = isLeaving ? { value: undefined } : click ? handleClick(click.line, click.column) : handleKey(key);
          if (!outcome) return show();
          state.activePrompt = null;
          mouse.track(false);
          if (state.nested) erasePrompt();
          else if (state.history) {
            state.pendingSummary = outcome.summary;
            erasePrompt();
          } else if (!outcome.summary) erasePrompt();
          else if (surface) {
            surface.live([]);
            surface.print(outcome.summary + '\n');
          } else write(backToPromptStart() + CLEAR_TO_END + outcome.summary + '\n');
          state.drawnLines = 0;
          return resolve(outcome.value);
        },
      };
      show();
    });
  }

  /** Renglón editable sin redibujo (modo plano): eco de lo tipeado, salvo en un secreto. La pista y los comandos van antes. */
  function readLine(prompt, { masked = false, hint = '' } = {}) {
    const guide = [hint, ...(state.navigable ? commands.map(command => command.value) : [])].filter(Boolean);
    if (guide.length) write(renderLine(InputGuide(guide)) + '\n');
    write(prompt);
    return new Promise((resolve, reject) => {
      let value = '';
      state.activePrompt = {
        handleKey(key) {
          if (key.name === 'enter') {
            write('\n');
            state.activePrompt = null;
            if (isCommand(value)) reject(new Navigate(value));
            else resolve(value);
          } else {
            const edited = editText(value, key);
            if (!masked) write(key.text || '\b \b'.repeat(Array.from(value).length - Array.from(edited).length));
            value = edited;
          }
        },
      };
    });
  }

  async function readValidLine(prompt, { masked = false, validate = () => undefined, defaultValue, hint = '' } = {}) {
    for (;;) {
      const typed = await readLine(prompt, { masked, hint });
      const value = typed === '' && defaultValue !== undefined ? defaultValue : typed;
      const problem = validate(value);
      if (!problem) return value;
      write(`${renderLine(Feedback(problem, painter))}\n`);
      hint = ''; // el aviso la reemplaza
    }
  }

  /** Pista y valor por defecto en un solo texto. */
  const fieldHint = (placeholder, defaultValue) =>
    [placeholder, defaultValue === undefined ? '' : messages.usesDefault(defaultValue)].filter(Boolean).join(' · ');

  /** Las claves de initial determinan los campos visibles y la forma del resultado. */
  async function time({ message, initial, flag, ...props }) {
    ensureCanPrompt(message, flag);
    const selection = new TimeSelection(initial);
    const summary = value => answeredLine(message, timeLabel(value));
    if (mode === 'plain') {
      const defaultValue = timeInput(initial);
      let hint = fieldHint(timePattern(initial), defaultValue);
      for (;;) {
        const typed = await readLine(renderLine(InputLabel(message)), { hint });
        try {
          const value = parseTime(typed || defaultValue, initial);
          write(summary(value) + '\n');
          return value;
        } catch (error) {
          if (!(error instanceof RangeError)) throw error;
          print(Feedback(error.message, painter));
          hint = '';
        }
      }
    }
    return runRich({
      render: () => renderView(TimePrompt(message, selection, {
        ...props, painter, extra: state.nested ? [BACK_PAIR, ...legendShortcuts] : legendShortcuts, navigation: navigationLegend(selection.draft === null),
      })),
      canLeave: () => selection.draft === null,
      handleKey(key) {
        const value = selection.input(key.text || key.name);
        if (value) return { value, summary: summary(value) };
      },
    });
  }

  // ── Confirm ─────────────────────────────────────────────────────────────────────────────────────────────────
  async function confirm({ message, destructive = false, defaultValue = !destructive, flag, transient = false }) {
    ensureCanPrompt(message, flag);
    const answerText = (value) => (value ? messages.yes : messages.no);
    if (mode === 'plain') {
      for (;;) {
        const question = renderLine(Inline([Text(message), Confirmation(defaultValue)], { gap: 1 }));
        const answer = (await readLine(renderLine(InputLabel(question)))).trim().toLowerCase();
        const value = answer === '' ? defaultValue : YES_ANSWERS.has(answer) ? true : NO_ANSWERS.has(answer) ? false : null;
        if (value !== null) {
          write(`${answeredLine(message, answerText(value))}\n`);
          return value;
        }
        write(renderLine(Notice(messages.answerYesOrNo, { tone: 'plain' })) + '\n');
      }
    }
    let error = '';
    const heading = Question(message, painter);
    const buttons = () => ConfirmButtons(defaultValue, { yes: answerText(true), no: answerText(false) });
    const answered = value => ({ value, summary: transient ? '' : answeredLine(message, answerText(value)) });
    return runRich({
      render: () => renderView(Prompt(
        heading, buttons(),
        legend({ kind: 'confirm', defaultYes: defaultValue }, 1),
        { error: error ? Feedback(error, painter, { margin: { left: 2 } }) : null })),
      canLeave: () => true,
      handleClick: (line, column) => {
        const value = confirmButtonAt(promptUI(painter), Math.max(4, columns() - 1), buttons(), line - renderView(heading).length, column);
        if (value === null) return undefined;
        // En algo que quita datos, el primer clic sobre Sí solo mueve el foco: el que activa la ventana no ejecuta.
        if (destructive && value && !defaultValue) {
          defaultValue = true;
          error = '';
          return undefined;
        }
        return answered(value);
      },
      handleKey: (key) => {
        if (key.name === 'left' || key.name === 'right') {
          defaultValue = key.name === 'left';
          error = '';
          return;
        }
        const typed = key.text.toLowerCase();
        const value = key.name === 'enter' ? defaultValue : YES_ANSWERS.has(typed) ? true : NO_ANSWERS.has(typed) ? false : null;
        if (value === null) {
          error = key.text ? messages.answerYesOrNo : error;
          return undefined;
        }
        return answered(value);
      },
    });
  }

  // ── Texto, secreto y confirmación escribiendo ───────────────────────────────────────────────────────────────
  function editText(current, key) {
    return key.text ? current + key.text : editedText(current, key.name);
  }

  /** El único campo que se escribe: texto, secreto, «Otro…» y confirmación escribiendo. `live` valida con cada tecla. */
  function textField({ message, placeholder, defaultValue, initialValue = '', validate = () => undefined, masked = false, live = false, kind = 'text' }) {
    const canLeave = () => kind === 'text' && ['', initialValue].includes(field.value);
    const field = {
      value: initialValue,
      error: '',
      canLeave,
      render() {
        // Con algo escrito, Enter ya no usa el valor por defecto. En un secreto no se muestra.
        const hint = fieldHint(placeholder, masked || field.value ? undefined : defaultValue);
        return renderView(TextPrompt(message, field.value, legend({ kind, value: field.value, canLeave: canLeave() }),
          { painter, masked, problem: field.error, hint }));
      },
      handleKey(key) {
        field.error = '';
        if (key.name === 'enter') {
          const candidate = field.value === '' && defaultValue !== undefined ? defaultValue : field.value;
          const problem = validate(candidate);
          if (!problem) return { value: candidate, summary: answeredLine(message, masked ? SECRET_SUMMARY : candidate) };
          field.error = problem;
          if (masked) field.value = '';
          return undefined;
        }
        field.value = key.name === 'escape' ? '' : editText(field.value, key);
        if (live && field.value) field.error = validate(field.value) || '';
        return undefined;
      },
    };
    return field;
  }

  async function askText({ local = false, flag, ...options }, { masked = false } = {}) {
    const { message, placeholder, defaultValue, validate } = options;
    ensureCanPrompt(message, flag);
    if (mode !== 'plain') return runRich(textField({ ...options, masked, live: local && !masked }));
    const hint = fieldHint(placeholder, masked ? undefined : defaultValue);
    const value = await readValidLine(renderLine(InputLabel(message)), { masked, validate, defaultValue, hint });
    write(`${answeredLine(message, masked ? SECRET_SUMMARY : value)}\n`);
    return value;
  }

  const text = (options) => askText(options);
  const secret = (options) => askText(options, { masked: true });
  async function typedConfirmation({ message, expected, flag }) {
    await askText({ message, flag, placeholder: messages.typedHint(expected), validate: (value) => (value === expected ? undefined : messages.typedMismatch(expected)) });
    return true;
  }

  // ── Select y multiselect ────────────────────────────────────────────────────────────────────────────────────
  /** Etiqueta de una opción del grupo, con su emoji si hay color. */
  const labelerFor = (choices) => {
    const showIcons = choicesShowIcons(choices, !painter.plain);
    return (choice) => displayLabel(choice, showIcons);
  };

  async function plainList({ message, choices, defaultValue, other, multiple, minimum, groups = [], subgroups = [] }) {
    const otherChoice = other ? [{ value: OTHER_VALUE,
      label: painter.plain ? renderLine(IconLabel(painter.glyphs.other, messages.otherLabel)) : messages.otherLabel,
      icon: '📝', description: messages.otherDescription }] : [];
    const listed = [...choices, ...otherChoice];
    const labelOf = labelerFor(choices);
    const current = multiple ? choices.map(choice => choice.value).filter(value => defaultValue.includes(value)) : [];
    const titles = new Map(groups);
    const subtitles = new Map(subgroups);
    const items = listed.map((choice, index) => ({
      group: titles.get(index), subgroup: subtitles.get(index),
      label: labelOf(choice), description: choice.description, before: Number(choice === commands[0]),
      mark: multiple ? (current.includes(choice.value) ? messages.currentMark : '')
        : defaultValue !== undefined && choice.value === defaultValue ? messages.defaultMark : '',
    }));
    write(renderLine(Stack([Text(message), NumberedList(items, { indent: 2 })])) + '\n');
    const isNumber = (part) => /^[0-9]+$/.test(part) && Number(part) >= 1 && Number(part) <= listed.length;
    if (multiple) {
      for (;;) {
        const parts = (await readLine(current.length ? messages.numbersPromptKeep : messages.numbersPrompt)).split(',').map((part) => part.trim()).filter(Boolean);
        const clears = current.length > 0 && parts.length === 1 && parts[0] === '0';
        if (!clears && !parts.every(isNumber)) {
          write(renderLine(Notice(messages.numbersInRange(listed.length), { tone: 'plain' })) + '\n');
          continue;
        }
        const picked = new Set(clears ? [] : parts.length ? parts.map((part) => listed[Number(part) - 1].value) : current);
        if (picked.size < minimum) {
          write(renderLine(Notice(messages.markAtLeast(minimum), { tone: 'plain' })) + '\n');
          continue;
        }
        const values = choices.filter((choice) => picked.has(choice.value)).map((choice) => choice.value);
        write(`${answeredLine(message, values.length ? values.join(', ') : messages.none)}\n`);
        return values;
      }
    }
    for (;;) {
      const typed = (await readLine(messages.numberPrompt(listed.length))).trim();
      const index = typed === '' && defaultValue !== undefined ? listed.findIndex((choice) => choice.value === defaultValue) : isNumber(typed) ? Number(typed) - 1 : -1;
      if (index < 0) {
        write(renderLine(Notice(messages.numberInRange(listed.length), { tone: 'plain' })) + '\n');
        continue;
      }
      const choice = listed[index];
      const value = choice.value === OTHER_VALUE
        ? await readValidLine(renderLine(InputLabel(messages.otherPrompt)), { validate: other.validate, hint: other.placeholder })
        : choice.value;
      write(`${answeredLine(message, choice.value === OTHER_VALUE ? value : labelOf(choice))}\n`);
      return value;
    }
  }

  function richList({ message, choices, defaultValue, other, multiple, minimum, details, transient, initialText = null, groups = [], subgroups = [] }) {
    const otherChoice = other ? { value: OTHER_VALUE, label: messages.otherLabel, icon: '📝', description: messages.otherDescription } : null;
    const footerCount = state.navigable && !multiple ? commands.length : 0;
    const listed = [...choices];
    if (otherChoice) listed.splice(listed.length - footerCount, 0, otherChoice);
    const labels = listed.map(labelerFor(listed));
    const searchable = listed.map((choice) => (choice === otherChoice ? { ...choice, value: messages.otherLabel } : choice));
    const otherField = value => textField({ message, placeholder: other.placeholder, validate: other.validate, initialValue: value, kind: 'other' });
    const view = {
      detail: null, offset: 0,
      query: '',
      cursor: Math.max(0, listed.findIndex((choice) => choice.value === defaultValue)),
      marked: new Set(multiple ? defaultValue : []),
      pageSize: MINIMUM_VISIBLE_OPTIONS,
      targets: [],
      beforeSearch: 0,
      error: '',
      otherField: initialText === null ? null : otherField(initialText), // «Otro…» mientras se escribe
    };
    const boundary = listed.length - footerCount;
    const recent = recentChoices.of(message, choices.slice(0, choices.length - footerCount).map((choice) => choice.value));
    let filteredBy = null;
    let found = null;
    /** Lo que coincide con lo escrito. Se calcula una vez por consulta. */
    function filtered() {
      if (filteredBy !== view.query) {
        filteredBy = view.query;
        found = filterChoices(searchable.slice(0, boundary), view.query, { groups, subgroups, recent, suggestionsTitle: messages.suggestions });
      }
      return found;
    }
    const shownIndexes = () => filtered().indexes.concat(Array.from({ length: footerCount }, (_, index) => boundary + index));

    function overlay(background) {
      const page = panel(background, view.detail.label ?? view.detail.value, details[view.detail.value],
        view.offset, columns(), available(), painter);
      view.offset = page.start;
      return page.lines;
    }

    function render() {
      if (view.otherField) {
        return view.otherField.render();
      }
      const { groups: titles, subgroups: subtitles, characters, matches } = filtered();
      const { page } = listPage({ listed, labels, shown: shownIndexes(), multiple, footerCount, other, message, groups: titles, subgroups: subtitles, characters, matches, ...view });
      view.pageSize = page.size;
      view.targets = page.targets;
      return renderView(page.content);
    }

    function handleKey(key) {
      if (view.detail) {
        if (key.name === 'enter' || key.name === 'escape') view.detail = null;
        const size = pageSize(available());
        view.offset += ({ up: -1, down: 1, pageUp: -size, pageDown: size })[key.name] ?? 0;
        return;
      }
      if (view.otherField) {
        if (key.name !== 'escape' || view.otherField.value) return view.otherField.handleKey(key);
        view.otherField = null;
        return undefined;
      }
      const shown = shownIndexes();
      view.error = '';
      if (key.name === 'up' && shown.length) view.cursor = (Math.max(view.cursor, 0) - 1 + shown.length) % shown.length;
      else if (key.name === 'down' && shown.length) view.cursor = (view.cursor + 1) % shown.length;
      else if (key.name === 'home' && shown.length) view.cursor = 0;
      else if (key.name === 'end' && shown.length) view.cursor = shown.length - 1;
      else if (key.name === 'pageUp' && shown.length) view.cursor = Math.max(0, view.cursor - view.pageSize);
      else if (key.name === 'pageDown' && shown.length) view.cursor = Math.min(shown.length - 1, view.cursor + view.pageSize);
      else if (key.name === 'space' && multiple) {
        const choice = listed[shown[view.cursor]];
        if (choice && view.marked.has(choice.value)) view.marked.delete(choice.value);
        else if (choice) view.marked.add(choice.value);
      } else if (key.name === 'enter') {
        if (multiple) {
          if (view.marked.size < minimum) {
            view.error = messages.markAtLeast(minimum);
            return undefined;
          }
          const values = choices.filter((choice) => view.marked.has(choice.value)).map((choice) => choice.value);
          return { value: values, summary: answeredLine(message, values.length ? values.join(', ') : messages.none) };
        }
        if (!shown.length || view.cursor < 0) {
          if (otherChoice) view.otherField = otherField(view.query);
          return undefined;
        }
        const choice = listed[shown[view.cursor]];
        if (choice === otherChoice) {
          view.otherField = otherField('');
          return undefined;
        }
        if (details && Object.hasOwn(details, choice.value)) {
          view.detail = choice;
          view.offset = 0;
          return;
        }
        return { value: choice.value, summary: transient || isCommand(choice.value) ? '' : answeredLine(message, labels[shown[view.cursor]]) };
      } else if (['backspace', 'deleteWord', 'clearLine', 'escape'].includes(key.name) || key.text) {
        if (!view.query) view.beforeSearch = view.cursor;
        view.query = key.name === 'escape' ? '' : editText(view.query, key);
        // Al salir de la búsqueda, conservar el elemento enfocado en su posición original.
        view.cursor = view.query ? 0 : (shown[view.cursor] ?? view.beforeSearch);
        if (otherChoice && view.query && !filtered().matches) view.cursor = -1;
      }
      return undefined;
    }

    /** Un clic enfoca la opción y hace lo que haría la tecla: Enter la elige y Espacio la marca. */
    function handleClick(line) {
      const position = view.targets[line] ?? null;
      if (position === null) return undefined;
      view.cursor = position;
      return handleKey(describeKey(multiple ? ' ' : '\r'));
    }

    const canLeave = () => !view.query && !view.detail && !view.otherField;
    return runRich({ render, handleKey, handleClick, canClick: () => !view.otherField, canLeave, activeOverlay: () => view.detail ? overlay : null });
  }

  function validateChoices(message, choices) {
    if (!Array.isArray(choices) || choices.length === 0) throw new TypeError(`PromptSession: «${message}» necesita al menos una opción`);
  }

  /**
   * La página activa y la decisión de mostrar el menú usan los mismos componentes. Si no entra ni una opción, pasa al modo
   * compacto: sin leyenda ni títulos, y con los comandos de navegación al final de la lista.
   */
  function listPage({ message, listed, shown, multiple, footerCount, other, cursor = 0, marked = new Set(), query = '', error = '',
    groups = [], subgroups = [], characters = new Map(), matches = shown.length - footerCount, labels = listed.map(labelerFor(listed)), rows = available() }) {
    const width = labels.reduce((maximum, label) => Math.max(maximum, visibleWidth(label)), 0);
    const items = shown.map((index, position) => Option(labels[index], {
      focused: position === cursor, painter, matched: shownCharacters(labels[index], listed[index], characters.get(index)),
      checked: multiple ? marked.has(listed[index].value) : null,
      description: listed[index].description, labelWidth: listed[index].description ? width : 0,
    }));
    const boundary = items.length - footerCount;
    const empty = matches || (boundary && !other) ? null
      : EmptyState(other ? messages.noMatchesWithOther(query) : messages.noMatches, { margin: { left: 2 } });
    const shared = {
      heading: ListHeading(message, { painter, query, marked: multiple ? messages.marked(marked.size) : null }),
      cursor, empty, minimum: 1, indent: 2,
      error: error ? Feedback(error, painter, { margin: { left: 2 } }) : null,
    };
    const ui = promptUI(painter);
    const page = selectionPage(ui, columns() - 1, rows, {
      ...shared, items: items.slice(0, boundary), commands: items.slice(boundary), groups, subgroups,
      legend: legend({ kind: multiple ? 'multiselect' : 'select', query, canLeave: !query }, 1),
    });
    if (page.fits) return { page, isCompact: false };
    return { page: selectionPage(ui, columns() - 1, rows, { ...shared, items }), isCompact: true };
  }

  /**
   * Corre `ask(entra)` con el lugar que consiguió el menú con flechas. Antes de rendirse al numerado le pide filas al
   * encabezado fijo, que las recupera al terminar.
   */
  async function withMenuRoom({ choices, other, multiple, message, groups, subgroups }, ask) {
    if (mode !== 'rich') return ask(false);
    const footerCount = state.navigable && !multiple ? commands.length : 0;
    const listed = [...choices];
    if (other) listed.splice(listed.length - footerCount, 0, {
      value: OTHER_VALUE, label: messages.otherLabel, icon: '📝', description: messages.otherDescription,
    });
    const wanted = Math.min(MINIMUM_VISIBLE_OPTIONS, listed.length - footerCount);
    const measure = (rows) => listPage({ message, listed, shown: listed.map((_, index) => index), multiple, footerCount, other, groups, subgroups, rows });
    const isEnough = (rows) => {
      const { page, isCompact } = measure(rows);
      return !isCompact && page.size >= wanted;
    };
    const yieldsHeader = Boolean(surface?.reserveFreeRows && surface.rows) && !isEnough();
    if (yieldsHeader) {
      let rows = available() + 1;
      while (rows <= output.rows && !isEnough(rows)) rows += 1;
      surface.reserveFreeRows(rows);
    }
    try {
      const { page } = measure();
      if (yieldsHeader && !page.fits) surface.reserveFreeRows(0);
      return await ask(page.fits);
    } finally {
      if (yieldsHeader && !state.closed) surface.reserveFreeRows(0);
    }
  }

  /** Recordar es una comodidad: si el archivo no se puede escribir, avisa una vez y sigue. */
  function rememberChoices(message, values) {
    try {
      recentChoices.remember(message, values);
    } catch (error) {
      if (!error.code) throw error;
      recentChoices.stop();
      print(Notice(messages.recentUnsaved(configFile, error.code)));
    }
  }

  async function select({ message, choices, defaultValue, other, flag, details, transient, initialText, groups = [], subgroups = [] }) {
    ensureCanPrompt(message, flag);
    validateChoices(message, choices);
    const options = { message, choices: state.navigable ? [...choices, ...commands] : choices,
      defaultValue, other, multiple: false, minimum: 0, details, transient, initialText,
      groups: optionGroups(groups, choices.length), subgroups: optionSubgroups(subgroups, choices.length) };
    // Con flechas, de una lista auxiliar se sale con Esc. El menú numerado no lo tiene y lleva una opción para volver.
    const leave = { value: LEAVE_VALUE, label: messages.back };
    const numbered = state.nested ? [...choices, leave, ...options.choices.slice(choices.length).filter((choice) => choice.value !== ':atras')]
      : options.choices;
    for (;;) {
      const { value, isRich } = await withMenuRoom(options, async (hasRoom) => ({
        isRich: hasRoom, value: await (hasRoom ? richList(options) : plainList({ ...options, choices: numbered })),
      }));
      if (value === LEAVE_VALUE) return undefined;
      if (isCommand(value)) throw new Navigate(value);
      if (isRich && !transient && choices.some((choice) => choice.value === value)) rememberChoices(message, [value]);
      if (isRich || !details || !Object.hasOwn(details, value)) return value;
      write(renderLine(Text(details[value])) + '\n');
    }
  }

  async function multiselect({ message, choices, minimum = 0, defaultValue = [], flag }) {
    ensureCanPrompt(message, flag);
    validateChoices(message, choices);
    const options = { message, choices, defaultValue, multiple: true, minimum };
    return withMenuRoom(options, async (hasRoom) => {
      if (!hasRoom) return plainList(options);
      const values = await richList(options);
      if (values) rememberChoices(message, values);
      return values;
    });
  }

  /** Preguntas auxiliares de una vista: no dejan resumen y Esc devuelve `undefined` sin cambiar nada. */
  async function nested(step) {
    const previous = state.nested;
    state.nested = true;
    try {
      return await step();
    } finally {
      state.nested = previous;
    }
  }

  // ── Menú de acciones ────────────────────────────────────────────────────────────────────────────────────────
  /** Todas las acciones en una lista. `undefined` si se vuelve a las secciones. */
  async function searchActions(sections) {
    const { choices, groups, subgroups } = allActions(sections);
    // Buscar otra vez dentro de la búsqueda no lleva a ningún lado.
    const shortcut = state.searchShortcut;
    state.searchShortcut = null;
    try {
      const value = await nested(() => select({ message: messages.searchAll, choices, groups, subgroups }));
      return choices.find((choice) => choice.value === value);
    } finally {
      state.searchShortcut = shortcut;
    }
  }

  /** Sección, acción y, si tiene, su submenú. `undefined` si se vuelve a las secciones. */
  async function browseActions(message, sections) {
    const section = sections[Number(await select({ message, choices: sectionChoices(sections), transient: true }))];
    const { choices, groups } = sectionActions(section);
    let value = await nested(() => select({ message: section.title, choices, groups }));
    const action = section.actions.find((candidate) => candidate.value === value);
    if (!action) return undefined;
    if (action.searches?.length) value = await nested(() => select({ message: action.label, choices: action.searches }));
    return allActions([section]).choices.find((choice) => choice.value === value);
  }

  /** Deja el resumen de una respuesta que llevó varias listas. En modo plano cada lista ya dejó el suyo. */
  function reportAnswer(summary) {
    if (mode === 'plain') return;
    if (state.history) state.pendingSummary = summary;
    else if (surface) surface.print(summary + '\n');
    else write(summary + '\n');
  }

  /**
   * El menú de un CLI con muchas acciones. Devuelve el valor de la acción elegida. La tecla de búsqueda (Ctrl+R) abre una
   * lista con las acciones de todas las secciones. Si el menú es la primera pregunta de una captura, también vale en las
   * siguientes, mientras no se haya escrito nada.
   */
  async function menu({ message, sections, flag }) {
    ensureCanPrompt(message, flag);
    validateSections(sections);
    if (mode === 'rich') state.searchShortcut = searchKey(navigationKeys, shortcuts, navigation);
    let isSearching = state.searchRequested;
    state.searchRequested = false;
    try {
      for (;;) {
        try {
          const chosen = await (isSearching ? searchActions(sections) : browseActions(message, sections));
          if (chosen) {
            reportAnswer(answeredLine(message, chosen.label ?? chosen.value));
            return chosen.value;
          }
          isSearching = false;
        } catch (error) {
          if (!(error instanceof Navigate) || error.message !== SEARCH_COMMAND) throw error;
          isSearching = true;
        }
      }
    } finally {
      if (!state.history) state.searchShortcut = null;
    }
  }

  /** Vista propia con el mismo teclado, encabezado y redibujo. Termina cuando `handleKey` devuelve un valor. */
  async function custom({ message, view, handleKey }) {
    ensureCanPrompt(message);
    if (mode !== 'rich') throw new Error(`PromptSession: «${message}» necesita una terminal con color y flechas`);
    return runRich({
      render: () => renderView(view({ ui: promptUI(painter), columns: Math.max(4, columns() - 1), rows: available(), painter, shortcuts: legendShortcuts })),
      handleKey: key => {
        const value = handleKey(key);
        return value === undefined ? undefined : { value, summary: '' };
      },
    });
  }

  /** @type {PromptSession} */
  const session = {
    mode,
    canPrompt: availability.allowed,
    blocker: availability.reason,
    blockerDescription: availability.reason ? messages.blockers[availability.reason] : null,
    get painter() {
      return painter;
    },
    get columns() {
      return columns();
    },
    capture: nextStep => capture(state, nextStep, text => surface ? surface.print(text) : write(text)),
    print,
    live,
    time,
    confirm,
    select,
    multiselect,
    menu,
    nested,
    custom,
    text,
    secret,
    typedConfirmation,
    setTheme(nextTheme) {
      painter = createPainter(depth, themeForBackground(nextTheme, background));
      redraw();
    },
    redraw,
    close: () => close(),
  };

  if (keyboard) {
    try {
      if (ownsHeader && !header?.pin()) {
        const title = version ? toolName + ' v' + version : toolName;
        print(Paragraph(description === toolName ? title : title + ' · ' + description, { tone: 'strong' }));
      }
      keyboard.start();
      if (mode === 'rich') write(HIDE_CURSOR);
    } catch (error) {
      close();
      throw error;
    }
    process.on('exit', onExit);
    output.on?.('resize', redraw);
  }
  // Sin preguntas también se cancela con aviso, 130 y 143.
  process.on('SIGINT', onSigint);
  process.on('SIGTERM', onSigterm);
  if (process.platform === 'win32') process.on('SIGBREAK', onSigint);
  return session;
}
