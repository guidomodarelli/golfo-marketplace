import { capture, Navigate, navigation, pageSize, panel } from './flow.mjs';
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
import { createKeyboard } from './keyboard.mjs';
import { layoutLegend, legendPairs } from './legend.mjs';
import { choicesShowIcons, displayLabel, MINIMUM_VISIBLE_OPTIONS, rankChoices, physicalWindow, windowSize } from './matching.mjs';
import { createPainter, DEFAULT_THEME, detectColorDepth, promptAvailability } from './style.mjs';
import { physicalLines, truncateToWidth, visibleWidth } from './text.mjs';

export const EXIT_INTERRUPTED = 130;
export const EXIT_TERMINATED = 143;
const ESCAPE = '\x1b[';
const HIDE_CURSOR = `${ESCAPE}?25l`;
const SHOW_CURSOR = `${ESCAPE}?25h`;
const CLEAR_TO_END = `${ESCAPE}0J`;
const moveUp = (lines) => (lines > 0 ? `${ESCAPE}${lines}A` : '');
const DEFAULT_COLUMNS = 80;
const OTHER_VALUE = Symbol('other');
const YES_ANSWERS = new Set(['s', 'si', 'sí', 'y', 'yes']);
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
  noMatches: 'nada coincide: Backspace borra, Esc limpia',
  noMatchesWithOther: (query) => `nada coincide: Enter escribe «${query}» como otro valor`,
  otherLabel: 'Otro…',
  otherDescription: 'escribir un valor',
  answerYesOrNo: 'Respondé s o n.',
  markAtLeast: (minimum) => `Marcá al menos ${minimum}.`,
  numberInRange: (total) => `Elegí un número entre 1 y ${total}.`,
  numbersInRange: (total) => `Usá números entre 1 y ${total}, separados por coma.`,
  numberPrompt: (total) => `Número [1-${total}]: `,
  numbersPrompt: 'Números separados por coma (vacío: ninguna): ',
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
 * @property {string} [defaultValue] Resaltado al abrir; en el menú numerado, lo que elige Enter vacío.
 * @property {{ placeholder?: string, validate?: (value: string) => string | undefined }} [other] Suma «✎ Otro…»
 *   al final; `validate` es la misma función que valida el flag.
 * @property {string} [flag] Flag equivalente, para el error sin terminal.
 */

/**
 * @typedef {object} MultiselectOptions
 * @property {string} message
 * @property {import('./matching.mjs').Choice[]} choices
 * @property {number} [minimum] Marcas mínimas para confirmar (0: vacío vale).
 * @property {string} [flag]
 */

/**
 * @typedef {object} TextOptions
 * @property {boolean} [local] Validar texto al editar solo si validate es una función pura.
 * @property {string} message
 * @property {string} [placeholder]
 * @property {string} [defaultValue] Lo que vale Enter con el campo vacío.
 * @property {(value: string) => string | undefined} [validate] Devuelve el error, o nada si vale.
 * @property {string} [flag]
 */

/**
 * Crea la sesión de prompts y, si se puede preguntar, toma el teclado en modo crudo hasta `close()`.
 * @param {object} options
 * @param {string} options.toolName Nombre del CLI: decide `<TOOL>_AGENT`.
 * @param {boolean} [options.noInput] Valor de `--no-input`.
 * @param {Shortcut[]} [options.shortcuts]
 * @param {{live: (lines: string[]) => void, print: (text: string) => void}} [options.surface] Superficie compartida con los modales del encabezado.
 * @param {(key: string) => boolean} [options.interceptKey] Consume teclas mientras se elige un efecto o una paleta.
 * @param {object} [options.theme] Tema con la forma de `DEFAULT_THEME` (el carácter del proyecto).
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
  noInput = false,
  shortcuts = [],
  interceptKey,
  surface = interceptKey?.surface,
  theme = DEFAULT_THEME,
  reservedRows = 0,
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
  const state = { activePrompt: null, drawnLines: 0, closed: false, interrupting: false };
  const write = (text) => output.write(text);
  const columns = () => (output.isTTY && output.columns ? output.columns : DEFAULT_COLUMNS);
  const legendShortcuts = shortcuts.filter((shortcut) => shortcut.legend).map((shortcut) => shortcut.legend);

  // ── Dibujo en el lugar ──────────────────────────────────────────────────────────────────────────────────────
  const backToPromptStart = () => (state.drawnLines > 0 ? `\r${moveUp(state.drawnLines - 1)}` : '\r');
  function draw(lines) {
    const width = Math.max(1, columns() - 1);
    // Pintar antes de borrar el sobrante evita un cuadro vacío entre pulsaciones.
    const visible = lines.map((line) => truncateToWidth(line, width));
    if (surface) surface.live(visible, () => (state.activePrompt?.render() ?? []).map((line) =>
      truncateToWidth(line, Math.max(1, columns() - 1))));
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

  const questionLine = (message, suffix = '') =>
    `${painter.accent(painter.glyphs.question, { bold: true })} ${painter.bold(message)}${suffix}`;
  const answeredLine = (message, answer) =>
    mode === 'plain'
      ? `${painter.glyphs.answered} ${message}: ${answer}`
      : `${painter.paint('done', painter.glyphs.answered)} ${message} ${painter.muted('›')} ${painter.accent(answer)}`;
  const errorLine = (problem) => `  ${painter.paint('error', `${painter.glyphs.error} ${problem}`)}`;
  const available = () => Math.max(1, (output.rows || 24) - (surface?.rows ?? reservedRows) - 1);
  const commands = [...navigation.values()];
  const isCommand = value => state.navigable && commands.some(command => command.value === value);
  function legendLines(legendState) {
    const layout = pairs => layoutLegend(pairs, columns(), { paintKey: painter.key, paintMuted: painter.muted });
    const lines = layout(legendPairs({ ...legendState, shortcuts: legendShortcuts }));
    if (state.navigable) lines.push('', ...layout([...navigation].map(([key, entry]) => ['Ctrl+' + key.slice(-1).toUpperCase(), entry.label])));
    return lines;
  }

  // ── Teclado ─────────────────────────────────────────────────────────────────────────────────────────────────
  function dispatchKey(key) {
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
    keyboard?.stop();
    if (mode === 'rich') write(SHOW_CURSOR);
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
    write(`${painter.muted(typeof notice === 'string' && notice ? notice : fallback)}\n`);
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

  /** Pregunta con redibujo: `render()` da las líneas y `handleKey` devuelve `{ value, summary }` al terminar. */
  function runRich({ render: renderPrompt, handleKey, inPanel = () => false, overlay }) {
    // La misma región contiene las respuestas vigentes y la pregunta, incluso tras un resize.
    function render() {
      const lines = renderPrompt();
      const history = (state.history ?? []).filter(Boolean).flatMap(answer => {
        const wrapped = physicalLines(answer, columns() - 1);
        return wrapped.length === 1 ? [answer] : wrapped;
      });
      const room = Math.max(0, available() - lines.length);
      const background = history.slice(Math.max(0, history.length - room)).concat(lines);
      return inPanel() ? overlay(background) : background;
    }
    return new Promise((resolve, reject) => {
      state.activePrompt = {
        render,
        handleKey(key) {
          if (state.navigable && navigation.has(key.name) && !inPanel()) {
            state.activePrompt = null;
            erasePrompt();
            return reject(new Navigate(navigation.get(key.name).value));
          }
          const outcome = handleKey(key);
          if (!outcome) return draw(render());
          state.activePrompt = null;
          if (state.history) {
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
      draw(render());
    });
  }

  /** Renglón editable sin redibujo (modo plano): eco de lo tipeado, salvo en un secreto. */
  function readLine(prompt, { masked = false } = {}) {
    write((state.navigable ? ':atras · :menu · ' : '') + prompt);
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
      write(`${errorLine(problem).trimStart()}\n`);
    }
  }

  // ── Confirm ─────────────────────────────────────────────────────────────────────────────────────────────────
  async function confirm({ message, destructive = false, defaultValue = !destructive, flag, transient = false }) {
    ensureCanPrompt(message, flag);
    const marks = defaultValue ? '[S/n]' : '[s/N]';
    const answerText = (value) => (value ? messages.yes : messages.no);
    if (mode === 'plain') {
      for (;;) {
        const answer = (await readLine(`${message} ${marks}: `)).trim().toLowerCase();
        const value = answer === '' ? defaultValue : YES_ANSWERS.has(answer) ? true : NO_ANSWERS.has(answer) ? false : null;
        if (value !== null) {
          write(`${answeredLine(message, answerText(value))}\n`);
          return value;
        }
        write(`${messages.answerYesOrNo}\n`);
      }
    }
    let error = '';
    return runRich({
      render: () => [
        questionLine(message),
        [true, false].map(value => {
          const label = (value ? '✅ ' : '❌ ') + answerText(value);
          return value === defaultValue ? painter.accent('❯ ' + label, { bold: true }) : '  ' + label;
        }).join('   '),
        ...(error ? [errorLine(error)] : []),
        '',
        ...legendLines({ kind: 'confirm', defaultYes: defaultValue }),
      ],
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
        return { value, summary: transient ? '' : answeredLine(message, answerText(value)) };
      },
    });
  }

  // ── Texto, secreto y confirmación escribiendo ───────────────────────────────────────────────────────────────
  function editText(current, key) {
    if (key.name === 'backspace') return Array.from(current).slice(0, -1).join('');
    if (key.name === 'clearLine') return '';
    return key.text ? current + key.text : current;
  }

  function fieldLine(value, { masked, placeholder }) {
    const shown = masked ? painter.glyphs.secret.repeat(Array.from(value).length) : value;
    const field = shown ? painter.accent(shown) : painter.muted(placeholder ?? '');
    return `  ${painter.accent(painter.glyphs.pointer)} ${field}${painter.accent(painter.glyphs.caret)}`;
  }

  async function askText({ message, placeholder, defaultValue, validate = () => undefined, flag, local = false }, { masked = false } = {}) {
    ensureCanPrompt(message, flag);
    const summaryOf = (value) => (masked ? SECRET_SUMMARY : value);
    if (mode === 'plain') {
      const hint = [placeholder && `(${placeholder})`, defaultValue !== undefined && !masked && `[${defaultValue}]`].filter(Boolean).join(' ');
      const value = await readValidLine(`${message}${hint ? ` ${hint}` : ''}: `, { masked, validate, defaultValue });
      write(`${answeredLine(message, summaryOf(value))}\n`);
      return value;
    }
    let value = '';
    let error = '';
    return runRich({
      render: () => [
        questionLine(message),
        fieldLine(value, { masked, placeholder: placeholder ?? (masked ? '' : defaultValue) }),
        ...(error ? [errorLine(error)] : []),
        '',
        ...(local && value && placeholder ? [painter.muted(placeholder)] : []),
        ...legendLines({ kind: 'text', value }),
      ],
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

  async function plainList({ message, choices, defaultValue, other, multiple, minimum }) {
    const otherChoice = other ? [{ value: OTHER_VALUE, label: painter.plain ? `${painter.glyphs.other} ${messages.otherLabel}` : messages.otherLabel, icon: '📝', description: messages.otherDescription }] : [];
    const listed = [...choices, ...otherChoice];
    const labelOf = labelerFor(choices);
    const labelWidth = listed.reduce((width, choice) => Math.max(width, visibleWidth(labelOf(choice))), 0);
    write(`${message}\n`);
    listed.forEach((choice, index) => {
      if (choice === commands[0]) write('\n');
      const isDefault = !multiple && defaultValue !== undefined && choice.value === defaultValue;
      const label = labelOf(choice);
      const gap = ' '.repeat(labelWidth - visibleWidth(label) + 2);
      const description = choice.description ? gap + choice.description : '';
      write(`  ${String(index + 1).padStart(String(listed.length).length)}) ${label}${description}${isDefault ? ` ${messages.defaultMark}` : ''}\n`);
    });
    const isNumber = (part) => /^[0-9]+$/.test(part) && Number(part) >= 1 && Number(part) <= listed.length;
    if (multiple) {
      for (;;) {
        const parts = (await readLine(messages.numbersPrompt)).split(',').map((part) => part.trim()).filter(Boolean);
        if (!parts.every(isNumber)) {
          write(`${messages.numbersInRange(listed.length)}\n`);
          continue;
        }
        const picked = new Set(parts.map((part) => listed[Number(part) - 1].value));
        if (picked.size < minimum) {
          write(`${messages.markAtLeast(minimum)}\n`);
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
        write(`${messages.numberInRange(listed.length)}\n`);
        continue;
      }
      const choice = listed[index];
      const value = choice.value === OTHER_VALUE ? await readValidLine(other.placeholder ? `${messages.otherPrompt} (${other.placeholder}): ` : `${messages.otherPrompt}: `, { validate: other.validate }) : choice.value;
      write(`${answeredLine(message, choice.value === OTHER_VALUE ? value : labelOf(choice))}\n`);
      return value;
    }
  }

  function richList({ message, choices, defaultValue, other, multiple, minimum, details, transient }) {
    const otherChoice = other ? { value: OTHER_VALUE, label: messages.otherLabel, icon: '📝', description: messages.otherDescription } : null;
    const footerCount = state.navigable && !multiple ? commands.length : 0;
    const listed = [...choices];
    if (otherChoice) listed.splice(listed.length - footerCount, 0, otherChoice);
    const labelOf = labelerFor(choices);
    const labelWidth = listed.reduce((width, choice) => Math.max(width, visibleWidth(labelOf(choice))), 0);
    const searchable = listed.map((choice) => (choice === otherChoice ? { ...choice, value: messages.otherLabel } : choice));
    const view = {
      detail: null, offset: 0,
      query: '',
      cursor: Math.max(0, listed.findIndex((choice) => choice.value === defaultValue)),
      marked: new Set(),
      pageSize: MINIMUM_VISIBLE_OPTIONS,
      beforeSearch: 0,
      error: '',
      otherText: null, // texto de «Otro…» mientras se escribe
    };
    const boundary = listed.length - footerCount;
    const shownIndexes = () => {
      const matches = rankChoices(searchable.slice(0, boundary), view.query);
      return matches.concat(Array.from({ length: footerCount }, (_, index) => boundary + index));
    };

    function renderOther() {
      return [
        questionLine(message),
        fieldLine(view.otherText, { masked: false, placeholder: other.placeholder }),
        ...(view.error ? [errorLine(view.error)] : []),
        '',
        ...legendLines({ kind: 'other', value: view.otherText }),
      ];
    }

    function overlay(background) {
      const page = panel(background, view.detail.label ?? view.detail.value, details[view.detail.value],
        view.offset, columns(), available(), painter);
      view.offset = page.start;
      return page.lines;
    }

    function render() {
      if (view.otherText !== null) return renderOther();
      const shown = shownIndexes();
      const counter = multiple ? painter.muted(` · ${messages.marked(view.marked.size)}`) : '';
      const typed = view.query ? ` ${painter.muted('›')} ${painter.accent(view.query, { bold: true })}` : '';
      const legend = legendLines({ kind: multiple ? 'multiselect' : 'select', query: view.query });
      const errors = view.error ? [errorLine(view.error)] : [];
      const width = columns() - 1;
      const heading = questionLine(message, counter + typed);
      const question = physicalLines(heading, width);
      const capacity = available() - question.length - errors.length - legend.length - 1;
      const rows = [];
      if (shown.length === footerCount) {
        rows.push(`  ${painter.muted(otherChoice ? messages.noMatchesWithOther(view.query) : messages.noMatches)}`);
      }
      if (shown.length) {
        const blocks = shown.map((index, position) => {
          const choice = listed[index];
          const focused = position === view.cursor;
          const pointer = focused ? painter.accent(painter.glyphs.pointer, { bold: true }) : ' ';
          const box = multiple
            ? `${view.marked.has(choice.value) ? painter.paint('done', painter.glyphs.checked) : painter.muted(painter.glyphs.unchecked)} `
            : '';
          const label = focused ? painter.accent(labelOf(choice), { bold: true }) : labelOf(choice);
          const gap = ' '.repeat(labelWidth - visibleWidth(label) + 2);
          const description = choice.description ? gap + painter.muted(choice.description) : '';
          const line = pointer + ' ' + box + label + description;
          const wrapped = physicalLines(line, width);
          const block = wrapped.length === 1 ? [line] : wrapped.map(part => focused ? painter.accent(part, { bold: true }) : part);
          return choice === commands[0] ? ['', ...block] : block;
        });
        const footer = blocks.splice(blocks.length - footerCount);
        const room = capacity - footer.reduce((sum, block) => sum + block.length, 0);
        const focus = Math.max(0, Math.min(view.cursor, blocks.length - 1));
        const visible = physicalWindow(blocks.map(block => block.length), focus, Math.max(1, room));
        view.pageSize = Math.max(1, visible.end - visible.start);
        if (visible.hiddenAbove) rows.push('  ' + painter.muted('↑ ' + visible.hiddenAbove + ' más'));
        rows.push(...blocks.slice(visible.start, visible.end).flat());
        if (visible.hiddenBelow) rows.push(`  ${painter.muted(`↓ ${visible.hiddenBelow} más`)}`);
        rows.push(...footer.flat());
      }
      const position = shown.length - footerCount > view.pageSize ? painter.muted(` · ${view.cursor + 1}/${shown.length} · PgUp/PgDn`) : '';
      if (question.length === 1) question[0] = heading + position;
      return [...question, ...rows, ...errors, '', ...legend];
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
        return { value: choice.value, summary: transient || isCommand(choice.value) ? '' : answeredLine(message, labelOf(choice)) };
      } else if (key.name === 'backspace' || key.name === 'escape' || key.name === 'clearLine' || key.text) {
        if (!view.query) view.beforeSearch = view.cursor;
        view.query = key.name === 'escape' ? '' : editText(view.query, key);
        // Al salir de la búsqueda, conservar el elemento enfocado en su posición original.
        view.cursor = view.query ? 0 : (shown[view.cursor] ?? view.beforeSearch);
        if (otherChoice && view.query && shownIndexes().length === footerCount) view.cursor = -1;
      }
      return undefined;
    }

    return runRich({ render, handleKey, overlay, inPanel: () => Boolean(view.detail) });
  }

  function validateChoices(message, choices) {
    if (!Array.isArray(choices) || choices.length === 0) throw new TypeError(`PromptSession: «${message}» necesita al menos una opción`);
  }

  /**
   * Si el menú con flechas entra en el alto de la terminal (al menos 3 opciones o la lista entera, con la pregunta,
   * las flechas y la leyenda). Si no entra, va el menú numerado: se imprime una vez y el scroll no lo rompe.
   */
  function arrowMenuFits({ choices, other, multiple, message }) {
    if (mode !== 'rich') return false;
    const legend = legendLines({ kind: multiple ? 'multiselect' : 'select', query: '' });
    let fixedRows = physicalLines('? ' + message, columns() - 1).length + 3 + legend.length;
    let total = choices.length + (other ? 1 : 0);
    if (state.navigable && !multiple) {
      fixedRows += 1 + commands.reduce((sum, command) => sum + physicalLines('    ' + command.label, columns() - 1).length, 0);
      total -= commands.length;
    }
    const label = labelerFor(choices);
    const width = Math.max(...choices.map(choice => visibleWidth(label(choice))));
    for (const choice of choices.slice(0, total - Number(Boolean(other)))) {
      let line = ' '.repeat(multiple ? 4 : 2) + label(choice);
      if (choice.description) line += ' '.repeat(width - visibleWidth(label(choice)) + 2) + choice.description;
      if (physicalLines(line, columns() - 1).length > available() - fixedRows) return false;
    }
    return windowSize(available(), fixedRows, { total }) > 0;
  }

  async function select({ message, choices, defaultValue, other, flag, details, transient }) {
    ensureCanPrompt(message, flag);
    validateChoices(message, choices);
    const options = { message, choices: state.navigable ? [...choices, ...commands] : choices,
      defaultValue, other, multiple: false, minimum: 0, details, transient };
    for (;;) {
      const value = await (arrowMenuFits(options) ? richList(options) : plainList(options));
      if (isCommand(value)) throw new Navigate(value);
      if (!details || !Object.hasOwn(details, value)) return value;
      write(details[value] + '\n');
    }
  }

  async function multiselect({ message, choices, minimum = 0, flag }) {
    ensureCanPrompt(message, flag);
    validateChoices(message, choices);
    const options = { message, choices, multiple: true, minimum };
    return arrowMenuFits(options) ? richList(options) : plainList(options);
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
    confirm,
    select,
    multiselect,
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
    keyboard.start();
    if (mode === 'rich') write(HIDE_CURSOR);
    process.on('SIGINT', onSigint);
    process.on('SIGTERM', onSigterm);
    if (process.platform === 'win32') process.on('SIGBREAK', onSigint);
    process.on('exit', onExit);
    output.on?.('resize', redraw);
  }
  return session;
}
