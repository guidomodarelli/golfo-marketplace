import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { chmodSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { clipboardCommands, copyText } from '../node/clipboard.mjs';

const python = (source, input, env = process.env) => {
  const result = spawnSync(process.env.PYTHON || 'python3', ['-c', source], { input: JSON.stringify(input), encoding: 'utf8',
    env: { ...env, PYTHONIOENCODING: 'utf-8', PYTHONPATH: fileURLToPath(new URL('../python', import.meta.url)) } });
  assert.equal(result.status, 0, result.error?.message ?? result.stderr);
  return JSON.parse(result.stdout);
};
const COMMANDS = 'import json,sys\nfrom cli_prompts.clipboard import clipboard_commands\nprint(json.dumps([clipboard_commands(*case) for case in json.load(sys.stdin)]))';
const COPY = 'import json,os,sys\nfrom cli_prompts.clipboard import copy_text\ntext, platform, env = json.load(sys.stdin)\nwritten = []\nprint(json.dumps([copy_text(text, written.append, platform=platform, env=env), "".join(written)]))';

test('elige el portapapeles de cada sistema y por SSH ninguno', () => {
  const cases = [['win32', {}], ['darwin', {}], ['linux', {}], ['linux', { WAYLAND_DISPLAY: 'w' }], ['linux', { DISPLAY: ':0' }],
    ['linux', { WAYLAND_DISPLAY: 'w', DISPLAY: ':0', WSL_DISTRO_NAME: 'Ubuntu' }], ['darwin', { SSH_TTY: '/dev/pts/1' }], ['linux', { SSH_CONNECTION: 'x', DISPLAY: ':0' }]];
  const expected = cases.map(([platform, env]) => clipboardCommands(platform, env));
  assert.deepEqual(expected.map(commands => commands.map(([program]) => program)),
    [['clip.exe'], ['pbcopy'], [], ['wl-copy'], ['xclip', 'xsel'], ['wl-copy', 'xclip', 'xsel', 'clip.exe'], [], []]);
  assert.deepEqual(python(COMMANDS, cases), expected);
});

test('sin una herramienta usa la terminal, con los acentos intactos', () => {
  const text = "publicar --message 'año ✔'";
  const written = [];
  assert.equal(copyText(text, sequence => written.push(sequence), { platform: 'linux', env: {} }), 'terminal');
  assert.equal(Buffer.from(written.join('').slice('\x1b]52;c;'.length, -1), 'base64').toString('utf8'), text);
  assert.deepEqual(python(COPY, [text, 'linux', {}]), ['terminal', written.join('')]);
});

test('manda el texto exacto al programa y prueba el siguiente si falla', { skip: process.platform === 'win32' && 'usa programas POSIX' }, () => {
  const directory = mkdtempSync(join(tmpdir(), 'clipboard-'));
  const path = process.env.PATH;
  try {
    const target = join(directory, 'copied');
    for (const [name, body] of [['xclip', 'exit 1'], ['xsel', 'cat > "' + target + '"']]) {
      writeFileSync(join(directory, name), '#!/bin/sh\n' + body + '\n');
      chmodSync(join(directory, name), 0o755);
    }
    process.env.PATH = directory + ':' + path;
    const env = { DISPLAY: ':0' };
    const refuse = () => assert.fail('no tenía que usar la terminal');
    assert.equal(copyText('año a', refuse, { platform: 'linux', env }), 'system');
    assert.equal(readFileSync(target, 'utf8'), 'año a');
    assert.deepEqual(python(COPY, ['año b', 'linux', env]), ['system', '']);
    assert.equal(readFileSync(target, 'utf8'), 'año b');
  } finally {
    process.env.PATH = path;
    rmSync(directory, { recursive: true, force: true });
  }
});
