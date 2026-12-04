/**
 * Efectos del lanzador: el wordmark en medios bloques, sus tamaños y las siete animaciones que se ofrecen en la
 * galería. Lo usan `gallery.mjs` (para elegir) y `pinned-header.mjs` (para animar el encabezado fijo y cambiarlo con
 * F2). Sin dependencias: solo Node.
 *
 * Reglas de tamaño y de ancho: references/launcher.md («Tamaño y ancho»).
 */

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

/**
 * Tema de ejemplo: solo muestra la forma. Cada proyecto pasa el suyo (paso «Fijar el carácter» de la skill) con
 * `createTheme`, que completa lo que falte con estos valores.
 */
export const DEFAULT_THEME = Object.freeze({
  gradientFrom: [94, 196, 182],
  gradientTo: [122, 140, 255],
  highlight: [236, 246, 255],
  accent: [94, 196, 182],
  muted: [138, 147, 166],
  ember: [[255, 196, 120], [255, 140, 90], [240, 90, 80]],
});

/** Tema del proyecto: los colores que pasa, completados con los del tema de ejemplo. */
export function createTheme(overrides = {}) {
  return Object.freeze({ ...DEFAULT_THEME, ...overrides });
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
const scaleRgb = (rgb, factor) => rgb.map((channel) => clamp(channel * factor));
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
      if (top && bottom) line += top.join() === bottom.join() ? `${foreground(top)}█${RESET}` : `${foreground(top)}${background(bottom)}▀${RESET}`;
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

const gradientAt = (canvas, theme, x, y) => mix(theme.gradientFrom, theme.gradientTo, (x + y) / (canvas.pixelWidth + canvas.pixelHeight));

// ── Efectos ──────────────────────────────────────────────────────────────────────────────────────────────────
// Cada efecto declara su margen [filas, columnas] y `create(canvas, theme)` devuelve `{ frame(milisegundos) }`.
// `quieto` es el degradé sin animación: el estado final de todos, y lo que se dibuja sin animación posible.

export const EFFECTS = Object.freeze({
  quieto: {
    description: 'Sin animación: solo el degradé',
    create: (canvas, theme) => ({ frame: () => renderFrame(canvas, (x, y) => gradientAt(canvas, theme, x, y)) }),
  },

  chispas: {
    description: 'Destellos sueltos sobre las letras y estrellitas alrededor',
    margin: [1, 3],
    create: (canvas, theme) => {
      const sparks = new Map();
      let stars = [];
      return {
        frame: (time) => {
          if (Math.random() < 0.9) {
            const x = Math.floor(Math.random() * canvas.pixelWidth);
            const y = Math.floor(Math.random() * canvas.pixelHeight);
            if (canvas.lit(x, y)) sparks.set(`${x},${y}`, time);
          }
          if (Math.random() < 0.35) {
            stars.push({ column: Math.floor(Math.random() * canvas.cellColumns), row: Math.floor(Math.random() * canvas.cellRows), born: time });
          }
          stars = stars.filter((star) => time - star.born < 700);
          const starAge = new Map(stars.map((star) => [`${star.column},${star.row}`, (time - star.born) / 700]));
          return renderFrame(
            canvas,
            (x, y) => {
              const sparkTime = sparks.get(`${x},${y}`);
              const glow = sparkTime === undefined ? 0 : Math.max(0, 1 - (time - sparkTime) / 450);
              if (glow === 0) sparks.delete(`${x},${y}`);
              return mix(gradientAt(canvas, theme, x, y), theme.highlight, glow);
            },
            (column, row) => {
              const age = starAge.get(`${column},${row}`);
              if (age === undefined) return null;
              const glyph = age < 0.25 ? '·' : age < 0.5 ? '✦' : age < 0.75 ? '✧' : '·';
              return { glyph, rgb: mix(theme.highlight, theme.gradientTo, age) };
            },
          );
        },
      };
    },
  },

  brasas: {
    description: 'Brasas que suben desde abajo y se apagan',
    margin: [2, 3],
    create: (canvas, theme) => {
      let embers = [];
      return {
        frame: (time) => {
          for (let spawn = 0; spawn < 2; spawn += 1) {
            if (Math.random() < 0.7) {
              embers.push({ column: Math.random() * canvas.cellColumns, row: canvas.cellRows - 0.01, speed: 0.08 + Math.random() * 0.12, drift: (Math.random() - 0.5) * 0.12, born: time });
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
            (x, y) => mix(gradientAt(canvas, theme, x, y), theme.ember[0], (y / canvas.pixelHeight) * 0.25 * flicker),
            (column, row) => {
              const ember = emberAt.get(`${column},${row}`);
              if (!ember) return null;
              const life = 1 - ember.row / canvas.cellRows;
              const glyph = life < 0.3 ? '•' : life < 0.7 ? '∙' : '·';
              const rgb = life < 0.4 ? theme.ember[0] : life < 0.75 ? theme.ember[1] : theme.ember[2];
              return { glyph, rgb: scaleRgb(rgb, 1 - life * 0.6) };
            },
          );
        },
      };
    },
  },

  estrellas: {
    description: 'Un campo de estrellas pasa por detrás',
    margin: [1, 4],
    create: (canvas, theme) => {
      const stars = Array.from({ length: Math.round(canvas.cellColumns * canvas.cellRows * 0.06) }, () => ({
        column: Math.random() * canvas.cellColumns,
        row: Math.floor(Math.random() * canvas.cellRows),
        depth: 0.3 + Math.random() * 0.7,
      }));
      return {
        frame: () => {
          for (const star of stars) {
            star.column -= star.depth * 0.9;
            if (star.column < 0) {
              star.column += canvas.cellColumns;
              star.row = Math.floor(Math.random() * canvas.cellRows);
            }
          }
          const starAt = new Map(stars.map((star) => [`${Math.floor(star.column)},${star.row}`, star]));
          return renderFrame(
            canvas,
            (x, y) => gradientAt(canvas, theme, x, y),
            (column, row) => {
              const star = starAt.get(`${column},${row}`);
              if (!star) return null;
              return { glyph: star.depth > 0.75 ? '✦' : star.depth > 0.5 ? '•' : '·', rgb: scaleRgb(theme.highlight, 0.35 + star.depth * 0.6) };
            },
          );
        },
      };
    },
  },

  aparicion: {
    description: 'Las letras caen columna por columna y después brillan',
    create: (canvas, theme) => {
      const delays = Array.from({ length: canvas.pixelWidth }, (_, x) => x * 14 + Math.random() * 120);
      const cycleMs = delays.length * 14 + 2600; // cae, brilla y vuelve a caer
      return {
        frame: (elapsed) => renderFrame(canvas, (x, y) => {
          const time = elapsed % cycleMs;
          const progress = (time - delays[x]) / 260;
          if (progress < 0) return null;
          if (y > progress * canvas.pixelHeight * 1.3) return null;
          const fresh = Math.max(0, 1 - (time - delays[x] - 260) / 500);
          return mix(gradientAt(canvas, theme, x, y), theme.highlight, Math.min(1, fresh));
        }),
      };
    },
  },

  escaner: {
    description: 'Una línea de escaneo recorre las letras con interferencia',
    create: (canvas, theme) => ({
      frame: (time) => {
        const position = (time / 18) % (canvas.pixelWidth + 20) - 10;
        return renderFrame(canvas, (x, y) => {
          const distance = Math.abs(x - position);
          if (distance < 1) return theme.highlight;
          if (distance < 4 && Math.random() < 0.25) return null;
          const trail = x < position ? Math.max(0, 1 - (position - x) / 14) : 0;
          return mix(gradientAt(canvas, theme, x, y), theme.accent, trail * 0.6);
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
        return mix(gradientAt(canvas, theme, x, y), theme.highlight, closeness * 0.8);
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
            return mix(gradientAt(canvas, theme, x, y), theme.highlight, closeness ** 2);
          });
        },
      };
    },
  },
});

/** Los efectos que se ofrecen, en el orden de la galería y de F2. */
export const LAUNCHER_EFFECTS = Object.freeze(['chispas', 'brasas', 'estrellas', 'aparicion', 'escaner', 'ola', 'brillo']);

/** El margen de filas más grande entre los efectos ofrecidos: con él, cambiar de efecto no cambia el alto. */
export const UNIFORM_MARGIN_ROWS = Math.max(...LAUNCHER_EFFECTS.map((effectName) => (EFFECTS[effectName].margin ?? [0, 0])[0]));

/** Ancho del encabezado: el de la terminal (80 si no se sabe), con tope en MAXIMUM_HEADER_COLUMNS. */
export function headerWidth(terminalColumns) {
  return Math.min(terminalColumns || 80, MAXIMUM_HEADER_COLUMNS);
}

/**
 * El lienzo más grande (hasta `requestedSize`) que entra en el ancho del encabezado. Debajo de 80 columnas queda en
 * tamaño 1 (2 filas). Con `uniformRows`, todos los efectos usan el mismo alto, para el encabezado fijo con F2.
 * Con `compact`, sin filas de margen de partículas: para el lanzador de arranque, que queda en 2 filas.
 * Devuelve null si ni el tamaño 1 entra: ahí va la línea de texto del lanzador.
 */
export function fittingCanvas(name, effectName, { terminalColumns, requestedSize = LARGEST_SIZE, uniformRows = false, compact = false } = {}) {
  const width = headerWidth(terminalColumns);
  const [effectMarginRows, effectMarginColumns] = EFFECTS[effectName].margin ?? [0, 0];
  const marginRows = compact ? 0 : uniformRows ? UNIFORM_MARGIN_ROWS : effectMarginRows;
  const largestAllowed = width < MINIMUM_COLUMNS_FOR_LARGE ? 1 : Math.min(requestedSize, LARGEST_SIZE);
  for (let size = largestAllowed; size >= 1; size -= 1) {
    for (const marginColumns of [effectMarginColumns, 0]) {
      const canvas = createCanvas(wordmarkBitmap(name, size), marginRows, marginColumns, size);
      if (canvas.cellColumns <= width) return canvas;
    }
  }
  return null;
}

/** La animación de un efecto sobre un lienzo, con el tema del proyecto. */
export function createAnimation(effectName, canvas, theme = DEFAULT_THEME) {
  const effect = EFFECTS[effectName];
  if (!effect) throw new Error(`launcher/effects:createAnimation: efecto desconocido «${effectName}». Efectos: ${LAUNCHER_EFFECTS.join(', ')}.`);
  return effect.create(canvas, theme);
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
