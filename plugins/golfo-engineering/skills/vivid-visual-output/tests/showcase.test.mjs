// Vidriera del lanzador y el kit de terminal (scripts/terminal/showcase.mjs y showcase.py): la versión de Node y la
// de Python tienen que dar la misma salida, sin terminal (un pipe) y recorriendo las preguntas en una pseudoconsola.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { describe, test } from 'node:test';
import { fileURLToPath } from 'node:url';

const PYTHON = process.env.LAUNCHER_PYTHON ?? process.env.EMOJI_PYTHON ?? 'python3';
const PTY_DRIVER = fileURLToPath(new URL('./ports/showcase-pty-driver.py', import.meta.url));
const SHOWCASES = [
  ['Node', [process.execPath, fileURLToPath(new URL('../scripts/terminal/showcase.mjs', import.meta.url))]],
  ['Python', [PYTHON, fileURLToPath(new URL('../scripts/terminal/showcase.py', import.meta.url))]],
];
const ESC = String.fromCharCode(27);
// Sin variables de agente ni de color: el modo plano lo decide el pipe, no el entorno de quien corre los tests.
const PLAIN_ENVIRONMENT = Object.fromEntries(Object.entries(process.env).filter(([name]) => (
  !['CLAUDECODE', 'AI_AGENT', 'CODEX_SESSION_ID', 'CODEX_THREAD_ID', 'HERMES_AGENT', 'FORCE_COLOR', 'COLORTERM'].includes(name)
)));
const PLAIN_OUTPUT = `equipo v1.0.0
Da de alta personas en el equipo y les asigna permisos.
Sin terminal interactiva: uso respuestas de ejemplo.

[1/3] Crear la cuenta… ok
[2/3] Asignar permisos… ok
[3/3] Enviar la invitación a lucia@ejemplo.com… ok

╭────────────────────────────────────────────────────────────────╮
│ ✔ Usuario creado · Lucía Fernández                             │
│ ID         usr_1iwlbto                                         │
│ Mail       lucia@ejemplo.com                                   │
│ Rol        editor                                              │
│ País       Uruguay                                             │
│ Avisos     Mail, Slack                                         │
│ Invitación https://equipo.ejemplo.com/invitaciones/usr_1iwlbto │
╰────────────────────────────────────────────────────────────────╯

Equipo (4)
Persona          Rol     País       Estado        Última vez
Ana Pereyra      admin   Argentina  ✔ activo      hace 5 min
Bruno Costa      editor  Brasil     ! inactivo  hace 12 días
Carla Méndez     lector  México     ↷ invitado         nunca
Lucía Fernández  editor  Uruguay    ~ nuevo           recién
`;

const run = ([command, ...args], extraArgs, env = PLAIN_ENVIRONMENT) => (
  spawnSync(command, [...args, ...extraArgs], { encoding: 'utf8', env, timeout: 30000 })
);

describe('la vidriera sin terminal interactiva', () => {
  for (const [language, command] of SHOWCASES) {
    test(`${language}: usa las respuestas de ejemplo y muestra el resultado sin escapes`, () => {
      const result = run(command, ['--fast']);
      assert.equal(result.status, 0, result.stderr);
      assert.equal(result.stdout, PLAIN_OUTPUT);
    });

    test(`${language}: con NO_COLOR también sale plana`, () => {
      const result = run(command, ['--fast'], { ...PLAIN_ENVIRONMENT, NO_COLOR: '1' });
      assert.equal(result.status, 0, result.stderr);
      assert.ok(!result.stdout.includes(ESC));
      assert.equal(result.stdout, PLAIN_OUTPUT);
    });

    test(`${language}: --help muestra el uso y una opción desconocida sale con 2`, () => {
      const help = run(command, ['--help']);
      assert.equal(help.status, 0, help.stderr);
      assert.match(help.stdout, /--fast {6}pasos de 150 ms/);
      const unknown = run(command, ['--rapido']);
      assert.equal(unknown.status, 2);
      assert.match(unknown.stderr, /^✖ Opción desconocida: --rapido\nUso: /);
    });
  }
});

describe('la vidriera con teclas de verdad', () => {
  const results = {};
  for (const [language, command] of SHOWCASES) {
    // Recorre las preguntas en una pseudoconsola real (pty de POSIX): ver tests/ports/showcase-pty-driver.py.
    test(`${language}: valida cada respuesta, filtra sin tildes y crea al usuario`, { skip: process.platform === 'win32' && 'necesita pty de POSIX' }, () => {
      const driver = spawnSync(PYTHON, [PTY_DRIVER, ...command, '--fast'], { encoding: 'utf8', timeout: 90000 });
      assert.equal(driver.status, 0, driver.stderr);
      const { status, visible, result } = JSON.parse(driver.stdout);
      assert.equal(status, 0, visible.slice(-2000));
      for (const message of [
        'Poné nombre y apellido, por ejemplo «Lucía Fernández».',
        '«lucia» no parece un mail: falta la @ o el dominio.',
        'Sin resultados para «xyz»: borrá letras para ver más.',
        'Elegí al menos un canal: sin ninguno no se entera de nada.',
        '✔ ¿Desde qué país trabaja? › 🇺🇾 Uruguay',
      ]) assert.ok(visible.includes(message), `falta «${message}»`);
      // Las teclas de la leyenda son chips como el de F2 del encabezado (con 24 bits de color), no «[Enter]».
      assert.ok(visible.includes(' Enter  confirmar') && !visible.includes('[Enter]'), 'la leyenda no usa el chip de F2');
      for (const line of ['✔ Usuario creado · Lucía Fernández', 'Rol        👀 lector', 'Avisos     📱 SMS', 'Equipo (4)']) {
        assert.ok(result.includes(line), `falta «${line}» en el resultado:\n${result}`);
      }
      results[language] = result;
    });
  }

  test('Node y Python terminan con el mismo resultado', { skip: process.platform === 'win32' && 'necesita pty de POSIX' }, (context) => {
    if (!results.Node || !results.Python) {
      context.skip('falló el recorrido de alguna de las dos');
      return;
    }
    assert.equal(results.Python, results.Node);
  });
});
