#!/usr/bin/env node
/**
 * Verifica que un cambio no rompa la paridad entre las versiones de un componente escritas en varios lenguajes.
 *
 * Un grupo de versiones ("ports") es un conjunto de archivos que implementan lo mismo en lenguajes distintos.
 * Se arma de dos formas:
 * - Declarado: un archivo `parity.json` del repo lista sus grupos ({ groups: [{ name, files, tests }] }), con rutas
 *   relativas a la carpeta del manifiesto.
 * - Inferido: archivos de la misma carpeta con el mismo nombre base y extensiones de lenguajes distintos
 *   (`catalog.mjs`, `catalog.sh`, `catalog.py`).
 *
 * Para cada grupo que el diff toca:
 * - Si cambiaron todas sus versiones, está bien.
 * - Si cambió solo una parte y también cambió su suite de paridad (los `tests` del manifiesto o, en un grupo inferido,
 *   un archivo cuyo nombre dice parity o conformance), queda como aviso: el caso nuevo de la suite prueba que las otras
 *   versiones ya se comportan así.
 * - Si cambió solo una parte y la suite no, es una brecha de paridad: sale con 1.
 *
 * Uso: node check-parity-diff.mjs [--base <ref>] [--json] [--help]
 * Salida: 0 sin brechas, 1 con alguna brecha, 2 si los argumentos o git fallan.
 */
import { execFileSync } from 'node:child_process';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

/** Extensión de archivo → lenguaje. Dos extensiones del mismo lenguaje no forman un grupo entre sí. */
export const LANGUAGE_BY_EXTENSION = Object.freeze({
  '.js': 'javascript', '.mjs': 'javascript', '.cjs': 'javascript', '.ts': 'typescript', '.mts': 'typescript',
  '.sh': 'bash', '.bash': 'bash', '.zsh': 'zsh', '.fish': 'fish',
  '.ps1': 'powershell', '.psm1': 'powershell',
  '.py': 'python', '.rb': 'ruby', '.go': 'go', '.rs': 'rust', '.java': 'java', '.kt': 'kotlin',
  '.cs': 'csharp', '.php': 'php', '.lua': 'lua', '.pl': 'perl', '.swift': 'swift', '.dart': 'dart',
});

export const MANIFEST_NAME = 'parity.json';
const PARITY_TEST_PATTERN = /parity|conformance/i;
const DEFAULT_BASE_CANDIDATES = ['origin/main', 'origin/master', 'origin/develop'];
const EXIT_OK = 0;
const EXIT_GAP = 1;
const EXIT_USAGE = 2;

const USAGE = `Uso: node check-parity-diff.mjs [--base <ref>] [--json] [--help]

Compara el diff de la rama (desde el merge-base con <ref>) más el árbol de trabajo y avisa
cuando un cambio tocó solo algunas versiones de un componente escrito en varios lenguajes.

  --base <ref>  rama base (por defecto origin/main, origin/master u origin/develop)
  --json        salida JSON para otro programa o un agente
  --help        esta ayuda

Salida: 0 sin brechas, 1 con alguna brecha de paridad, 2 si los argumentos o git fallan.`;

/** Error de uso o de git, que termina con exit 2. */
class ParityCheckError extends Error {}

function git(cwd, args) {
  try {
    return execFileSync('git', args, { cwd, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  } catch (cause) {
    const stderr = String(cause.stderr ?? '').trim();
    throw new ParityCheckError(`check-parity-diff: git ${args.join(' ')} falló${stderr ? `: ${stderr}` : ''}`, { cause });
  }
}

function refExists(cwd, ref) {
  try {
    execFileSync('git', ['rev-parse', '--verify', '--quiet', `${ref}^{commit}`], { cwd, stdio: 'ignore' });
    return true;
  } catch {
    return false;
  }
}

/** Lenguaje de un archivo según su extensión, o null si no es código de un lenguaje conocido. */
export function languageOf(filePath) {
  return LANGUAGE_BY_EXTENSION[path.extname(filePath).toLowerCase()] ?? null;
}

function toPosix(filePath) {
  return filePath.split(path.sep).join('/');
}

/**
 * Archivos que cambió la rama: commits desde el merge-base con la base, cambios sin commitear y archivos nuevos sin
 * trackear. Un rename cuenta como cambio del nombre viejo y del nuevo.
 */
export function collectChangedFiles(cwd, baseRef) {
  const changed = new Set();
  const addNameStatus = (output) => {
    for (const line of output.split('\n')) {
      if (!line.trim()) continue;
      const [, ...paths] = line.split('\t');
      for (const changedPath of paths) changed.add(changedPath);
    }
  };
  if (baseRef) {
    const mergeBase = git(cwd, ['merge-base', baseRef, 'HEAD']).trim();
    addNameStatus(git(cwd, ['diff', '--name-status', '-M', `${mergeBase}`, 'HEAD']));
  }
  addNameStatus(git(cwd, ['diff', '--name-status', '-M', 'HEAD']));
  for (const untracked of git(cwd, ['ls-files', '--others', '--exclude-standard']).split('\n')) {
    if (untracked.trim()) changed.add(untracked);
  }
  return changed;
}

function readManifestGroups(root) {
  const groups = [];
  const manifests = git(root, ['ls-files', '--cached', '--others', '--exclude-standard', `*${MANIFEST_NAME}`])
    .split('\n')
    .filter((manifestPath) => path.posix.basename(manifestPath) === MANIFEST_NAME);
  for (const manifestPath of manifests) {
    const absolute = path.join(root, manifestPath);
    if (!existsSync(absolute)) continue;
    let manifest;
    try {
      manifest = JSON.parse(readFileSync(absolute, 'utf8'));
    } catch (cause) {
      throw new ParityCheckError(`check-parity-diff: ${manifestPath} no es JSON válido`, { cause });
    }
    if (!Array.isArray(manifest?.groups)) {
      throw new ParityCheckError(`check-parity-diff: ${manifestPath} no tiene un array "groups"`);
    }
    const directory = path.posix.dirname(manifestPath);
    const resolve = (relativePath) => path.posix.normalize(path.posix.join(directory, relativePath));
    manifest.groups.forEach((group, index) => {
      if (!Array.isArray(group?.files) || group.files.length < 2) {
        throw new ParityCheckError(`check-parity-diff: ${manifestPath} groups[${index}] necesita al menos dos "files"`);
      }
      groups.push({
        name: String(group.name ?? `${manifestPath}#${index}`),
        source: manifestPath,
        files: group.files.map(resolve),
        tests: (group.tests ?? []).map(resolve),
      });
    });
  }
  return groups;
}

/** Grupos inferidos: hermanos de cada archivo cambiado con el mismo nombre base y otro lenguaje. */
function inferGroups(root, changedFiles, declaredFiles) {
  const groups = new Map();
  for (const changedPath of changedFiles) {
    if (!languageOf(changedPath) || declaredFiles.has(changedPath)) continue;
    const directory = path.posix.dirname(changedPath);
    const stem = path.posix.basename(changedPath, path.posix.extname(changedPath));
    const key = `${directory}/${stem}`;
    if (groups.has(key)) continue;
    const members = new Set();
    const absoluteDirectory = path.join(root, directory);
    const candidates = existsSync(absoluteDirectory) ? readdirSync(absoluteDirectory) : [];
    for (const entry of candidates) {
      if (path.extname(entry) && path.basename(entry, path.extname(entry)) === stem && languageOf(entry)) {
        members.add(directory === '.' ? entry : `${directory}/${entry}`);
      }
    }
    for (const otherPath of changedFiles) {
      // Una versión borrada sigue siendo parte del grupo aunque ya no esté en disco.
      if (path.posix.dirname(otherPath) === directory && languageOf(otherPath)
        && path.posix.basename(otherPath, path.posix.extname(otherPath)) === stem) {
        members.add(otherPath);
      }
    }
    const files = [...members].filter((member) => !declaredFiles.has(member)).sort();
    if (new Set(files.map(languageOf)).size >= 2) {
      groups.set(key, { name: key, source: 'inferido', files, tests: null });
    }
  }
  return [...groups.values()];
}

/**
 * Evalúa cada grupo tocado por el diff.
 * @returns {{ status: 'ok' | 'warn' | 'gap', name: string, source: string, changed: string[], unchanged: string[],
 *   tests: string[] }[]}
 */
export function evaluateParity(root, changedFiles) {
  const declared = readManifestGroups(root);
  const declaredFiles = new Set(declared.flatMap((group) => group.files));
  const changedParityTests = [...changedFiles].filter((changedPath) => PARITY_TEST_PATTERN.test(path.posix.basename(changedPath)));
  const results = [];
  for (const group of [...declared, ...inferGroups(root, changedFiles, declaredFiles)]) {
    const changed = group.files.filter((file) => changedFiles.has(file));
    if (changed.length === 0) continue;
    const unchanged = group.files.filter((file) => !changedFiles.has(file));
    const tests = group.tests ? group.tests.filter((test) => changedFiles.has(test)) : changedParityTests;
    const status = unchanged.length === 0 ? 'ok' : tests.length > 0 ? 'warn' : 'gap';
    results.push({ status, name: group.name, source: group.source, changed, unchanged, tests });
  }
  return results;
}

function parseArguments(argv) {
  const options = { base: null, json: false, help: false };
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    if (argument === '--help' || argument === '-h') options.help = true;
    else if (argument === '--json') options.json = true;
    else if (argument === '--base') {
      options.base = argv[index + 1];
      index += 1;
      if (!options.base) throw new ParityCheckError('check-parity-diff: --base necesita una ref');
    } else throw new ParityCheckError(`check-parity-diff: argumento desconocido «${argument}». Probá --help.`);
  }
  return options;
}

function colorEnabled(stream) {
  if (process.env.NO_COLOR !== undefined || process.env.TERM === 'dumb') return false;
  if (process.env.FORCE_COLOR && process.env.FORCE_COLOR !== '0') return true;
  return Boolean(stream.isTTY);
}

function renderReport(results, baseRef, useColor) {
  const paint = (code, text) => (useColor ? `\u001b[${code}m${text}\u001b[0m` : text);
  const symbol = { ok: paint('32', '✔'), warn: paint('33', '⚠'), gap: paint('31', '✖') };
  const lines = [paint('1', `Paridad entre lenguajes${baseRef ? ` (desde ${baseRef})` : ''}`)];
  if (results.length === 0) {
    lines.push(`${paint('2', '–')} El cambio no toca ningún componente con versiones en varios lenguajes.`);
    return lines.join('\n');
  }
  for (const result of results) {
    lines.push(`${symbol[result.status]} ${result.name} ${paint('2', `(${result.source})`)}`);
    lines.push(`    cambiaron: ${result.changed.join(', ')}`);
    if (result.unchanged.length > 0) lines.push(`    sin cambios: ${result.unchanged.join(', ')}`);
    if (result.status === 'warn') {
      lines.push(`    suite de paridad tocada: ${result.tests.join(', ')}; confirmá que las otras versiones ya pasan el caso nuevo.`);
    }
    if (result.status === 'gap') {
      lines.push('    hacé el mismo cambio en las versiones sin cambios, o sumá a la suite de paridad el caso que prueba que ya se comportan así.');
    }
  }
  const gaps = results.filter((result) => result.status === 'gap').length;
  const warnings = results.filter((result) => result.status === 'warn').length;
  const summary = gaps > 0 ? paint('31', `✖ ${gaps} brecha(s) de paridad`) : paint('32', '✔ Sin brechas de paridad');
  lines.push('', `${summary}${warnings > 0 ? paint('33', ` · ${warnings} aviso(s)`) : ''}`);
  return lines.join('\n');
}

/** Punto de entrada; devuelve el exit code. */
export function main(argv = process.argv.slice(2), cwd = process.cwd()) {
  let options;
  try {
    options = parseArguments(argv);
    if (options.help) {
      process.stdout.write(`${USAGE}\n`);
      return EXIT_OK;
    }
    const root = git(cwd, ['rev-parse', '--show-toplevel']).trim();
    let baseRef = options.base;
    if (baseRef && !refExists(root, baseRef)) {
      throw new ParityCheckError(`check-parity-diff: la ref base «${baseRef}» no existe`);
    }
    baseRef ??= DEFAULT_BASE_CANDIDATES.find((candidate) => refExists(root, candidate)) ?? null;
    const changedFiles = new Set([...collectChangedFiles(root, baseRef)].map(toPosix));
    const results = evaluateParity(root, changedFiles);
    const hasGap = results.some((result) => result.status === 'gap');
    if (options.json) {
      process.stdout.write(`${JSON.stringify({ base: baseRef, ok: !hasGap, groups: results }, null, 2)}\n`);
    } else {
      process.stdout.write(`${renderReport(results, baseRef, colorEnabled(process.stdout))}\n`);
    }
    return hasGap ? EXIT_GAP : EXIT_OK;
  } catch (error) {
    if (!(error instanceof ParityCheckError)) throw error;
    process.stderr.write(`✖ ${error.message}\n`);
    return EXIT_USAGE;
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = main();
}
