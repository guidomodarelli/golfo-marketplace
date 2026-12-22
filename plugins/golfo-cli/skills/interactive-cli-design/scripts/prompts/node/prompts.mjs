import { createMouse, mouseAvailable, wheelKey } from './mouse.mjs';
import { capture, Navigate, navigationByKey, navigationCommands, pageSize, panel } from './flow.mjs';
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
import { printPage } from './terminal-page.mjs';
import { parseTime, TimePrompt, TimeSelection, timeInput, timeLabel, timePattern } from './terminal-time.mjs';
import { createKeyboard } from './keyboard.mjs';
import { describeKey } from './keys.mjs';
import { Answer, EmptyState, Feedback, Inline, Legend, Lines, Notice, Option, Paragraph, promptUI, Question, Stack, Text, Wrap } from './terminal-ui.mjs';
import { CommandPrompt, Confirmation, ConfirmButtons, ConfirmLegend, History, IconLabel, InputLabel, ListHeading,
  NumberedList, confirmButtonAt, Prompt, selectionPage, TextPrompt } from './terminal-controls.mjs';
import { legendPairs } from './legend.mjs';
import { choicesShowIcons, displayLabel, MINIMUM_VISIBLE_OPTIONS, optionGroups, rankChoices } from './matching.mjs';
import { createPainter, DEFAULT_THEME, detectColorDepth, promptAvailability } from './style.mjs';
import { visibleWidth } from './text.mjs';

export const EXIT_INTERRUPTED = 130;
export const EXIT_TERMINATED = 143;
const ESCAPE = '\x1b[';
const HIDE_CURSOR = `${ESCAPE}?25l`;
const SHOW_CURSOR = `${ESCAPE}?25h`;
const CLEAR_TO_END = `${ESCAPE}0J`;
const moveUp = (lines) => (lines > 0 ? `${ESCAPE}${lines}A` : '');
const DEFAULT_COLUMNS = 80;
// A 46 columnas, un menú de captura con dos opciones, navegación y leyendas usa 13 filas y el cursor otra.
const MINIMUM_PROMPT_ROWS = 14;
const OTHER_VALUE = Symbol('other');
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
 *   Se omiten con menos de seis opciones, al filtrar o si no entran con la lista completa.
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
 * @param {{ back?: string, menu?: string }} [options.navigationKeys] Teclas de la captura, como `{ back: 'ctrl+t' }`.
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
  exit = (code) => process.exit(code),
}) {
  if (!toolName) throw new TypeError('createPromptSession: falta toolName, que decide la variable <TOOL>_AGENT');
  const messages = { ...DEFAULT_MESSAGES, ...customMessages, blockers: { ...DEFAULT_MESSAGES.blockers, ...customMessages.blockers } };
  const availability = promptAvailability({ toolName, noInput, input, output, env });
  const depth = detectColorDepth(output, { toolName, env });
  let painter = createPainter(depth, theme);
  const mode = !availability.allowed ? 'none' : painter.plain ? 'plain' : 'rich';
  // Una superficie del llamador ya administra su encabezado y conserva su ciclo de vida.
  const ownsHeader = !surface && !reservedRows && !interceptKey && presentation;
  const header = mode === 'rich' && ownsHeader && fixedHeader ? createPinnedHeader({
    name: toolName, shortName, version, description, effect, font, palette, stream: output, env, minimumScrollRows: MINIMUM_PROMPT_ROWS,
    configFile: launcherConfigFile(toolName, { env, overrideDirectory: env.VIVID_LAUNCHER_CONFIG_DIR }),
  }) : null;
  if (header) {
    surface = header.handlePickerKey.surface;
    interceptKey = header.handlePickerKey;
    shortcuts = [...header.shortcuts, ...shortcuts];
  }
  const navigation = navigationByKey(navigationKeys, shortcuts);
  const state = { nested: false, activePrompt: null, drawnLines: 0, closed: false, interrupting: false };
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
    if (surface) surface.live(render(), render);
    else draw(render());
  }
  const answeredLine = (message, answer) => renderLine(Answer(message, answer, painter));
  const available = () => Math.max(1, (output.rows || 24) - (surface?.rows ?? reservedRows) - 1);
  const commands = navigationCommands(env);
  const isCommand = value => state.navigable && commands.some(command => command.value === value);
  function navigationLegend() {
    if (!state.navigable) return null;
    const actions = [...navigation.values()].map(({ key, label }) => [key, label]);
    return Legend(actions, { gap: 3, margin: { top: 1 } });
  }
  function legend(legendState, before = 0) {
    const back = state.nested && legendState.canLeave !== false ? [BACK_PAIR] : [];
    const shown = [...back, ...legendShortcuts];
    const pairs = legendPairs({ ...legendState, shortcuts: [] }).filter(([key]) => !back.length || key !== BACK_PAIR[0]);
    const controls = legendState.kind === 'confirm'
      ? ConfirmLegend(legendState.defaultYes, { yes: messages.yes, no: messages.no, extra: shown, gap: 3 })
      : Legend([...pairs, ...shown], { gap: 3 });
    return Stack([controls, navigationLegend()], { margin: { top: before } });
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
  const keyboard = mode === 'none' ? null : createKeyboard({ input, onKey: dispatchKey, onEnd: () => interrupt(EXIT_INTERRUPTED) });

  function restoreTerminal() {
    try {
      keyboard?.stop();
    } finally {
      mouse.track(false);
      header?.unpin();
      if (mode === 'rich') write(SHOW_CURSOR);
    }
  }

  function interrupt(code) {
    if (state.interrupting) return; // desde el segundo Ctrl+C: ignorarlo mientras se cierra
    state.interrupting = true;
    const notice = onInterrupt?.();
    if (state.activePrompt && mode === 'rich') erasePrompt();
    else write('\n');
    state.activePrompt = null;
    close();
    const fallback = code === EXIT_TERMINATED ? messages.terminated : messages.interrupted;
    write(`${renderLine(Notice(typeof notice === 'string' && notice ? notice : fallback))}\n`);
    exit(code);
  }

  const onSigint = () => interrupt(EXIT_INTERRUPTED);
  const onSigterm = () => interrupt(EXIT_TERMINATED);
  const onExit = () => restoreTerminal();

  function close() {
    if (state.closed) return;
    state.closed = true;
    restoreTerminal();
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
          if (state.navigable && navigation.has(key.sequence) && !activeOverlay()) {
            state.activePrompt = null;
            mouse.track(false);
            erasePrompt();
            return reject(new Navigate(navigation.get(key.sequence).value));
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

  /** Renglón editable sin redibujo (modo plano): eco de lo tipeado, salvo en un secreto. */
  function readLine(prompt, { masked = false } = {}) {
    write(renderLine(CommandPrompt(state.navigable ? commands.map(command => command.value) : [], prompt)));
    return new Promise((resolve, reject) => {
      let value = '';
      state.activePrompt = {
        handleKey(key) {
          if (key.name === 'enter') {
            write('\n');
            state.activePrompt = null;
            if (isCommand(value)) reject(new Navigate(value));
            else resolve(value);
          } else if (key.name === 'backspace' && value) {
            value = Array.from(value).slice(0, -1).join('');
            if (!masked) write('\b \b');
          } else if (key.name === 'clearLine') {
            if (!masked) write('\b \b'.repeat(Array.from(value).length));
            value = '';
          } else if (key.text) {
            value += key.text;
            if (!masked) write(key.text);
          }
        },
      };
    });
  }

  async function readValidLine(prompt, { masked = false, validate = () => undefined, defaultValue } = {}) {
    for (;;) {
      const typed = await readLine(prompt, { masked });
      const value = typed === '' && defaultValue !== undefined ? defaultValue : typed;
      const problem = validate(value);
      if (!problem) return value;
      write(`${renderLine(Feedback(problem, painter))}\n`);
    }
  }

  /** Las claves de initial determinan los campos visibles y la forma del resultado. */
  async function time({ message, initial, flag, ...props }) {
    ensureCanPrompt(message, flag);
    const selection = new TimeSelection(initial);
    const summary = value => answeredLine(message, timeLabel(value));
    if (mode === 'plain') {
      const defaultValue = timeInput(initial);
      const label = renderLine(InputLabel(message, { placeholder: timePattern(initial), defaultValue }));
      for (;;) {
        const typed = await readLine(label);
        try {
          const value = parseTime(typed || defaultValue, initial);
          write(summary(value) + '\n');
          return value;
        } catch (error) {
          if (!(error instanceof RangeError)) throw error;
          print(Feedback(error.message, painter));
        }
      }
    }
    return runRich({
      render: () => renderView(TimePrompt(message, selection, {
        ...props, painter, extra: state.nested ? [BACK_PAIR, ...legendShortcuts] : legendShortcuts, navigation: navigationLegend(),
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
    if (key.name === 'backspace') return Array.from(current).slice(0, -1).join('');
    if (key.name === 'clearLine') return '';
    return key.text ? current + key.text : current;
  }

  async function askText({ message, placeholder, defaultValue, initialValue = '', validate = () => undefined, flag, local = false }, { masked = false } = {}) {
    ensureCanPrompt(message, flag);
    const summaryOf = (value) => (masked ? SECRET_SUMMARY : value);
    if (mode === 'plain') {
      const prompt = renderLine(InputLabel(message, { placeholder, defaultValue: masked ? undefined : defaultValue }));
      const value = await readValidLine(prompt, { masked, validate, defaultValue });
      write(`${answeredLine(message, summaryOf(value))}\n`);
      return value;
    }
    let value = initialValue;
    let error = '';
    const canLeave = () => value === '' || value === initialValue;
    return runRich({
      canLeave,
      render: () => renderView(TextPrompt(message, value, legend({ kind: 'text', value, canLeave: canLeave() }), {
        painter, placeholder: placeholder || (masked ? '' : defaultValue), masked, problem: error,
        hint: local && value ? placeholder : '', indent: 2,
      })),
      handleKey: (key) => {
        error = '';
        if (key.name === 'enter') {
          const candidate = value === '' && defaultValue !== undefined ? defaultValue : value;
          const problem = validate(candidate);
          if (problem) {
            if (masked) value = '';
            error = problem;
            return undefined;
          }
          return { value: candidate, summary: answeredLine(message, summaryOf(candidate)) };
        }
        value = key.name === 'escape' ? '' : editText(value, key);
        if (local && !masked && value) error = validate(value) || '';
        return undefined;
      },
    });
  }

  const text = (options) => askText(options);
  const secret = (options) => askText(options, { masked: true });
  async function typedConfirmation({ message, expected, flag }) {
    await askText({ message, flag, validate: (value) => (value === expected ? undefined : messages.typedMismatch(expected)) });
    return true;
  }

  // ── Select y multiselect ────────────────────────────────────────────────────────────────────────────────────
  /** Etiqueta de una opción del grupo, con su emoji si hay color. */
  const labelerFor = (choices) => {
    const showIcons = choicesShowIcons(choices, !painter.plain);
    return (choice) => displayLabel(choice, showIcons);
  };

  async function plainList({ message, choices, defaultValue, other, multiple, minimum, groups = [] }) {
    const otherChoice = other ? [{ value: OTHER_VALUE,
      label: painter.plain ? renderLine(IconLabel(painter.glyphs.other, messages.otherLabel)) : messages.otherLabel,
      icon: '📝', description: messages.otherDescription }] : [];
    const listed = [...choices, ...otherChoice];
    const labelOf = labelerFor(choices);
    const current = multiple ? choices.map(choice => choice.value).filter(value => defaultValue.includes(value)) : [];
    const titles = new Map(groups);
    const items = listed.map((choice, index) => ({
      group: titles.get(index),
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
        ? await readValidLine(renderLine(InputLabel(messages.otherPrompt, { placeholder: other.placeholder })), { validate: other.validate })
        : choice.value;
      write(`${answeredLine(message, choice.value === OTHER_VALUE ? value : labelOf(choice))}\n`);
      return value;
    }
  }

  function richList({ message, choices, defaultValue, other, multiple, minimum, details, transient, initialText = null, groups = [] }) {
    const otherChoice = other ? { value: OTHER_VALUE, label: messages.otherLabel, icon: '📝', description: messages.otherDescription } : null;
    const footerCount = state.navigable && !multiple ? commands.length : 0;
    const listed = [...choices];
    if (otherChoice) listed.splice(listed.length - footerCount, 0, otherChoice);
    const labels = listed.map(labelerFor(listed));
    const searchable = listed.map((choice) => (choice === otherChoice ? { ...choice, value: messages.otherLabel } : choice));
    const view = {
      detail: null, offset: 0,
      query: '',
      cursor: Math.max(0, listed.findIndex((choice) => choice.value === defaultValue)),
      marked: new Set(multiple ? defaultValue : []),
      pageSize: MINIMUM_VISIBLE_OPTIONS,
      targets: [],
      beforeSearch: 0,
      error: '',
      otherText: initialText, // texto de «Otro…» mientras se escribe
    };
    const boundary = listed.length - footerCount;
    const shownIndexes = () => {
      const matches = rankChoices(searchable.slice(0, boundary), view.query);
      return matches.concat(Array.from({ length: footerCount }, (_, index) => boundary + index));
    };

    function overlay(background) {
      const page = panel(background, view.detail.label ?? view.detail.value, details[view.detail.value],
        view.offset, columns(), available(), painter);
      view.offset = page.start;
      return page.lines;
    }

    function render() {
      if (view.otherText !== null) {
        return renderView(TextPrompt(message, view.otherText, legend({ kind: 'other', value: view.otherText, canLeave: false }),
          { painter, placeholder: other.placeholder, problem: view.error, indent: 2 }));
      }
      const page = listPage({ listed, labels, shown: shownIndexes(), multiple, footerCount, other, message, groups: view.query ? [] : groups, ...view });
      view.pageSize = page.size;
      view.targets = page.targets;
      return renderView(page.content);
    }

    function handleOtherKey(key) {
      view.error = '';
      if (key.name === 'enter') {
        const problem = other.validate?.(view.otherText);
        if (problem) {
          view.error = problem;
          return undefined;
        }
        return { value: view.otherText, summary: answeredLine(message, view.otherText) };
      }
      if (key.name === 'escape') view.otherText = view.otherText ? '' : null;
      else view.otherText = editText(view.otherText, key);
      return undefined;
    }

    function handleKey(key) {
      if (view.detail) {
        if (key.name === 'enter' || key.name === 'escape') view.detail = null;
        const size = pageSize(available());
        view.offset += ({ up: -1, down: 1, pageUp: -size, pageDown: size })[key.name] ?? 0;
        return;
      }
      if (view.otherText !== null) return handleOtherKey(key);
      const shown = shownIndexes();
      view.error = '';
      if (key.name === 'up' && shown.length) view.cursor = (view.cursor - 1 + shown.length) % shown.length;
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
          if (otherChoice) view.otherText = view.query;
          return undefined;
        }
        const choice = listed[shown[view.cursor]];
        if (choice === otherChoice) {
          view.otherText = '';
          return undefined;
        }
        if (details && Object.hasOwn(details, choice.value)) {
          view.detail = choice;
          view.offset = 0;
          return;
        }
        return { value: choice.value, summary: transient || isCommand(choice.value) ? '' : answeredLine(message, labels[shown[view.cursor]]) };
      } else if (key.name === 'backspace' || key.name === 'escape' || key.name === 'clearLine' || key.text) {
        if (!view.query) view.beforeSearch = view.cursor;
        view.query = key.name === 'escape' ? '' : editText(view.query, key);
        // Al salir de la búsqueda, conservar el elemento enfocado en su posición original.
        view.cursor = view.query ? 0 : (shown[view.cursor] ?? view.beforeSearch);
        if (otherChoice && view.query && shownIndexes().length === footerCount) view.cursor = -1;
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

    const canLeave = () => !view.query && !view.detail && view.otherText === null;
    return runRich({ render, handleKey, handleClick, canClick: () => view.otherText === null, canLeave, activeOverlay: () => view.detail ? overlay : null });
  }

  function validateChoices(message, choices) {
    if (!Array.isArray(choices) || choices.length === 0) throw new TypeError(`PromptSession: «${message}» necesita al menos una opción`);
  }

  /** La decisión de mostrar el menú usa los mismos componentes que la página activa. */
  function listPage({ message, listed, shown, multiple, footerCount, other, cursor = 0, marked = new Set(),
    query = '', error = '', groups = [], labels = listed.map(labelerFor(listed)) }) {
    const width = labels.reduce((maximum, label) => Math.max(maximum, visibleWidth(label)), 0);
    const items = shown.map((index, position) => Option(labels[index], {
      focused: position === cursor, painter, checked: multiple ? marked.has(listed[index].value) : null,
      description: listed[index].description, labelWidth: listed[index].description ? width : 0,
    }));
    const fixed = footerCount ? items.splice(-footerCount) : [];
    const empty = items.length ? null
      : EmptyState(other ? messages.noMatchesWithOther(query) : messages.noMatches, { margin: { left: 2 } });
    return selectionPage(promptUI(painter), columns() - 1, available(), {
      heading: ListHeading(message, { painter, query, marked: multiple ? messages.marked(marked.size) : null }),
      items, cursor, commands: fixed, empty, groups, minimum: MINIMUM_VISIBLE_OPTIONS, indent: 2,
      legend: legend({ kind: multiple ? 'multiselect' : 'select', query, canLeave: !query }, 1),
      error: error ? Feedback(error, painter, { margin: { left: 2 } }) : null,
    });
  }

  function arrowMenuFits({ choices, other, multiple, message }) {
    if (mode !== 'rich') return false;
    const footerCount = state.navigable && !multiple ? commands.length : 0;
    const listed = [...choices];
    if (other) listed.splice(listed.length - footerCount, 0, {
      value: OTHER_VALUE, label: messages.otherLabel, icon: '📝', description: messages.otherDescription,
    });
    return listPage({ message, listed, shown: listed.map((_, index) => index), multiple, footerCount, other }).fits;
  }

  async function select({ message, choices, defaultValue, other, flag, details, transient, initialText, groups = [] }) {
    ensureCanPrompt(message, flag);
    validateChoices(message, choices);
    const options = { message, choices: state.navigable ? [...choices, ...commands] : choices,
      defaultValue, other, multiple: false, minimum: 0, details, transient, initialText,
      groups: optionGroups(groups, choices.length) };
    for (;;) {
      const value = await (arrowMenuFits(options) ? richList(options) : plainList(options));
      if (isCommand(value)) throw new Navigate(value);
      if (!details || !Object.hasOwn(details, value)) return value;
      write(renderLine(Text(details[value])) + '\n');
    }
  }

  async function multiselect({ message, choices, minimum = 0, defaultValue = [], flag }) {
    ensureCanPrompt(message, flag);
    validateChoices(message, choices);
    const options = { message, choices, defaultValue, multiple: true, minimum };
    return arrowMenuFits(options) ? richList(options) : plainList(options);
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
    nested,
    custom,
    text,
    secret,
    typedConfirmation,
    setTheme(nextTheme) {
      painter = createPainter(depth, nextTheme);
      redraw();
    },
    redraw,
    close,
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
