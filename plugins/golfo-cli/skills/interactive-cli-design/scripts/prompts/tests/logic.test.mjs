// Lógica pura de los prompts de Node: filtro, ventana, teclas, leyenda, ancho y capacidades.
import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  agentOverrideVariable,
  choicesShowIcons,
  createKeyboard,
  createPainter,
  createPromptSession,
  describeKey,
  detectColorDepth,
  displayLabel,
  isAgentSession,
  layoutLegend,
  legendPairs,
  PromptUnavailableError,
  promptAvailability,
  rankChoices,
  splitKeys,
  stripAnsi,
  truncateToWidth,
  visibleWidth,
  visibleWindow,
  windowSize,
} from '../node/index.mjs';
import { validateSections } from '../node/action-menu.mjs';

const terminal = { isTTY: true, setRawMode() {} };
const pipe = { isTTY: false };

describe('rankChoices', () => {
  const choices = [
    { value: 'up', description: 'levanta todo hasta el final' },
    { value: 'status', description: 'muestra el estado' },
    { value: 'mexico', label: '🚨 México' },
    { value: 'billing-test', description: 'cobros en sandbox' },
    { value: 'billing', description: 'cobros y facturas' },
  ];

  it('pone primero lo que empieza con lo escrito y al final lo que solo está en la descripción', () => {
    // status empieza con s; billing-test la tiene en el nombre; up y billing, solo en la descripción.
    assert.deepEqual(rankChoices(choices, 's'), [1, 3, 0, 4]);
  });

  it('ignora mayúsculas y acentos y no confunde los escapes de color con texto', () => {
    const painted = [{ value: 'prod', label: '\x1b[31m🚨 prod\x1b[0m' }, { value: 'mx', label: 'México' }];
    assert.deepEqual(rankChoices(painted, 'MEXICO'), [1]);
    assert.deepEqual(rankChoices(painted, '3'), []);
  });

  it('la palabra entera va antes que la que sigue y sin filtro devuelve todo', () => {
    assert.deepEqual(rankChoices(choices, 'bil'), [4, 3]);
    assert.deepEqual(rankChoices(choices, ''), [0, 1, 2, 3, 4]);
  });
});

describe('emojis de las opciones', () => {
  const environments = [
    { value: 'staging', icon: '🧪' },
    { value: 'produccion', label: 'producción', icon: '🚨' },
  ];

  it('todas las opciones llevan emoji cuando hay color', () => {
    assert.equal(choicesShowIcons(environments, true), true);
    assert.equal(choicesShowIcons(environments, false), false);
    assert.equal(choicesShowIcons([...environments, { value: 'local' }], true), true);
    assert.equal(displayLabel({ value: 'local' }, true), '🔹 local');
    assert.equal(choicesShowIcons([], true), false);
  });

  it('el emoji va junto a la palabra, sin U+FE0F, y sin emojis queda la palabra sola', () => {
    assert.equal(displayLabel(environments[1], true), '🚨 producción');
    assert.equal(displayLabel(environments[1], false), 'producción');
    assert.equal(displayLabel({ value: 'alerta', icon: '⚠️' }, true), '⚠️ alerta');
  });

  it('el filtro no mira el emoji y el ancho cuenta 2 celdas por emoji o bandera', () => {
    assert.deepEqual(rankChoices(environments, 'prod'), [1]);
    assert.equal(visibleWidth(displayLabel({ value: 'mx', label: 'México', icon: '🇲🇽' }, true)), 9);
  });
});

describe('visibleWindow y windowSize', () => {
  it('sigue al resaltado en el medio y se pega a los bordes', () => {
    assert.deepEqual(visibleWindow(0, 15, 8), { start: 0, end: 8, hiddenAbove: 0, hiddenBelow: 7 });
    assert.deepEqual(visibleWindow(6, 15, 8), { start: 2, end: 10, hiddenAbove: 2, hiddenBelow: 5 });
    assert.deepEqual(visibleWindow(14, 15, 8), { start: 7, end: 15, hiddenAbove: 7, hiddenBelow: 0 });
  });

  it('no abre ventana si la lista entra', () => {
    assert.deepEqual(visibleWindow(2, 3, 8), { start: 0, end: 3, hiddenAbove: 0, hiddenBelow: 0 });
  });

  it('aprovecha todas las filas disponibles', () => {
    assert.equal(windowSize(Array(50).fill(1), 34), 32, 'dos filas son para los indicadores');
    assert.equal(windowSize(Array(10).fill(1), 10), 10, 'una lista que entra entera no los lleva');
    assert.ok(windowSize(Array(50).fill(1), 34, [0, 20]) < 32, 'los títulos ocupan filas');
  });

  it('da 0 si no entra el mínimo o la lista entera', () => {
    assert.equal(windowSize(Array(9).fill(1), 4), 0);
    assert.equal(windowSize(Array(9).fill(3), 5), 0, 'cada opción ocupa tres filas');
    assert.equal(windowSize([1, 1], 2), 2);
    assert.equal(windowSize([1, 1], 1), 0);
  });
});

describe('teclas', () => {
  it('separa varias teclas de una lectura y les pone nombre', () => {
    const { keys, rest } = splitKeys('\x1b[Bab\r');
    assert.deepEqual(keys.map((key) => key.name), ['down', 'character', 'character', 'enter']);
    assert.equal(rest, '');
  });

  it('reconoce combinaciones partidas para efectos y paletas', () => {
    for (const [sequence, name] of [['\x1b[1;2S', 'shift+f4'], ['\x1b[1;5S', 'ctrl+f4'], ['\x1b[1;5Q', 'ctrl+f2']]) {
      const { rest } = splitKeys(sequence.slice(0, -1));
      assert.equal(splitKeys(rest + sequence.at(-1)).keys[0].name, name);
    }
  });
  it('separa F3 y F4 partidos sin contaminar el filtro', () => {
    for (const pair of ['\x1bOR\x1bOS', '\x1b[13~\x1b[14~', '\x1b[[C\x1b[[D']) {
      const { keys, rest } = splitKeys('a' + pair.slice(0, -1));
      const tail = splitKeys(rest + pair.slice(-1) + 'b').keys;
      assert.deepEqual([...keys, ...tail].map((key) => key.text || key.name), ['a', 'f3', 'f4', 'b']);
    }
  });
  it('reconoce F2 en las variantes de xterm, VT220 y la consola de Linux', () => {
    for (const sequence of ['\x1bOQ', '\x1b[12~', '\x1b[[B']) assert.equal(splitKeys(sequence).keys[0].name, 'f2');
    assert.equal(describeKey('\x1b[1;2Q').name, 'shift+f2');
  });

  it('deja pendiente una secuencia cortada y la completa con la lectura siguiente', () => {
    const first = splitKeys('a\x1b[');
    assert.deepEqual(first.keys.map((key) => key.text), ['a']);
    assert.equal(first.rest, '\x1b[');
    assert.equal(splitKeys(`${first.rest}A`).keys[0].name, 'up');
  });

  it('entrega un Esc solo cuando se pide vaciar lo pendiente', () => {
    assert.equal(splitKeys('\x1b').keys.length, 0);
    assert.equal(splitKeys('\x1b', { flush: true }).keys[0].name, 'escape');
  });

  it('nombra los controles y deja el texto solo para lo imprimible', () => {
    assert.equal(describeKey('\x03').name, 'interrupt');
    assert.equal(describeKey('\x7f').name, 'backspace');
    assert.equal(describeKey('\b').name, 'deleteWord');
    assert.equal(describeKey(' ').text, ' ');
    assert.equal(describeKey('ñ').text, 'ñ');
    assert.equal(describeKey('\x1b[3~').text, '');
    assert.equal(describeKey('\x02').name, 'unknown');
  });

  it('el decodificador entrega el Esc solo después de esperar y une secuencias partidas entre lecturas', async () => {
    const received = [];
    const decoder = createKeyboard({ onKey: (key) => received.push(key.name), escapeTimeoutMs: 5 });
    decoder.feed('\x1b');
    assert.deepEqual(received, []);
    await new Promise((resolve) => setTimeout(resolve, 20));
    assert.deepEqual(received, ['escape']);
    decoder.feed('\x1b[');
    decoder.feed('B');
    assert.deepEqual(received, ['escape', 'down']);
    decoder.stop();
  });
});

describe('leyenda', () => {
  it('lleva solo las teclas del widget y del estado, con los atajos al final', () => {
    assert.deepEqual(legendPairs({ kind: 'select' }), [['↑/↓', 'mover'], ['Enter', 'elegir']]);
    assert.deepEqual(legendPairs({ kind: 'multiselect', query: 'bi', shortcuts: [['F2', 'acento']] }), [
      ['↑/↓', 'mover'], ['Espacio', 'marcar'], ['Enter', 'confirmar'], ['Backspace', 'borrar'], ['Esc', 'limpiar'], ['F2', 'acento'],
    ]);
    assert.deepEqual(legendPairs({ kind: 'text' }), [['Enter', 'confirmar']]);
    assert.deepEqual(legendPairs({ kind: 'other' }), [['Enter', 'confirmar'], ['Esc', 'volver a la lista']]);
    assert.deepEqual(legendPairs({ kind: 'confirm', defaultYes: true }), [['s', 'sí'], ['n', 'no'], ['Enter', 'sí']]);
  });

  it('sin color usa corchetes y separa los pares con ·', () => {
    assert.deepEqual(layoutLegend([['Espacio', 'marcar'], ['Enter', 'confirmar']], 80), ['[Espacio] marcar   [Enter] confirmar']);
  });

  it('en una terminal angosta parte entre pares, nunca dentro de uno, y no empieza con el separador', () => {
    const lines = layoutLegend(legendPairs({ kind: 'multiselect', query: 'x' }), 36);
    assert.equal(lines.length, 5);
    for (const line of lines) {
      assert.ok(visibleWidth(line) <= 35, `«${line}» pasa de 35 celdas`);
      assert.ok(!line.startsWith(' · '));
      assert.equal((line.match(/\[/g) ?? []).length, (line.match(/\] /g) ?? []).length, `«${line}» corta un par`);
    }
    for (const [key, label] of legendPairs({ kind: 'multiselect', query: 'x' })) {
      assert.ok(lines.some(line => line.includes('[' + key + '] ' + label)));
    }
  });

  it('mide los chips sin contar los escapes de color', () => {
    const painter = createPainter(24);
    const [line] = layoutLegend([['Enter', 'confirmar']], 80, { paintKey: painter.key, paintMuted: painter.muted });
    assert.equal(stripAnsi(line), ' Enter  confirmar');
  });
});

describe('ancho visible', () => {
  it('cuenta los emojis como dos celdas y los escapes como cero', () => {
    assert.equal(visibleWidth('\x1b[31m🚨 prod\x1b[0m'), 7);
    assert.equal(visibleWidth('❯ ◉ México'), 10);
  });

  it('corta sin partir un grapheme y cierra el color', () => {
    const cut = truncateToWidth('\x1b[32mabcdef\x1b[0m', 4);
    assert.equal(stripAnsi(cut), 'abc…');
    assert.ok(cut.includes('\x1b[0m'));
    assert.equal(truncateToWidth('corto', 10), 'corto');
    assert.equal(stripAnsi(truncateToWidth('🚨🚨🚨', 4)), '🚨…');
  });
});

describe('capacidades', () => {
  it('detecta agentes por entorno y respeta <TOOL>_AGENT', () => {
    assert.equal(agentOverrideVariable('release-status'), 'RELEASE_STATUS_AGENT');
    assert.equal(isAgentSession('demo', { CLAUDECODE: '1' }), true);
    assert.equal(isAgentSession('demo', { CODEX_THREAD_ID: 'abc' }), true);
    assert.equal(isAgentSession('demo', { CLAUDECODE: '1', DEMO_AGENT: '0' }), false);
    assert.equal(isAgentSession('demo', { DEMO_AGENT: 'true' }), true);
    assert.equal(isAgentSession('demo', {}), false);
  });

  it('solo deja preguntar con terminal, sin --no-input, sin CI, sin TERM=dumb y sin agente', () => {
    const ask = (overrides) => promptAvailability({ toolName: 'demo', input: terminal, output: terminal, env: {}, ...overrides });
    assert.deepEqual(ask({}), { allowed: true, reason: null });
    assert.equal(ask({ noInput: true }).reason, 'no-input');
    assert.equal(ask({ input: pipe }).reason, 'not-a-terminal');
    assert.equal(ask({ output: pipe }).reason, 'not-a-terminal');
    assert.equal(ask({ env: { CI: 'true' } }).reason, 'ci');
    assert.equal(ask({ env: { CI: 'false' } }).allowed, true);
    assert.equal(ask({ env: { TERM: 'dumb' } }).reason, 'dumb-terminal');
    assert.equal(ask({ env: { AI_AGENT: 'claude-code' } }).reason, 'agent');
  });

  it('una CI inactiva no llega al detector nativo ni cambia el entorno original', () => {
    // Node y Bun desactivan el color por la mera presencia de CI, incluso si vale "false".
    const stream = { isTTY: true, getColorDepth: (environment) => 'CI' in environment ? 1 : 8 };
    for (const value of ['0', 'false', 'FALSE', '']) {
      const env = Object.freeze({ CI: value, TERM: 'xterm-256color' });
      assert.equal(detectColorDepth(stream, { toolName: 'demo', env }), 8);
      assert.equal(detectColorDepth(stream, { toolName: 'demo', env: { ...env, NO_COLOR: '1' } }), 1);
    }
  });

  it('decide el color en el orden de vivid-visual-output', () => {
    const stream = { isTTY: true, getColorDepth: () => 24 };
    assert.equal(detectColorDepth(stream, { toolName: 'demo', env: {} }), 24);
    assert.equal(detectColorDepth(stream, { toolName: 'demo', env: { NO_COLOR: '1', FORCE_COLOR: '3' } }), 1);
    assert.equal(detectColorDepth(stream, { toolName: 'demo', env: { NO_COLOR: '' } }), 24);
    assert.equal(detectColorDepth(stream, { toolName: 'demo', env: { FORCE_COLOR: '0' } }), 1);
    assert.equal(detectColorDepth({ isTTY: false }, { toolName: 'demo', env: { FORCE_COLOR: '2' } }), 8);
    assert.equal(detectColorDepth(stream, { toolName: 'demo', env: { CI: '1' } }), 1);
    assert.equal(detectColorDepth(stream, { toolName: 'demo', env: { CLAUDECODE: '1', FORCE_COLOR: '3' } }), 1);
  });

  it('sin terminal la sesión no toma el teclado y cada prompt lanza PromptUnavailableError con el flag', async () => {
    const session = createPromptSession({ toolName: 'demo', noInput: true, input: terminal, output: terminal, env: {} });
    assert.equal(session.mode, 'none');
    assert.equal(session.blockerDescription, 'se pasó --no-input');
    await assert.rejects(session.select({ message: '¿Entorno?', choices: [{ value: 'a' }], flag: '--environment' }), (caughtError) => {
      assert.ok(caughtError instanceof PromptUnavailableError);
      assert.equal(caughtError.flag, '--environment');
      assert.match(caughtError.message, /pasá --environment/);
      return true;
    });
    session.close();
  });
});

describe('menú de acciones', () => {
  const find = (label, searches) => ({ value: 'buscar', label, searches: searches.map((value) => ({ value })) });

  it('no acepta dos acciones con el mismo valor en una sección, aunque sus submenús difieran', () => {
    const actions = [find('Buscar A', ['a']), find('Buscar B', ['b'])];
    assert.throws(() => validateSections([{ title: 'Recursos', actions }]), /«buscar» se repite/);
    assert.doesNotThrow(() => validateSections(actions.map((action, index) => ({ title: `Sección ${index}`, actions: [action] }))));
  });
});
