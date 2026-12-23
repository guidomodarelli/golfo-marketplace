import { isAgentSession, isContinuousIntegration, isFalsyFlag } from './terminal-env.mjs';
export { AGENT_ENVIRONMENT_SIGNALS, agentOverrideVariable, isAgentSession, isContinuousIntegration } from './terminal-env.mjs';

import { legible } from './header-colors.mjs';
import { themedKey } from './terminal-ui.mjs';
/**
 * Capacidades y pintura del stream donde se dibujan los prompts (stderr). Sigue el contrato de
 * `vivid-visual-output` (`references/terminal.md`, «Capacidades», «Modo agente» y «Kit de Node»): mismo orden de
 * señales y mismo formato de tema, así el `THEME` del proyecto se pasa tal cual.
 *
 * @module style
 */

const ESCAPE = '\x1b[';
export const RESET = `${ESCAPE}0m`;
const BOLD = `${ESCAPE}1m`;
/** Blanco sobre rojo en los 16 colores básicos: se ve igual en cualquier profundidad. */
const DANGER = `${ESCAPE}1;97;41m`;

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

/** El cubo de 256 colores: seis niveles por canal desde el índice 16. */
const cubeLevel = channel => (channel < 48 ? 0 : channel < 115 ? 1 : Math.floor((channel - 35) / 40));

/**
 * El tema con cada color oscurecido lo justo para leerse sobre un fondo claro. En uno oscuro queda como está. Los 16 colores
 * básicos los define la terminal y no se tocan.
 * @param {typeof DEFAULT_THEME} theme
 * @param {'light' | 'dark'} background
 */
export function themeForBackground(theme, background) {
  if (background !== 'light') return theme;
  const colors = { ...DEFAULT_THEME.colors, ...theme.colors };
  return { ...theme, colors: Object.fromEntries(Object.entries(colors).map(([name, color]) => {
    const rgb = legible(color.rgb, background);
    const [red, green, blue] = rgb.map(cubeLevel);
    return [name, { ...color, rgb, ansi256: 16 + 36 * red + 6 * green + blue }];
  })) };
}

/**
 * @typedef {object} Painter
 * @property {boolean} plain Sin color: los prompts se dibujan sin redibujar (menú numerado).
 * @property {Record<string, string>} glyphs Glifos del tema, o los de modo plano.
 * @property {(name: string, text: string, options?: { bold?: boolean }) => string} paint Pinta con un color del tema.
 * @property {(text: string, options?: { bold?: boolean }) => string} accent
 * @property {(text: string) => string} muted
 * @property {(text: string) => string} bold
 * @property {(text: string) => string} danger Cartel de un entorno peligroso, como producción.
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
    danger: (text) => (plain ? `│ ${text} │` : `${DANGER} ${text} ${RESET}`),
    key: key => themedKey(key, depth, text => paint('accent', text, { bold: true })),
  };
}
