// Comportamiento del kit de terminal (scripts/terminal/kit.mjs y kit.py) y de su tabla de anchos. La igualdad byte a
// byte entre los dos lenguajes la cubre terminal-kit-parity.test.mjs; acá se prueba qué tiene que pasar: el ancho
// medido, que las tablas y recuadros no se pasen del layout, la degradación sin color, el brillo y el spinner con su
// reloj real, y la restauración del cursor.
//
// LAUNCHER_PYTHON elige otro Python (la CI prueba el 3.9); si no, EMOJI_PYTHON y después python3.

import { describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { WriteStream } from 'node:tty';
import { fileURLToPath } from 'node:url';
import * as kit from '../scripts/terminal/kit.mjs';
import { buildWidthData, formatWidthData } from '../scripts/terminal/build-width-data.mjs';

const TESTS_DIRECTORY = dirname(fileURLToPath(import.meta.url));
const TERMINAL_DIRECTORY = join(TESTS_DIRECTORY, '..', 'scripts', 'terminal');
const PYTHON = process.env.LAUNCHER_PYTHON ?? process.env.EMOJI_PYTHON ?? 'python3';

function fakeStream({ isTTY = true, columns = 80, rows = 24 } = {}) {
  return { isTTY, columns, rows, text: '', write(text) { this.text += text; return true; } };
}

const lines = (text) => text.split('\n');

describe('hipervínculos OSC 8', () => {
  const link = (url, text, terminator) => `\x1b]8;;${url}${terminator}${text}\x1b]8;;${terminator}`;
  for (const [name, terminator] of [['ST', '\x1b\\'], ['BEL', '\x07']]) {
    test(`cerrados con ${name}, miden lo que su texto y una tabla no se apila por la URL`, () => {
      const docs = link('https://example.com/una/ruta/muy/larga/de/documentacion', 'docs', terminator);
      assert.equal(kit.visibleWidth(docs), 4);
      assert.equal(kit.stripAnsi(docs), 'docs');
      const table = kit.renderTable(kit.outputFor({ isTTY: false }, 1), [{ title: 'Ver', read: (row) => row }], [docs]);
      assert.equal(kit.stripAnsi(table), 'Ver\ndocs');
    });

    test(`cerrados con ${name}, al cortar el texto el vínculo sigue cerrado`, () => {
      const cut = kit.sliceVisible(`${link('https://example.com', 'documentación', terminator)} y más`, 3);
      assert.equal(kit.stripAnsi(cut), 'doc');
      assert.ok(cut.includes(`\x1b]8;;${terminator}`), JSON.stringify(cut));
    });
  }
});

describe('sílabas coreanas descompuestas', () => {
  const HAN = '한'; // 한 en jamo: L + V + T
  test('cada sílaba es un solo carácter de ancho 2 y al cortar no se parte', () => {
    assert.deepEqual(kit.graphemes(`${HAN}글`), [HAN, '글']);
    assert.equal(kit.visibleWidth(HAN), 2);
    assert.equal(kit.sliceVisible(`${HAN}글`, 2), HAN);
    assert.equal(kit.visibleWidth('각'), 2); // 가 precompuesta + T = 각
  });
});

describe('marcas vocálicas que ocupan espacio', () => {
  test('la i de कि se pega a su base: un solo carácter de ancho 1 que no se parte al cortar', () => {
    assert.deepEqual(kit.graphemes('किताब'), ['कि', 'ता', 'ब']);
    assert.equal(kit.visibleWidth('कि'), 1);
    assert.equal(kit.sliceVisible('किताब', 1), 'कि');
  });
});

describe('tabla de anchos', () => {
  const data = JSON.parse(readFileSync(join(TERMINAL_DIRECTORY, 'width-data.json'), 'utf8'));

  test('los rangos están ordenados, sin solaparse y dentro de Unicode', () => {
    for (const ranges of [data.combining, data.spacing, data.wide]) {
      ranges.forEach(([start, end], index) => {
        assert.ok(start <= end && end <= 0x10ffff, `rango inválido ${start}-${end}`);
        if (index > 0) assert.ok(start > ranges[index - 1][1] + 1, `rango ${start} pegado o solapado con el anterior`);
      });
    }
  });

  test('el generador escribe un JSON que se vuelve a leer igual', () => {
    const generated = buildWidthData();
    assert.deepEqual(JSON.parse(formatWidthData(generated)), generated);
    assert.ok(generated.wide.some(([start, end]) => start <= 0x1f600 && 0x1f600 <= end), 'falta 😀 entre los anchos');
  });
});

describe('ancho visible', () => {
  test('mide emoji, CJK, banderas, keycaps y marcas combinantes como los dibuja la terminal', () => {
    assert.equal(kit.visibleWidth('漢字'), 4);
    assert.equal(kit.visibleWidth('🇦🇷'), 2);
    assert.equal(kit.visibleWidth('1️⃣'), 2);
    assert.equal(kit.visibleWidth('👩‍💻'), 2);
    assert.equal(kit.visibleWidth('é'), 1);
    assert.equal(kit.visibleWidth('\x1b[1;36mhola\x1b[0m'), 4);
  });

  test('wrapText deja entera una palabra más ancha que la línea', () => {
    assert.deepEqual(kit.wrapText('ver https://ejemplo.com/ruta/larga ya', 10), ['ver', 'https://ejemplo.com/ruta/larga', 'ya']);
  });

  test('truncateVisible no parte una bandera y cierra el color cortado', () => {
    assert.equal(kit.truncateVisible('🇦🇷🇧🇷🇨🇱', 5), '🇦🇷🇧🇷…');
    assert.equal(kit.sliceVisible('\x1b[32mverde\x1b[0m', 2), `\x1b[32mve${kit.RESET}`);
  });
});

describe('tablas, recuadros y carteles', () => {
  const columns = [
    { title: 'Servicio', read: (row) => row.name },
    { title: 'Ruta', read: (row) => row.url },
  ];
  const rows = [{ name: 'api', url: 'https://ejemplo.com/servicios/api/gateway' }, { name: 'web', url: 'corta' }];

  test('una tabla que entra no se pasa del layout ni deja espacios al final', () => {
    const output = kit.outputFor(fakeStream({ columns: 80 }), 1);
    for (const line of lines(kit.renderTable(output, columns, rows))) {
      assert.ok(kit.visibleWidth(line) <= 80);
      assert.equal(line, line.trimEnd());
    }
  });

  test('apilada: divisoria a lo ancho, campos con sangría y un dato que no entra sin sangría', () => {
    const output = kit.outputFor(fakeStream({ columns: 40 }), 1);
    assert.deepEqual(lines(kit.renderTable(output, columns, rows)), [
      'api', '  Ruta:', 'https://ejemplo.com/servicios/api/gateway', '─'.repeat(40), 'web', '  Ruta: corta',
    ]);
  });

  test('el recuadro deja sin borde solo el dato que no entra', () => {
    const output = kit.outputFor(fakeStream({ columns: 30 }), 1);
    const box = lines(kit.renderBox(output, 'Resumen', ['listo', 'https://ejemplo.com/reportes/2026/corrida']));
    assert.ok(box.includes('https://ejemplo.com/reportes/2026/corrida'));
    assert.ok(box.filter((line) => line.startsWith('│')).every((line) => kit.visibleWidth(line) <= 30));
  });

  test('el cartel de entorno peligroso sin color usa bordes y la palabra sin emoji', () => {
    const output = kit.outputFor(fakeStream({ isTTY: false }), 1);
    const banner = kit.renderDangerBanner(output, 'prod', 'datos reales');
    assert.ok(banner.every((line) => line.startsWith('│ ') && line.endsWith(' │')));
    assert.ok(banner.some((line) => line.includes('PROD · datos reales')));
    assert.ok(!banner.join('').includes('🚨'));
  });
});

describe('detección', () => {
  const terminal = { isTTY: true, getColorDepth: WriteStream.prototype.getColorDepth };
  const environment = { TERM: 'xterm-256color' };

  for (const value of ['0', 'false', 'False', '']) {
    test(`CI=${value} conserva el color de la terminal sin modificar el entorno`, () => {
      const disabled = Object.freeze({ ...environment, CI: value });
      assert.equal(kit.detectColorDepth(terminal, disabled), terminal.getColorDepth(environment));
    });
  }

  test('CI activa conserva texto plano aunque la terminal tenga color', () => {
    assert.equal(kit.detectColorDepth(terminal, { ...environment, CI: 'true', GITHUB_ACTIONS: 'true' }), 1);
  });

  test('bajo un agente no hay color aunque se fuerce', () => {
    assert.equal(kit.detectColorDepth(fakeStream(), { CLAUDECODE: '1', FORCE_COLOR: '3' }), 1);
    assert.equal(kit.detectColorDepth(fakeStream({ isTTY: false }), { FORCE_COLOR: '2' }), 8);
  });
});

describe('pasos y spinner en Node', () => {
  test('sin animación, el latido escribe cada heartbeatIntervalMs', async (context) => {
    context.mock.timers.enable({ apis: ['setInterval'] });
    const stream = fakeStream({ isTTY: false });
    let now = 0;
    const spinner = kit.startSpinner(kit.outputFor(stream, 1), 'Esperar', { now: () => now });
    now = kit.THEME.heartbeatIntervalMs;
    context.mock.timers.tick(kit.THEME.heartbeatIntervalMs);
    spinner.stop();
    spinner.stop();
    assert.equal(stream.text, '... Esperar\n... Esperar (00:20)\n');
  });

  test('un paso fallido relanza el error y deja la marca de error', async () => {
    const stream = fakeStream();
    const output = kit.outputFor(stream, 4);
    await assert.rejects(kit.runStep(output, 'Migrar', async () => { throw new Error('se cayó'); }), /se cayó/);
    assert.ok(stream.text.endsWith(`  ${kit.paint(output, 'error', '✖')} Migrar\n`));
    assert.ok(stream.text.includes(kit.SHOW_CURSOR));
  });

  test('el brillo redibuja el wordmark y devuelve el cursor', async () => {
    const stream = fakeStream({ columns: 80, rows: 24 });
    const output = kit.outputFor(stream, 24);
    const launcher = kit.renderLauncher(output, { name: 'deploy', version: '1.0.0', description: 'Prueba.' });
    const value = await kit.withLauncherShimmer(output, launcher, new Promise((resolve) => setTimeout(() => resolve('hecho'), 150)));
    assert.equal(value, 'hecho');
    assert.ok(stream.text.startsWith(kit.HIDE_CURSOR) && stream.text.endsWith(kit.SHOW_CURSOR));
    assert.ok(stream.text.includes(`\x1b[${launcher.lines.length}A`));
  });

  test('el brillo no escribe nada si la terminal es más baja que el lanzador', async () => {
    const stream = fakeStream({ columns: 80, rows: 2 });
    const output = kit.outputFor(stream, 24);
    const launcher = kit.renderLauncher(output, { name: 'deploy', version: '1.0.0', description: 'Prueba.' });
    await kit.withLauncherShimmer(output, launcher, Promise.resolve());
    assert.equal(stream.text, '');
  });
});

/** Corre un script contra kit.py y devuelve su stdout (UTF-8). */
function runPython(script) {
  const result = spawnSync(PYTHON, ['-c', script], {
    cwd: TERMINAL_DIRECTORY, encoding: 'utf8', env: { ...process.env, PYTHONIOENCODING: 'utf-8' },
  });
  assert.equal(result.status, 0, `${PYTHON} falló: ${result.error?.message ?? result.stderr}`);
  return result.stdout;
}

const PYTHON_PRELUDE = `
import json, sys, time
sys.path.insert(0, '.')
import kit
class Stream:
    def __init__(self, columns=80, rows=24, is_tty=True):
        self.columns, self.rows, self.is_tty, self.text = columns, rows, is_tty, ''
    def write(self, text):
        self.text += text
`;

describe('bytes que escribe kit.py', () => {
  test('create_output deja UTF-8 y \\n aunque el stream traduzca saltos a \\r\\n (Windows con salida redirigida)', () => {
    const written = runPython(`${PYTHON_PRELUDE}
import io
raw = io.BytesIO()
stream = io.TextIOWrapper(raw, encoding='cp1252', newline='\\r\\n')
output = kit.create_output(stream, {})
output.write('paso ✔\\nlisto\\n')
print(raw.getvalue().hex())
`).trim();
    assert.equal(Buffer.from(written, 'hex').toString('utf8'), 'paso ✔\nlisto\n');
  });
});

describe('hilos y salida de kit.py', () => {
  test('el brillo dibuja cuadros desde su hilo, se asienta en el degradé y devuelve el cursor', () => {
    const result = JSON.parse(runPython(`${PYTHON_PRELUDE}
stream = Stream()
output = kit.output_for(stream, 24)
launcher = kit.render_launcher(output, 'deploy', '1.0.0', 'Prueba.')
with kit.launcher_shimmer(output, launcher):
    time.sleep(0.2)
print(json.dumps({'text': stream.text, 'up': kit.ESCAPE + str(len(launcher.lines)) + 'A', 'settled': kit.paint_wordmark(output, launcher.wordmark)[-1]}))
`));
    assert.ok(result.text.startsWith(kit.HIDE_CURSOR) && result.text.endsWith(kit.SHOW_CURSOR));
    assert.ok(result.text.split(result.up).length > 2, 'no dibujó cuadros del brillo');
    assert.ok(result.text.includes(result.settled), 'no se asentó en el degradé');
  });

  test('el brillo no escribe nada sin lugar en la terminal', () => {
    assert.equal(runPython(`${PYTHON_PRELUDE}
stream = Stream(rows=2)
output = kit.output_for(stream, 24)
with kit.launcher_shimmer(output, kit.render_launcher(output, 'deploy', '1.0.0', 'Prueba.')):
    pass
print(repr(stream.text))
`).trim(), "''");
  });

  test('el spinner anima desde su hilo, stop es idempotente y borra la línea', () => {
    const result = JSON.parse(runPython(`${PYTHON_PRELUDE}
stream = Stream()
spinner = kit.start_spinner(kit.output_for(stream, 4), 'Esperar')
time.sleep(0.25)
spinner.stop()
spinner.stop()
print(json.dumps({'text': stream.text}))
`));
    const frames = result.text.split(kit.CLEAR_LINE).filter((part) => part.includes('Esperar'));
    assert.ok(frames.length >= 2, `esperaba varios cuadros, hubo ${frames.length}`);
    assert.ok(result.text.endsWith(`${kit.CLEAR_LINE}${kit.SHOW_CURSOR}`));
    assert.equal(result.text.split(kit.SHOW_CURSOR).length, 2, 'el segundo stop volvió a escribir');
  });

  test('install_terminal_restore devuelve el cursor al salir con Ctrl+C', () => {
    const result = spawnSync(PYTHON, ['-c', `
import os, signal, sys
sys.path.insert(0, '.')
import kit
class Stream:
    is_tty = True
    columns = 80
    rows = 24
    def write(self, text): pass
    def fileno(self): return sys.stdout.fileno()
kit.install_terminal_restore(kit.output_for(Stream(), 4))
signal.raise_signal(signal.SIGINT) if hasattr(signal, 'raise_signal') else os.kill(os.getpid(), signal.SIGINT)
`], { cwd: TERMINAL_DIRECTORY, encoding: 'utf8' });
    assert.equal(result.status, 130, result.stderr);
    assert.equal(result.stdout, `${kit.CLEAR_LINE}${kit.SHOW_CURSOR}`);
  });
});
