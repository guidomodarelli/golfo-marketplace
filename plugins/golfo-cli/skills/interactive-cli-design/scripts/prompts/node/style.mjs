/**
 * Capacidades y pintura del stream donde se dibujan los prompts (stderr). Sigue el contrato de
 * `vivid-visual-output` (`references/terminal.md`, «Capacidades», «Modo agente» y «Kit de Node»): mismo orden de
 * señales y mismo formato de tema, así el `THEME` del proyecto se pasa tal cual.
 *
 * @module style
 */

const ESCAPE = '\x1b[';
export const RESET = `${ESCAPE}0m`;
const KEY_STYLE = `${ESCAPE}48;2;44;62;70m${ESCAPE}1m${ESCAPE}38;2;236;246;255m`;
const BOLD = `${ESCAPE}1m`;

/**
 * Tema por defecto, con la forma del kit de `vivid-visual-output`. Reemplazarlo por el carácter del proyecto.
 * @type {{ colors: Record<string, { rgb: number[], ansi256: number, ansi16: number }>, glyphs: Record<string, string> }}
 */
export const DEFAULT_THEME = Object.freeze({
  colors: {
    accent: { rgb: [94, 196, 182], ansi256: 79, ansi16: 36 },
    muted: { rgb: [138, 147, 166], ansi256: 102, ansi16: 90 },
    done: { rgb: [126, 211, 135], ansi256: 114, ansi16: 32 },
    warning: { rgb: [240, 196, 96], ansi256: 221, ansi16: 33 },
    error: { rgb: [244, 118, 118], ansi256: 210, ansi16: 31 },
  },
  glyphs: {
    question: '?',
    answered: '✓',
    pointer: '❯',
    checked: '◉',
    unchecked: '◯',
    error: '✗',
    other: '✎',
    secret: '•',
    caret: '▏',
  },
});

/** Glifos del modo plano: sin color, ASCII donde el glifo no se entiende solo. */
export const PLAIN_GLYPHS = Object.freeze({ answered: '+', error: 'x', checked: '[x]', unchecked: '[ ]' });

/** Señales de sesión de agente, como en `vivid-visual-output` («Modo agente»): [variable, valor esperado o null]. */
export const AGENT_ENVIRONMENT_SIGNALS = Object.freeze([
  ['AI_AGENT', null],
  ['CLAUDECODE', '1'],
  ['CODEX_SESSION_ID', null],
  ['CODEX_THREAD_ID', null],
  ['HERMES_AGENT', 'true'],
]);

/**
 * Variable que fuerza o apaga el modo agente de una herramienta: `release-status` → `RELEASE_STATUS_AGENT`.
 * @param {string} toolName
 * @returns {string}
 */
export function agentOverrideVariable(toolName) {
  return `${String(toolName).toUpperCase().replace(/[^A-Z0-9]+/g, '_')}_AGENT`;
}

const isTruthyFlag = (value) => value === '1' || value === 'true';
const isFalsyFlag = (value) => value === '0' || value === 'false';

/**
 * Si corre bajo un agente (Claude Code, Codex, Hermes), aunque haya pseudoconsola. `<TOOL>_AGENT` manda.
 * @param {string} toolName
 * @param {NodeJS.ProcessEnv} [env]
 * @returns {boolean}
 */
export function isAgentSession(toolName, env = process.env) {
  const override = (env[agentOverrideVariable(toolName)] ?? '').trim().toLowerCase();
  if (isFalsyFlag(override)) return false;
  if (isTruthyFlag(override)) return true;
  return AGENT_ENVIRONMENT_SIGNALS.some(([name, expected]) => {
    const value = (env[name] ?? '').trim().toLowerCase();
    return value !== '' && (expected === null || value === expected);
  });
}

/**
 * Si `CI` está definida y no vale `0` ni `false` (sin importar mayúsculas).
 * @param {NodeJS.ProcessEnv} env
 * @returns {boolean}
 */
export function isContinuousIntegration(env) {
  const value = (env.CI ?? '').trim().toLowerCase();
  return value !== '' && !isFalsyFlag(value);
}

/**
 * @typedef {'no-input' | 'not-a-terminal' | 'ci' | 'dumb-terminal' | 'agent'} PromptBlocker
 */

/**
 * Si se puede preguntar: stdin y el stream de dibujo son terminales, no se pasó `--no-input`, no es CI, `TERM`
 * no es `dumb` y no corre bajo un agente. `reason` dice qué lo impide, para el mensaje de exit 2.
 * @param {{ toolName: string, noInput?: boolean, input?: NodeJS.ReadStream, output?: NodeJS.WriteStream, env?: NodeJS.ProcessEnv }} options
 * @returns {{ allowed: boolean, reason: PromptBlocker | null }}
 */
export function promptAvailability({ toolName, noInput = false, input = process.stdin, output = process.stderr, env = process.env }) {
  if (noInput) return { allowed: false, reason: 'no-input' };
  if (!input.isTTY || !output.isTTY || typeof input.setRawMode !== 'function') return { allowed: false, reason: 'not-a-terminal' };
  if (isContinuousIntegration(env)) return { allowed: false, reason: 'ci' };
  if (env.TERM === 'dumb') return { allowed: false, reason: 'dumb-terminal' };
  if (isAgentSession(toolName, env)) return { allowed: false, reason: 'agent' };
  return { allowed: true, reason: null };
}

/**
 * Profundidad de color del stream: 1 (plano), 4, 8 o 24 bits, en el orden de «Capacidades».
 * @param {NodeJS.WriteStream} stream
 * @param {{ toolName: string, env?: NodeJS.ProcessEnv }} options
 * @returns {1 | 4 | 8 | 24}
 */
export function detectColorDepth(stream, { toolName, env = process.env }) {
  if (isAgentSession(toolName, env)) return 1;
  const forceColor = (env.FORCE_COLOR ?? '').trim().toLowerCase();
  if (env.NO_COLOR || env.TERM === 'dumb' || isFalsyFlag(forceColor)) return 1;
  if (forceColor) return { 1: 4, 2: 8, 3: 24 }[forceColor] ?? 4;
  if (isContinuousIntegration(env) || !stream.isTTY) return 1;
  // Node y Bun interpretan la presencia de CI como activa aunque el usuario la haya desactivado.
  const { CI: _inactiveCI, ...terminalEnv } = env;
  return typeof stream.getColorDepth === 'function' ? stream.getColorDepth(terminalEnv) : 4;
}

function colorCode(color, depth) {
  if (depth === 24) return `38;2;${color.rgb.join(';')}`;
  if (depth === 8) return `38;5;${color.ansi256}`;
  return String(color.ansi16);
}

/**
 * @typedef {object} Painter
 * @property {boolean} plain Sin color: los prompts se dibujan sin redibujar (menú numerado).
 * @property {Record<string, string>} glyphs Glifos del tema, o los de modo plano.
 * @property {(name: string, text: string, options?: { bold?: boolean }) => string} paint Pinta con un color del tema.
 * @property {(text: string, options?: { bold?: boolean }) => string} accent
 * @property {(text: string) => string} muted
 * @property {(text: string) => string} bold
 * @property {(key: string) => string} key Chip de una tecla de la leyenda.
 */

/**
 * Pintor de un tema para una profundidad de color. En profundidad 1 devuelve el texto tal cual.
 * @param {1 | 4 | 8 | 24} depth
 * @param {typeof DEFAULT_THEME} [theme]
 * @returns {Painter}
 */
export function createPainter(depth, theme = DEFAULT_THEME) {
  const plain = depth <= 1;
  const glyphs = plain ? { ...DEFAULT_THEME.glyphs, ...theme.glyphs, ...PLAIN_GLYPHS } : { ...DEFAULT_THEME.glyphs, ...theme.glyphs };
  const paint = (name, text, { bold = false } = {}) => {
    if (plain) return String(text);
    const color = theme.colors[name] ?? DEFAULT_THEME.colors[name];
    return `${bold ? BOLD : ''}${ESCAPE}${colorCode(color, depth)}m${text}${RESET}`;
  };
  return {
    plain,
    glyphs,
    paint,
    accent: (text, options) => paint('accent', text, options),
    muted: (text) => paint('muted', text),
    bold: (text) => (plain ? String(text) : `${BOLD}${text}${RESET}`),
    key: (key) => {
      if (plain) return `[${key}]`;
      return depth === 24 ? `${KEY_STYLE} ${key} ${RESET}` : paint('accent', ` ${key} `, { bold: true });
    },
  };
}
