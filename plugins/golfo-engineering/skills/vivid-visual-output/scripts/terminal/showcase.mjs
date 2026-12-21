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

import { createTheme } from '../launcher/effects.mjs';
import { ENTER_KEYS, createKeyboard, isPrintableKey } from '../launcher/keyboard.mjs';
import { createPinnedHeader, launcherConfigFile } from '../launcher/pinned-header.mjs';
import { ARROW_DOWN, ARROW_UP, createLiveSession, printPage } from '../launcher/live-session.mjs';
import { Checklist, FilterSelect, Flag, Help, IconLabel, InlineQuestion, PromptFooter } from '../launcher/terminal-controls.mjs';
import { createReportUI, Definitions, LaunchBanner, Status, Summary, Table } from '../launcher/terminal-reports.mjs';
import { Answer, createTerminalUI, Detail, EmptyState, Feedback, Notice, ResultTitle, Stack, Step, Text } from '../launcher/terminal-ui.mjs';
import * as kit from './kit.mjs';

// ── Constantes del proyecto (las del CLI que lo copia) ──────────────────────────────────────────────────────
const TOOL_NAME = 'equipo';
const TOOL_VERSION = '1.0.0';
const TOOL_DESCRIPTION = 'Da de alta personas en el equipo y les asigna permisos.';
const LAUNCHER_EFFECT = 'brillo';
const LAUNCHER_THEME = createTheme(); // reemplazar por los colores del proyecto
const plain = createTerminalUI();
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
const BACKSPACE_KEYS = ['\x7f', '\b'];
const SPACE = ' ';
const FNV_OFFSET_BASIS = 0x811c9dc5;
const FNV_PRIME = 0x01000193;
const SAMPLE_ANSWERS = {
  name: 'Lucía Fernández', email: 'lucia@ejemplo.com', role: 'editor', country: 'uy', notifications: ['email', 'slack'],
};

const USAGE = Help('node showcase.mjs [--fast]', [
  [Flag('fast'), 'pasos de 150 ms'], [Flag('help', { short: 'h' }), 'muestra esta ayuda'],
], { indent: 2 });

const STEP_MS = 900;
const FAST_STEP_MS = 150;

const argv = process.argv.slice(2);
if (argv.includes('-h') || argv.includes('--help')) {
  printPage(USAGE, { name: TOOL_NAME, version: TOOL_VERSION, description: TOOL_DESCRIPTION,
    theme: LAUNCHER_THEME, agent: kit.isAgentSession(), fixedHeader: true });
  process.exit(0);
}
const unknownOption = argv.find((argument) => argument !== '--fast');
if (unknownOption !== undefined) {
  process.stderr.write(plain.text(Stack([Feedback('Opción desconocida: ' + unknownOption), USAGE])) + '\n');
  process.exit(2);
}
const options = { fast: argv.includes('--fast') };

const stream = process.stdout;
const output = kit.createOutput(stream);
const ui = createReportUI(kit, output, { keyColor: LAUNCHER_THEME.highlight });
const interactive = Boolean(stream.isTTY && process.stdin.isTTY) && output.depth > 1 && !output.isAgent;
const label = item => ui.text(IconLabel(output.depth > 1 && !output.isAgent ? item.emoji : null, item.word));
const sleep = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));
/** Sin tildes ni mayúsculas, para que «mex» encuentre «México». */
const foldText = (text) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

const header = interactive
  ? createPinnedHeader({ name: TOOL_NAME, version: TOOL_VERSION, description: TOOL_DESCRIPTION, projectEffect: LAUNCHER_EFFECT,
    configFile: launcherConfigFile(TOOL_NAME, { overrideDirectory: process.env.VIVID_LAUNCHER_CONFIG_DIR }), theme: LAUNCHER_THEME, stream })
  : null;
const keyboard = interactive ? createKeyboard({ onInterrupt: interrupt }) : null;
if (header) {
  keyboard.setInterceptor(header.handlePickerKey);
  for (const { keys, action } of header.shortcuts) keyboard.addShortcuts(keys, action);
}

const session = createLiveSession({ header, keyboard, ui, columns: () => output.width });

function restoreTerminal() {
  keyboard?.stop();
  header?.unpin();
  if (interactive) stream.write('\x1b[0m\x1b[?25h');
}

function interrupt() {
  restoreTerminal();
  stream.write(ui.text(Notice('Interrumpido: no se creó nada.', { margin: { top: 1 } })) + '\n');
  process.exit(130);
}

/** Texto libre: se escribe en el lugar; el error aparece debajo al confirmar y se va al volver a escribir. */
function textInput(question, { placeholder, validate }) {
  let value = '';
  let error = '';
  return session.ask({
    render() {
      const footer = PromptFooter([['Enter', 'confirmar']], { problem: error, margin: { top: 1 } });
      return InlineQuestion(question, value, footer, { placeholder });
    },
    onKey: (key, finish) => {
      if (ENTER_KEYS.includes(key)) {
        error = validate(value.trim()) ?? '';
        if (!error) finish(value.trim(), Answer(question, value.trim()));
        return;
      }
      if (BACKSPACE_KEYS.includes(key)) value = kit.graphemes(value).slice(0, -1).join('');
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
  return session.ask({
    render: () => {
      const items = matches().map(choice => ({ label: label(choice) }));
      const footer = PromptFooter([['↑/↓', 'mover'], ['Enter', 'elegir'], ['Retroceso', 'borrar']],
        { gap: 3, margin: { top: 1 } });
      const empty = EmptyState('Sin resultados para «' + query + '»: borrá letras para ver más.', { margin: { left: 2 } });
      return FilterSelect(question, items, cursor, footer, {
        query, total: choices.length, limit: FILTER_VISIBLE_ROWS, placeholder: 'escribí para filtrar', empty,
      });
    },
    onKey: (key, finish) => {
      const found = matches();
      if (key === ARROW_UP && found.length) cursor = (cursor - 1 + found.length) % found.length;
      else if (key === ARROW_DOWN && found.length) cursor = (cursor + 1) % found.length;
      else if (ENTER_KEYS.includes(key) && found.length) finish(found[cursor].value, Answer(question, label(found[cursor])));
      else if (BACKSPACE_KEYS.includes(key)) {
        query = kit.graphemes(query).slice(0, -1).join('');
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
  const checked = new Set(choices.filter((choice) => choice.checked).map((choice) => choice.value));
  let cursor = 0;
  let error = '';
  return session.ask({
    render() {
      const items = choices.map(choice => ({
        label: label(choice), description: choice.detail, checked: checked.has(choice.value),
      }));
      const hints = [['↑/↓', 'mover'], ['Espacio', 'marcar'], ['a', 'todos'], ['Enter', 'confirmar']];
      const footer = PromptFooter(hints, { problem: error, gap: 3, margin: { top: 1 } });
      return Checklist(question, items, cursor, footer);
    },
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
          finish(picked.map((choice) => choice.value), Answer(question, picked.map(label).join(', ')));
        }
      }
    },
  });
}

async function runStep(index, total, title, durationMs) {
  if (!header) {
    await sleep(durationMs);
    stream.write(ui.text(Step(index, total, title, { plain: true })) + '\n');
    return;
  }
  await session.step(index, total, title, durationMs, {
    intervalMs: output.theme.spinnerIntervalMs, frames: output.theme.spinnerFrames,
  });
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
    status: Status(status, STATUS_WORDS[status]),
    statusColor: status,
    lastSeen,
  };
}

function renderResult(user) {
  const userId = userIdFor(user.email);
  const fields = Definitions([
    ['ID', userId], ['Mail', user.email], ['Rol', label(findBy(ROLES, user.role))],
    ['País', label(findBy(COUNTRIES, user.country))],
    ['Avisos', user.notifications.map(value => label(findBy(NOTIFICATIONS, value))).join(', ')],
    ['Invitación', 'https://equipo.ejemplo.com/invitaciones/' + userId],
  ]);
  const title = Detail([ResultTitle('Usuario creado'), Text(user.name)]);
  const box = Summary(title, [fields]);
  const members = [...EXISTING_MEMBERS, { ...user, status: 'changed', lastSeen: 'recién' }].map(memberRow);
  const table = Table([
    { title: 'Persona', read: (row) => row.name },
    { title: 'Rol', read: (row) => row.role },
    { title: 'País', read: (row) => row.country },
    { title: 'Estado', read: (row) => row.status, colorOf: (row) => row.statusColor },
    { title: 'Última vez', read: (row) => row.lastSeen, alignRight: true },
  ], members);
  const listing = Stack([Text('Equipo (' + members.length + ')', { tone: 'bold' }), table]);
  return ui.text(Stack([box, listing], { gap: 1, margin: { top: 1 } }), output.layoutWidth) + '\n';
}

async function main() {
  const stepMs = options.fast ? FAST_STEP_MS : STEP_MS;
  let user = SAMPLE_ANSWERS;
  if (interactive) {
    if (!header.pin()) session.print(Notice('(ventana baja: el encabezado no se fija)'));
    keyboard.start();
    const name = await textInput('¿Cómo se llama?', {
      placeholder: 'nombre y apellido',
      validate: (value) => (value.split(/\s+/).length < 2 ? 'Poné nombre y apellido, por ejemplo «Lucía Fernández».' : null),
    });
    const email = await textInput('¿Su mail?', {
      placeholder: 'nombre@empresa.com',
      validate: (value) => (EMAIL_PATTERN.test(value) ? null : `«${kit.truncateVisible(value || ' ', 30)}» no parece un mail: falta la @ o el dominio.`),
    });
    const roles = ROLES.map(item => ({ value: item.value, label: label(item), description: item.detail }));
    const role = await session.select('¿Qué rol tiene?', roles, { initial: 'editor' });
    const country = await filterSelect('¿Desde qué país trabaja?', COUNTRIES);
    const notifications = await checklist('¿Por dónde le avisamos?', NOTIFICATIONS);
    user = { name, email, role, country, notifications };
    const question = '¿Creo a ' + name + ' como ' + label(findBy(ROLES, role)) + '?';
    if (!(await session.confirm(question, { margin: { top: 1 }, answerProps: { margin: { bottom: 1 } } }))) {
      restoreTerminal();
      stream.write(ui.text(Notice('Cancelado: no se creó nada.', { mark: '↷', margin: { top: 1 } })) + '\n');
      return 1;
    }
  } else {
    const intro = Stack([LaunchBanner(TOOL_NAME, TOOL_VERSION, TOOL_DESCRIPTION),
      Notice('Sin terminal interactiva: uso respuestas de ejemplo.')], { margin: { bottom: 1 } });
    stream.write(ui.text(intro, output.layoutWidth) + '\n');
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
  process.stderr.write(plain.text(Feedback('showcase.mjs falló: ' + (caughtError.stack ?? caughtError))) + '\n');
  process.exit(1);
});
for (const [signalName, exitCode] of [['SIGTERM', 143], ['SIGINT', 130]]) {
  process.on(signalName, () => {
    restoreTerminal();
    process.exit(exitCode);
  });
}

process.exit(await main());
