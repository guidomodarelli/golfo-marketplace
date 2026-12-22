/** Cualquier paleta se lee con cualquier efecto y fuente, sobre fondo oscuro y claro, igual en Node y en Python. */
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { describe, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { createAnimation, createSeededRandom, DEFAULT_THEME, LAUNCHER_EFFECTS } from '../scripts/launcher/effects.mjs';
import { headerCanvas, HEADER_FONTS } from '../scripts/launcher/header-canvas.mjs';
import { contrastRatio, reportedBackground, terminalBackground } from '../scripts/launcher/header-colors.mjs';
import { PALETTE_NAMES, paletteTheme } from '../scripts/launcher/header-palette.mjs';
import { screensaverNames } from '../scripts/launcher/screensaver.mjs';

const TERMINALS = { dark: [18, 18, 24], light: [250, 250, 250] };
const MINIMUM_CONTRAST = 2;
/** Los destellos y las colas de un efecto pueden apagarse; el nombre, no. */
const MAXIMUM_DIM_SHARE = 0.15;
const TIMES = [300, 1100, 2300];
const PARTICLES = new Set('·✦✧•∙ ');
/** Los de Omarchy dependen de lo que haya instalado: usan los mismos colores, adaptados por el tema. */
const OWN_EFFECTS = LAUNCHER_EFFECTS.filter(name => !screensaverNames().includes(name));

/** Cuántas letras lleva cada color. */
function countColors(lines, counts) {
  for (const line of lines) {
    let color = null;
    for (const [, codes, character] of line.matchAll(/\x1b\[([0-9;]*)m|([^\x1b])/gu)) {
      if (character === undefined) color = /38;2;(\d+;\d+;\d+)/.exec(codes)?.[1] ?? (codes === '0' ? null : color);
      else if (color && !PARTICLES.has(character)) counts.set(color, (counts.get(color) ?? 0) + 1);
    }
  }
}

function dimShare(theme, effect, font, columns, background) {
  const canvas = headerCanvas('golfo', effect, { rows: 24, columns }, 2, font);
  const animation = createAnimation(effect, canvas, theme, { random: createSeededRandom(7) });
  const counts = new Map();
  for (const time of TIMES) countColors(animation.frame(time), counts);
  let total = 0;
  let dim = 0;
  for (const [color, count] of counts) {
    total += count;
    if (contrastRatio(color.split(';').map(Number), TERMINALS[background]) < MINIMUM_CONTRAST) dim += count;
  }
  return dim / total;
}

describe('colores del encabezado', () => {
  for (const background of Object.keys(TERMINALS)) {
    test(`todas las paletas se leen con todos los efectos sobre fondo ${background}`, () => {
      const unreadable = [];
      for (const [index, palette] of PALETTE_NAMES.entries()) {
        const theme = paletteTheme(palette, null, DEFAULT_THEME, background);
        for (const [position, effect] of OWN_EFFECTS.entries()) {
          // Cada paleta y cada efecto pasan por todas las fuentes y los dos tamaños sin recorrer el producto entero.
          const font = HEADER_FONTS[(index + position) % HEADER_FONTS.length];
          const share = dimShare(theme, effect, font, index % 2 ? 40 : 80, background);
          if (share > MAXIMUM_DIM_SHARE) unreadable.push([palette, effect, font, share]);
        }
      }
      assert.deepEqual(unreadable, []);
    });

    test(`los textos y las teclas se leen sobre fondo ${background}`, () => {
      for (const palette of PALETTE_NAMES) {
        const { accent, muted, highlight } = paletteTheme(palette, null, DEFAULT_THEME, background);
        for (const color of [accent, muted, highlight]) assert.ok(contrastRatio(color, TERMINALS[background]) >= 4.5, palette);
      }
    });
  }

  test('Python da los mismos colores y lee igual el fondo', () => {
    const cases = {
      colors: [[255, 247, 93], [131, 115, 115], [0, 0, 0], [255, 255, 255]],
      replies: ['\x1b]11;rgb:ffff/ffff/ffff\x1b\\', '\x1b]11;rgb:1e1e/1e1e/2e2e\x07', '\x1b]11;rgba:ff/ff/ff/ff\x07', '\x1b]10;rgb:0/0/0\x07', 'a'],
      environments: [{}, { COLORFGBG: '0;15' }, { COLORFGBG: '15;0' }, { COLORFGBG: '0;default;15' }, { VIVID_BACKGROUND: 'light' },
        { VIVID_BACKGROUND: 'dark', COLORFGBG: '0;15' }, { VIVID_BACKGROUND: 'otro' }],
    };
    const { status, stdout, stderr } = spawnSync(process.env.PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3'),
      [fileURLToPath(new URL('ports/header-colors-driver.py', import.meta.url))], { input: JSON.stringify(cases), encoding: 'utf8', maxBuffer: 2 ** 26 });
    assert.equal(status, 0, stderr);
    const python = JSON.parse(stdout);
    for (const background of Object.keys(TERMINALS)) {
      for (const [index, palette] of PALETTE_NAMES.entries()) {
        const theme = JSON.parse(JSON.stringify(paletteTheme(palette, null, DEFAULT_THEME, background)));
        for (const role of ['gradient', 'dimmed', 'glow', 'highlight', 'accent', 'muted', 'ember', 'fade', 'ink']) {
          assert.deepEqual(python.themes[background][index][role], theme[role], `${palette} ${background} ${role}`);
        }
      }
    }
    const { adapt } = paletteTheme('oceano', null, DEFAULT_THEME, 'light');
    assert.deepEqual(python.adapted, cases.colors.map(color => adapt(color)));
    assert.deepEqual(python.reported, cases.replies.map(reportedBackground));
    assert.deepEqual(python.reported, ['light', 'dark', 'light', null, null]);
    assert.deepEqual(python.terminal, cases.environments.map(terminalBackground));
  });
});
