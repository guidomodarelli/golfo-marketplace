import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const python = process.env.LAUNCHER_PYTHON ?? process.env.EMOJI_PYTHON ?? 'python3';
const driver = fileURLToPath(new URL('./ports/launcher-interaction.py', import.meta.url));
for (const [runtime, extension] of [[process.execPath, 'mjs'], [python, 'py']]) {
  const scenarios = {
    demo: ['interactive', 'plain', 'time', 'help', 'help-agent', 'help-ci'],
    gallery: ['interactive', 'plain', 'help', 'help-agent', 'help-ci'],
    showcase: ['help', 'help-agent', 'help-ci'],
  };
  for (const [name, modes] of Object.entries(scenarios)) {
    for (const mode of modes) {
      const file = name + '.' + extension;
      const scenario = { plain: 'NO_COLOR sin escapes', interactive: 'interacción completa y cambio de tamaño',
        time: 'hora y pausa bajo el encabezado fijo', help: 'ayuda con encabezado fijo',
        'help-agent': 'ayuda de agente sin escapes', 'help-ci': 'ayuda de CI sin escapes' }[mode];
      test(file + ' en pseudoterminal con ' + scenario, { skip: process.platform === 'win32' && 'necesita pty de POSIX' }, () => {
        const directory = name === 'showcase' ? 'terminal' : 'launcher';
        const script = fileURLToPath(new URL('../scripts/' + directory + '/' + file, import.meta.url));
        const result = spawnSync(python, [driver, runtime, script, mode], { timeout: 45000, encoding: 'utf8' });
        assert.equal(result.status, 0, result.error?.message ?? result.stderr);
      });
    }
  }
}
