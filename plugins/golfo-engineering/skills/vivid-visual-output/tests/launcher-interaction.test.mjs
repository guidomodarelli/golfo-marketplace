import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const python = process.env.LAUNCHER_PYTHON ?? process.env.EMOJI_PYTHON ?? 'python3';
const driver = fileURLToPath(new URL('./ports/launcher-interaction.py', import.meta.url));
for (const [runtime, extension] of [[process.execPath, 'mjs'], [python, 'py']]) {
  for (const name of ['demo', 'gallery']) {
    for (const mode of ['interactive', 'plain']) {
      const file = name + '.' + extension;
      const scenario = mode === 'plain' ? 'NO_COLOR sin escapes' : 'interacción completa y cambio de tamaño';
      test(file + ' en pseudoterminal con ' + scenario, { skip: process.platform === 'win32' && 'necesita pty de POSIX' }, () => {
        const script = fileURLToPath(new URL('../scripts/launcher/' + file, import.meta.url));
        const result = spawnSync(python, [driver, runtime, script, mode], { timeout: 45000, encoding: 'utf8' });
        assert.equal(result.status, 0, result.error?.message ?? result.stderr);
      });
    }
  }
}
