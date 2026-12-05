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
 *   un archivo cuyo nombre dice parity o conformance y que nombra a una de las versiones del grupo, como `catalog.sh`),
 *   queda como aviso: el caso nuevo de la suite prueba que las otras versiones ya se comportan así.
 * - Si cambió solo una parte y la suite no, es una brecha de paridad: sale con 1.
 * - Una versión nueva al lado de un grupo declarado que no figura en su `parity.json` también es una brecha.
 * - Los grupos declarados suman los miembros que tenían en la base: borrar una versión y sacarla del manifiesto en el
 *   mismo cambio sigue contando como un cambio que las otras versiones o la suite tienen que acompañar.
 *
 * Sin --base usa la rama por defecto del remoto (origin/HEAD) o, si no está, origin/main, origin/master u
 * origin/develop; si no encuentra ninguna, sale con 2 y pide --base.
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
const REMOTE_HEAD_REF = 'refs/remotes/origin/HEAD';
const REMOTE_REF_PREFIX = 'refs/remotes/';
/** Estados de `git diff --name-status` que traen dos rutas: rename y copia. */
const TWO_PATH_STATUSES = /^[RC]/;
const EXIT_OK = 0;
const EXIT_GAP = 1;
const EXIT_USAGE = 2;

const USAGE = `Uso: node check-parity-diff.mjs [--base <ref>] [--json] [--help]

Compara el diff de la rama (desde el merge-base con <ref>) más el árbol de trabajo y avisa
cuando un cambio tocó solo algunas versiones de un componente escrito en varios lenguajes.

  --base <ref>  rama base (por defecto la de origin/HEAD, o origin/main, origin/master u origin/develop)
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

/** Rutas de una salida de git con -z: separadas por NUL y sin las comillas ni escapes de core.quotePath. */
function splitNul(output) {
  return output.split('\0').filter(Boolean);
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
  // Con -z cada entrada es «estado NUL ruta NUL», o «estado NUL vieja NUL nueva NUL» en un rename o una copia.
  const addNameStatus = (output) => {
    const fields = splitNul(output);
    for (let index = 0; index < fields.length;) {
      const pathCount = TWO_PATH_STATUSES.test(fields[index]) ? 2 : 1;
      for (const changedPath of fields.slice(index + 1, index + 1 + pathCount)) changed.add(changedPath);
      index += 1 + pathCount;
    }
  };
  if (baseRef) {
    const mergeBase = git(cwd, ['merge-base', baseRef, 'HEAD']).trim();
    addNameStatus(git(cwd, ['diff', '--name-status', '-z', '-M', `${mergeBase}`, 'HEAD']));
  }
  addNameStatus(git(cwd, ['diff', '--name-status', '-z', '-M', 'HEAD']));
  for (const untracked of splitNul(git(cwd, ['ls-files', '-z', '--others', '--exclude-standard']))) changed.add(untracked);
  return changed;
}

/** Manifiestos del árbol de trabajo: rutas y una función que lee el contenido de cada uno, o null si ya no está. */
function workingTreeManifests(root) {
  const paths = splitNul(git(root, ['ls-files', '-z', '--cached', '--others', '--exclude-standard', `*${MANIFEST_NAME}`]));
  const read = (manifestPath) => {
    const absolute = path.join(root, manifestPath);
    return existsSync(absolute) ? readFileSync(absolute, 'utf8') : null;
  };
  return { paths, read };
}

/** Manifiestos tal como estaban en el commit COMMIT (el merge-base con la rama base). */
function committedManifests(root, commit) {
  const paths = splitNul(git(root, ['ls-tree', '-r', '-z', '--name-only', commit]));
  return { paths, read: (manifestPath) => git(root, ['show', `${commit}:${manifestPath}`]) };
}

function readManifestGroups(root, manifests = workingTreeManifests(root)) {
  const groups = [];
  for (const manifestPath of manifests.paths.filter((candidate) => path.posix.basename(candidate) === MANIFEST_NAME)) {
    const content = manifests.read(manifestPath);
    if (content === null) continue;
    let manifest;
    try {
      manifest = JSON.parse(content);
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

/**
 * Grupos inferidos: hermanos de cada archivo cambiado con el mismo nombre base y otro lenguaje. Si un hermano ya está
 * en un grupo declarado, el archivo cambiado que no figura en ningún parity.json queda como versión sin registrar.
 */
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
    const declaredSiblings = [...members].filter((member) => declaredFiles.has(member));
    const files = [...members].filter((member) => !declaredFiles.has(member)).sort();
    if (declaredSiblings.length > 0) {
      groups.set(key, { name: key, source: 'inferido', files: [...members].sort(), tests: [], unregistered: files });
    } else if (new Set(files.map(languageOf)).size >= 2) {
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
export function evaluateParity(root, changedFiles, baseCommit = null) {
  const declared = readManifestGroups(root);
  if (baseCommit) {
    // Un grupo declarado en la base conserva sus miembros de entonces, aunque el cambio los haya sacado del manifiesto.
    for (const baseGroup of readManifestGroups(root, committedManifests(root, baseCommit))) {
      const current = declared.find((group) => group.source === baseGroup.source && group.name === baseGroup.name);
      if (current) {
        current.files = [...new Set([...current.files, ...baseGroup.files])];
        current.tests = [...new Set([...current.tests, ...baseGroup.tests])];
      } else {
        declared.push(baseGroup);
      }
    }
  }
  const declaredFiles = new Set(declared.flatMap((group) => group.files));
  const changedParityTests = [...changedFiles].filter((changedPath) => PARITY_TEST_PATTERN.test(path.posix.basename(changedPath)));
  const results = [];
  for (const group of [...declared, ...inferGroups(root, changedFiles, declaredFiles)]) {
    const changed = group.files.filter((file) => changedFiles.has(file));
    if (changed.length === 0) continue;
    const unchanged = group.files.filter((file) => !changedFiles.has(file));
    const tests = group.tests ?? changedParityTests.filter((test) => testNamesGroup(root, test, group.files));
    const changedTests = group.tests ? tests.filter((test) => changedFiles.has(test)) : tests;
    const unregistered = group.unregistered ?? [];
    const status = unregistered.length > 0 ? 'gap' : unchanged.length === 0 ? 'ok' : changedTests.length > 0 ? 'warn' : 'gap';
    const result = { status, name: group.name, source: group.source, changed, unchanged, tests: changedTests };
    if (unregistered.length > 0) result.unregistered = unregistered;
    results.push(result);
  }
  return results;
}

/**
 * Un test de paridad cuenta para un grupo inferido solo si nombra a una de sus versiones (`catalog.sh`): un test de
 * paridad de otro componente no prueba nada sobre este. Un test borrado no se puede leer y no cuenta.
 */
function testNamesGroup(root, testPath, groupFiles) {
  const absolute = path.join(root, testPath);
  if (!existsSync(absolute)) return false;
  const content = readFileSync(absolute, 'utf8');
  return groupFiles.some((file) => content.includes(path.posix.basename(file)));
}

/** Rama base por defecto: la de origin/HEAD o la primera de DEFAULT_BASE_CANDIDATES que exista. */
function defaultBase(root) {
  try {
    const remoteHead = execFileSync('git', ['symbolic-ref', '--quiet', REMOTE_HEAD_REF], { cwd: root, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
    const ref = remoteHead.startsWith(REMOTE_REF_PREFIX) ? remoteHead.slice(REMOTE_REF_PREFIX.length) : remoteHead;
    if (ref && refExists(root, ref)) return ref;
  } catch {
    // Sin origin/HEAD: se prueban los nombres de siempre.
  }
  const candidate = DEFAULT_BASE_CANDIDATES.find((name) => refExists(root, name));
  if (candidate) return candidate;
  throw new ParityCheckError(
    `check-parity-diff: no encontré la rama base (origin/HEAD, ${DEFAULT_BASE_CANDIDATES.join(', ')}); pasala con --base <ref>, por ejemplo --base origin/trunk`,
  );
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
    if (result.unregistered) {
      lines.push(`    sin registrar en parity.json: ${result.unregistered.join(', ')}; sumalas a su grupo y a la suite de paridad.`);
    } else if (result.status === 'gap') {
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
    baseRef ??= defaultBase(root);
    const changedFiles = new Set([...collectChangedFiles(root, baseRef)].map(toPosix));
    const mergeBase = git(root, ['merge-base', baseRef, 'HEAD']).trim();
    const results = evaluateParity(root, changedFiles, mergeBase);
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
