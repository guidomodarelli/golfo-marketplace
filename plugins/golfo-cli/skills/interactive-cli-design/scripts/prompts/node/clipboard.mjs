/**
 * Copia texto al portapapeles del sistema o, por SSH y si no hay una herramienta, al de la terminal (OSC 52).
 * Todo cambio va también en `cli_prompts/clipboard.py`.
 *
 * @module clipboard
 */
import { spawnSync } from 'node:child_process';

const TIMEOUT_MS = 2000;

/** Programas que copian lo que reciben por stdin, en el orden en que conviene probarlos. */
export function clipboardCommands(platform, env) {
  if (env.SSH_CONNECTION || env.SSH_TTY) return [];
  if (platform === 'win32') return [['clip.exe']];
  if (platform === 'darwin') return [['pbcopy']];
  return [...(env.WAYLAND_DISPLAY ? [['wl-copy']] : []),
    ...(env.DISPLAY ? [['xclip', '-selection', 'clipboard'], ['xsel', '--clipboard', '--input']] : []),
    ...(env.WSL_DISTRO_NAME ? [['clip.exe']] : [])];
}

/**
 * @param {string} text
 * @param {(sequence: string) => void} write Escribe en la terminal.
 * @returns {'system'|'terminal'} Dónde quedó. Con `terminal` no hay forma de saber si el emulador lo aceptó.
 */
export function copyText(text, write, { platform = process.platform, env = process.env } = {}) {
  for (const [program, ...options] of clipboardCommands(platform, env)) {
    // clip.exe solo respeta los acentos en UTF-16 con BOM.
    const input = program === 'clip.exe' ? Buffer.from('\ufeff' + text, 'utf16le') : text;
    const result = spawnSync(program, options, { input, stdio: ['pipe', 'ignore', 'ignore'], timeout: TIMEOUT_MS });
    if (result.status === 0) return 'system';
  }
  write('\x1b]52;c;' + Buffer.from(text, 'utf8').toString('base64') + '\x07');
  return 'terminal';
}
