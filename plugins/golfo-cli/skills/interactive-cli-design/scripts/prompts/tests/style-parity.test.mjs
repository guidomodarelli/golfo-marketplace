/** El tema sobre un fondo claro y el cartel de peligro salen iguales en Node y Python, y todo color se lee. */
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { it } from 'node:test';
import { fileURLToPath } from 'node:url';
import { createPainter, DEFAULT_THEME, themeForBackground } from '../node/style.mjs';

const SOURCE = `
import json, sys
sys.path.insert(0, sys.argv[1])
from cli_prompts.style import DEFAULT_THEME, Painter, theme_for_background
colors = {name: [list(color["rgb"]), color["ansi256"]] for name, color in theme_for_background(DEFAULT_THEME, "light")["colors"].items()}
print(json.dumps({"colors": colors, "danger": [Painter(depth, DEFAULT_THEME).danger("PRODUCCIÓN") for depth in (1, 4, 8, 24)]}))
`;
const MINIMUM_CONTRAST = 3;

/** Contraste WCAG contra blanco. */
function contrastOnWhite(rgb) {
  const [red, green, blue] = rgb.map(value => value / 255).map(value => (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4));
  return 1.05 / (0.2126 * red + 0.7152 * green + 0.0722 * blue + 0.05);
}

it('un fondo claro oscurece cada color lo justo y el cartel se distingue sin color, igual en los dos lenguajes', () => {
  const result = spawnSync(process.env.PYTHON || 'python3', ['-c', SOURCE, fileURLToPath(new URL('../python', import.meta.url))],
    { encoding: 'utf8', env: { ...process.env, PYTHONIOENCODING: 'utf-8' } });
  assert.equal(result.status, 0, result.stderr);
  const light = themeForBackground(DEFAULT_THEME, 'light');
  const colors = Object.fromEntries(Object.entries(light.colors).map(([name, color]) => [name, [color.rgb, color.ansi256]]));
  const danger = [1, 4, 8, 24].map(depth => createPainter(depth, DEFAULT_THEME).danger('PRODUCCIÓN'));
  assert.deepEqual(JSON.parse(result.stdout), { colors, danger });
  for (const [name, [rgb]] of Object.entries(colors)) assert.ok(contrastOnWhite(rgb) >= MINIMUM_CONTRAST, `${name} no se lee sobre blanco`);
  assert.equal(danger[0], '│ PRODUCCIÓN │');
  assert.equal(themeForBackground(DEFAULT_THEME, 'dark'), DEFAULT_THEME);
});
