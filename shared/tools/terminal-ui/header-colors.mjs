/**
 * Ajusta los colores del encabezado al fondo de la terminal, para que cualquier paleta se lea con cualquier efecto y
 * fuente. Funciones puras. Todo cambio va también en `header_colors.py`.
 */
import { DEFAULT_THEME, gradientColor, gradientStops, mix } from './effects.mjs';

/**
 * `fade` es hacia dónde se apaga un color, `ink` hacia dónde se enciende y `reference`, el fondo contra el que se mide: el
 * gris de los temas habituales, no el negro o el blanco puros, que darían más contraste del que hay.
 */
const BACKGROUNDS = Object.freeze({
  dark: { fade: [0, 0, 0], ink: [255, 255, 255], reference: [30, 30, 46] },
  light: { fade: [255, 255, 255], ink: [18, 22, 30], reference: [239, 241, 245] },
});
/** WCAG: 4,5 para texto y 3 para letras grandes. Un color apagado por un efecto dura un instante y le alcanza con menos. */
export const TEXT_CONTRAST = 4.5;
export const DIMMED_CONTRAST = 2.5;
/** Cuánto se apaga la luz en los efectos que respiran. */
const DIMMED_RATIO = 0.55;
const STEPS = 20;
/** Un destello se nota si se aparta esta distancia, en algún canal, de la mitad del degradado. */
const GLOW_DISTANCE = 70;
const GLOW_SAMPLES = 9;
const LIGHT_ANSI_COLORS = [7, 9, 10, 11, 12, 13, 14, 15];

/**
 * Manda `VIVID_BACKGROUND`; si no está, vale `COLORFGBG`, que escriben algunas terminales (Konsole, rxvt). Sin ninguna,
 * se supone oscuro.
 * @param {NodeJS.ProcessEnv} env
 * @returns {'light' | 'dark'}
 */
export function terminalBackground(env) {
  if (Object.hasOwn(BACKGROUNDS, env.VIVID_BACKGROUND ?? '')) return env.VIVID_BACKGROUND;
  const color = /;([0-9]+)$/.exec(env.COLORFGBG ?? '');
  return color && LIGHT_ANSI_COLORS.includes(Number(color[1])) ? 'light' : 'dark';
}

/** OSC 11: la terminal contesta su color de fondo como si fuera una tecla. Las que no lo tienen no contestan. */
export const BACKGROUND_QUERY = '\x1b]11;?\x07';
const BACKGROUND_REPLY = /^\x1b\]11;rgba?:([0-9a-f]{1,4})\/([0-9a-f]{1,4})\/([0-9a-f]{1,4})/i;

/**
 * El fondo según la respuesta de la terminal, o `null` si la secuencia es otra cosa.
 * @param {string} sequence
 * @returns {'light' | 'dark' | null}
 */
export function reportedBackground(sequence) {
  const reply = BACKGROUND_REPLY.exec(sequence);
  if (!reply) return null;
  const color = reply.slice(1).map(channel => parseInt(channel, 16) * 255 / (16 ** channel.length - 1));
  return contrastRatio(color, BACKGROUNDS.light.ink) > contrastRatio(color, BACKGROUNDS.dark.ink) ? 'light' : 'dark';
}

function luminance(rgb) {
  const [red, green, blue] = rgb.map(channel => (channel / 255 <= 0.03928 ? channel / 255 / 12.92 : ((channel / 255 + 0.055) / 1.055) ** 2.4));
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

/** Contraste WCAG entre dos colores, de 1 a 21. */
export function contrastRatio(first, second) {
  const levels = [luminance(first), luminance(second)];
  return (Math.max(...levels) + 0.05) / (Math.min(...levels) + 0.05);
}

/**
 * El color más parecido que se lee sobre ese fondo. Primero cambia la luz y conserva el tono; recién después lo mezcla con
 * la tinta.
 * @param {number[]} rgb
 * @param {'light' | 'dark'} background
 * @param {number} [minimum]
 * @returns {number[]}
 */
export function legible(rgb, background, minimum = TEXT_CONTRAST) {
  const { ink, reference } = BACKGROUNDS[background];
  const peak = Math.max(...rgb);
  const vivid = background === 'dark' && peak ? mix([0, 0, 0], rgb, 255 / peak) : rgb;
  for (const [source, target] of [[rgb, vivid], [vivid, ink]]) {
    for (let step = 0; step <= STEPS; step += 1) {
      const candidate = mix(source, target, step / STEPS);
      if (contrastRatio(candidate, reference) >= minimum) return candidate;
    }
  }
  return ink;
}

/** La luz de los efectos. Sobre un degradado casi del mismo color que el destello, pasa a ser una sombra. */
function glowOf(gradient, highlight, background) {
  const samples = Array.from({ length: GLOW_SAMPLES }, (_, index) => gradientColor(gradient, index / (GLOW_SAMPLES - 1)));
  const close = samples.filter(color => Math.max(...color.map((channel, index) => Math.abs(channel - highlight[index]))) < GLOW_DISTANCE);
  if (close.length * 2 <= GLOW_SAMPLES) return highlight;
  return legible(mix(BACKGROUNDS[background].fade, gradient[0], 0.45), background, DIMMED_CONTRAST);
}

/** El mismo tema con cada color legible sobre el fondo: degradado, luz de los efectos, brasas y textos. */
export function readableTheme(project, background = 'dark') {
  const theme = { ...DEFAULT_THEME, ...project };
  const { fade, ink } = BACKGROUNDS[background];
  const gradient = gradientStops(theme).map(stop => legible(stop, background));
  const highlight = background === 'dark' ? legible(theme.highlight, background) : ink;
  // Una captura trae miles de celdas con unos pocos colores.
  const adapted = new Map();
  const adapt = (color) => {
    const key = color.join();
    if (!adapted.has(key)) adapted.set(key, legible(color, background, DIMMED_CONTRAST));
    return adapted.get(key);
  };
  return {
    ...theme, adapt, background, fade, ink, gradient, key: theme.highlight, highlight, glow: glowOf(gradient, highlight, background),
    dimmed: gradient.map(stop => legible(mix(fade, stop, DIMMED_RATIO), background, DIMMED_CONTRAST)),
    accent: legible(theme.accent, background), muted: legible(theme.muted, background),
    ember: theme.ember.map(color => legible(color, background)),
  };
}
