#!/usr/bin/env node
/**
 * Ejemplo completo: un CLI de publicación que pregunta lo que falta con los prompts de `index.mjs` y que, sin
 * terminal, con `--no-input` o bajo un agente, sale con 2 nombrando todos los flags que faltan.
 *
 * Uso: node example.mjs [--environment <entorno>] [--services a,b] [--tag <etiqueta>] [--message <texto>]
 *                       [--token-file <ruta>] [--confirm <servicio>] [-y] [--no-input]
 *
 * F2 cambia el color de acento en cualquier momento: durante un paso y dentro de cada pregunta.
 * `PROMPTS_DEMO_STEP_MS` fija cuánto dura cada paso simulado (los tests lo bajan).
 */
import { readFileSync } from 'node:fs';
import { parseArgs } from 'node:util';
import { EquivalentCommand, Flag, Help } from './terminal-controls.mjs';
import { Counter, createTerminalUI, Detail, Notice, Paragraph, Progress, promptUI, Stack, Step, StepDetails, Text } from './terminal-ui.mjs';
import { createPainter, createPromptSession, DEFAULT_THEME, detectColorDepth, PromptUnavailableError } from './index.mjs';

const TOOL_NAME = 'prompts-demo';
const VERSION = '1.0.0';
const EXIT_OK = 0;
const EXIT_FAILED = 1;
const EXIT_USAGE = 2;
const STEP_MS = Number(process.env.PROMPTS_DEMO_STEP_MS ?? 1200);
const REPLACE_LINE = '\r\x1b[2K';
const TOTAL_STEPS = 3;
const SPINNER_INTERVAL_MS = 90;
const TAG_PATTERN = /^[a-z0-9][a-z0-9._-]*$/i;
const PRODUCTION_CONFIRMATION = 'PROD!';
const ENVIRONMENTS = [
  { value: 'desarrollo', label: 'desarrollo', description: 'local, sin datos reales', icon: '💻' },
  { value: 'staging', label: 'staging', description: 'copia de producción', icon: '🧪' },
  { value: 'produccion', label: 'producción', description: 'clientes reales', icon: '🚨' },
];
const SERVICES = [
  ['api', 'API pública'], ['web', 'sitio y panel'], ['worker', 'colas y jobs'], ['billing', 'facturación'],
  ['geolocation', 'ubicación de choferes'], ['notifications', 'push, mail y SMS'], ['search', 'índices de búsqueda'],
  ['reports', 'reportes nocturnos'], ['auth', 'login y tokens'], ['payments', 'cobros con tarjeta'],
  ['media', 'imágenes y videos'], ['analytics', 'métricas de uso'],
].map(([value, description]) => ({ value, description }));
const TAGS = [
  { value: 'latest', description: 'la de siempre' },
  { value: 'stable', description: 'para clientes' },
  { value: 'beta', description: 'solo internos' },
];
/** Acentos que recorre F2: muestran que un atajo global redibuja la pregunta abierta. */
const ACCENTS = [
  { name: 'turquesa', color: DEFAULT_THEME.colors.accent },
  { name: 'violeta', color: { rgb: [178, 132, 255], ansi256: 141, ansi16: 35 } },
  { name: 'naranja', color: { rgb: [255, 160, 90], ansi256: 215, ansi16: 33 } },
];

// ── Validación única: la usan los flags y los prompts ─────────────────────────────────────────────────────────
const validateEnvironment = (value) =>
  ENVIRONMENTS.some((environment) => environment.value === value) ? undefined : `Entorno desconocido «${value}». Válidos: ${ENVIRONMENTS.map((environment) => environment.value).join(', ')}.`;
const validateService = (value) =>
  SERVICES.some((service) => service.value === value) ? undefined : `Servicio desconocido «${value}». Válidos: ${SERVICES.map((service) => service.value).join(', ')}.`;
const validateTag = (value) => (TAG_PATTERN.test(value) ? undefined : 'La etiqueta lleva letras, dígitos, punto, guion o guion bajo.');
const validateMessage = (value) => (value.trim() ? undefined : 'Escribí al menos una palabra.');
const validateToken = (value) => (value.length >= 4 ? undefined : 'El token tiene al menos 4 caracteres.');

const OPTIONS = {
  environment: { argument: 'entorno', description: 'desarrollo, staging o produccion' },
  services: { argument: 'a,b', description: 'servicios a publicar, separados por coma (al menos uno)' },
  tag: { argument: 'etiqueta', description: 'latest, stable, beta u otra' },
  message: { argument: 'texto', description: 'mensaje del release' },
  'token-file': { argument: 'ruta', description: 'archivo con el token de despliegue' },
  confirm: { argument: 'servicio', description: 'en producción, el primer servicio para confirmar sin preguntar' },
  yes: { short: 'y', description: 'publica sin la confirmación final' },
  'no-input': { description: 'nunca pregunta. Sale con código 2 si falta algo' },
  help: { short: 'h', description: 'muestra esta ayuda' },
  version: { description: 'muestra la versión' },
};

function help() {
  const ui = promptUI(createPainter(detectColorDepth(process.stdout, { toolName: TOOL_NAME })));
  const options = Object.entries(OPTIONS).map(([name, { short, argument, description }]) =>
    [Flag(name, { short, argument }), description]);
  const heading = Stack([Text(TOOL_NAME + ' ' + VERSION, { tone: 'strong' }),
    Paragraph('Publica servicios (ejemplo de los prompts de interactive-cli-design).')]);
  const footer = Stack([Paragraph('Sin flags pregunta todo. F2 cambia el acento en cualquier momento.'),
    Paragraph('Salida: 0 bien, 1 falló o se canceló, 2 uso incorrecto o faltan datos, 130 Ctrl+C.')], { margin: { top: 1 } });
  const usage = Help('node example.mjs [opciones]', options, {
    intro: Text('Opciones:', { tone: 'strong', margin: { top: 1 } }), footer, indent: 2,
  });
  return ui.text(Stack([heading, usage], { gap: 1 }), Math.min(80, Math.max(3, process.stdout.columns || 80)));
}

function fail(message, code = EXIT_USAGE) {
  const report = Stack([Notice('error: ' + message, { mark: '✗' }),
    Text('Corré node example.mjs --help', { margin: { left: 2 } })]);
  process.stderr.write(createTerminalUI().text(report, 80) + '\n');
  process.exit(code);
}

function parseFlags(argv) {
  let parsed;
  try {
    parsed = parseArgs({
      args: argv,
      options: Object.fromEntries(Object.entries(OPTIONS).map(([name, { short, argument }]) =>
        [name, { ...(short ? { short } : {}), type: argument ? 'string' : 'boolean' }])),
    });
  } catch (parseError) {
    fail(parseError.message);
  }
  const values = parsed.values;
  const problems = [];
  if (values.environment !== undefined) problems.push(validateEnvironment(values.environment));
  const services = values.services?.split(',').map((service) => service.trim()).filter(Boolean);
  if (services) problems.push(...services.map(validateService), services.length ? undefined : '--services necesita al menos uno.');
  if (values.tag !== undefined) problems.push(validateTag(values.tag));
  if (values.message !== undefined) problems.push(validateMessage(values.message));
  const firstProblem = problems.find(Boolean);
  if (firstProblem) fail(firstProblem);
  return { ...values, services };
}

function readToken(path) {
  try {
    return readFileSync(path, 'utf8').trim();
  } catch (readError) {
    fail(`no pude leer --token-file ${path} (${readError.code ?? readError.message}).`);
  }
  return '';
}

/** Comando para repetir la corrida sin preguntas: comillas simples en POSIX, dobles en Windows; nunca el secreto. */
function equivalentCommand(values) {
  const quote = (value) => (process.platform === 'win32' ? `"${value.replaceAll('"', '\\"')}"` : `'${value.replaceAll("'", "'\\''")}'`);
  const parts = ['node example.mjs', `--environment ${values.environment}`, `--services ${values.services.join(',')}`, `--tag ${quote(values.tag)}`, `--message ${quote(values.message)}`, '--token-file <ruta>'];
  if (values.environment === 'produccion') parts.push(`--confirm ${values.services[0]}`);
  parts.push('--yes');
  return EquivalentCommand(parts, {
    nerdFont: Boolean(process.stderr.isTTY) && process.env.NERD_FONT !== '0',
    multiline: process.platform !== 'win32' && Boolean(process.stderr.isTTY), indent: 2, margin: { top: 1 },
  });
}

async function runStep(session, index, title, details, { before = 0, after = 0 } = {}) {
  const startedAt = Date.now();
  const draw = component => {
    const ui = session.mode === 'rich' ? promptUI(session.painter) : createTerminalUI();
    return ui.text(component, Math.max(5, session.columns - 1));
  };
  const elapsed = () => ((Date.now() - startedAt) / 1000).toFixed(1) + 's';
  if (session.mode !== 'rich') {
    process.stderr.write(draw(Progress(title, { counter: Counter(index, TOTAL_STEPS, { brackets: true }) })) + '\n');
    await new Promise(resolve => setTimeout(resolve, STEP_MS));
    process.stderr.write(draw(Detail([Notice('hecho', { mark: '+' }), Text(elapsed())], { margin: { left: 2 } })) + '\n');
    return;
  }
  let frame = 0;
  const drawFrame = () => {
    const spinning = Step(index, TOTAL_STEPS, title, { frame, elapsed: elapsed(), clip: true, margin: { top: frame ? 0 : before } });
    process.stderr.write(REPLACE_LINE + draw(spinning));
    frame += 1;
  };
  drawFrame();
  const timer = setInterval(drawFrame, SPINNER_INTERVAL_MS);
  await new Promise(resolve => setTimeout(resolve, STEP_MS));
  clearInterval(timer);
  const result = Stack([Step(index, TOTAL_STEPS, title, { mark: '✓', elapsed: elapsed() }),
    StepDetails(details, { margin: { left: 4 } })], { margin: { bottom: after } });
  process.stderr.write(REPLACE_LINE + draw(result) + '\n');
}

async function main() {
  const flags = parseFlags(process.argv.slice(2));
  if (flags.help) return void process.stdout.write(help() + '\n');
  if (flags.version) return void process.stdout.write(createTerminalUI().text(Text(VERSION)) + '\n');

  let accentIndex = 0;
  const themeWithAccent = (index) => ({ ...DEFAULT_THEME, colors: { ...DEFAULT_THEME.colors, accent: ACCENTS[index].color } });
  const session = createPromptSession({
    toolName: TOOL_NAME,
    noInput: flags['no-input'],
    shortcuts: [
      {
        keys: ['f2'],
        legend: ['F2', 'acento'],
        action: (current) => {
          accentIndex = (accentIndex + 1) % ACCENTS.length;
          current.setTheme(themeWithAccent(accentIndex));
        },
      },
    ],
  });

  // Sin terminal no se pregunta: se nombran todos los flags que faltan, en una línea.
  const missing = [
    !flags.environment && '--environment',
    !flags.services && '--services',
    !flags.tag && '--tag',
    !flags.message && '--message',
    !flags['token-file'] && '--token-file',
  ].filter(Boolean);
  if (!session.canPrompt && missing.length) {
    session.close();
    fail(`faltan ${missing.join(', ')} y no puedo preguntar (${session.blockerDescription}).`);
  }

  try {
    await runStep(session, 1, 'Leer manifiestos', ['apps/web/package.json', 'apps/api/package.json'], { after: 1 });
    let asked = false;
    const ask = async (prompt) => {
      asked = true;
      return prompt();
    };
    const environment = flags.environment ?? (await ask(() => session.select({ message: '¿A qué entorno publico?', choices: ENVIRONMENTS, flag: '--environment' })));
    if (!flags.environment && environment === 'produccion') {
      await session.secret({
        message: '🚨 Producción · Confirmación obligatoria',
        validate: (value) => value === PRODUCTION_CONFIRMATION ? undefined : 'La confirmación no coincide.',
      });
    }
    const services = flags.services ?? (await ask(() => session.multiselect({ message: '¿Qué servicios publico?', choices: SERVICES, minimum: 1, flag: '--services' })));
    const tag = flags.tag ?? (await ask(() => session.select({ message: '¿Con qué etiqueta?', choices: TAGS, other: { placeholder: 'por ejemplo, 2.3.0-rc1', validate: validateTag }, flag: '--tag' })));
    const message = flags.message ?? (await ask(() => session.text({ message: 'Mensaje del release', placeholder: 'qué cambia, en una línea', validate: validateMessage, flag: '--message' })));
    const token = flags['token-file'] ? readToken(flags['token-file']) : await ask(() => session.secret({ message: 'Token de despliegue', validate: validateToken, flag: '--token-file' }));
    if (validateToken(token)) fail(`el token de --token-file ${flags['token-file']} es demasiado corto.`);

    if (environment === 'produccion' && flags.confirm !== services[0]) {
      await ask(() => session.typedConfirmation({ message: `Escribí «${services[0]}» para publicar en producción`, expected: services[0], flag: `--confirm ${services[0]}` }));
    }
    if (!flags.yes) {
      const environmentLabel = ENVIRONMENTS.find((candidate) => candidate.value === environment).label;
      const accepted = await ask(() => session.confirm({ message: `¿Publico ${services.length} servicios en ${environmentLabel} con la etiqueta ${tag}?`, defaultValue: environment !== 'produccion', flag: '--yes' }));
      if (!accepted) {
        session.close();
        const notice = Notice('Cancelado antes de publicar: no se cambió nada.', { mark: '↷' });
        process.stderr.write(promptUI(session.painter).text(notice, session.columns) + '\n');
        process.exit(EXIT_FAILED);
      }
    }

    await runStep(session, 2, 'Subir imágenes', services.map((service) => `registry.local/${service}:${tag}`), { before: 1 });
    await runStep(session, 3, 'Publicar servicios', services.map((service) => `${service} → réplicas sanas`));
    session.close();

    if (asked) {
      const repeat = equivalentCommand({ environment, services, tag, message });
      process.stderr.write(createTerminalUI().text(repeat, Math.max(5, session.columns)) + '\n');
    }
    process.stdout.write(`environment=${environment} services=${services.join(',')} tag=${tag} accent=${ACCENTS[accentIndex].name}\n`);
  } catch (caughtError) {
    session.close();
    if (caughtError instanceof PromptUnavailableError) fail(caughtError.message);
    throw caughtError;
  }
  return undefined;
}

await main();
process.exit(EXIT_OK);
