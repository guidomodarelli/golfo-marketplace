/** Verifica que las vistas de ambos kits de terminal compongan controles sin reconstruir el dibujo. */
import { parse } from '@babel/parser';
import { spawnSync } from 'node:child_process';
import { readFileSync, readdirSync } from 'node:fs';
import { basename, extname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const prompts = 'plugins/golfo-cli/skills/interactive-cli-design/scripts/prompts';
const visual = 'plugins/golfo-engineering/skills/vivid-visual-output/scripts';
const roots = [prompts + '/node', prompts + '/python', visual + '/launcher', visual + '/terminal'];
// Estos módulos implementan el dibujo, el tema, los efectos por píxel o el acceso a la terminal.
const adapters = new Set(['terminal-ui', 'terminal-controls', 'terminal-reports', 'terminal-text', 'style',
  'kit', 'effects', 'header-canvas', 'screensaver', 'launcher-ui', 'keyboard', 'terminal-keyboard', 'console', 'build-width-data', 'install-launcher']);
const painters = new Set(['paint', 'accent', 'strong', 'bold', 'muted', 'key', 'keycap', 'themedKey', 'themed_key', 'foreground',
  'paintBold', 'paint_bold', 'renderTable', 'render_table', 'renderStackedRows', 'render_stacked_rows',
  'renderBox', 'render_box', 'renderLauncher', 'render_launcher', 'renderDangerBanner', 'render_danger_banner',
  'renderTask', 'render_task']);
const padding = new Set(['ljust', 'rjust', 'center', 'padStart', 'padEnd']);

function viewFiles() {
  return roots.flatMap(root => readdirSync(root, { recursive: true })
    .filter(name => /\.(mjs|py)$/.test(name) && !adapters.has(basename(name, extname(name)).replaceAll('_', '-')))
    .map(name => join(root, name)));
}

/** Extrae los mismos eventos que python-terminal-nodes.py sin importar ni ejecutar las vistas. */
function javascriptNodes(path) {
  const { program } = parse(readFileSync(path, 'utf8'), { sourceType: 'module' });
  const aliases = new Map(program.body.filter(node => node.type === 'ImportDeclaration')
    .flatMap(node => node.specifiers.filter(item => item.type === 'ImportSpecifier')
      .map(item => [item.local.name, item.imported.name])));
  const nodes = [];
  function visit(node) {
    if (!node?.type) return;
    if (node.type === 'CallExpression' || node.type === 'OptionalCallExpression') {
      const { callee } = node;
      const name = callee.property?.name ?? callee.property?.value ?? aliases.get(callee.name) ?? callee.name;
      nodes.push([name === 'repeat' && callee.object?.value === ' ' ? 'spacing' : 'call', name, node.loc.start.line]);
    }
    if (node.type === 'StringLiteral') nodes.push(['literal', node.value, node.loc.start.line]);
    if (node.type === 'TemplateElement') nodes.push(['literal', node.value.cooked, node.loc.start.line]);
    for (const child of Object.values(node)) {
      if (Array.isArray(child)) child.forEach(visit);
      else if (child?.type) visit(child);
    }
  }
  visit(program);
  return nodes;
}

function pythonNodes(paths) {
  if (!paths.length) return {};
  const adapter = fileURLToPath(new URL('./lib/python-terminal-nodes.py', import.meta.url));
  const run = spawnSync(process.env.PYTHON || 'python3', [adapter, ...paths], { encoding: 'utf8' });
  if (run.error) throw run.error;
  if (run.status !== 0) throw new Error(run.stderr);
  return JSON.parse(run.stdout);
}

function violation(type, value) {
  if (type === 'call' && painters.has(value)) return ['UI001', 'Delegá el estilo al tema o a un componente.'];
  if (type === 'spacing' || type === 'call' && padding.has(value)) {
    return ['UI002', 'Pasá margin, gap o minimum a la instancia que necesita espacio.'];
  }
  if (type !== 'literal') return;
  if (/^ *(?:-\w, )?--[\w-]+(?: [<\[][^\n>\]]+[>\]])? {2,}\S/mu.test(value)) {
    return ['UI002', 'Componé las columnas de ayuda con Help y Flag.'];
  }
  // El movimiento de cursor y el reset al salir pertenecen a la superficie de terminal.
  if (/\x1b\[(?!0?m)[0-9;:]+m/u.test(value)) return ['UI003', 'Declarar el color en el tema.'];
  if (/[❯◉◯⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏╭╮╰╯│★☆▏]|\[(?:S\/n|s\/N|Enter|Esc|Ctrl\+[a-zA-Z])\]|Enter\/Esc/u.test(value)) {
    return ['UI004', 'Usá los componentes de selección, indicador, panel o atajo correspondientes.'];
  }
}

const files = process.argv.length > 2 ? process.argv.slice(2) : viewFiles();
const report = { passed: [], failed: [], unchecked: [] };
const python = pythonNodes(files.filter(path => path.endsWith('.py')));
for (const path of files) {
  const nodes = path.endsWith('.mjs') ? javascriptNodes(path) : python[path];
  if (!nodes) {
    report.unchecked.push(path);
    continue;
  }
  const findings = nodes.flatMap(([type, value, line]) => {
    const issue = violation(type, value);
    return issue ? [{ rule: issue[0], path, line, fix: issue[1] }] : [];
  });
  if (!findings.length) report.passed.push(path);
  report.failed.push(...findings.sort((first, second) => first.line - second.line));
}
console.log(JSON.stringify(report, null, 2));
if (!files.length || report.failed.length || report.unchecked.length) process.exitCode = 1;
