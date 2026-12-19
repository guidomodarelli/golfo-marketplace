import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';

function inspect(context, fixtures, status) {
  const directory = mkdtempSync(join(tmpdir(), 'terminal-ui-'));
  context.after(() => rmSync(directory, { recursive: true, force: true }));
  const files = Object.entries(fixtures).map(([name, source]) => {
    const path = join(directory, name);
    writeFileSync(path, source);
    return path;
  });
  const result = spawnSync(process.execPath, ['scripts/check-terminal-composition.mjs', ...files], { encoding: 'utf8' });
  assert.equal(result.status, status, result.stderr || result.stdout);
  return JSON.parse(result.stdout);
}

test('admite composición, documentación y control de cursor sin ejecutar las vistas', context => {
  const report = inspect(context, {
    'vista.py': '"""[Enter] y [Esc]"""\nwrite("\\x1b[0m\\x1b[?25h")\nLegend([Shortcut(("Enter","Esc"), "cerrar")])',
    'vista.mjs': '// ❯ antes\nthrow Error("no ejecutar");\nPanel([Key("Esc")], { margin: { top: 1 } });',
  }, 0);
  assert.equal(report.passed.length, 2);
  assert.deepEqual(report.failed, []);
  assert.deepEqual(report.unchecked, []);
});

test('detecta pintores, espaciado, colores y controles manuales con línea y corrección en ambos lenguajes', context => {
  const { failed, passed } = inspect(context, {
    'vista.py': 'from kit import paint as pintar\npintar("x")\n" " * width\nf"\\x1b[32m{title}"\n"◯ guardar"\n"  -h, --help  Mostrar ayuda"',
    'vista.mjs': 'import { renderTable as tabla } from "./kit.mjs";\ntabla();\nname.padEnd(3);\n"\\x1b[1;32m";\n"[Enter] ver";\n"Opciones\\n  --nombre <valor>   Elegí el nombre";',
  }, 1);
  assert.deepEqual(passed, []);
  for (const suffix of ['.py', '.mjs']) {
    const errors = failed.filter(item => item.path.endsWith(suffix));
    assert.ok(errors.every(item => item.fix.length > 0));
    assert.deepEqual(errors.map(({ rule, line }) => [rule, line]), [['UI001', 2], ['UI002', 3], ['UI003', 4], ['UI004', 5], ['UI002', 6]]);
  }
});
