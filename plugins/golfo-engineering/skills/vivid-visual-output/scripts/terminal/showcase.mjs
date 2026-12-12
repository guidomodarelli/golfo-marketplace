#!/usr/bin/env node
/**
 * Vidriera de todo lo que dibujan juntos el lanzador y el kit de terminal: un alta de usuario con cada tipo de
 * pregunta (opciones fijas con emoji, texto libre con validación, lista con filtro, checklist y confirmación), pasos
 * con spinner y el resultado (un recuadro con los datos creados y una tabla con íconos y estados de color).
 *
 * Versión de Node de `showcase.py`, con el mismo recorrido y la misma salida.
 *
 * Uso: node showcase.mjs [--fast]
 *   --fast   pasos de 150 ms
 * Sin terminal interactiva (un pipe, NO_COLOR, un agente), no pregunta: usa respuestas de ejemplo y muestra el
 * resultado sin escapes, como lo vería un log.
 */

import { RESET, createTheme, foreground } from '../launcher/effects.mjs';
import { ENTER_KEYS, createKeyboard, isPrintableKey } from '../launcher/keyboard.mjs';
import { createPinnedHeader } from '../launcher/pinned-header.mjs';
import {
  THEME, createOutput, graphemes, optionLabel, padVisible, visibleWidth, paint, paintBold, renderBox, renderTable, statusLabel, truncateVisible,
} from './kit.mjs';

// ── Constantes del proyecto (las del CLI que lo copia) ──────────────────────────────────────────────────────
const TOOL_NAME = 'equipo';
const TOOL_VERSION = '1.0.0';
const TOOL_DESCRIPTION = 'Da de alta personas en el equipo y les asigna permisos.';
const LAUNCHER_EFFECT = 'brillo';
const LAUNCHER_THEME = createTheme(); // reemplazar por los colores del proyecto
const CHIP_BACKGROUND = [44, 62, 70]; // el de la tecla F2 del encabezado
const LEGEND_GAP = '   ';
const TRUECOLOR_DEPTH = 24;
const ROLES = [
  { value: 'admin', emoji: '👑', word: 'admin', detail: 'todo, también facturación' },
  { value: 'editor', emoji: '✏️', word: 'editor', detail: 'crea y edita contenido' },
  { value: 'reader', emoji: '👀', word: 'lector', detail: 'solo mira' },
];
const COUNTRIES = [
  ['ar', '🇦🇷', 'Argentina'], ['bo', '🇧🇴', 'Bolivia'], ['br', '🇧🇷', 'Brasil'], ['cl', '🇨🇱', 'Chile'],
  ['co', '🇨🇴', 'Colombia'], ['cr', '🇨🇷', 'Costa Rica'], ['ec', '🇪🇨', 'Ecuador'], ['es', '🇪🇸', 'España'],
  ['us', '🇺🇸', 'Estados Unidos'], ['mx', '🇲🇽', 'México'], ['pa', '🇵🇦', 'Panamá'], ['py', '🇵🇾', 'Paraguay'],
  ['pe', '🇵🇪', 'Perú'], ['pt', '🇵🇹', 'Portugal'], ['uy', '🇺🇾', 'Uruguay'], ['ve', '🇻🇪', 'Venezuela'],
].map(([value, emoji, word]) => ({ value, emoji, word }));
const NOTIFICATIONS = [
  { value: 'email', emoji: '📧', word: 'Mail', detail: 'resumen diario', checked: true },
  { value: 'slack', emoji: '💬', word: 'Slack', detail: 'menciones y alertas', checked: true },
  { value: 'sms', emoji: '📱', word: 'SMS', detail: 'solo incidentes' },
  { value: 'push', emoji: '🔔', word: 'Push', detail: 'en la app móvil' },
  { value: 'weekly', emoji: '📊', word: 'Reporte semanal', detail: 'los lunes' },
];
const EXISTING_MEMBERS = [
  { name: 'Ana Pereyra', role: 'admin', country: 'ar', status: 'done', lastSeen: 'hace 5 min' },
  { name: 'Bruno Costa', role: 'editor', country: 'br', status: 'warning', lastSeen: 'hace 12 días' },
  { name: 'Carla Méndez', role: 'reader', country: 'mx', status: 'skipped', lastSeen: 'nunca' },
];
const STATUS_WORDS = { done: 'activo', warning: 'inactivo', skipped: 'invitado', changed: 'nuevo', error: 'bloqueado' };
const FILTER_VISIBLE_ROWS = 6;
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const ARROW_UP = '\x1b[A';
const ARROW_DOWN = '\x1b[B';
const BACKSPACE_KEYS = ['\x7f', '\b'];
const SPACE = ' ';
const FNV_OFFSET_BASIS = 0x811c9dc5;
const FNV_PRIME = 0x01000193;
const SAMPLE_ANSWERS = {
  name: 'Lucía Fernández', email: 'lucia@ejemplo.com', role: 'editor', country: 'uy', notifications: ['email', 'slack'],
};

const USAGE = 'Uso: node showcase.mjs [--fast]\n  --fast      pasos de 150 ms\n  -h, --help  muestra esta ayuda\n';
const STEP_MS = 900;
const FAST_STEP_MS = 150;

const argv = process.argv.slice(2);
if (argv.includes('-h') || argv.includes('--help')) {
  process.stdout.write(USAGE);
  process.exit(0);
}
const unknownOption = argv.find((argument) => argument !== '--fast');
if (unknownOption !== undefined) {
  process.stderr.write(`✖ Opción desconocida: ${unknownOption}\n${USAGE}`);
  process.exit(2);
}
const options = { fast: argv.includes('--fast') };

const stream = process.stdout;
const ui = createOutput(stream);
const interactive = Boolean(stream.isTTY && process.stdin.isTTY) && ui.depth > 1 && !ui.isAgent;
const muted = (text) => paint(ui, 'muted', text);
const accent = (text) => paint(ui, 'accent', text, { bold: true });
const label = (item) => optionLabel(ui, item.emoji, item.word);
const sleep = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));
/** Sin tildes ni mayúsculas, para que «mex» encuentre «México». */
const foldText = (text) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

const header = interactive
  ? createPinnedHeader({ name: TOOL_NAME, version: TOOL_VERSION, description: TOOL_DESCRIPTION, effect: LAUNCHER_EFFECT, theme: LAUNCHER_THEME, stream })
  : null;
const keyboard = interactive ? createKeyboard({ onInterrupt: interrupt }) : null;
if (header) {
  keyboard.setInterceptor(header.handlePickerKey);
  for (const { keys, action } of header.shortcuts) keyboard.addShortcuts(keys, action);
}

function restoreTerminal() {
  keyboard?.stop();
  header?.unpin();
  if (interactive) stream.write('\x1b[0m\x1b[?25h');
}

function interrupt() {
  restoreTerminal();
  stream.write(`\n${muted('Interrumpido: no se creó nada.')}\n`);
  process.exit(130);
}

const print = (text) => (header ? header.print(text) : stream.write(text));

// ── Preguntas ───────────────────────────────────────────────────────────────────────────────────────────────
/** La tecla como el chip de F2 del encabezado; sin color de 24 bits, entre corchetes y en negrita. */
const chip = (key) => (ui.depth === TRUECOLOR_DEPTH
  ? `[48;2;${CHIP_BACKGROUND.join(';')}m[1m${foreground(LAUNCHER_THEME.highlight)} ${key} ${RESET}`
  : paintBold(ui, `[${key}]`));
/** La leyenda de teclas, separada de la pregunta por una línea en blanco. */
const legend = (pairs) => ['', pairs.map(([key, action]) => `${chip(key)} ${muted(action)}`).join(LEGEND_GAP)];
const footer = (error, pairs) => (error ? ['', errorLine(error)] : legend(pairs));
const answered = (question, answer) => `${paint(ui, 'done', '✔')} ${question} ${muted('›')} ${accent(answer)}`;
const errorLine = (message) => `${paint(ui, 'error', '✖')} ${paint(ui, 'error', message)}`;

/** Una pregunta es el bloque vivo del encabezado: `render()` da sus líneas y `onKey(key, finish)` la actualiza. */
function ask({ render, onKey }) {
  return new Promise((resolve) => {
    let done = false;
    const finish = (value, summary) => {
      done = true;
      keyboard.setActivePrompt(null);
      header.live([]);
      header.print(`${summary}\n`);
      resolve(value);
    };
    keyboard.setActivePrompt({
      onKey: (key) => {
        onKey(key, finish);
        if (!done) header.live(render());
      },
    });
    header.live(render());
  });
}

/** Opciones fijas: flechas y Enter. */
function select(question, choices, initialValue) {
  const width = Math.max(...choices.map((choice) => visibleWidth(label(choice))));
  let cursor = Math.max(choices.findIndex((choice) => choice.value === initialValue), 0);
  return ask({
    render: () => [
      `${accent('?')} ${question}`,
      ...choices.map((choice, index) => (index === cursor
        ? `${accent('❯')} ${accent(padVisible(label(choice), width))}  ${muted(choice.detail)}`
        : `  ${padVisible(label(choice), width)}  ${muted(choice.detail)}`)),
      ...legend([['↑↓', 'mover'], ['Enter', 'elegir']]),
    ],
    onKey: (key, finish) => {
      if (key === ARROW_UP) cursor = (cursor - 1 + choices.length) % choices.length;
      else if (key === ARROW_DOWN) cursor = (cursor + 1) % choices.length;
      else if (ENTER_KEYS.includes(key)) finish(choices[cursor].value, answered(question, label(choices[cursor])));
    },
  });
}

/** Texto libre: se escribe en el lugar; el error aparece debajo al confirmar y se va al volver a escribir. */
function textInput(question, { placeholder, validate }) {
  let value = '';
  let error = '';
  return ask({
    render: () => [
      `${accent('?')} ${question} ${value ? value : muted(placeholder)}${accent('▏')}`,
      ...footer(error, [['Enter', 'confirmar']]),
    ],
    onKey: (key, finish) => {
      if (ENTER_KEYS.includes(key)) {
        error = validate(value.trim()) ?? '';
        if (!error) finish(value.trim(), answered(question, value.trim()));
        return;
      }
      if (BACKSPACE_KEYS.includes(key)) value = graphemes(value).slice(0, -1).join('');
      else if (isPrintableKey(key)) value += key;
      else return;
      error = '';
    },
  });
}

/** Lista larga con filtro: lo que se escribe filtra (sin importar tildes) y las flechas mueven dentro del resultado. */
function filterSelect(question, choices) {
  let query = '';
  let cursor = 0;
  const matches = () => choices.filter((choice) => foldText(choice.word).includes(foldText(query)));
  return ask({
    render: () => {
      const found = matches();
      const firstVisible = Math.min(Math.max(cursor - FILTER_VISIBLE_ROWS + 1, 0), Math.max(found.length - FILTER_VISIBLE_ROWS, 0));
      const visible = found.slice(firstVisible, firstVisible + FILTER_VISIBLE_ROWS);
      const rows = visible.map((choice, offset) => (firstVisible + offset === cursor ? `${accent('❯')} ${accent(label(choice))}` : `  ${label(choice)}`));
      const counter = muted(`${found.length} de ${choices.length}`);
      return [
        `${accent('?')} ${question} ${query || muted('escribí para filtrar')}${accent('▏')}  ${counter}`,
        ...(rows.length ? rows : [`  ${muted(`Sin resultados para «${query}»: borrá letras para ver más.`)}`]),
        ...legend([['↑↓', 'mover'], ['Enter', 'elegir'], ['Retroceso', 'borrar']]),
      ];
    },
    onKey: (key, finish) => {
      const found = matches();
      if (key === ARROW_UP && found.length) cursor = (cursor - 1 + found.length) % found.length;
      else if (key === ARROW_DOWN && found.length) cursor = (cursor + 1) % found.length;
      else if (ENTER_KEYS.includes(key) && found.length) finish(found[cursor].value, answered(question, label(found[cursor])));
      else if (BACKSPACE_KEYS.includes(key)) {
        query = graphemes(query).slice(0, -1).join('');
        cursor = 0;
      } else if (isPrintableKey(key)) {
        query += key;
        cursor = 0;
      }
    },
  });
}

/** Checklist: Espacio marca, «a» marca o desmarca todo, Enter confirma con al menos uno. */
function checklist(question, choices) {
  const width = Math.max(...choices.map((choice) => visibleWidth(label(choice))));
  const checked = new Set(choices.filter((choice) => choice.checked).map((choice) => choice.value));
  let cursor = 0;
  let error = '';
  return ask({
    render: () => [
      `${accent('?')} ${question} ${muted(`${checked.size} de ${choices.length}`)}`,
      ...choices.map((choice, index) => {
        const box = checked.has(choice.value) ? paint(ui, 'done', '◉') : muted('◯');
        const text = `${box} ${padVisible(label(choice), width)}  ${muted(choice.detail)}`;
        return index === cursor ? `${accent('❯')} ${text}` : `  ${text}`;
      }),
      ...footer(error, [['↑↓', 'mover'], ['Espacio', 'marcar'], ['a', 'todos'], ['Enter', 'confirmar']]),
    ],
    onKey: (key, finish) => {
      error = '';
      if (key === ARROW_UP) cursor = (cursor - 1 + choices.length) % choices.length;
      else if (key === ARROW_DOWN) cursor = (cursor + 1) % choices.length;
      else if (key === SPACE) {
        const { value } = choices[cursor];
        if (checked.has(value)) checked.delete(value);
        else checked.add(value);
      } else if (key.toLowerCase() === 'a') {
        if (checked.size === choices.length) checked.clear();
        else choices.forEach((choice) => checked.add(choice.value));
      } else if (ENTER_KEYS.includes(key)) {
        if (checked.size === 0) error = 'Elegí al menos un canal: sin ninguno no se entera de nada.';
        else {
          const picked = choices.filter((choice) => checked.has(choice.value));
          finish(picked.map((choice) => choice.value), answered(question, picked.map(label).join(', ')));
        }
      }
    },
  });
}

/** Sí o no, con el default en mayúscula. */
function confirm(question) {
  return ask({
    render: () => [`${accent('?')} ${question} ${muted('[S/n]')}`, ...legend([['s', 'sí'], ['n', 'no']])],
    onKey: (key, finish) => {
      if (key.toLowerCase() === 's' || ENTER_KEYS.includes(key)) finish(true, answered(question, 'sí'));
      else if (key.toLowerCase() === 'n') finish(false, answered(question, 'no'));
    },
  });
}

// ── Pasos ───────────────────────────────────────────────────────────────────────────────────────────────────
async function runStep(index, total, title, durationMs) {
  const counter = accent(`[${index}/${total}]`);
  const startedAt = Date.now();
  const elapsed = () => muted(`${((Date.now() - startedAt) / 1000).toFixed(1)} s`);
  if (!header) {
    await sleep(durationMs);
    stream.write(`[${index}/${total}] ${title}… ok\n`);
    return;
  }
  let frame = 0;
  const spinner = setInterval(() => {
    header.live([`${accent(THEME.spinnerFrames[frame % THEME.spinnerFrames.length])} ${counter} ${title} ${elapsed()}`]);
    frame += 1;
  }, THEME.spinnerIntervalMs);
  await sleep(durationMs);
  clearInterval(spinner);
  header.live([]);
  header.print(`${paint(ui, 'done', '✔')} ${counter} ${title} ${elapsed()}\n`);
}

// ── Resultado ───────────────────────────────────────────────────────────────────────────────────────────────
const findBy = (items, value) => items.find((item) => item.value === value);

/** ID estable a partir del mail (FNV-1a de 32 bits en base 36): la misma corrida da la misma salida en Node y Python. */
function userIdFor(email) {
  let hash = FNV_OFFSET_BASIS;
  for (const byte of new TextEncoder().encode(email)) hash = Math.imul(hash ^ byte, FNV_PRIME) >>> 0;
  return `usr_${hash.toString(36)}`;
}

function memberRow({ name, role, country, status, lastSeen }) {
  return {
    name,
    role: label(findBy(ROLES, role)),
    country: label(findBy(COUNTRIES, country)),
    status: `${statusLabel(status).split(' ')[0]} ${STATUS_WORDS[status]}`,
    statusColor: status,
    lastSeen,
  };
}

function renderResult(user) {
  const userId = userIdFor(user.email);
  const box = renderBox(ui, `✔ Usuario creado · ${user.name}`, [
    `ID         ${userId}`,
    `Mail       ${user.email}`,
    `Rol        ${label(findBy(ROLES, user.role))}`,
    `País       ${label(findBy(COUNTRIES, user.country))}`,
    `Avisos     ${user.notifications.map((value) => label(findBy(NOTIFICATIONS, value))).join(', ')}`,
    `Invitación https://equipo.ejemplo.com/invitaciones/${userId}`,
  ]);
  const members = [...EXISTING_MEMBERS, { ...user, status: 'changed', lastSeen: 'recién' }].map(memberRow);
  const table = renderTable(ui, [
    { title: 'Persona', read: (row) => row.name },
    { title: 'Rol', read: (row) => row.role },
    { title: 'País', read: (row) => row.country },
    { title: 'Estado', read: (row) => row.status, colorOf: (row) => row.statusColor },
    { title: 'Última vez', read: (row) => row.lastSeen, alignRight: true },
  ], members);
  return `\n${box}\n\n${paintBold(ui, `Equipo (${members.length})`)}\n${table}\n`;
}

async function main() {
  const stepMs = options.fast ? FAST_STEP_MS : STEP_MS;
  let user = SAMPLE_ANSWERS;
  if (interactive) {
    if (!header.pin()) header.print(`${muted('(ventana baja: el encabezado no se fija)')}\n`);
    keyboard.start();
    header.print('\n');
    const name = await textInput('¿Cómo se llama?', {
      placeholder: 'nombre y apellido',
      validate: (value) => (value.split(/\s+/).length < 2 ? 'Poné nombre y apellido, por ejemplo «Lucía Fernández».' : null),
    });
    const email = await textInput('¿Su mail?', {
      placeholder: 'nombre@empresa.com',
      validate: (value) => (EMAIL_PATTERN.test(value) ? null : `«${truncateVisible(value || ' ', 30)}» no parece un mail: falta la @ o el dominio.`),
    });
    const role = await select('¿Qué rol tiene?', ROLES, 'editor');
    const country = await filterSelect('¿Desde qué país trabaja?', COUNTRIES);
    const notifications = await checklist('¿Por dónde le avisamos?', NOTIFICATIONS);
    user = { name, email, role, country, notifications };
    print('\n');
    if (!(await confirm(`¿Creo a ${name} como ${label(findBy(ROLES, role))}?`))) {
      restoreTerminal();
      stream.write(`\n${muted('↷ Cancelado: no se creó nada.')}\n`);
      return 1;
    }
    print('\n');
  } else {
    stream.write(`${TOOL_NAME} v${TOOL_VERSION}\n${TOOL_DESCRIPTION}\nSin terminal interactiva: uso respuestas de ejemplo.\n\n`);
  }
  await runStep(1, 3, 'Crear la cuenta', stepMs);
  await runStep(2, 3, 'Asignar permisos', stepMs);
  await runStep(3, 3, `Enviar la invitación a ${user.email}`, stepMs);
  restoreTerminal();
  stream.write(renderResult(user));
  return 0;
}

process.on('uncaughtException', (caughtError) => {
  restoreTerminal();
  process.stderr.write(`✖ showcase.mjs falló: ${caughtError.stack ?? caughtError}\n`);
  process.exit(1);
});
for (const [signalName, exitCode] of [['SIGTERM', 143], ['SIGINT', 130]]) {
  process.on(signalName, () => {
    restoreTerminal();
    process.exit(exitCode);
  });
}

process.exit(await main());
