/**
 * Definición única de un CLI. De acá salen el parser, la ayuda, las preguntas, el comando equivalente y el JSON que
 * leen los agentes y `cli-audit`. Todo cambio va también en `cli_prompts/definition.py`, con su caso en
 * `tests/definition-parity.test.mjs`.
 *
 * @module definition
 */
import { parseTime, timeInput, timePattern } from './terminal-time.mjs';

export const SCHEMA_VERSION = 1;
export const NONE_VALUE = 'none';
export const EFFECTS = Object.freeze(['read', 'write', 'destroy']);
export const EXIT_CODES = Object.freeze({ 0: 'bien', 1: 'falló o se canceló', 2: 'uso incorrecto o faltan datos', 130: 'cancelado con Ctrl+C', 143: 'cortado con SIGTERM' });
/** Códigos de uso que produce el parser. El CLI suma los suyos en `errors`. */
export const USAGE_ERRORS = Object.freeze(['unknown_flag', 'missing_command', 'unknown_command', 'unexpected_argument', 'missing_value', 'invalid_value',
  'repeated_flag', 'conflict', 'not_applicable', 'missing_flags', 'confirmation_required', 'secret_missing']);
/** Códigos que pone `runCli` por su cuenta: una cancelación y un fallo sin prever. */
export const RUN_ERRORS = Object.freeze(['cancelled', 'unexpected']);
/** Todos los valores que puede tener `error.code`. */
export const errorCodes = definition => [...new Set([...USAGE_ERRORS, ...RUN_ERRORS, ...definition.errors])];

const FLAG_NAME = /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/;
const SHORT_NAME = /^[A-Za-z]$/;
const SECRET_NAME = /(?:^|-)(?:token|password|passwd|secret|secreto|clave|contrasena|api-key|apikey|credential|credencial)$/;
const INTEGER = /^-?[0-9]+$/;
const MAXIMUM_INTEGER = 9007199254740991;
const SHOWN_VALUE_LENGTH = 60;

/** Las constantes del CLI fallan al definirse, antes de ejecutar nada. Cada problema lleva un código estable. */
export class DefinitionError extends TypeError {
  constructor(name, problems) {
    super('defineCli: ' + name + ' tiene ' + problems.length + (problems.length === 1 ? ' problema' : ' problemas') + '\n'
      + problems.map(({ rule, message }) => '  ' + rule + ' ' + message).join('\n'));
    this.name = 'DefinitionError';
    this.problems = problems;
  }
}

const asChoice = option => typeof option === 'string' ? { value: option } : option;
const parameter = (kind, props) => ({ kind, ...props });

/** Una opción exclusiva. Con `open` acepta también un valor propio, validado con `pattern` o `validate`. */
export const choice = (options, props = {}) => parameter('choice', { ...props, options: options.map(asChoice) });
/** Varias opciones: `--x a,b`, repetible, con `none` para la lista vacía. */
export const many = (options, props = {}) => parameter('many', { ...props, options: options.map(asChoice) });
export const text = (props = {}) => parameter('text', props);
export const path = (props = {}) => parameter('path', props);
/** Entero con `minimum` y `maximum` opcionales. */
export const number = (props = {}) => parameter('number', props);
/** Las unidades de `initial` fijan el formato, como en `session.time`. */
export const time = (initial, props = {}) => parameter('time', { ...props, initial });
export const toggle = (props = {}) => parameter('toggle', props);
/** Un secreto entra por `--<nombre>-file` o se pregunta. Su valor nunca es un argumento. */
export const secret = (props = {}) => parameter('secret', props);

const flagName = key => key.replace(/_/g, '-').replace(/[A-Z]/g, letter => '-' + letter.toLowerCase());
const ARGUMENTS = { choice: 'valor', many: 'a,b', text: 'texto', path: 'ruta', number: 'n', secret: 'ruta' };

function completeParameter(key, source) {
  const name = flagName(key);
  const argument = source.kind === 'toggle' ? null : source.argument ?? (source.kind === 'time' ? timePattern(source.initial) : ARGUMENTS[source.kind]);
  return Object.freeze({ required: false, description: '', ...source, key, argument,
    flag: source.kind === 'secret' ? name + '-file' : name });
}

/** Enteros sin perder precisión, igual en Node y en Python. `undefined` si no es un entero válido. */
function parseInteger(typed) {
  const value = INTEGER.test(typed) ? Number(typed) : NaN;
  return Math.abs(value) <= MAXIMUM_INTEGER ? value + 0 : undefined;
}

const listed = values => values.length < 2 ? values.join('') : values.slice(0, -1).join(', ') + ' o ' + values.at(-1);

/** Texto del usuario apto para un mensaje: una línea, sin controles y acotado. */
export function shownValue(value) {
  const clean = Array.from(String(value).replace(/[\u0000-\u001f\u007f-\u009f]/g, ' '));
  return clean.length > SHOWN_VALUE_LENGTH ? clean.slice(0, SHOWN_VALUE_LENGTH).join('') + '…' : clean.join('');
}

const notInteger = value => '«' + shownValue(value) + '» no es un número entero.';

/** Única validación de un valor ya convertido. La usan el flag, la pregunta y el builder. */
export function valueProblem(source, value, values = {}) {
  const { kind, options, minimum, maximum } = source;
  const valid = options?.map(option => option.value);
  const rejected = item => source.sensitive ? 'El valor no es válido.' : '«' + shownValue(item) + '» no es válido.';
  if (kind === 'choice' && !valid.includes(value)) {
    if (!source.open) return rejected(value) + ' Usá ' + listed(valid) + '.';
  }
  if (kind === 'many') {
    const unknown = value.find(item => !valid.includes(item));
    if (unknown !== undefined) return rejected(unknown) + ' Usá ' + listed(valid) + '.';
    if (value.length < (minimum ?? 0)) return 'Elegí al menos ' + minimum + '.';
  }
  if (kind === 'number') {
    if (!Number.isSafeInteger(value)) return notInteger(value);
    if (minimum !== undefined && value < minimum) return 'El mínimo es ' + minimum + '.';
    if (maximum !== undefined && value > maximum) return 'El máximo es ' + maximum + '.';
  }
  if (['text', 'path', 'secret'].includes(kind) && !String(value).trim()) return 'No puede estar vacío.';
  const isListed = kind === 'choice' && valid.includes(value);
  if (source.pattern && !isListed && !new RegExp('^(?:' + source.pattern + ')$', 'u').test(value)) {
    return source.hint ?? rejected(value);
  }
  return source.validate?.(value, values) || undefined;
}

/** Convierte lo escrito en un flag o en el builder. Devuelve `{ value }` o `{ problem }`. */
export function readValue(source, typed, values = {}) {
  let value = typed;
  if (source.kind === 'number') {
    value = parseInteger(typed);
    if (value === undefined) return { problem: notInteger(typed) };
  } else if (source.kind === 'time') {
    try {
      value = parseTime(typed, source.initial);
    } catch (error) {
      if (!(error instanceof RangeError)) throw error;
      return { problem: error.message };
    }
  } else if (source.kind === 'many') {
    const items = typed.split(',').map(item => item.trim()).filter(Boolean);
    const isNone = items.length === 1 && items[0] === NONE_VALUE;
    value = isNone ? [] : [...new Set(items)];
  }
  const problem = source.kind === 'secret' ? (typed.trim() ? undefined : 'Falta la ruta del archivo.') : valueProblem(source, value, values);
  return problem ? { problem } : { value };
}

/** El valor como se escribe en la línea de comandos. */
export function writeValue(source, value) {
  if (source.kind === 'many') return value.length ? value.join(',') : NONE_VALUE;
  if (source.kind === 'time') return timeInput(value);
  return String(value);
}

/** Si el parámetro corresponde con los valores elegidos hasta ahora. */
export function applies(source, values) {
  return Object.entries(source.when ?? {}).every(([key, expected]) => {
    const actual = values[key];
    const accepted = Array.isArray(expected) ? expected : [expected];
    return Array.isArray(actual) ? accepted.some(item => actual.includes(item)) : accepted.includes(actual);
  });
}

function parameterProblems(source, byKey, label) {
  const problems = [];
  const report = (rule, message) => problems.push({ rule, message: label + message });
  if (!FLAG_NAME.test(source.flag)) report('DEF001', 'necesita un nombre en kebab-case.');
  if (source.short !== undefined && !SHORT_NAME.test(source.short)) report('DEF002', 'el corto tiene que ser una sola letra.');
  if (!source.description.trim()) report('DEF004', 'necesita una descripción para la ayuda.');
  if (['choice', 'many'].includes(source.kind)) {
    const options = source.options.map(option => option.value);
    if (!options.length) report('DEF005', 'necesita al menos una opción.');
    if (new Set(options).size !== options.length) report('DEF005', 'repite una opción.');
    if (source.kind === 'many' && options.some(option => option.includes(',') || option === NONE_VALUE)) {
      report('DEF005', 'una opción no puede llevar coma ni llamarse none.');
    }
  }
  if (source.kind !== 'secret' && SECRET_NAME.test(source.flag)) report('DEF006', 'parece un secreto. Declaralo con secret.');
  if (source.kind === 'secret' && source.default !== undefined) report('DEF006', 'un secreto no lleva valor por defecto.');
  if (source.default !== undefined && source.kind !== 'secret') {
    const problem = source.kind === 'toggle' ? typeof source.default !== 'boolean' && 'tiene que ser booleano.' : valueProblem(source, source.default);
    if (problem) report('DEF007', 'el valor por defecto no es válido. ' + problem);
  }
  if (source.required && source.default !== undefined) report('DEF008', 'es obligatorio y tiene valor por defecto.');
  if (source.kind === 'toggle' && source.required) report('DEF008', 'un interruptor no puede ser obligatorio. Usá confirms.');
  if (source.confirms && source.kind !== 'toggle') report('DEF008', 'confirms solo va en un interruptor.');
  if (source.positional && ['toggle', 'many', 'secret'].includes(source.kind)) report('DEF008', 'no puede ser posicional.');
  for (const key of Object.keys(source.when ?? {})) {
    if (!byKey.has(key) || key === source.key) report('DEF009', 'when nombra ' + key + ', que no es otro parámetro.');
  }
  return problems;
}

function scopeProblems(scope, inherited, label) {
  const all = [...inherited, ...scope.params];
  const byKey = new Map(all.map(item => [item.key, item]));
  const problems = scope.params.flatMap(item => parameterProblems(item, byKey, label + '--' + item.flag + ': '));
  const names = new Map([['help', 'reservado'], ['version', 'reservado'], ['no-input', 'reservado'], ['json', 'reservado']]);
  const shorts = new Map([['h', 'help'], ['V', 'version']]);
  for (const item of all) {
    if (names.has(item.flag)) problems.push({ rule: 'DEF001', message: label + '--' + item.flag + ': nombre repetido o reservado.' });
    names.set(item.flag, item.key);
    if (!item.short) continue;
    if (shorts.has(item.short)) problems.push({ rule: 'DEF003', message: label + '-' + item.short + ': lo usan --' + shorts.get(item.short) + ' y --' + item.flag + '.' });
    shorts.set(item.short, item.flag);
  }
  for (const item of all) {
    if (item.kind === 'toggle' && names.has('no-' + item.flag)) {
      problems.push({ rule: 'DEF001', message: label + '--' + item.flag + ': se apaga con --no-' + item.flag + ', que ya está en uso.' });
    }
  }
  for (const group of scope.conflicts) {
    const unknown = group.filter(key => !byKey.has(key));
    if (unknown.length || group.length < 2) problems.push({ rule: 'DEF010', message: label + 'conflicts necesita dos parámetros existentes' + (unknown.length ? ': ' + unknown.join(', ') : '') + '.' });
    else if (group.filter(key => byKey.get(key).required && !byKey.get(key).when).length > 1) {
      problems.push({ rule: 'DEF010', message: label + 'conflicts excluye dos parámetros obligatorios: ' + group.join(', ') + '.' });
    }
  }
  if (!EFFECTS.includes(scope.effects)) problems.push({ rule: 'DEF011', message: label + 'effects tiene que ser ' + listed(EFFECTS) + '.' });
  if (scope.effects === 'destroy' && !all.some(item => item.kind === 'toggle' && item.confirms)) {
    problems.push({ rule: 'DEF012', message: label + 'una acción que borra necesita un interruptor con confirms, como --force.' });
  }
  for (const [name, wait] of Object.entries(scope.waits)) {
    const limits = [wait.attempts, wait.seconds].filter(limit => limit !== undefined);
    if (limits.some(limit => !Number.isInteger(limit) || limit < 1)) problems.push({ rule: 'DEF013', message: label + 'la espera ' + name + ' necesita enteros positivos.' });
  }
  return problems;
}

const completeScope = ({ params = {}, conflicts = [], examples = [], effects = 'read', waits = {}, ...rest }) => ({
  ...rest, params: Object.entries(params).map(([key, source]) => completeParameter(key, source)), conflicts, examples, effects, waits,
});

/**
 * @param {object} source `name`, `version`, `description`, `params` y, si corresponde, `commands`, `conflicts`,
 *   `examples`, `effects`, `waits`, `exitCodes`, `errors`, `command` (cómo se invoca) y `json`.
 * @returns {object} Definición completa e inmutable.
 * @throws {DefinitionError} Con todos los problemas juntos.
 */
export function defineCli({ name, version, description, command = name, commands = {}, exitCodes = {}, errors = [], json = false, ...source }) {
  const root = completeScope(source);
  const definition = { ...root, name, version, description, command, exitCodes: { ...EXIT_CODES, ...exitCodes }, errors, json,
    commands: Object.entries(commands).map(([key, entry]) => ({ name: key, ...completeScope(entry) })) };
  const problems = [];
  for (const field of ['name', 'version', 'description']) {
    if (!definition[field]) problems.push({ rule: 'DEF004', message: 'falta ' + field + '.' });
  }
  problems.push(...scopeProblems(root, [], ''));
  for (const entry of definition.commands) {
    if (!FLAG_NAME.test(entry.name)) problems.push({ rule: 'DEF001', message: entry.name + ': necesita un nombre en kebab-case.' });
    if (!entry.description) problems.push({ rule: 'DEF004', message: entry.name + ': necesita una descripción.' });
    problems.push(...scopeProblems(entry, root.params, entry.name + ' '));
  }
  if (problems.length) throw new DefinitionError(name || 'el CLI', problems);
  return Object.freeze(definition);
}

/** Parámetros y reglas que valen para un subcomando, o para el CLI si no tiene. */
export function scopeOf(definition, commandName) {
  const entry = definition.commands.find(item => item.name === commandName);
  if (!entry) return definition;
  return { ...entry, params: [...definition.params, ...entry.params], conflicts: [...definition.conflicts, ...entry.conflicts],
    waits: { ...definition.waits, ...entry.waits } };
}

/** El texto de una espera sale de los mismos límites que usa el reintento. */
export function waitNote(definition, name, attempt, commandName) {
  const wait = scopeOf(definition, commandName).waits[name];
  if (!wait) throw new RangeError('waitNote: ' + name + ' no está en waits');
  const parts = [attempt > 1 ? 'reintentando, ' + attempt + (wait.attempts ? '/' + wait.attempts : '') : '',
    wait.seconds ? 'hasta ' + wait.seconds + ' s' : ''];
  return parts.filter(Boolean).join(' · ');
}

function describeParameter(source, conflicts) {
  const result = { flag: '--' + source.flag };
  if (source.short) result.short = '-' + source.short;
  result.type = source.kind;
  if (source.argument) result.argument = source.argument;
  result.description = source.description;
  result.required = source.required;
  if (source.positional) result.positional = true;
  if (source.confirms) result.confirms = true;
  if (source.kind === 'secret' || source.sensitive) result.secret = true;
  if (source.options) result.values = source.options.map(option => ({ value: option.value, ...(option.description ? { description: option.description } : {}) }));
  if (source.open) result.open = true;
  if (source.default !== undefined) result.default = source.kind === 'toggle' ? source.default : writeValue(source, source.default);
  for (const limit of ['minimum', 'maximum', 'pattern']) if (source[limit] !== undefined) result[limit] = source[limit];
  if (source.when) result.when = conflicts.when(source.when);
  const excluded = conflicts.of(source.key);
  if (excluded.length) result.conflicts = excluded;
  return result;
}

function describeScope(scope, all) {
  const flagOf = key => '--' + all.find(item => item.key === key).flag;
  const relations = {
    when: when => Object.fromEntries(Object.entries(when).map(([key, expected]) => [flagOf(key), Array.isArray(expected) ? expected : [expected]])),
    of: key => [...new Set(scope.conflicts.filter(group => group.includes(key)).flat())].filter(other => other !== key).map(flagOf),
  };
  return { effects: scope.effects, flags: scope.params.map(item => describeParameter(item, relations)),
    ...(Object.keys(scope.waits).length ? { waits: scope.waits } : {}), examples: scope.examples };
}

/** Datos de `--help --json`. Otro lenguaje puede emitir la misma forma y usar el mismo verificador. */
export function describeCli(definition) {
  return {
    schema_version: SCHEMA_VERSION, name: definition.name, command: definition.command, version: definition.version, description: definition.description,
    ...describeScope(definition, definition.params),
    commands: definition.commands.map(entry => ({ name: entry.name, description: entry.description,
      ...describeScope(entry, [...definition.params, ...entry.params]) })),
    json: definition.json, exit_codes: definition.exitCodes, error_codes: errorCodes(definition),
  };
}
