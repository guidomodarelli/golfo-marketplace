/**
 * Los kits de bash, zsh y PowerShell se cargan como los distribuye la skill y dan la misma tabla y el mismo recuadro
 * que el de Node. Un shell que no está instalado se saltea, salvo que KIT_SHELLS_REQUIRED (en la CI) lo nombre.
 * KIT_BASH, KIT_ZSH y KIT_PWSH eligen otro ejecutable.
 */
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { copyFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, describe, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import * as kit from '../scripts/terminal/kit.mjs';

const KITS = fileURLToPath(new URL('../scripts/terminal/', import.meta.url));
const DOCUMENT = readFileSync(new URL('../references/terminal.md', import.meta.url), 'utf8');
const ROWS = [
  ['Servicio', 'Estado', 'Detalle'],
  ['api', 'done', 'Publicación en São Paulo'],
  ['cache', 'error', 'Sin respuesta'],
  ['worker', 'warning', 'https://ejemplo.test/una/ruta/bastante/larga'],
];
const BOX = ['Resumen', '2 servicios, 1 con aviso', 'Siguiente paso: revisar el servicio worker antes de cerrar la ventana'];
const WIDTHS = [80, 34];
const FOUR_BITS = 4;
const REQUIRED = (process.env.KIT_SHELLS_REQUIRED ?? '').split(',');
const directory = mkdtempSync(join(tmpdir(), 'kit-shell-'));
after(() => rmSync(directory, { recursive: true, force: true }));
for (const file of ['kit.sh', 'kit.ps1']) copyFileSync(join(KITS, file), join(directory, file));

const environment = (overrides = {}) => {
  const inherited = Object.fromEntries(Object.entries(process.env)
    .filter(([name]) => !/^(AI_AGENT|CLAUDECODE|CODEX_.*|HERMES_AGENT|TOOL_AGENT|NO_COLOR|FORCE_COLOR|CI|COLORTERM)$/.test(name)));
  return { ...inherited, TERM: 'xterm', LC_ALL: 'C.UTF-8', DOTNET_SYSTEM_GLOBALIZATION_INVARIANT: '1', ...overrides };
};

function run(command, extension, source, overrides) {
  const script = join(directory, 'ejemplo.' + extension);
  writeFileSync(script, source);
  const flags = extension === 'ps1' ? ['-NoProfile', '-NonInteractive', '-File'] : [];
  const result = spawnSync(command, [...flags, script], { env: environment(overrides), encoding: 'utf8', timeout: 30000 });
  if (result.error) throw new Error(command + ' no pudo correr ' + script, { cause: result.error });
  return { status: result.status, stdout: result.stdout.replaceAll('\r\n', '\n'), stderr: result.stderr.replaceAll('\r\n', '\n') };
}

const isInstalled = (command, args) => spawnSync(command, args, { env: environment() }).status === 0;
const lines = text => text.trimEnd().split('\n');

/** Lo que dibuja el kit de Node con la misma tabla y el mismo recuadro. */
function expected(width, depth) {
  const output = { ...kit.outputFor({ isTTY: true, columns: width }, depth) };
  const read = index => row => (index === 1 ? kit.statusLabel(row[index]) : row[index]);
  const columns = ROWS[0].map((title, index) => ({ title, read: read(index), ...(index === 1 ? { colorOf: row => row[1] } : {}) }));
  return { table: [kit.renderTable(output, columns, ROWS.slice(1))].flat().join('\n').split('\n'),
    box: [kit.renderBox(output, BOX[0], BOX.slice(1))].flat().join('\n').split('\n').map(kit.stripAnsi) };
}

const example = language => DOCUMENT.match(new RegExp('^```' + language + '\\n([\\s\\S]*?kit\\.(?:sh|ps1)[\\s\\S]*?)^```$', 'm'))[1];

for (const [name, command, extension] of [
  ['bash', process.env.KIT_BASH ?? 'bash', 'sh'], ['zsh', process.env.KIT_ZSH ?? 'zsh', 'sh'], ['PowerShell', process.env.KIT_PWSH ?? 'pwsh', 'ps1'],
]) {
  const probe = extension === 'ps1' ? ['-NoProfile', '-Command', 'exit 0'] : ['-c', 'exit 0'];
  const skip = REQUIRED.includes(name) || isInstalled(command, probe) ? false : command + ' no está instalado';
  const load = extension === 'ps1' ? '. "$PSScriptRoot/kit.ps1" -Invocation $MyInvocation\n' : '. "' + join(directory, 'kit.sh').replaceAll('\\', '/') + '"\n';

  describe('kit de ' + name, { skip }, () => {
    for (const width of WIDTHS) {
      for (const depth of [1, FOUR_BITS]) {
        test('la tabla y el recuadro coinciden con Node a ' + width + ' columnas y ' + depth + ' bits', () => {
          const quote = text => "'" + text + "'";
          const source = extension === 'ps1' ? load + `
$script:MaximumLayoutColumns = ${width}
Invoke-WithConsole {
  $rows = @(${ROWS.slice(1).map(row => '@{ Name = ' + quote(row[0]) + '; Status = ' + quote(row[1]) + '; Detail = ' + quote(row[2]) + ' }').join(', ')})
  $columns = @(@{ Title = 'Servicio'; Read = { param($row) $row.Name } },
    @{ Title = 'Estado'; Read = { param($row) Get-StatusLabel $row.Status }; ColorOf = { param($row) $row.Status } },
    @{ Title = 'Detalle'; Read = { param($row) $row.Detail } })
  $output = $script:DataOutput; $output.Depth = ${depth}
  Get-RenderedTable -Output $output -Columns $columns -Rows $rows | Write-Output
  Write-Box -Output $script:UiOutput -Title ${quote(BOX[0])} -Lines @(${BOX.slice(1).map(quote).join(', ')})
}` : load + `
printf '%s\\n' ${ROWS.map(row => quote(row.join('|'))).join(' ')} | render_table ${depth} ${width} 2
printf '%s\\n' ${BOX.map(quote).join(' ')} | render_box 1 ${width} >&2
`;
          // PowerShell 5.1 lee como ANSI un archivo sin BOM.
          const result = run(command, extension, extension === 'ps1' ? '\ufeff' + source : source);
          assert.equal(result.status, 0, result.stderr);
          const node = expected(width, depth);
          assert.deepEqual(lines(result.stdout), node.table);
          assert.deepEqual(lines(result.stderr), node.box);
        });
      }
    }

    test('el ejemplo documentado corre y no pinta con NO_COLOR, en CI, por pipe ni bajo un agente', () => {
      for (const overrides of [{}, { NO_COLOR: '1' }, { CI: 'true' }, { DEPLOY_AGENT: '1', FORCE_COLOR: '3' }]) {
        const result = run(command, extension, example(extension === 'ps1' ? 'powershell' : 'bash'), overrides);
        assert.equal(result.status, 0, result.stderr);
        assert.deepEqual(lines(result.stdout), ['Servicio  Estado', 'api       ✔ hecho', 'worker    ! aviso']);
        assert.doesNotMatch(result.stdout + result.stderr, /\x1b/);
      }
    });

    test('un trabajo que falla conserva su código de salida', () => {
      const source = extension === 'ps1'
        ? load + "Invoke-WithConsole { throw 'no respondio' }"
        : load + 'fail_with_seven() { return 7; }\nrun_with_spinner Publicar fail_with_seven\nexit $?';
      const result = run(command, extension, source);
      assert.equal(result.status, extension === 'ps1' ? 1 : 7, result.stderr);
      assert.match(result.stderr, extension === 'ps1' ? /✖ error: no respondio/ : /\.\.\. Publicar/);
    });
  });
}
