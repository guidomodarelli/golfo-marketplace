// Kit de terminal de vivid-visual-output para Node: color con degradación, ancho visible, tablas, recuadros, cartel
// de entorno peligroso, lanzador con brillo, spinner y pasos. Sin dependencias, Node 18 o más nuevo.
//
// Tiene un par en Python (kit.py) con la misma API y la misma salida byte a byte: los dos miden el ancho con la tabla
// compartida width-data.json. tests/terminal-kit-parity.test.mjs lo comprueba. Para usarlo en un proyecto, copiar
// kit.mjs y width-data.json juntos a la carpeta de helpers de consola y cambiar solo THEME.

import { readFileSync, writeSync } from 'node:fs';

const ESCAPE = '\x1b[';
export const RESET = `${ESCAPE}0m`;
export const HIDE_CURSOR = `${ESCAPE}?25l`;
export const SHOW_CURSOR = `${ESCAPE}?25h`;
export const CLEAR_LINE = `\r${ESCAPE}2K`;
export const COLUMN_GAP = 2;
/** Separa las filas de una tabla apilada; se repite a lo ancho del layout. */
export const STACKED_ROW_DIVIDER = '─';
export const STACKED_FIELD_INDENT = '  ';
/** Tablas, recuadros y carteles: nunca más anchos que esto. */
export const MAXIMUM_LAYOUT_COLUMNS = 80;

/** El carácter del proyecto vive acá. Reemplazar estos valores: solo muestran la forma. */
export const THEME = {
  colors: {
    accent: { rgb: [94, 196, 182], ansi256: 79, ansi16: 36 },
    muted: { rgb: [138, 147, 166], ansi256: 102, ansi16: 90 },
    done: { rgb: [126, 211, 135], ansi256: 114, ansi16: 32 },
    skipped: { rgb: [138, 147, 166], ansi256: 102, ansi16: 90 },
    changed: { rgb: [122, 176, 255], ansi256: 111, ansi16: 34 },
    warning: { rgb: [240, 196, 96], ansi256: 221, ansi16: 33 },
    error: { rgb: [244, 118, 118], ansi256: 210, ansi16: 31 },
  },
  /** Cartel de entorno peligroso: letras blancas en negrita sobre fondo rojo, con cualquier profundidad de color. */
  danger: '1;97;41',
  gradient: { from: [94, 196, 182], to: [122, 176, 255] },
  /** Brillo del lanzador: color de la franja, su ancho y su paso en columnas, y el ritmo del ciclo. */
  shimmer: { highlight: [236, 246, 255], bandColumns: 7, stepColumns: 2, frameMs: 40, restFrames: 12 },
  statuses: {
    done: { glyph: '✔', word: 'hecho' },
    skipped: { glyph: '↷', word: 'saltado' },
    changed: { glyph: '~', word: 'cambiado' },
    warning: { glyph: '!', word: 'aviso' },
    error: { glyph: '✖', word: 'error' },
  },
  spinnerFrames: ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏'],
  spinnerIntervalMs: 90,
  heartbeatIntervalMs: 20000,
};

// Modo agente (§1 de terminal.md): renombrar TOOL_AGENT por herramienta. [variable, valor esperado o null si alcanza
// con que no esté vacía]
export const AGENT_OVERRIDE_VARIABLE = 'TOOL_AGENT';
export const AGENT_ENVIRONMENT_SIGNALS = [
  ['AI_AGENT', null],
  ['CLAUDECODE', '1'],
  ['CODEX_SESSION_ID', null],
  ['CODEX_THREAD_ID', null],
  ['HERMES_AGENT', 'true'],
];

export function isAgentSession(env = process.env) {
  const override = (env[AGENT_OVERRIDE_VARIABLE] ?? '').trim().toLowerCase();
  if (override === '0' || override === 'false') return false;
  if (override === '1' || override === 'true') return true;
  return AGENT_ENVIRONMENT_SIGNALS.some(([name, expected]) => {
    const value = (env[name] ?? '').trim().toLowerCase();
    return value !== '' && (expected === null || value === expected);
  });
}

/**
 * Profundidad de color de un stream: 1 (plano), 4, 8 o 24 bits. Bajo un agente, con NO_COLOR, TERM=dumb, en CI o
 * sin TTY, 1; FORCE_COLOR gana sobre CI y la falta de TTY, pero no sobre el modo agente.
 */
export function detectColorDepth(stream, env = process.env) {
  if (isAgentSession(env)) return 1;
  const forceColor = (env.FORCE_COLOR ?? '').toLowerCase();
  if (env.NO_COLOR || env.TERM === 'dumb' || forceColor === '0' || forceColor === 'false') return 1;
  if (forceColor) return { 1: 4, 2: 8, 3: 24 }[forceColor] ?? 4;
  const continuousIntegration = (env.CI ?? '').toLowerCase();
  if ((continuousIntegration && continuousIntegration !== '0' && continuousIntegration !== 'false') || !stream.isTTY) return 1;
  // El detector nativo comprueba la presencia de CI, incluso si vale 0 o false.
  let terminalEnv = env;
  if ('CI' in env) {
    terminalEnv = { ...env };
    delete terminalEnv.CI;
  }
  return stream.getColorDepth?.(terminalEnv) ?? 4;
}

/**
 * Lo que el kit necesita saber de un stream para dibujar. `width` es el ancho de la terminal (sin TTY, infinito);
 * `layoutWidth`, el de tablas, recuadros y carteles: el de la terminal hasta MAXIMUM_LAYOUT_COLUMNS, o ese tope sin TTY.
 */
export function outputFor(stream, depth, isAgent = false, { theme = THEME } = {}) {
  return {
    stream,
    theme,
    depth,
    isAgent,
    canAnimate: depth > 1 && Boolean(stream.isTTY),
    get width() {
      return stream.isTTY ? stream.columns ?? MAXIMUM_LAYOUT_COLUMNS : Infinity;
    },
    get layoutWidth() {
      return Math.min(stream.isTTY ? stream.columns ?? MAXIMUM_LAYOUT_COLUMNS : MAXIMUM_LAYOUT_COLUMNS, MAXIMUM_LAYOUT_COLUMNS);
    },
  };
}

export function createOutput(stream, env = process.env, options) {
  return outputFor(stream, detectColorDepth(stream, env), isAgentSession(env), options);
}

// --- Ancho visible -------------------------------------------------------------------------------------------------

const WIDTH_DATA = JSON.parse(readFileSync(new URL('./width-data.json', import.meta.url), 'utf8'));
const ZERO_WIDTH_JOINER = '‍';
const TEXT_PRESENTATION = '︎';
const EMOJI_PRESENTATION = '️';
const KEYCAP = '⃣';
const isSkinTone = (codePoint) => codePoint >= 0x1f3fb && codePoint <= 0x1f3ff;
const isRegionalIndicator = (codePoint) => codePoint >= 0x1f1e6 && codePoint <= 0x1f1ff;
const HANGUL_SYLLABLE_FIRST = 0xac00;
const HANGUL_SYLLABLE_LAST = 0xd7a3;
const HANGUL_TRAILING_COUNT = 28;

/** Tipo de jamo para pegar una sílaba coreana descompuesta (ᄒ + ᅡ + ᆫ = 한): L, V, T, LV, LVT o null. */
function hangulType(codePoint) {
  if ((codePoint >= 0x1100 && codePoint <= 0x115f) || (codePoint >= 0xa960 && codePoint <= 0xa97c)) return 'L';
  if ((codePoint >= 0x1160 && codePoint <= 0x11a7) || (codePoint >= 0xd7b0 && codePoint <= 0xd7c6)) return 'V';
  if ((codePoint >= 0x11a8 && codePoint <= 0x11ff) || (codePoint >= 0xd7cb && codePoint <= 0xd7fb)) return 'T';
  if (codePoint >= HANGUL_SYLLABLE_FIRST && codePoint <= HANGUL_SYLLABLE_LAST) {
    return (codePoint - HANGUL_SYLLABLE_FIRST) % HANGUL_TRAILING_COUNT === 0 ? 'LV' : 'LVT';
  }
  return null;
}

/** Las reglas GB6-GB8 de Unicode: L sigue con L, V, LV o LVT; V o LV con V o T; T o LVT con T. */
function joinsHangul(previousCodePoint, codePoint) {
  const previousType = hangulType(previousCodePoint);
  const currentType = hangulType(codePoint);
  if (previousType === 'L') return ['L', 'V', 'LV', 'LVT'].includes(currentType);
  if (previousType === 'V' || previousType === 'LV') return currentType === 'V' || currentType === 'T';
  if (previousType === 'T' || previousType === 'LVT') return currentType === 'T';
  return false;
}
// Escapes CSI (color, cursor) y OSC (un hipervínculo OSC 8, terminado en BEL o ST): miden 0 y se copian enteros al
// cortar.
const ANSI_ESCAPE_SOURCE = String.raw`\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)`;
const ANSI_ESCAPE_SPLIT = new RegExp(`(${ANSI_ESCAPE_SOURCE})`);
const ANSI_ESCAPE = new RegExp(`^(?:${ANSI_ESCAPE_SOURCE})$`);
const ANSI_ESCAPE_GLOBAL = new RegExp(ANSI_ESCAPE_SOURCE, 'g');
const OSC_PREFIX = '\x1b]';

function inRanges(ranges, codePoint) {
  let low = 0;
  let high = ranges.length - 1;
  while (low <= high) {
    const middle = (low + high) >> 1;
    if (codePoint < ranges[middle][0]) high = middle - 1;
    else if (codePoint > ranges[middle][1]) low = middle + 1;
    else return true;
  }
  return false;
}

export function stripAnsi(text) {
  return text.replace(ANSI_ESCAPE_GLOBAL, '');
}

/**
 * Lo que una terminal dibuja como un solo carácter: marcas combinantes (también las que ocupan espacio, como la i de
 * कि), selectores de variación, ZWJ, tonos de piel,
 * keycaps, pares de indicadores regionales y los jamo de una sílaba coreana se pegan al anterior. No es la segmentación completa de Unicode: alcanza
 * para medir y cortar, igual en Node y en Python.
 */
export function graphemes(text) {
  const clusters = [];
  for (const character of text) {
    const codePoint = character.codePointAt(0);
    const previous = clusters[clusters.length - 1];
    const joins = previous !== undefined && (
      inRanges(WIDTH_DATA.combining, codePoint) || inRanges(WIDTH_DATA.spacing, codePoint)
      || character === TEXT_PRESENTATION || character === EMOJI_PRESENTATION || character === ZERO_WIDTH_JOINER
      || isSkinTone(codePoint) || previous.endsWith(ZERO_WIDTH_JOINER)
      || (isRegionalIndicator(codePoint) && [...previous].length === 1 && isRegionalIndicator(previous.codePointAt(0)))
      || joinsHangul([...previous].at(-1).codePointAt(0), codePoint)
    );
    if (joins) clusters[clusters.length - 1] += character;
    else clusters.push(character);
  }
  return clusters;
}

export function clusterWidth(cluster) {
  const first = cluster.codePointAt(0);
  if (isRegionalIndicator(first)) return 2; // una bandera son dos indicadores y ocupa 2 celdas, no 4
  if (cluster.includes(EMOJI_PRESENTATION) || cluster.includes(ZERO_WIDTH_JOINER) || cluster.includes(KEYCAP)) return 2;
  if (inRanges(WIDTH_DATA.combining, first)) return 0;
  return inRanges(WIDTH_DATA.wide, first) ? 2 : 1;
}

/** Columnas que ocupa un texto en la terminal, sin contar los escapes de color. */
export function visibleWidth(text) {
  return graphemes(stripAnsi(text)).reduce((total, cluster) => total + clusterWidth(cluster), 0);
}

export function padVisible(text, width, { alignRight = false } = {}) {
  const padding = ' '.repeat(Math.max(width - visibleWidth(text), 0));
  return alignRight ? `${padding}${text}` : `${text}${padding}`;
}

/**
 * Prefijo que entra en maximumWidth celdas. Siempre lleva un grapheme, para que el ajuste avance. Los escapes de
 * color miden 0 y se copian enteros; si se cortó un texto pintado, cierra el color.
 */
export function sliceVisible(text, maximumWidth) {
  let usedWidth = 0;
  let prefix = '';
  let hasEscapes = false;
  let wasCut = false;
  for (const part of text.split(ANSI_ESCAPE_SPLIT)) {
    if (ANSI_ESCAPE.test(part)) {
      // Después del corte se siguen copiando los OSC: así un hipervínculo abierto recibe su cierre.
      if (!wasCut || part.startsWith(OSC_PREFIX)) prefix += part;
      hasEscapes = true;
      continue;
    }
    for (const cluster of graphemes(part)) {
      if (wasCut) break;
      const width = clusterWidth(cluster);
      if (usedWidth > 0 && usedWidth + width > maximumWidth) {
        wasCut = true;
        break;
      }
      usedWidth += width;
      prefix += cluster;
    }
  }
  return wasCut && hasEscapes ? `${prefix}${RESET}` : prefix;
}

export function truncateVisible(text, maximumWidth) {
  if (visibleWidth(text) <= maximumWidth) return text;
  return `${sliceVisible(text, Math.max(maximumWidth - 1, 1))}…`;
}

/**
 * Parte en palabras. Una palabra más ancha que la línea (una URL, un mail, un ID) va sola en su renglón, entera
 * aunque se pase: partirla rompe el clic y el copiado.
 */
export function wrapText(text, width) {
  const lines = [];
  let line = '';
  for (const word of text.split(' ')) {
    const candidate = line ? `${line} ${word}` : word;
    if (visibleWidth(candidate) <= width) {
      line = candidate;
      continue;
    }
    if (line) lines.push(line);
    line = word;
    if (visibleWidth(word) > width) {
      lines.push(word);
      line = '';
    }
  }
  if (line || lines.length === 0) lines.push(line);
  return lines;
}

// --- Color ---------------------------------------------------------------------------------------------------------

function colorCode(color, depth) {
  if (depth === 24) return `38;2;${color.rgb.join(';')}`;
  if (depth === 8) return `38;5;${color.ansi256}`;
  return String(color.ansi16);
}

export function paint(output, colorName, text, { bold = false } = {}) {
  if (output.depth === 1) return text;
  const weight = bold ? '1;' : '';
  return `${ESCAPE}${weight}${colorCode((output.theme ?? THEME).colors[colorName], output.depth)}m${text}${RESET}`;
}

export function paintBold(output, text) {
  return output.depth === 1 ? text : `${ESCAPE}1m${text}${RESET}`;
}

const mixRgb = (from, to, ratio) => from.map((channel, index) => Math.round(channel + (to[index] - channel) * ratio));

/** Degradé del acento por grapheme (un escape entre los dos indicadores de 🇧🇷 rompe la bandera); sin 24 bits, acento en negrita. */
export function paintGradient(output, text) {
  if (output.depth < 24) return paint(output, 'accent', text, { bold: true });
  const clusters = graphemes(text);
  const painted = clusters.map((cluster, index) => {
    const rgb = mixRgb((output.theme ?? THEME).gradient.from, (output.theme ?? THEME).gradient.to, index / Math.max(clusters.length - 1, 1));
    return `${ESCAPE}1;38;2;${rgb.join(';')}m${cluster}`;
  });
  return `${painted.join('')}${RESET}`;
}

export function statusLabel(statusName, theme = THEME) {
  const { glyph, word } = theme.statuses[statusName];
  return `${glyph} ${word}`;
}

/** Sin color (NO_COLOR, TERM=dumb, pipe) o bajo un agente, la palabra sola: `🚨 PROD` pasa a `PROD`. */
export function optionLabel(output, emoji, word) {
  return output.depth > 1 && !output.isAgent ? `${emoji} ${word}` : word;
}

// --- Tablas y recuadros --------------------------------------------------------------------------------------------

/** Achica primero las columnas más anchas, sin bajar del mínimo de cada una (su palabra más larga). */
export function fitColumnWidths(naturalWidths, minimumWidths, availableWidth) {
  const widths = [...naturalWidths];
  let excess = widths.reduce((total, width) => total + width, 0) - availableWidth;
  const widestFirst = widths.map((_, index) => index).sort((left, right) => widths[right] - widths[left] || left - right);
  for (const column of widestFirst) {
    if (excess <= 0) break;
    const reduction = Math.min(excess, widths[column] - minimumWidths[column]);
    widths[column] -= reduction;
    excess -= reduction;
  }
  return widths; // si todavía suman más que availableWidth, la tabla se apila
}

/** Lee cada celda una sola vez y conserva sus saltos aun si la tabla acaba apilada. */
function tableRows(columns, rows) {
  return rows.map(row => ({
    row,
    cells: columns.map(({ read }) => read(row).split(/\r\n?|\n/u)),
  }));
}

function wrapCell(lines, width) {
  return lines.flatMap(line => visibleWidth(line) <= width ? [line] : wrapText(line, width));
}

/**
 * Cada columna admite { title, read(row), colorOf?(row), alignRight? }. El ancho natural corresponde a
 * la línea más ancha. Si la palabra más larga de cada columna impide el ajuste, se apilan las filas.
 */
export function renderTable(output, columns, rows) {
  const records = tableRows(columns, rows);
  const naturalWidths = columns.map(({ title }) => visibleWidth(title));
  const minimumWidths = [...naturalWidths];
  for (const { cells } of records) {
    cells.forEach((lines, index) => {
      for (const line of lines) {
        naturalWidths[index] = Math.max(naturalWidths[index], visibleWidth(line));
        for (const word of line.split(' ')) minimumWidths[index] = Math.max(minimumWidths[index], visibleWidth(word));
      }
    });
  }
  const gapsWidth = COLUMN_GAP * (columns.length - 1);
  const fitted = fitColumnWidths(naturalWidths, minimumWidths, output.layoutWidth - gapsWidth);
  if (fitted.reduce((total, width) => total + width, 0) + gapsWidth > output.layoutWidth) {
    return stackedRecords(output, columns, records);
  }
  const cellLines = records.map(({ cells }) => cells.map((lines, index) => wrapCell(lines, fitted[index])));
  // Después de partir, cada columna mide lo que ocupa su línea más ancha, sin espacio de sobra.
  const columnWidths = columns.map(({ title }, index) =>
    Math.max(visibleWidth(title), ...cellLines.flatMap((lines) => lines[index].map(visibleWidth))),
  );
  const gap = ' '.repeat(COLUMN_GAP);
  const header = columns
    .map(({ title, alignRight }, index) => paintBold(output, padVisible(title, columnWidths[index], { alignRight })))
    .join(gap);
  const body = records.flatMap(({ row }, rowIndex) => {
    const lineCount = Math.max(...cellLines[rowIndex].map((lines) => lines.length));
    return Array.from({ length: lineCount }, (_, lineIndex) =>
      columns
        .map(({ colorOf, alignRight }, index) => {
          const cell = padVisible(cellLines[rowIndex][index][lineIndex] ?? '', columnWidths[index], { alignRight });
          return colorOf ? paint(output, colorOf(row), cell) : cell;
        })
        .join(gap)
        .trimEnd(),
    );
  });
  return [header.trimEnd(), ...body].join('\n');
}

/** Cada fila es un bloque (el nombre y, debajo, un campo por línea) y una línea divisoria la separa de la siguiente. */
export function renderStackedRows(output, columns, rows) {
  return stackedRecords(output, columns, tableRows(columns, rows));
}

function stackedRecords(output, columns, records) {
  const detailColumns = columns.slice(1);
  const divider = paint(output, 'muted', STACKED_ROW_DIVIDER.repeat(output.layoutWidth));
  return records
    .map(({ row, cells }) =>
      [
        ...wrapCell(cells[0], output.layoutWidth).map(line => paintBold(output, line)),
        ...detailColumns.flatMap(({ title, colorOf }, index) => {
          const fieldWidth = Math.max(output.layoutWidth - STACKED_FIELD_INDENT.length, 1);
          const [first, ...rest] = cells[index + 1];
          // La etiqueta pertenece a la primera línea. Una URL demasiado larga se conserva sin sangría.
          return wrapCell([title + ': ' + first, ...rest], fieldWidth).map(line => {
            const indented = visibleWidth(line) > fieldWidth ? line : `${STACKED_FIELD_INDENT}${line}`;
            return colorOf ? paint(output, colorOf(row), indented) : indented;
          });
        }),
      ].join('\n'),
    )
    .join(`\n${divider}\n`);
}

/** Recuadro con título, para el resumen y los avisos largos. */
export function renderBox(output, title, lines) {
  const maximumInnerWidth = Math.max(output.layoutWidth - 4, 1);
  const innerWidth = Math.min(Math.max(visibleWidth(title), ...lines.map(visibleWidth)), maximumInnerWidth);
  const border = (text) => paint(output, 'accent', text);
  const toRow = (content) => `${border('│')} ${content} ${border('│')}`;
  return [
    border(`╭${'─'.repeat(innerWidth + 2)}╮`),
    // El título no es un dato que se copia: una palabra más ancha que el recuadro se recorta.
    ...wrapText(title, innerWidth).map((line) => toRow(paintGradient(output, padVisible(truncateVisible(line, innerWidth), innerWidth)))),
    // Un dato más ancho que el recuadro (una URL) va entero y sin borde: con borde se partiría o se cortaría.
    ...lines
      .flatMap((line) => wrapText(line, innerWidth))
      .map((line) => (visibleWidth(line) > innerWidth ? line : toRow(padVisible(line, innerWidth)))),
    border(`╰${'─'.repeat(innerWidth + 2)}╯`),
  ].join('\n');
}

// --- Cartel de entorno peligroso -----------------------------------------------------------------------------------

/** Letras grandes de los entornos peligrosos del proyecto: 5 filas del mismo ancho por letra. */
export const BIG_LETTERS = {
  P: ['████ ', '█   █', '████ ', '█    ', '█    '],
  R: ['████ ', '█   █', '████ ', '█  █ ', '█   █'],
  O: [' ███ ', '█   █', '█   █', '█   █', ' ███ '],
  D: ['████ ', '█   █', '█   █', '█   █', '████ '],
};
const BIG_LETTER_GAP = ' ';

/** Las 5 filas del nombre en letras grandes, o null si falta alguna letra. */
export function bigText(word) {
  const letters = [...word];
  if (letters.length === 0 || letters.some((letter) => !BIG_LETTERS[letter])) return null;
  return [0, 1, 2, 3, 4].map((row) => letters.map((letter) => BIG_LETTERS[letter][row]).join(BIG_LETTER_GAP));
}

/** Cartel de entorno peligroso: fondo rojo y letras blancas; sin color, bordes │ y sin fondo. Devuelve las líneas. */
export function renderDangerBanner(output, environmentName, subtitle) {
  const innerWidth = Math.max(output.layoutWidth - 4, 1);
  const name = environmentName.toUpperCase();
  const art = bigText(name);
  const rows = [''];
  if (art && visibleWidth(art[0]) <= innerWidth) rows.push(...art, ''); // más angosta que el arte: sin letras grandes
  rows.push(...wrapText(`${optionLabel(output, '🚨', name)} · ${subtitle}`, innerWidth), '');
  const centered = rows.map((row) => padVisible(' '.repeat(Math.max(Math.floor((innerWidth - visibleWidth(row)) / 2), 0)) + row, innerWidth));
  if (output.depth > 1) return centered.map((row) => `${ESCAPE}${(output.theme ?? THEME).danger}m  ${row}  ${RESET}`);
  return centered.map((row) => `│ ${row} │`);
}

// --- Lanzador ------------------------------------------------------------------------------------------------------

/** Letras de bloque del lanzador: 2 filas del mismo ancho por carácter, sin distinguir mayúsculas. */
export const WORDMARK_FONT = {
  a: ['▄▀█', '█▀█'], b: ['█▄▄', '█▄█'], c: ['█▀▀', '█▄▄'], d: ['█▀▄', '█▄▀'], e: ['█▀▀', '██▄'],
  f: ['█▀▀', '█▀ '], g: ['█▀▀', '█▄█'], h: ['█ █', '█▀█'], i: ['█', '█'], j: ['  █', '█▄█'],
  k: ['█▄▀', '█ █'], l: ['█  ', '█▄▄'], m: ['█▀▄▀█', '█ ▀ █'], n: ['█▄ █', '█ ▀█'], o: ['█▀█', '█▄█'],
  p: ['█▀█', '█▀▀'], q: ['█▀█', '▀▀█'], r: ['█▀█', '█▀▄'], s: ['█▀', '▄█'], t: ['▀█▀', ' █ '],
  u: ['█ █', '█▄█'], v: ['█ █', '▀▄▀'], w: ['█ █ █', '▀▄▀▄▀'], x: ['▀▄▀', '█ █'], y: ['█▄█', ' █ '],
  z: ['▀█', '█▄'], 0: ['█▀█', '█▄█'], 1: ['▄█', ' █'], 2: ['▀█', '█▄'], 3: ['▀▀█', '▄██'],
  4: ['█ █', '▀▀█'], 5: ['█▀', '▄█'], 6: ['█▄▄', '█▄█'], 7: ['▀▀█', '  █'], 8: ['███', '█▄█'],
  9: ['█▀█', '▀▀█'], '-': ['▄▄', '  '], _: ['  ', '▄▄'], '.': [' ', '▄'], ' ': ['  ', '  '],
};

/** Las 2 filas del wordmark, o null si algún carácter no está en la fuente. */
export function wordmarkRows(name) {
  const glyphs = [...name.toLowerCase()].map((character) => WORDMARK_FONT[character]);
  if (glyphs.length === 0 || glyphs.some((glyph) => !glyph)) return null;
  return [0, 1].map((rowIndex) => glyphs.map((glyph) => glyph[rowIndex]).join(' '));
}

/** Degradé en diagonal; con `bandCenter`, la franja del brillo aclara las celdas cercanas a esa diagonal. */
export function paintWordmark(output, rows, bandCenter = null) {
  if (output.depth < 24) return rows.map((row) => paint(output, 'accent', row, { bold: true }));
  const { highlight, bandColumns } = (output.theme ?? THEME).shimmer;
  const lastDiagonal = Math.max([...rows[0]].length - 1 + 2 * (rows.length - 1), 1);
  return rows.map((row, rowIndex) => {
    const cells = [...row].map((cell, column) => {
      if (cell === ' ') return cell;
      const diagonal = column + 2 * rowIndex; // la fila de abajo va corrida: el degradé y el brillo caen en diagonal
      const base = mixRgb((output.theme ?? THEME).gradient.from, (output.theme ?? THEME).gradient.to, diagonal / lastDiagonal);
      const closeness = bandCenter === null ? 0 : Math.max(0, 1 - Math.abs(diagonal - bandCenter) / bandColumns);
      return `${ESCAPE}38;2;${mixRgb(base, highlight, closeness ** 2).join(';')}m${cell}`;
    });
    return `${cells.join('')}${RESET}`;
  });
}

/**
 * Lanzador: el nombre como wordmark de 2 filas y, debajo, la versión y qué hace. Devuelve las líneas y las filas del
 * wordmark, que el brillo necesita para redibujarlo (null si bajó a una línea o no hay color).
 */
export function renderLauncher(output, { name, version, description }) {
  const versionLabel = `v${version}`;
  if (output.depth === 1) {
    return { wordmark: null, lines: [`${name} ${versionLabel}`, ...wrapText(description, output.layoutWidth)] };
  }
  const rows = wordmarkRows(name);
  if (!rows || visibleWidth(rows[0]) > output.layoutWidth) {
    const titleLine = `${paintGradient(output, name)} ${paint(output, 'muted', versionLabel)}`;
    const descriptionLines = wrapText(description, output.layoutWidth).map((line) => paint(output, 'muted', line));
    return { wordmark: null, lines: [titleLine, ...descriptionLines] };
  }
  // La descripción sigue a la versión; si se parte, sus renglones quedan alineados debajo de su primera palabra.
  const metaPrefixWidth = visibleWidth(versionLabel) + 3;
  const metaLines = wrapText(description, Math.max(output.layoutWidth - metaPrefixWidth, 1)).map((line, index) => {
    const prefix = index === 0
      ? `${paint(output, 'accent', versionLabel, { bold: true })} ${paint(output, 'muted', '·')} `
      : ' '.repeat(metaPrefixWidth);
    return `${prefix}${paint(output, 'muted', line)}`;
  });
  return { wordmark: rows, lines: [...paintWordmark(output, rows), ...metaLines] };
}

/** Los cuadros de un ciclo del brillo: un barrido en diagonal y un descanso en el degradé. */
export function shimmerCycle(output, rows) {
  const { bandColumns, stepColumns, restFrames } = (output.theme ?? THEME).shimmer;
  const lastDiagonal = [...rows[0]].length - 1 + 2 * (rows.length - 1);
  const frames = [];
  for (let bandCenter = -bandColumns; bandCenter <= lastDiagonal + bandColumns; bandCenter += stepColumns) {
    frames.push(paintWordmark(output, rows, bandCenter));
  }
  return [...frames, ...Array(restFrames).fill(paintWordmark(output, rows))];
}

/**
 * Espera `work` (una promesa ya en marcha) con el brillo sobre el lanzador recién escrito, que tiene que ser lo
 * último en la terminal. Mientras dura, nada más escribe: el brillo sube el cursor para redibujar el wordmark. Sin 24
 * bits, sin animación o en una terminal más baja o angosta que el lanzador, solo espera.
 */
export async function withLauncherShimmer(output, launcher, work) {
  if (!launcher.wordmark || !output.canAnimate || output.depth < 24) return work;
  const frames = shimmerCycle(output, launcher.wordmark);
  const linesAbove = launcher.lines.length; // el cursor está en el renglón siguiente a la última línea
  const linesBelowWordmark = linesAbove - launcher.wordmark.length + 1;
  const widestLine = Math.max(...launcher.lines.map(visibleWidth));
  // Con menos filas, el wordmark ya salió por arriba: ESC[nA se frena en el borde y redibujaría un renglón más abajo,
  // pisando la línea de meta. Una línea más ancha que la terminal ocupa dos renglones y corre el redibujo igual. Se
  // mide en cada cuadro, porque la terminal puede achicarse en medio.
  const fitsOnScreen = () => (output.stream.rows ?? 0) > linesAbove && (output.stream.columns ?? 0) >= widestLine;
  const draw = (paintedRows) => {
    const body = paintedRows.map((row) => `${ESCAPE}2K${row}`).join('\n');
    output.stream.write(`${ESCAPE}${linesAbove}A\r${body}\r${ESCAPE}${linesBelowWordmark}B`);
  };
  if (!fitsOnScreen()) return work;
  let frameIndex = 0;
  output.stream.write(HIDE_CURSOR);
  const timer = setInterval(() => {
    if (!fitsOnScreen()) return;
    draw(frames[frameIndex % frames.length]);
    frameIndex += 1;
  }, (output.theme ?? THEME).shimmer.frameMs);
  try {
    return await work;
  } finally {
    clearInterval(timer);
    if (frameIndex > 0 && fitsOnScreen()) draw(paintWordmark(output, launcher.wordmark)); // se asienta en el degradé
    output.stream.write(SHOW_CURSOR);
  }
}

// --- Esperas -------------------------------------------------------------------------------------------------------

export function formatElapsed(elapsedMs) {
  const totalSeconds = Math.floor(elapsedMs / 1000);
  return `${String(Math.floor(totalSeconds / 60)).padStart(2, '0')}:${String(totalSeconds % 60).padStart(2, '0')}`;
}

/** Estado declarativo de un paso del kit. También se puede ubicar en un árbol de TerminalUI. */
export function Task(label, { state = 'pending', elapsed = '', frame, note = '', ...props } = {}) {
  return { kind: 'task', content: label, props: { ...props, state, elapsed, frame, note } };
}

/** Dibujo puro. No lee el reloj, no escribe al stream y no altera el estado de la tarea. */
export function renderTask(output, task, { indent = 0 } = {}) {
  const { content: label, props: { state, elapsed, frame, note } } = task;
  const theme = output.theme ?? THEME;
  if (state === 'note') return ' '.repeat(indent) + label;
  if (state === 'done' || state === 'error') {
    if (output.isAgent) return label + (state === 'done' ? '… ok' : '… error');
    const mark = paint(output, state, theme.statuses[state].glyph);
    const time = elapsed ? ' ' + paint(output, 'muted', '· ' + elapsed) : '';
    return ' '.repeat(indent) + mark + ' ' + label + time;
  }
  if (frame == null) return '... ' + label + (elapsed ? ' (' + elapsed + ')' : '');
  const frames = Array.from(theme.spinnerFrames);
  const mark = paint(output, 'accent', frames[((frame % frames.length) + frames.length) % frames.length]);
  const text = truncateVisible(label + (elapsed ? ' ' + elapsed : '') + (note ? ' · ' + note : ''), output.width - 3);
  return mark + ' ' + text;
}

/**
 * Spinner Braille con el tiempo transcurrido. Sin animación, una línea al arrancar y otra cada heartbeatIntervalMs.
 * `setNote` agrega un estado («reintentando, 2/3»); sin animación, una línea solo cuando cambia. `stop` es idempotente:
 * lo llama quien necesita la terminal (un prompt) y lo llama el final.
 */
export function startSpinner(output, label, { now = Date.now } = {}) {
  const startedAt = now();
  const elapsedText = () => formatElapsed(now() - startedAt);
  let note = '';
  let stopped = false;
  if (!output.canAnimate) {
    output.stream.write(renderTask(output, Task(label)) + '\n');
    const heartbeat = setInterval(() =>
      output.stream.write(renderTask(output, Task(label, { elapsed: elapsedText() })) + '\n'), (output.theme ?? THEME).heartbeatIntervalMs);
    return {
      elapsedText,
      setNote(text) {
        if (text !== note && text) output.stream.write(renderTask(output, Task(text, { state: 'note' }), { indent: 4 }) + '\n');
        note = text;
      },
      stop() {
        stopped = true;
        clearInterval(heartbeat);
      },
    };
  }
  let frameIndex = 0;
  const drawFrame = () => {
    const task = Task(label, { frame: frameIndex, elapsed: elapsedText(), note });
    frameIndex += 1;
    output.stream.write(CLEAR_LINE + renderTask(output, task));
  };
  output.stream.write(HIDE_CURSOR);
  drawFrame();
  const timer = setInterval(drawFrame, (output.theme ?? THEME).spinnerIntervalMs);
  return {
    elapsedText,
    setNote(text) {
      note = text;
    },
    stop() {
      if (stopped) return;
      stopped = true;
      clearInterval(timer);
      output.stream.write(`${CLEAR_LINE}${SHOW_CURSOR}`);
    },
  };
}

/**
 * Un paso con spinner: espera `work(spinner)` y deja `  ✔ etiqueta · 00:03`, o `  ✖ etiqueta` y relanza el error.
 * Bajo un agente, una sola línea por paso y sin glifos: `Compilar… ok` o `Compilar… error`.
 */
export async function runStep(output, label, work, { now = Date.now } = {}) {
  const startedAt = now();
  const spinner = output.isAgent
    ? { elapsedText: () => formatElapsed(now() - startedAt), setNote() {}, stop() {} }
    : startSpinner(output, label, { now });
  let result;
  try {
    result = await work(spinner);
  } catch (workError) {
    spinner.stop();
    output.stream.write(renderTask(output, Task(label, { state: 'error' }), { indent: 2 }) + '\n');
    throw workError;
  }
  spinner.stop();
  const done = Task(label, { state: 'done', elapsed: output.isAgent ? '' : spinner.elapsedText() });
  output.stream.write(renderTask(output, done, { indent: 2 }) + '\n');
  return result;
}

/**
 * Deja la terminal como estaba al salir, también con Ctrl+C o SIGTERM: borra la línea del spinner y devuelve el
 * cursor. Llamarla una vez con la salida de la interfaz (stderr).
 */
export function installTerminalRestore(output) {
  process.on('exit', () => {
    if (!output.canAnimate) return;
    try {
      writeSync(output.stream.fd, `${CLEAR_LINE}${SHOW_CURSOR}`);
    } catch {
      // La terminal ya no está: no queda nada que restaurar.
    }
  });
  process.on('SIGINT', () => process.exit(130));
  process.on('SIGTERM', () => process.exit(143));
}
