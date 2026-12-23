#!/usr/bin/env node
/**
 * Ejemplo completo: un CLI de publicación con una sola definición. De ella salen los flags, la ayuda, las preguntas, el
 * comando equivalente y el JSON. Sin terminal, con `--no-input` o bajo un agente, sale con 2 y nombra lo que falta.
 *
 * F2 cambia el color de acento en cualquier momento: durante un paso y dentro de cada pregunta.
 * `PROMPTS_DEMO_STEP_MS` fija cuánto dura cada paso simulado (los tests lo bajan).
 */
import { choice, DEFAULT_THEME, defineCli, many, runCli, secret, text, toggle } from './index.mjs';
import { Counter, createTerminalUI, Detail, Notice, Progress, promptUI, Stack, Step, StepDetails, Text } from './terminal-ui.mjs';

const STEP_MS = Number(process.env.PROMPTS_DEMO_STEP_MS ?? 1200);
const TOTAL_STEPS = 3;
const SPINNER_INTERVAL_MS = 90;
const MINIMUM_TOKEN_LENGTH = 4;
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

/** En producción el entorno elegido a mano se confirma antes de seguir. */
async function askEnvironment(session) {
  const environment = await session.select({ message: '¿A qué entorno publico?', choices: ENVIRONMENTS, flag: '--environment' });
  if (environment === 'produccion') {
    session.print(Text('🚨 PRODUCCIÓN · los cambios llegan a clientes reales', { tone: session.painter.danger, margin: { top: 1, bottom: 1 } }));
    // cli-lint: permitir LINT006 sin terminal, producción se confirma con --confirm
    await session.secret({ message: '🚨 Producción · Confirmación obligatoria',
      validate: value => value === PRODUCTION_CONFIRMATION ? undefined : 'La confirmación no coincide.' });
  }
  return environment;
}

async function askServiceName(session, { services: [expected] }) {
  await session.typedConfirmation({ message: 'Nombre del primer servicio', expected, flag: `--confirm ${expected}` });
  return expected;
}

function askToPublish(session, { environment, services, tag }) {
  const { label } = ENVIRONMENTS.find(candidate => candidate.value === environment);
  return session.confirm({ message: `¿Publico ${services.length} servicios en ${label} con la etiqueta ${tag}?`,
    defaultValue: environment !== 'produccion', flag: '--yes' });
}

const cli = defineCli({
  name: 'prompts-demo', version: '1.2.0', description: 'Publica servicios en el entorno elegido.', command: 'node example.mjs',
  effects: 'write', json: true,
  examples: ['node example.mjs --environment staging --services api,web --tag beta --message "Corrige el login" --token-file token.txt --yes'],
  params: {
    environment: choice(ENVIRONMENTS, { icon: '🌎', argument: 'entorno', description: 'Entorno de destino', required: true, ask: askEnvironment }),
    services: many(SERVICES, { icon: '📦', description: 'Servicios a publicar', question: '¿Qué servicios publico?', minimum: 1, required: true }),
    tag: choice(TAGS, { icon: '🏷️', argument: 'etiqueta', description: 'Etiqueta de las imágenes', question: '¿Con qué etiqueta?', open: true,
      pattern: '[A-Za-z0-9][A-Za-z0-9._-]*', hint: 'La etiqueta lleva letras, dígitos, punto, guion o guion bajo.',
      placeholder: 'por ejemplo, 2.3.0-rc1', required: true }),
    message: text({ icon: '💬', description: 'Mensaje del release', placeholder: 'qué cambia, en una línea', required: true }),
    // cli-lint: permitir LINT001 la publicación es simulada y no usa la credencial
    token: secret({ icon: '🔑', description: 'Archivo con el token de despliegue', question: 'Token de despliegue', required: true,
      validate: value => value.length < MINIMUM_TOKEN_LENGTH ? `Es demasiado corto: lleva al menos ${MINIMUM_TOKEN_LENGTH} caracteres.` : undefined }),
    confirm: text({ icon: '🔒', argument: 'servicio', description: 'Primer servicio, para confirmar producción sin preguntar', required: true,
      when: { environment: 'produccion' }, ask: askServiceName,
      validate: (value, { services }) => services && value !== services[0] ? `Escribí el primer servicio, ${services[0]}.` : undefined }),
    yes: toggle({ icon: '✅', short: 'y', description: 'Publica sin la confirmación final', confirms: true, ask: askToPublish }),
  },
});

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
    const spinning = Step(index, TOTAL_STEPS, title, { frame, elapsed: elapsed(), clip: true, margin: { top: before } });
    session.live(spinning);
    frame += 1;
  };
  drawFrame();
  const timer = setInterval(drawFrame, SPINNER_INTERVAL_MS);
  await new Promise(resolve => setTimeout(resolve, STEP_MS));
  clearInterval(timer);
  const result = Stack([Step(index, TOTAL_STEPS, title, { mark: '✓', elapsed: elapsed() }),
    StepDetails(details, { margin: { left: 4 } })], { margin: { top: before, bottom: after } });
  session.live(null);
  session.print(result);
}

let accentIndex = 0;
const accentShortcut = {
  keys: ['f2'],
  legend: ['F2', 'acento'],
  action: session => {
    accentIndex = (accentIndex + 1) % ACCENTS.length;
    session.setTheme({ ...DEFAULT_THEME, colors: { ...DEFAULT_THEME.colors, accent: ACCENTS[accentIndex].color } });
  },
};

process.exitCode = await runCli(cli, {
  session: { shortName: 'demo', shortcuts: [accentShortcut] },
  prepare: session => runStep(session, 1, 'Leer manifiestos', ['apps/web/package.json', 'apps/api/package.json'], { after: 1 }),
  async run({ session, values: { environment, services, tag } }) {
    await runStep(session, 2, 'Subir imágenes', services.map(service => `registry.local/${service}:${tag}`), { before: 1 });
    await runStep(session, 3, 'Publicar servicios', services.map(service => `${service} → réplicas sanas`));
    const accent = ACCENTS[accentIndex].name;
    return { text: `environment=${environment} services=${services.join(',')} tag=${tag} accent=${accent}`, data: { environment, services, tag, accent } };
  },
});
