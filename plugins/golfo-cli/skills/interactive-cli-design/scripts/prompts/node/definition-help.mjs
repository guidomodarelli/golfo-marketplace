/**
 * Ayuda y errores de uso armados desde la definición. Todo cambio va también en `cli_prompts/definition_help.py`.
 *
 * @module definition-help
 */
import { NONE_VALUE, errorCodes, scopeOf, writeValue } from './definition.mjs';
import { Flag, Help, HelpOptions } from './terminal-controls.mjs';
import { agentOverrideVariable } from './terminal-env.mjs';
import { Definitions } from './terminal-reports.mjs';
import { Notice, Paragraph, Stack, Text } from './terminal-ui.mjs';

const listed = values => values.length < 2 ? values.join('') : values.slice(0, -1).join(', ') + ' o ' + values.at(-1);
const sentence = text => text.replace(/\.$/, '') + '.';

/** Flags que agrega el ejecutor. */
export function builtinOptions(definition) {
  return [
    { flag: 'no-input', description: 'Nunca pregunta. Si falta algo, sale con código 2.' },
    ...(definition.json ? [{ flag: 'json', description: 'Escribe un solo documento JSON en stdout.' }] : []),
    { flag: 'help', short: 'h', description: definition.json ? 'Muestra esta ayuda. Con --json, la definición completa.' : 'Muestra esta ayuda.' },
    { flag: 'version', short: 'V', description: 'Muestra la versión.' },
  ];
}

/** Explica valores, límites y relaciones con los mismos datos que usa el parser. */
export function parameterNote(scope, item) {
  const flagOf = key => '--' + scope.params.find(candidate => candidate.key === key).flag;
  const parts = [sentence(item.description)];
  if (item.options && !item.sensitive) parts.push('Valores: ' + listed(item.options.map(option => option.value)) + (item.open ? ', u otro.' : '.'));
  if (item.kind === 'many') parts.push('Se separan con coma' + (item.minimum ? '.' : ' y ' + NONE_VALUE + ' los quita todos.'));
  if (item.minimum !== undefined && item.kind === 'number') parts.push('Mínimo ' + item.minimum + '.');
  if (item.maximum !== undefined && item.kind === 'number') parts.push('Máximo ' + item.maximum + '.');
  if (item.default !== undefined && item.kind !== 'toggle' && !item.sensitive) parts.push('Por defecto: ' + writeValue(item, item.default) + '.');
  for (const [key, expected] of Object.entries(item.when ?? {})) parts.push('Solo con ' + flagOf(key) + ' ' + listed([].concat(expected).map(String)) + '.');
  const excluded = [...new Set(scope.conflicts.filter(group => group.includes(item.key)).flat())].filter(key => key !== item.key);
  if (excluded.length) parts.push('No va con ' + listed(excluded.map(flagOf)) + '.');
  if (item.required) parts.push('Obligatorio.');
  return parts.join(' ');
}

/** Un interruptor activo por defecto se muestra con el nombre que lo apaga. */
export const shownFlag = item => item.kind === 'toggle' && item.default === true ? 'no-' + item.flag : item.flag;

/** Cómo usar el CLI sin una persona delante: la variable que fuerza el modo y la forma del JSON con sus códigos. */
function agentUsage(definition) {
  return [`${agentOverrideVariable(definition.name)}=1 evita las preguntas y deja la salida en texto plano. Con 0, vuelve a preguntar.`,
    ...definition.json ? ['--json escribe { "ok": true, "data" } o { "ok": false, "error": { "code", "message" } }. error.code es uno de: '
      + errorCodes(definition).join(', ') + '.'] : []];
}

/**
 * @param {object} definition
 * @param {string|null} [command] Subcomando consultado.
 * @returns {object} Página declarativa, sin encabezado.
 */
export function cliHelp(definition, command = null) {
  const scope = scopeOf(definition, command);
  const operands = scope.params.filter(item => item.positional).map(item => '[' + item.argument + ']');
  const choosing = definition.commands.length > 0 && !command;
  const usage = [definition.command, command ?? (choosing ? '<subcomando>' : ''), ...operands, '[opciones]'].filter(Boolean).join(' ');
  const section = title => Text(title, { tone: 'strong', margin: { top: 1 } });
  const commands = choosing ? Stack([section('Subcomandos:'),
    HelpOptions(definition.commands.map(entry => [entry.name, entry.description]), { margin: { left: 2 } })]) : null;
  const options = [
    ...scope.params.map(item => [Flag(shownFlag(item), { short: shownFlag(item) === item.flag ? item.short : undefined, argument: item.argument }), parameterNote(scope, item)]),
    ...builtinOptions(definition).map(({ flag, short, description }) => [Flag(flag, { short }), description]),
  ];
  const examples = scope.examples.length ? [section('Ejemplos:'), ...scope.examples.map(example => Paragraph(example, { margin: { left: 2 } }))] : [];
  const exits = Object.entries(definition.exitCodes).map(([code, meaning]) => code + ' ' + meaning).join(', ');
  const agents = command ? [] : [section('Uso desde agentes y scripts:'), ...agentUsage(definition).map(text => Paragraph(text, { margin: { left: 2 } }))];
  const footer = Stack([...examples, ...agents, choosing ? Paragraph('La ayuda de cada uno: ' + definition.command + ' <subcomando> --help', { margin: { top: 1 } }) : null,
    Paragraph('Salida: ' + exits + '.', { margin: { top: 1 } })]);
  return Help(usage, options, { intro: Stack([command ? Paragraph(sentence(scope.description), { margin: { top: 1 } }) : null, commands, section('Opciones:')]), footer, indent: 2 });
}

/** Lo que quedó hecho antes de un fallo o una cancelación y cómo seguir, o `null` si no hay nada que contar. */
export function progressReport(done, resumeCommand) {
  if (!done.length && !resumeCommand) return null;
  const margin = { left: 2 };
  return Stack([
    done.length ? Notice(done.map(item => typeof item === 'string' ? item : JSON.stringify(item)).join(', '), { mark: 'Ya quedó hecho:', margin }) : null,
    resumeCommand ? Notice(resumeCommand, { mark: 'Para seguir:', margin }) : null,
  ]);
}

/** Todos los problemas de una corrida, con lo que hace falta para corregirlos en un intento. */
export function usageReport(definition, error, command = null) {
  const missing = error.missing?.map(item => [item.flag, item.values?.join(' | ') ?? item.description]);
  return Stack([
    ...error.message.split('\n').map(message => Notice('error: ' + message, { mark: '✗' })),
    missing ? Definitions(missing, { gap: 2, margin: { left: 2 } }) : null,
    error.retryCommand ? Notice(error.retryCommand, { mark: 'Reintentá:', margin: { left: 2 } }) : null,
    Paragraph('Corré ' + [definition.command, command, '--help'].filter(Boolean).join(' '), { margin: { left: 2 } }),
  ]);
}

