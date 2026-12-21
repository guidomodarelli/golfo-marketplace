/** Precomputes the light patterns shared by every title face. */
import { readFileSync } from 'node:fs';

export const MOTIONS = JSON.parse(readFileSync(new URL('./header-motion.json', import.meta.url), 'utf8'));
const cycle = 1024;
const radians = 2 * Math.PI;
const phase = turns => Math.round(turns * cycle) & (cycle - 1);

// Spatial offsets never depend on time, so no geometry or trigonometry runs in the animation loop.
function offset(shape, column, row, x, y) {
  const horizontal = x * 2 - 1;
  const vertical = y * 2 - 1;
  const radius = Math.sqrt(horizontal * horizontal + vertical * vertical);
  const angle = Math.atan2(vertical, horizontal) / radians;
  switch (shape) {
    case 'steady': return 0;
    case 'heart': return Math.abs(horizontal) * 0.38 + (Math.abs(horizontal) < 0.22 ? 0 : 0.16);
    case 'rings': return radius * 1.4;
    case 'spiral': return radius + angle;
    case 'angle': return angle;
    case 'fan': return angle * 2;
    case 'silk': return 1.5 * x + Math.sin(y * 5 + x * 4) * 0.28;
    case 'curtain': return 2 * x + 0.16 * Math.sin(y * 4);
    case 'rain': return y + ((column * 73 + column * column * 19) % 113) / 113;
    case 'falls': return y * 0.65 + Math.floor(x * 10) * 0.12;
    case 'horizon': return -y * 0.5;
    case 'stripes': return row * 0.25;
    case 'lens': return Math.sqrt((x + 0.35) ** 2 + (vertical * 0.27) ** 2) * 0.8;
    case 'diagonal': return x + y * 0.5;
    case 'mirror': return Math.abs(horizontal) * 0.8;
    case 'tide': return y * 0.6 + Math.sin(x * radians * 2) * 0.25;
    case 'tiles': return (Math.floor(column / 5) + Math.floor(row / 3)) * 0.5;
    case 'scatter': return ((column * 137 + row * 71 + row * column * 17) % 191) / 191;
    case 'bulbs': return Math.floor(column / 2) * 0.25;
    case 'diamond': return Math.abs(horizontal) + Math.abs(vertical) * 0.5;
    case 'helix': return x * 2 + Math.sin(y * Math.PI) * 0.5;
    case 'reverse': return x * 2 - Math.sin(y * Math.PI) * 0.5;
    default: throw new RangeError('Trayectoria desconocida en header-motion.json · ' + shape);
  }
}

/**
 * Builds one spatial phase map and a quantized light curve. Each frame only shifts table indices.
 * @param {object} motion - Entry from header-motion.json.
 * @param {number} width - Width of the letter mask in pixels.
 * @param {number} height - Height of the letter mask in pixels.
 * @returns {Function} Time in milliseconds to an intensity sampler between 0 and 1.
 */
export function lightPattern(motion, width, height) {
  const map = shape => Array.from({ length: height }, (_, row) => Array.from({ length: width }, (_, column) =>
    phase(offset(shape, column, row, column / Math.max(1, width - 1), row / Math.max(1, height - 1)))));
  const forward = map(motion.shape);
  const reverse = motion.counter && map(motion.counter);
  const curve = Array.from({ length: cycle }, (_, index) => {
    const wave = (1 + Math.cos(index / cycle * radians)) / 2;
    return Math.round(wave ** motion.power * 255) / 255;
  });
  return time => {
    const frame = phase(time / motion.periodMs);
    return (x, y) => {
      const first = curve[(forward[y][x] - frame) & (cycle - 1)];
      return reverse ? (first + curve[(reverse[y][x] + frame) & (cycle - 1)]) / 2 : first;
    };
  };
}
