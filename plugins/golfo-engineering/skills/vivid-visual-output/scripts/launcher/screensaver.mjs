/** Adaptador de ttfx para Omarchy. El motor solo ve pipes. La terminal pertenece al lanzador. */
import { spawnSync } from 'node:child_process';

const MAX_BYTES = 12 * 1024 * 1024;
const TIMEOUT_MS = 750;
const FRAME_INTERVAL_MS = 40;
const MAX_FRAMES = 300;
const OPTIONS = { timeout: TIMEOUT_MS, windowsHide: true, killSignal: 'SIGKILL' };

/** La lista procede del motor instalado. Sin él se conserva el catálogo propio. */
export function screensaverNames() {
  const result = spawnSync('ttfx', ['--help'], { ...OPTIONS, encoding: 'utf8' });
  if (result.status !== 0) return [];
  return Array.from(result.stdout.matchAll(/^  ([a-z]+) +/gm), (match) => match[1]).filter((name) => name !== 'help');
}

/** Solo pasan colores SGR y texto del tamaño del lienzo, nunca órdenes de cursor de ttfx. */
function frameLines(frame, rows, columns) {
  const lines = frame.split('\n');
  if (lines.length !== rows) return null;
  for (const line of lines) {
    const plain = line.replace(/\x1b\[[0-9;]*m/g, '');
    if (/[\x00-\x1f\x7f-\x9f]/.test(plain) || [...plain].length > columns) return null;
  }
  return lines;
}

/** Captura una vuelta acotada, también para matrix y thunderstorm que usan tiempo de pared. */
export function screensaverAnimation(name, text, rows, columns, gradient) {
  const args = ['--frame-rate', '0', '--seed', '1', '--ignore-terminal-dimensions', '--no-eol', '--no-restore-cursor',
    '--canvas-width', String(columns), '--canvas-height', String(rows), '--anchor-text', 'c', name];
  // El color del texto es independiente de la dirección en que se mueve el efecto.
  const gradientOption = name === 'synthgrid' ? '--text-gradient' : '--final-gradient';
  args.push(`${gradientOption}-direction`, 'diagonal', `${gradientOption}-stops`, ...gradient.map((rgb) => Buffer.from(rgb).toString('hex')));
  const result = spawnSync('ttfx', args, { ...OPTIONS, input: text, maxBuffer: MAX_BYTES });
  const marker = Buffer.from(`\x1b8\x1b7\x1b[${rows}A`);
  const data = result.stdout?.subarray(0, MAX_BYTES) ?? Buffer.alloc(0);
  const offsets = [];
  for (let start = data.indexOf(marker); start !== -1; start = data.indexOf(marker, start + marker.length)) offsets.push(start);
  if (result.status === 0 && data.length < MAX_BYTES) offsets.push(data.length);
  if (offsets.length < 2) return null;
  const count = Math.min(MAX_FRAMES, offsets.length - 1);
  return {
    frame(time) {
      const index = Math.floor((Math.floor(time / FRAME_INTERVAL_MS) % count) * (offsets.length - 1) / count);
      return frameLines(data.toString('utf8', offsets[index] + marker.length, offsets[index + 1]), rows, columns);
    },
  };
}
