#!/usr/bin/env node
/**
 * Compara cuántas piezas de interfaz (modales, popovers, botones y campos) hay en los archivos cambiados
 * contra una base de git. Conteo estático de etiquetas: no abre los componentes por dentro.
 *
 * Uso: node count-ui-pieces.mjs [--base <ref>] [rutas...]
 * Sale con 0 si no hay más piezas, 1 si hay más y 2 si no pudo comparar.
 */
import { spawnSync } from 'node:child_process';
import { readFileSync, existsSync } from 'node:fs';
import { extname, join } from 'node:path';
import { pathToFileURL } from 'node:url';

const DEFAULT_BASE = 'origin/main';
const EXIT = { passed: 0, failed: 1, unavailable: 2 };
const MARKUP_EXTENSIONS = new Set(['.jsx', '.tsx', '.js', '.vue', '.svelte', '.html']);
const TEST_FILE_PATTERN = /(^|\/)(__tests__|tests?|e2e)\/|\.(test|spec|stories)\.[^/]+$/;
const COMMENT_PATTERN = /<!--[\s\S]*?-->|\/\*[\s\S]*?\*\/|(?<=^|\s)\/\/.*$/gm;
/** Una etiqueta de apertura. El lookbehind descarta genéricos de TypeScript, como `useRef<Button>`. */
const OPENING_TAG_PATTERN = /(?<![\w$)\]])<([A-Za-z][\w.-]*)/g;
/** El nombre termina en la pieza, así `DialogTitle` o `ButtonGroup` no cuentan como otra más. */
const PIECE_PATTERNS = {
  modals: /(dialog|modal|drawer|sheet)$/i,
  popovers: /(popover|dropdown-?menu|context-?menu)$/i,
  buttons: /button$/i,
  fields: /^(input|select|textarea)$|(input|select|textarea|checkbox|switch|combobox|text-?field)$/i,
};

/** Cuenta las piezas de un archivo. `Dialog.Root` cuenta como `Dialog`; sus otras partes, no. */
export function countPieces(source) {
  const counts = Object.fromEntries(Object.keys(PIECE_PATTERNS).map((piece) => [piece, 0]));
  for (const [, tag] of source.replace(COMMENT_PATTERN, '').matchAll(OPENING_TAG_PATTERN)) {
    const name = tag.replace(/\.Root$/, '');
    if (name.includes('.')) continue;
    const match = Object.entries(PIECE_PATTERNS).find(([, pattern]) => pattern.test(name));
    if (match) counts[match[0]] += 1;
  }
  return counts;
}

const add = (left, right) => Object.fromEntries(Object.keys(left).map((piece) => [piece, left[piece] + right[piece]]));
const total = (counts) => Object.values(counts).reduce((sum, count) => sum + count, 0);

function git(args, cwd) {
  const { status, stdout, stderr, error } = spawnSync('git', args, { cwd, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  if (error || status !== 0) {
    throw new Error(`count-ui-pieces: falló git ${args.join(' ')}: ${(error?.message ?? stderr).trim()}`, { cause: error });
  }
  return stdout;
}

/** Compara el árbol de trabajo con el ancestro común de `base`, incluidos los archivos sin trackear. */
export function compare({ base, paths, cwd }) {
  const root = git(['rev-parse', '--show-toplevel'], cwd).trim();
  const ancestor = git(['merge-base', base, 'HEAD'], cwd).trim();
  // Sin rutas se revisa todo el repo, aunque se corra desde un subdirectorio: `ls-files` solo mira el actual.
  const pathspecs = paths.length > 0 ? paths : [':/'];
  const list = (args) => git([...args, '--', ...pathspecs], cwd).split('\0').filter(Boolean);
  // Sin detectar renombres, un archivo movido cuenta en los dos lados y se compensa.
  const tracked = list(['diff', '--name-only', '--no-relative', '--no-renames', '-z', ancestor]);
  const untracked = list(['ls-files', '--others', '--exclude-standard', '--full-name', '-z']);
  const changed = [...new Set([...tracked, ...untracked])].filter((file) => !TEST_FILE_PATTERN.test(file)).sort();
  const files = changed.filter((file) => MARKUP_EXTENSIONS.has(extname(file)));
  const inBase = new Set(git(['ls-tree', '-r', '--name-only', '-z', '--full-tree', ancestor], cwd).split('\0'));

  let before = countPieces('');
  let after = countPieces('');
  for (const file of files) {
    if (inBase.has(file)) before = add(before, countPieces(git(['show', `${ancestor}:${file}`], cwd)));
    const current = join(root, file);
    if (existsSync(current)) after = add(after, countPieces(readFileSync(current, 'utf8')));
  }

  const rules = [
    { id: 'KIS001', ok: after.modals <= before.modals, message: `Modales: ${before.modals} → ${after.modals}.`,
      fix: 'Probá editar en el lugar o un popover junto al dato, o nombrá por qué la tarea exige el modal.' },
    { id: 'KIS002', ok: total(after) <= total(before), message: `Piezas en total: ${total(before)} → ${total(after)}.`,
      fix: 'Borrá lo que el cambio reemplaza, o nombrá qué tarea nueva justifica cada pieza.' },
  ];
  return {
    base, files, before, after,
    passed: rules.filter(({ ok }) => ok).map(({ id, message }) => ({ id, message })),
    failed: rules.filter(({ ok }) => !ok).map(({ id, message, fix }) => ({ id, message, fix })),
    unchecked: changed.filter((file) => !files.includes(file)),
  };
}

function parseArguments(args) {
  const paths = [];
  let base = DEFAULT_BASE;
  for (let index = 0; index < args.length; index += 1) {
    if (args[index] === '--base') {
      index += 1;
      if (!args[index]) throw new Error('count-ui-pieces: --base necesita una referencia de git.');
      base = args[index];
    } else if (args[index].startsWith('-')) throw new Error(`count-ui-pieces: opción desconocida ${args[index]}.`);
    else paths.push(args[index]);
  }
  return { base, paths };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    const report = compare({ ...parseArguments(process.argv.slice(2)), cwd: process.cwd() });
    console.log(JSON.stringify(report, null, 2));
    if (report.files.length === 0) {
      console.error(`count-ui-pieces: no hay archivos de interfaz cambiados contra ${report.base}.`);
      process.exitCode = EXIT.unavailable;
    } else process.exitCode = report.failed.length ? EXIT.failed : EXIT.passed;
  } catch (error) {
    console.error(error.message);
    process.exitCode = EXIT.unavailable;
  }
}
