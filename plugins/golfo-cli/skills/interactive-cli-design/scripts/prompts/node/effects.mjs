/**
 * Efectos del lanzador: el wordmark en medios bloques, sus tamaños y las animaciones que se ofrecen en la
 * galería. Lo usan `gallery.mjs` (para elegir) y `pinned-header.mjs` (para animar el encabezado fijo y cambiarlo con
 * Ctrl+E). También lo usa la sesión de prompts. Node sin dependencias obligatorias.
 *
 * La galería ofrece también los efectos de ttfx cuando está instalado.
 */

import { MOTIONS, lightPattern } from './header-motion.mjs';
import { screensaverAnimation, screensaverNames } from './screensaver.mjs';
import { stripVTControlCharacters } from 'node:util';

export const ESCAPE = '\x1b[';
export const RESET = `${ESCAPE}0m`;
/** Un cuadro cada 40 ms: fluido sin cargar la terminal. */
export const FRAME_MS = 40;
/** El encabezado usa el ancho de la terminal hasta este tope. */
export const MAXIMUM_HEADER_COLUMNS = 120;
/** Debajo de este ancho el wordmark queda en 2 filas (tamaño 1). */
export const MINIMUM_COLUMNS_FOR_LARGE = 80;
export const LARGEST_SIZE = 3;

/** El degradé del wordmark por defecto: un arcoíris, de rojo a violeta, en diagonal. */
export const RAINBOW_GRADIENT = Object.freeze([
  [255, 95, 95], [255, 165, 70], [250, 220, 90], [110, 215, 120], [80, 200, 230], [110, 140, 255], [190, 120, 255],
]);

/**
 * Tema por defecto. El degradé del wordmark es `gradient`, una lista de 2 o más colores [r, g, b] que se recorre en
 * diagonal (por defecto, el arcoíris); `gradientFrom` y `gradientTo` siguen valiendo para un degradé de dos colores.
 * Cada proyecto pasa sus colores (paso «Fijar el carácter» de la skill) con `createTheme`, que completa el resto.
 */
export const DEFAULT_THEME = Object.freeze({
  gradient: RAINBOW_GRADIENT,
  gradientFrom: RAINBOW_GRADIENT[0],
  gradientTo: RAINBOW_GRADIENT[RAINBOW_GRADIENT.length - 1],
  highlight: [236, 246, 255],
  accent: [94, 196, 182],
  muted: [138, 147, 166],
  ember: [[255, 196, 120], [255, 140, 90], [240, 90, 80]],
});

/**
 * Tema del proyecto: los colores que pasa, completados con los del tema por defecto. Con `gradientFrom` o
 * `gradientTo` y sin `gradient`, el degradé es de esos dos colores, no el arcoíris.
 */
export function createTheme(overrides = {}) {
  const theme = { ...DEFAULT_THEME, ...overrides };
  if (!overrides.gradient && (overrides.gradientFrom || overrides.gradientTo)) theme.gradient = [theme.gradientFrom, theme.gradientTo];
  return Object.freeze(theme);
}

/** Los colores del degradé de un tema: `gradient`, o si no `gradientFrom` y `gradientTo`. */
export function gradientStops(theme) {
  return theme.gradient ?? [theme.gradientFrom, theme.gradientTo];
}

/** El color en `ratio` (de 0 a 1) de un degradé de varios colores, repartidos en tramos iguales. */
export function gradientColor(stops, ratio) {
  const segment = Math.max(0, Math.min(1, ratio)) * (stops.length - 1);
  const index = Math.min(Math.floor(segment), stops.length - 2);
  return mix(stops[index], stops[index + 1], segment - index);
}

// Fuente de bloques de 2 filas, la misma de los kits de terminal.md. Cada celda son 2 píxeles de alto.
const WORDMARK_FONT = {
  a: ['▄▀█', '█▀█'], b: ['█▄▄', '█▄█'], c: ['█▀▀', '█▄▄'], d: ['█▀▄', '█▄▀'], e: ['█▀▀', '██▄'],
  f: ['█▀▀', '█▀ '], g: ['█▀▀', '█▄█'], h: ['█ █', '█▀█'], i: ['█', '█'], j: ['  █', '█▄█'],
  k: ['█▄▀', '█ █'], l: ['█  ', '█▄▄'], m: ['█▀▄▀█', '█ ▀ █'], n: ['█▄ █', '█ ▀█'], o: ['█▀█', '█▄█'],
  p: ['█▀█', '█▀▀'], q: ['█▀█', '▀▀█'], r: ['█▀█', '█▀▄'], s: ['█▀', '▄█'], t: ['▀█▀', ' █ '],
  u: ['█ █', '█▄█'], v: ['█ █', '▀▄▀'], w: ['█ █ █', '▀▄▀▄▀'], x: ['▀▄▀', '█ █'], y: ['█▄█', ' █ '],
  z: ['▀█', '█▄'], 0: ['█▀█', '█▄█'], 1: ['▄█', ' █'], 2: ['▀█', '█▄'], 3: ['▀▀█', '▄██'],
  4: ['█ █', '▀▀█'], 5: ['█▀', '▄█'], 6: ['█▄▄', '█▄█'], 7: ['▀▀█', '  █'], 8: ['███', '█▄█'],
  9: ['█▀█', '▀▀█'], '-': ['▄▄', '  '], _: ['  ', '▄▄'], '.': [' ', '▄'], ' ': ['  ', '  '],
};

/** true si el nombre se puede dibujar con la fuente (letras, dígitos, `-`, `_`, `.` y espacios). */
export function canDrawWordmark(name) {
  return name.length > 0 && [...name.toLowerCase()].every((character) => character in WORDMARK_FONT);
}

/** Mapa de píxeles del nombre (true = lleno), escalado `size` veces en los dos ejes. */
export function wordmarkBitmap(name, size) {
  const glyphs = [...name.toLowerCase()].map((character) => WORDMARK_FONT[character] ?? WORDMARK_FONT[' ']);
  const rows = [0, 1].map((row) => glyphs.map((glyph) => glyph[row]).join(' '));
  const base = [];
  for (const row of rows) {
    base.push([...row].map((cell) => cell === '▀' || cell === '█'));
    base.push([...row].map((cell) => cell === '▄' || cell === '█'));
  }
  return base.flatMap((pixelRow) => {
    const wide = pixelRow.flatMap((pixel) => Array(size).fill(pixel));
    return Array.from({ length: size }, () => wide);
  });
}

const clamp = (value) => Math.max(0, Math.min(255, Math.round(value)));
export const mix = (from, to, ratio) => from.map((channel, index) => clamp(channel + (to[index] - channel) * ratio));
/** Apaga un color hacia el fondo de la terminal: 0 es el fondo y 1, el color entero. */
const fade = (theme, rgb, light) => mix(theme.fade ?? [0, 0, 0], rgb, light);
/** La luz de los efectos. `readableTheme` elige una que se note sobre el degradado. */
const glowOf = (theme) => theme.glow ?? theme.highlight;
export const foreground = (rgb) => `${ESCAPE}38;2;${rgb.join(';')}m`;
const background = (rgb) => `${ESCAPE}48;2;${rgb.join(';')}m`;

/**
 * Lienzo: el wordmark con un margen alrededor para las partículas. `cellRows` y `cellColumns` son lo que ocupa en
 * la terminal.
 */
export function createCanvas(bitmap, marginRows, marginColumns, size = 1) {
  const pixelHeight = bitmap.length;
  const pixelWidth = bitmap[0].length;
  return {
    size,
    pixelHeight,
    pixelWidth,
    marginRows,
    marginColumns,
    cellRows: pixelHeight / 2 + marginRows * 2,
    cellColumns: pixelWidth + marginColumns * 2,
    lit: (x, y) => y >= 0 && y < pixelHeight && x >= 0 && x < pixelWidth && bitmap[y][x],
  };
}

/**
 * Pinta un cuadro: `pixelColor(x, y)` da el color de un píxel lleno (o null para apagarlo) y `particleAt(column, row)`
 * la partícula de una celda vacía (`{ glyph, rgb }` o null). Devuelve una línea por fila del lienzo.
 */
export function renderFrame(canvas, pixelColor, particleAt = () => null) {
  const lines = [];
  for (let row = 0; row < canvas.cellRows; row += 1) {
    let line = '';
    for (let column = 0; column < canvas.cellColumns; column += 1) {
      const x = column - canvas.marginColumns;
      const topY = (row - canvas.marginRows) * 2;
      const top = canvas.lit(x, topY) ? pixelColor(x, topY) : null;
      const bottom = canvas.lit(x, topY + 1) ? pixelColor(x, topY + 1) : null;
      const glyph = canvas.glyphs?.[row - canvas.marginRows]?.[x];
      if (glyph && glyph !== ' ' && (top || bottom)) line += `${foreground(top && bottom ? mix(top, bottom, 0.5) : top ?? bottom)}${glyph}${RESET}`;
      else if (top && bottom) line += top.join() === bottom.join() ? `${foreground(top)}█${RESET}` : `${foreground(top)}${background(bottom)}▀${RESET}`;
      else if (top) line += `${foreground(top)}▀${RESET}`;
      else if (bottom) line += `${foreground(bottom)}▄${RESET}`;
      else {
        const particle = particleAt(column, row);
        line += particle ? `${foreground(particle.rgb)}${particle.glyph}${RESET}` : ' ';
      }
    }
    lines.push(line);
  }
  return lines;
}

const gradientAt = (canvas, stops, x, y) => gradientColor(stops, (x / Math.max(1, canvas.pixelWidth - 1) + y / Math.max(1, canvas.pixelHeight - 1)) / 2);

// ── Efectos ──────────────────────────────────────────────────────────────────────────────────────────────────
// Cada efecto declara su margen [filas, columnas] y `create(canvas, theme)` devuelve `{ frame(milisegundos) }`.
// `quieto` es el degradé sin animación: el estado final de todos, y lo que se dibuja sin animación posible.

const nativeNames = screensaverNames();

/** El texto de entrada sale de la misma máscara que las animaciones propias, sin bordes ni ANSI. */
function createNativeEffect(name, canvas, theme) {
  const still = EFFECTS.quieto.create(canvas, theme).frame(0);
  const text = still.slice(canvas.marginRows, canvas.marginRows + canvas.pixelHeight / 2)
    .map((row) => [...stripVTControlCharacters(row)].slice(canvas.marginColumns, canvas.marginColumns + canvas.pixelWidth).join('')).join('\n');
  const animation = screensaverAnimation(name, text, canvas.cellRows, canvas.cellColumns, (ratio) => gradientColor(gradientStops(theme), ratio),
    { fade: theme.fade, ink: theme.ink, adapt: theme.adapt });
  return { frame: (time) => animation?.frame(time) ?? still };
}

function createMotion(motion, canvas, theme) {
  const sample = lightPattern(motion, canvas.pixelWidth, canvas.pixelHeight);
  const colors = stops => Array.from({ length: canvas.pixelHeight }, (_, y) =>
    Array.from({ length: canvas.pixelWidth }, (_, x) => gradientAt(canvas, stops, x, y)));
  const base = colors(gradientStops(theme));
  const dimmed = colors(theme.dimmed ?? gradientStops(theme).map(stop => fade(theme, stop, 0.55)));
  return {
    frame(time) {
      const intensity = sample(time);
      return renderFrame(canvas, (x, y) => {
        const light = intensity(x, y);
        const color = base[y][x];
        if (motion.mode === 'breathe') return mix(dimmed[y][x], color, light);
        if (motion.mode === 'flow') return mix(color, gradientColor(gradientStops(theme), light), 0.72);
        return mix(color, glowOf(theme), light * 0.85);
      });
    },
  };
}

export const EFFECTS = Object.freeze({
  ...Object.fromEntries(Object.entries(MOTIONS).map(([name, motion]) => [name, {
    description: motion.description, create: (canvas, theme) => createMotion(motion, canvas, theme),
  }])),
  ...Object.fromEntries(nativeNames.map((name) => [name, {
    description: 'Salvapantallas de Omarchy', margin: [2, 4],
    create: (canvas, theme) => createNativeEffect(name, canvas, theme),
  }])),
  quieto: {
    description: 'Sin animación: solo el degradé',
    create: (canvas, theme) => ({ frame: () => renderFrame(canvas, (x, y) => gradientAt(canvas, gradientStops(theme), x, y)) }),
  },

  chispas: {
    description: 'Destellos sueltos sobre las letras y estrellitas alrededor',
    margin: [1, 3],
    create: (canvas, theme, random) => {
      const sparks = new Map();
      let stars = [];
      return {
        frame: (time) => {
          if (random() < 0.9) {
            const x = Math.floor(random() * canvas.pixelWidth);
            const y = Math.floor(random() * canvas.pixelHeight);
            if (canvas.lit(x, y)) sparks.set(`${x},${y}`, time);
          }
          if (random() < 0.35) {
            stars.push({ column: Math.floor(random() * canvas.cellColumns), row: Math.floor(random() * canvas.cellRows), born: time });
          }
          stars = stars.filter((star) => time - star.born < 700);
          const starAge = new Map(stars.map((star) => [`${star.column},${star.row}`, (time - star.born) / 700]));
          return renderFrame(
            canvas,
            (x, y) => {
              const sparkTime = sparks.get(`${x},${y}`);
              const glow = sparkTime === undefined ? 0 : Math.max(0, 1 - (time - sparkTime) / 450);
              if (glow === 0) sparks.delete(`${x},${y}`);
              return mix(gradientAt(canvas, gradientStops(theme), x, y), glowOf(theme), glow);
            },
            (column, row) => {
              const age = starAge.get(`${column},${row}`);
              if (age === undefined) return null;
              const glyph = age < 0.25 ? '·' : age < 0.5 ? '✦' : age < 0.75 ? '✧' : '·';
              return { glyph, rgb: mix(glowOf(theme), gradientStops(theme).at(-1), age) };
            },
          );
        },
      };
    },
  },

  brasas: {
    description: 'Brasas que suben desde abajo y se apagan',
    margin: [2, 3],
    create: (canvas, theme, random) => {
      let embers = [];
      return {
        frame: (time) => {
          for (let spawn = 0; spawn < 2; spawn += 1) {
            if (random() < 0.7) {
              embers.push({ column: random() * canvas.cellColumns, row: canvas.cellRows - 0.01, speed: 0.08 + random() * 0.12, drift: (random() - 0.5) * 0.12, born: time });
            }
          }
          for (const ember of embers) {
            ember.row -= ember.speed;
            ember.column += ember.drift;
          }
          embers = embers.filter((ember) => ember.row >= 0 && time - ember.born < 2600);
          const emberAt = new Map(embers.map((ember) => [`${Math.round(ember.column)},${Math.floor(ember.row)}`, ember]));
          const flicker = (Math.sin(time / 90) + 1) / 2;
          return renderFrame(
            canvas,
            (x, y) => mix(gradientAt(canvas, gradientStops(theme), x, y), theme.ember[0], (y / canvas.pixelHeight) * 0.25 * flicker),
            (column, row) => {
              const ember = emberAt.get(`${column},${row}`);
              if (!ember) return null;
              const life = 1 - ember.row / canvas.cellRows;
              const glyph = life < 0.3 ? '•' : life < 0.7 ? '∙' : '·';
              const rgb = life < 0.4 ? theme.ember[0] : life < 0.75 ? theme.ember[1] : theme.ember[2];
              return { glyph, rgb: fade(theme, rgb, 1 - life * 0.6) };
            },
          );
        },
      };
    },
  },

  estrellas: {
    description: 'Un campo de estrellas pasa por detrás',
    margin: [1, 4],
    create: (canvas, theme, random) => {
      const stars = Array.from({ length: Math.round(canvas.cellColumns * canvas.cellRows * 0.06) }, () => ({
        column: random() * canvas.cellColumns,
        row: Math.floor(random() * canvas.cellRows),
        depth: 0.3 + random() * 0.7,
      }));
      return {
        frame: () => {
          for (const star of stars) {
            star.column -= star.depth * 0.9;
            if (star.column < 0) {
              star.column += canvas.cellColumns;
              star.row = Math.floor(random() * canvas.cellRows);
            }
          }
          const starAt = new Map(stars.map((star) => [`${Math.floor(star.column)},${star.row}`, star]));
          return renderFrame(
            canvas,
            (x, y) => gradientAt(canvas, gradientStops(theme), x, y),
            (column, row) => {
              const star = starAt.get(`${column},${row}`);
              if (!star) return null;
              return { glyph: star.depth > 0.75 ? '✦' : star.depth > 0.5 ? '•' : '·', rgb: fade(theme, glowOf(theme), 0.35 + star.depth * 0.6) };
            },
          );
        },
      };
    },
  },

  aparicion: {
    description: 'Las letras caen columna por columna y después brillan',
    create: (canvas, theme, random) => {
      const delays = Array.from({ length: canvas.pixelWidth }, (_, x) => x * 14 + random() * 120);
      const cycleMs = delays.length * 14 + 2600; // cae, brilla y vuelve a caer
      return {
        frame: (elapsed) => renderFrame(canvas, (x, y) => {
          const time = elapsed % cycleMs;
          const progress = (time - delays[x]) / 260;
          if (progress < 0) return null;
          if (y > progress * canvas.pixelHeight * 1.3) return null;
          const fresh = Math.max(0, 1 - (time - delays[x] - 260) / 500);
          return mix(gradientAt(canvas, gradientStops(theme), x, y), glowOf(theme), Math.min(1, fresh));
        }),
      };
    },
  },

  escaner: {
    description: 'Una línea de escaneo recorre las letras con interferencia',
    create: (canvas, theme, random) => ({
      frame: (time) => {
        const position = (time / 18) % (canvas.pixelWidth + 20) - 10;
        return renderFrame(canvas, (x, y) => {
          const distance = Math.abs(x - position);
          if (distance < 1) return glowOf(theme);
          if (distance < 4 && random() < 0.25) return null;
          const trail = x < position ? Math.max(0, 1 - (position - x) / 14) : 0;
          return mix(gradientAt(canvas, gradientStops(theme), x, y), theme.accent, trail * 0.6);
        });
      },
    }),
  },

  ola: {
    description: 'Una ola de luz sube y baja por las letras',
    create: (canvas, theme) => ({
      frame: (time) => renderFrame(canvas, (x, y) => {
        const crest = ((Math.sin(x / 5 - time / 180) + 1) / 2) * canvas.pixelHeight;
        const closeness = Math.max(0, 1 - Math.abs(y - crest) / (canvas.pixelHeight * 0.45));
        return mix(gradientAt(canvas, gradientStops(theme), x, y), glowOf(theme), closeness * 0.8);
      }),
    }),
  },

  brillo: {
    description: 'Una franja clara cruza en diagonal (el de los kits)',
    create: (canvas, theme) => {
      const span = canvas.pixelWidth + canvas.pixelHeight;
      const band = 7 * Math.max(1, canvas.pixelHeight / 4);
      const cycle = (span + band * 2) * 1.6;
      return {
        frame: (time) => {
          const center = (((time / FRAME_MS) * 2 * (canvas.pixelHeight / 4)) % cycle) - band;
          return renderFrame(canvas, (x, y) => {
            const closeness = Math.max(0, 1 - Math.abs(x + y - center) / band);
            return mix(gradientAt(canvas, gradientStops(theme), x, y), glowOf(theme), closeness ** 2);
          });
        },
      };
    },
  },
});

/** Los efectos que se ofrecen, en el orden de la galería y de Ctrl+E. */
export const LAUNCHER_EFFECTS = Object.freeze(['chispas', 'brasas', 'estrellas', 'aparicion', 'escaner', 'ola', 'brillo', ...Object.keys(MOTIONS), ...nativeNames]);

/**
 * El margen más grande entre los efectos ofrecidos, en filas y en columnas: con él, todos ocupan el mismo lienzo y
 * cambiar de efecto no mueve el wordmark ni de alto ni de costado.
 */
export const UNIFORM_MARGIN_ROWS = Math.max(...LAUNCHER_EFFECTS.map((effectName) => (EFFECTS[effectName].margin ?? [0, 0])[0]));
export const UNIFORM_MARGIN_COLUMNS = Math.max(...LAUNCHER_EFFECTS.map((effectName) => (EFFECTS[effectName].margin ?? [0, 0])[1]));

/** Ancho del encabezado: el de la terminal (80 si no se sabe), con tope en MAXIMUM_HEADER_COLUMNS. */
export function headerWidth(terminalColumns) {
  return Math.min(terminalColumns || 80, MAXIMUM_HEADER_COLUMNS);
}

/**
 * El lienzo más grande (hasta `requestedSize`) que entra en el ancho del encabezado. Debajo de 80 columnas queda en
 * tamaño 1 (2 filas). Con `uniformSize`, todos los efectos usan el mismo lienzo (mismo alto y mismo ancho, con el wordmark
 * en el mismo lugar): para el encabezado fijo con F2 y para la galería. `uniformRows` es su nombre anterior.
 * Con `compact`, sin filas de margen de partículas: para el lanzador de arranque, que queda en 2 filas.
 * Devuelve null si ni el tamaño 1 entra: ahí va la línea de texto del lanzador.
 */
export function fittingCanvas(name, effectName, { terminalColumns, requestedSize = LARGEST_SIZE, uniformRows = false, uniformSize = uniformRows, compact = false } = {}) {
  const width = headerWidth(terminalColumns);
  const [effectMarginRows, effectMarginColumnsOwn] = EFFECTS[effectName].margin ?? [0, 0];
  const marginRows = compact ? 0 : uniformSize ? UNIFORM_MARGIN_ROWS : effectMarginRows;
  const effectMarginColumns = uniformSize ? UNIFORM_MARGIN_COLUMNS : effectMarginColumnsOwn;
  const largestAllowed = width < MINIMUM_COLUMNS_FOR_LARGE ? 1 : Math.min(requestedSize, LARGEST_SIZE);
  for (let size = largestAllowed; size >= 1; size -= 1) {
    for (const marginColumns of [effectMarginColumns, 0]) {
      const canvas = createCanvas(wordmarkBitmap(name, size), marginRows, marginColumns, size);
      if (canvas.cellColumns <= width) return canvas;
    }
  }
  return null;
}

/**
 * La animación de un efecto sobre un lienzo, con el tema del proyecto. `random` reemplaza a `Math.random`: con
 * `createSeededRandom` los cuadros se repiten, y así los compara el test de paridad con la versión de Python.
 */
export function createAnimation(effectName, canvas, theme = DEFAULT_THEME, { random = Math.random } = {}) {
  const effect = EFFECTS[effectName];
  if (!effect) throw new Error(`launcher/effects:createAnimation: efecto desconocido «${effectName}». Efectos: ${LAUNCHER_EFFECTS.join(', ')}.`);
  return effect.create(canvas, theme, random);
}

/**
 * Números pseudoaleatorios en [0, 1) a partir de una semilla (mulberry32): la misma semilla da la misma serie en
 * Node y en Python (`seeded_random`), con aritmética de 32 bits.
 */
export function createSeededRandom(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}

/** Columnas que ocupa un texto en la terminal, sin contar los escapes de color ni de cursor. */
export function visibleWidth(text) {
  return [...stripVTControlCharacters(text)].length;
}

/**
 * Filas físicas que ocupan unas líneas en una terminal de `columns` columnas: una línea más ancha se parte en varias.
 * Quien redibuja una pregunta en su lugar sube esta cantidad de filas, no la cantidad de líneas.
 */
export function physicalRows(lines, columns) {
  const width = Math.max(1, columns || 80);
  return lines.reduce((total, line) => total + Math.max(1, Math.ceil(visibleWidth(line) / width)), 0);
}
