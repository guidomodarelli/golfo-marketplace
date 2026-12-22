/** El filtro, las marcas y las teclas que borran dan lo mismo en Node y en Python. */
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { describe, it } from 'node:test';
import { fileURLToPath } from 'node:url';
import { editDistance, filterChoices, rankChoices } from '../node/index.mjs';
import { consoleSequence, editingLabels, readsConsoleKeys, splitSequences } from '../node/terminal-keyboard.mjs';
import { editedText, highlightCharacters } from '../node/terminal-text.mjs';

const MENU = [
  ['crear', 'Crear recurso'], ['editar', 'Modificar recurso'], ['por-codigo', 'Buscar recursos › Por código'],
  ['por-nombre', 'Buscar recursos › Por nombre'], ['borrar', 'Eliminar recurso', 'no se puede deshacer'],
  ['dar', 'Dar acceso a México'], ['quitar', 'Quitar acceso'], ['ver', 'Ver documentación del recurso'],
];
const GROUPS = [[0, 'Recursos'], [5, 'Accesos']];
const SUBGROUPS = [[0, 'Crear'], [1, 'Modificar'], [2, 'Consultar'], [4, 'Eliminar'], [6, 'Eliminar'], [7, 'Consultar']];
const QUERIES = ['', ' ', 'recurso', 'RECURSO', 'mexico', 'México', 'vdr', 'rec cre', 'cre rec', 'bcod', 'por c', 'crera', 'mofidicar',
  'deshacer', 'zzz', 'e', 'acceso', 'dar', '›', 'eliminar rec', 'documentacion', 'me\u0301xico', 'ñ'];
const PIECES = ['re', 'cu', 'so', 'á', 'É', 'ñ', 'e\u0301', ' ', '-', '日本', '🚀', 'x', '9', '_', '👩‍💻', 'İ', 'ß'];

/** Textos al azar, siempre los mismos. */
function generator(seed) {
  let state = seed;
  const next = limit => { state = (state * 1103515245 + 12345) % 2147483648; return Math.floor(state / 65536) % limit; };
  return { next, text: length => Array.from({ length: 1 + next(length) }, () => PIECES[next(PIECES.length)]).join('') };
}

const { next, text } = generator(431);
const random = Array.from({ length: 250 }, () => {
  const choices = Array.from({ length: 2 + next(9) }, (_, index) => [`v${index}`, `a${text(7)}`, text(3)]);
  return { choices, query: text(3), groups: [[0, 'Uno'], [1, 'Dos']], subgroups: [[1, 'A']], recent: ['v1'] };
});
const cases = {
  filtered: [...QUERIES.map(query => ({ choices: MENU, query, groups: GROUPS, subgroups: SUBGROUPS })),
    { choices: MENU, query: 'recurso', recent: ['ver', 'editar'] }, ...random],
  distances: [['crera', 'crear'], ['', 'abc'], ['abc', ''], ['estado', 'estados'], ['ñandú', 'nandu'], ['ca', 'abc']],
  edited: ['backspace', 'deleteWord', 'clearLine', 'up'].flatMap(key =>
    ['', 'hola', 'uno dos', 'uno dos  ', '  ', 'año e\u0301', 'a 👩‍💻', 'ruta/al-archivo.txt'].map(value => [value, key])),
  marked: ['inverse', 'underline'].flatMap(mark => [['🔧 Reparar', [2, 3, 4], mark], ['\x1b[31mrojo\x1b[0m', [0, 2], mark], ['abc', [], mark]]),
  platforms: ['darwin', 'win32', 'linux'],
  console: ['\b', '\x7f', '\x1b\b', 'a', '\x1b[A'],
  split: ['\x1b[1;5Hab', '\x1b]11;rgb:ffff/ffff/ffff\x1b\\a', '\x1b]11;rgb:0/0/0\x07', 'a\x1b]11;rgb:ff', '\x1b\x7f\x17'],
};

const shape = ({ value, label, description }) => [value, label, description];
const choice = ([value, label, description]) => ({ value, label, description });

describe('paridad del filtro y del teclado', () => {
  const { status, stdout, stderr } = spawnSync(process.env.PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3'),
    [fileURLToPath(new URL('filtering_driver.py', import.meta.url))],
    { input: JSON.stringify(cases), encoding: 'utf8', env: { ...process.env, PYTHONUTF8: '1' }, maxBuffer: 2 ** 26 });
  assert.equal(status, 0, stderr);
  const python = JSON.parse(stdout);

  it('muestra las mismas opciones, títulos y marcas', () => {
    for (const [index, { choices, query, groups = [], subgroups = [], recent = [] }] of cases.filtered.entries()) {
      const { characters, ...found } = filterChoices(choices.map(choice), query, { groups, subgroups, recent });
      const node = { ...found, characters: [...characters].map(([position, marked]) => [position, [...marked].sort((a, b) => a - b)]) };
      assert.deepEqual(python.filtered[index], node, JSON.stringify({ query, choices: choices.map(choice).map(shape) }));
    }
  });

  it('borra, marca, nombra y separa las teclas igual', () => {
    assert.deepEqual(python.distances, cases.distances.map(pair => editDistance(...pair)));
    assert.deepEqual(python.edited, cases.edited.map(pair => editedText(...pair)));
    assert.deepEqual(python.marked, cases.marked.map(([value, positions, mark]) => highlightCharacters(value, new Set(positions), mark)));
    assert.deepEqual(python.labels, cases.platforms.map(editingLabels));
    assert.deepEqual(python.console, cases.console.map(consoleSequence));
    assert.deepEqual(python.split, cases.split.map(data => { const { sequences, rest } = splitSequences(data); return [sequences, rest]; }));
  });
});

describe('orden de la búsqueda', () => {
  const labels = query => rankChoices(MENU.map(choice), query).map(index => MENU[index][1]);

  it('prefiere lo contiguo, después las iniciales y al final los términos sueltos', () => {
    assert.equal(labels('vdr')[0], 'Ver documentación del recurso');
    assert.equal(labels('cre rec')[0], 'Crear recurso');
    assert.equal(labels('rec cre')[0], 'Crear recurso');
    assert.deepEqual(labels('deshacer'), ['Eliminar recurso']);
  });

  it('sugiere ante un error de tipeo sin contarlo como coincidencia', () => {
    const found = filterChoices(MENU.map(choice), 'crera');
    assert.equal(found.matches, 0);
    assert.deepEqual([found.indexes, found.groups], [[0], [[0, '¿Quisiste decir?']]]);
  });
});

describe('teclas que borran en Windows', () => {
  it('traduce la consola clásica solo cuando Node no pide las secuencias VT', () => {
    assert.deepEqual(['20.19.0', '22.16.0', '22.17.0', '23.11.0', '24.1.0', '24.2.0', '26.0.0'].map(version => readsConsoleKeys('win32', version)),
      [true, true, false, true, true, false, false]);
    assert.equal(readsConsoleKeys('linux', '20.0.0'), false);
  });

  it('Ctrl+Backspace, Alt+Backspace y Ctrl+Inicio tienen su nombre', () => {
    assert.deepEqual(editingLabels('win32'), { deleteWord: 'Ctrl+⌫/Alt+⌫/Ctrl+W', clearLine: 'Ctrl+Inicio/Ctrl+U' });
    assert.equal(consoleSequence('\x7f'), '\b');
  });
});
