/**
 * Lee la línea de comandos con la definición del CLI y arma el comando que la reproduce. Junta todos los problemas
 * para que se corrijan en un intento. Todo cambio va también en `cli_prompts/command_line.py`.
 *
 * @module command-line
 */
import { applies, readValue, scopeOf, shownValue, valueProblem, writeValue } from './definition.mjs';

export const SHELLS = Object.freeze(['posix', 'powershell', 'windows']);
const SAFE_ARGUMENT = {
  // zsh reemplaza `=nombre` por la ruta de ese programa: un `=` inicial siempre se cita.
  posix: /^(?!=)[A-Za-z0-9_@%+=:,./-]+$/,
  powershell: /^[A-Za-z0-9_+=:./\\-]+$/,
  // PowerShell lee un `@` inicial como una variable.
  windows: /^(?!@)[A-Za-z0-9_@+=:,./\\-]+$/,
};
const NEGATIVE_NUMBER = /^-[0-9]+$/;
const MAXIMUM_DISTANCE = 2;

/** Los problemas de uso de una corrida, todos juntos. `code` es el del primero. */
export class UsageError extends Error {
  constructor(problems, details = {}) {
    super(problems.map(problem => problem.message).join('\n'));
    this.name = 'UsageError';
    this.problems = problems;
    this.code = problems[0].code;
    Object.assign(this, details);
  }
}

/** Distancia de edición que cuenta como uno el intercambio de dos letras vecinas. */
export function editDistance(first, second) {
  const source = Array.from(first);
  const target = Array.from(second);
  const rows = Array.from({ length: source.length + 1 }, (_, row) => [row]);
  rows[0] = Array.from({ length: target.length + 1 }, (_, column) => column);
  for (let i = 1; i <= source.length; i += 1) {
    for (let j = 1; j <= target.length; j += 1) {
      const cost = source[i - 1] === target[j - 1] ? 0 : 1;
      rows[i][j] = Math.min(rows[i - 1][j] + 1, rows[i][j - 1] + 1, rows[i - 1][j - 1] + cost);
      if (i > 1 && j > 1 && source[i - 1] === target[j - 2] && source[i - 2] === target[j - 1]) rows[i][j] = Math.min(rows[i][j], rows[i - 2][j - 2] + 1);
    }
  }
  return rows[source.length][target.length];
}

/** El nombre más parecido, o `undefined` si ninguno se acerca. Un comienzo que coincide también vale. */
export function suggest(typed, names) {
  const word = typed.toLowerCase();
  if (word.length > 1) {
    const starts = names.filter(name => name.startsWith(word));
    if (starts.length === 1) return starts[0];
  }
  const limit = Math.min(MAXIMUM_DISTANCE, Math.floor(Array.from(word).length / 2));
  let best;
  let distance = limit + 1;
  for (const name of names) {
    const next = editDistance(word, name);
    if (next < distance) [best, distance] = [name, next];
  }
  return best;
}

const didYouMean = (typed, names, prefix = '') => {
  const suggestion = suggest(typed, names);
  return suggestion === undefined ? {} : { suggestion: prefix + suggestion };
};
const withSuggestion = (message, { suggestion } = {}) => suggestion ? message + ' ¿Quisiste decir ' + suggestion + '?' : message;

function readTokens(definition, argv) {
  const state = { command: null, entries: [], positionals: [], builtins: {}, problems: [] };
  let scope = definition;
  const report = (code, message, details = {}) => state.problems.push({ code, message: withSuggestion(message, details), ...details });
  const builtins = new Map([['help', 'help'], ['version', 'version'], ['no-input', 'noInput'], ['json', 'json']]);
  const wantsHelp = argv.slice(0, argv.includes('--') ? argv.indexOf('--') : undefined).some(token => token === '--help' || token === '-h');
  const isValue = token => token !== undefined && (!token.startsWith('-') || token === '-' || NEGATIVE_NUMBER.test(token));
  let index = 0;
  const take = (item, label, inline) => {
    if (inline !== undefined) return state.entries.push([item, inline]);
    if (isValue(argv[index])) return state.entries.push([item, argv[index++]]);
    return report('missing_value', label + ' necesita un valor: ' + label + ' <' + item.argument + '>.', { flag: '--' + item.flag });
  };
  function long(token) {
    const separator = token.indexOf('=');
    const name = token.slice(2, separator < 0 ? undefined : separator);
    const inline = separator < 0 ? undefined : token.slice(separator + 1);
    const builtin = builtins.get(name);
    if (builtin && (builtin !== 'json' || definition.json || wantsHelp)) {
      if (inline !== undefined && !wantsHelp) report('invalid_value', '--' + name + ' no lleva valor.', { flag: '--' + name });
      state.builtins[builtin] = true;
      return;
    }
    const item = scope.params.find(candidate => candidate.flag === name);
    if (item && item.kind !== 'toggle') return void take(item, '--' + name, inline);
    const denied = scope.params.find(candidate => candidate.kind === 'toggle' && 'no-' + candidate.flag === name);
    if (item || denied) {
      if (inline !== undefined) report('invalid_value', '--' + name + ' no lleva valor.', { flag: '--' + name });
      state.entries.push([item ?? denied, Boolean(item)]);
      return;
    }
    const hidden = scope.params.find(candidate => candidate.kind === 'secret' && candidate.flag === name + '-file');
    if (hidden) {
      if (inline === undefined && isValue(argv[index])) index += 1;
      report('unknown_flag', '--' + name + ' no recibe el secreto como argumento, porque queda en el historial. Usá --' + hidden.flag + ' <' + hidden.argument + '>.', { flag: '--' + name });
      return;
    }
    const names = [...scope.params.map(candidate => candidate.flag), ...[...builtins.keys()].filter(key => key !== 'json' || definition.json)];
    report('unknown_flag', 'No existe --' + shownValue(name) + '.', { flag: '--' + shownValue(name), ...didYouMean(name, names, '--') });
  }
  function short(token) {
    const letters = Array.from(token.slice(1));
    while (letters.length) {
      const letter = letters.shift();
      if (letter === 'h') state.builtins.help = true;
      else if (letter === 'V') state.builtins.version = true;
      else {
        const item = scope.params.find(candidate => candidate.short === letter);
        if (item?.kind === 'toggle') state.entries.push([item, true]);
        else if (item) {
          const rest = letters.join('');
          return void take(item, '-' + letter, rest ? rest.replace(/^=/, '') : undefined);
        } else {
          // El resto puede ser el valor pegado de un secreto: no se muestra.
          return void report('unknown_flag', 'No existe -' + shownValue(letter) + '.', { flag: '-' + shownValue(letter) });
        }
      }
    }
  }
  while (index < argv.length) {
    const token = argv[index++];
    if (token === '--') {
      state.positionals.push(...argv.slice(index));
      break;
    }
    if (token.startsWith('--')) long(token);
    else if (token.startsWith('-') && token !== '-') short(token);
    else if (definition.commands.length && state.command === null) {
      const names = definition.commands.map(entry => entry.name);
      if (names.includes(token)) {
        state.command = token;
        scope = scopeOf(definition, token);
      } else {
        report('unknown_command', 'No existe el subcomando «' + shownValue(token) + '».', didYouMean(token, names));
        state.command = '';
      }
    } else state.positionals.push(token);
  }
  state.command ||= null;
  return { ...state, scope };
}

function relationProblems(scope, values, given) {
  const problems = [];
  const flagOf = key => '--' + scope.params.find(item => item.key === key).flag;
  for (const group of scope.conflicts) {
    const used = group.filter(key => given.has(key));
    if (used.length > 1) problems.push({ code: 'conflict', message: used.map(flagOf).join(' y ') + ' no se pueden usar juntos.', flag: flagOf(used[1]) });
  }
  for (const item of scope.params) {
    if (!given.has(item.key) || !item.when || applies(item, values)) continue;
    const pending = Object.entries(item.when).filter(([key]) => values[key] !== undefined);
    // Si el dato del que depende todavía se va a preguntar, no hay contradicción.
    const [key, expected] = pending.find(([name, value]) => !applies({ when: { [name]: value } }, values)) ?? [];
    if (key) problems.push({ code: 'not_applicable', message: '--' + item.flag + ' solo sirve con ' + flagOf(key) + ' ' + [].concat(expected).join(' o ') + '.', flag: '--' + item.flag });
  }
  return problems;
}

/** Aplica los valores por defecto de lo que corresponde, sin importar el orden de los parámetros. No pisa lo elegido. */
export function withDefaults(scope, values) {
  const result = { ...values };
  let applied;
  // Un valor por defecto puede habilitar otro declarado antes: se repite hasta que no quede ninguno por aplicar.
  do {
    applied = false;
    for (const item of scope.params) {
      if (result[item.key] !== undefined || item.default === undefined || !applies(item, result)) continue;
      result[item.key] = item.default;
      applied = true;
    }
  } while (applied);
  return result;
}

/**
 * @param {object} definition Resultado de `defineCli`.
 * @param {string[]} argv
 * @returns {{ command: string|null, values: object, given: string[], help: boolean, version: boolean, noInput: boolean, json: boolean, problems: object[] }}
 *   Los secretos aparecen en `values` como la ruta de su archivo.
 */
export function parseCommandLine(definition, argv) {
  const { command, entries, positionals, builtins, problems, scope } = readTokens(definition, argv);
  const flags = { help: Boolean(builtins.help), version: Boolean(builtins.version), noInput: Boolean(builtins.noInput), json: Boolean(builtins.json) };
  if (flags.help || flags.version) return { command, values: {}, given: [], ...flags, problems: [] };
  const operands = scope.params.filter(item => item.positional);
  positionals.forEach((typed, index) => {
    if (operands[index]) entries.push([operands[index], typed]);
    else problems.push({ code: 'unexpected_argument', message: 'Sobra «' + shownValue(typed) + '».' });
  });
  const typedValues = new Map();
  for (const [item, typed] of entries) typedValues.set(item, [...(typedValues.get(item) ?? []), typed]);
  const values = {};
  const converted = [];
  for (const item of scope.params.filter(candidate => typedValues.has(candidate))) {
    const typed = typedValues.get(item);
    const label = '--' + item.flag;
    if (item.kind !== 'many' && new Set(typed).size > 1) {
      problems.push({ code: 'repeated_flag', message: label + ' vino más de una vez con valores distintos.', flag: label });
      continue;
    }
    const written = item.kind === 'many' ? typed.join(',') : typed[0];
    // Las validaciones que miran otros datos corren después, con todos los valores convertidos.
    const { value, problem } = item.kind === 'toggle' ? { value: written } : readValue({ ...item, validate: undefined }, written);
    if (problem) {
      const options = item.options?.map(option => option.value);
      const wrong = item.kind === 'many' ? written.split(',').map(part => part.trim()).find(part => part && !options.includes(part)) ?? '' : written;
      const hint = options && !item.sensitive && !item.open ? didYouMean(wrong, options) : {};
      problems.push({ code: 'invalid_value', message: label + ': ' + withSuggestion(problem, hint), flag: label, ...(options ? { values: options } : {}), ...hint });
      continue;
    }
    values[item.key] = value;
    converted.push(item);
  }
  const given = converted.map(item => item.key);
  problems.push(...crossProblems(scope, values, given, [...typedValues.keys()].map(item => item.key)));
  return { command, values, given, ...flags, problems };
}

/**
 * Revisa los flags dados contra los demás valores. Se repite después de cada respuesta, cuando hay más datos.
 * @param {string[]} given Claves con un valor convertido.
 * @param {string[]} [used] Claves escritas, incluidas las que no se pudieron convertir.
 */
export function crossProblems(scope, values, given, used = given) {
  const problems = [];
  const complete = withDefaults(scope, values);
  for (const item of scope.params) {
    if (!item.validate || item.kind === 'secret' || !given.includes(item.key)) continue;
    const problem = valueProblem(item, values[item.key], complete);
    if (problem) problems.push({ code: 'invalid_value', message: '--' + item.flag + ': ' + problem, flag: '--' + item.flag });
  }
  return [...problems, ...relationProblems(scope, complete, new Set(used))];
}

/** Un parámetro queda afuera si ya se eligió otro con el que no puede convivir. */
export const isExcluded = (scope, item, values) => excludedBy(scope, item, values) !== undefined;

/** La clave del parámetro elegido que excluye a este, o `undefined`. */
export function excludedBy(scope, item, values) {
  return scope.conflicts.filter(group => group.includes(item.key)).flat().find(key => {
    const other = scope.params.find(candidate => candidate.key === key);
    const value = values[key];
    if (key === item.key || value === undefined || value === false) return false;
    return other.default === undefined || (other.kind === 'toggle' ? value !== other.default : writeValue(other, value) !== writeValue(other, other.default));
  });
}

/** Lo que falta para correr sin preguntas, en el orden de la definición. */
export function missingParameters(scope, values) {
  return scope.params.filter(item => applies(item, values) && !isExcluded(scope, item, values)
    && (item.confirms ? values[item.key] !== true : item.required && values[item.key] === undefined));
}

/** Cita un argumento para copiarlo en `posix`, `powershell` o `windows` (sirve en cmd y PowerShell). */
export function quoteArgument(value, shell = process.platform === 'win32' ? 'windows' : 'posix') {
  if (!SHELLS.includes(shell)) throw new RangeError('quoteArgument: shell tiene que ser ' + SHELLS.join(', '));
  if (SAFE_ARGUMENT[shell].test(value)) return value;
  if (shell === 'posix') return "'" + value.replaceAll("'", "'\\''") + "'";
  // PowerShell también toma las comillas tipográficas como cierre.
  if (shell === 'powershell') return "'" + value.replace(/['\u2018-\u201b]/g, '$&$&') + "'";
  return '"' + value.replace(/(\\*)"/g, '$1$1\\"').replace(/(\\+)$/, '$1$1') + '"';
}

// Entre comillas dobles PowerShell expande `$` y el acento grave, corta en `\"` y, según la versión, pierde el argumento vacío.
const POWERSHELL_DIFFERS = /\\"|[$`]|""/;
const TITLE = 'Para repetirlo sin preguntas';

/**
 * Los comandos que hay que mostrar. En Windows alcanza uno para los dos shells, salvo que un valor lleve algo que
 * PowerShell lee distinto: ahí `--%` le pide que pase el resto tal como está.
 * @param {string[]} parts Lo que devuelve `commandParts`.
 * @returns {{ title: string, parts: string[] }[]}
 */
export function equivalentCommands(parts, shell = process.platform === 'win32' ? 'windows' : 'posix') {
  const [program, ...rest] = parts;
  if (shell !== 'windows' || !rest.some(part => POWERSHELL_DIFFERS.test(part))) return [{ title: TITLE + ':', parts }];
  return [{ title: TITLE + ' en PowerShell:', parts: [program + ' --%', ...rest] }, { title: TITLE + ' en cmd:', parts }];
}

/**
 * Argumentos que reproducen la corrida, agrupados por flag. Un secreto preguntado queda como `<ruta>`. Con `only`
 * salen solo esas claves, aunque los demás valores decidan qué corresponde.
 * @returns {string[]} El comando primero y después un elemento por flag, ya citado.
 */
export function commandParts(definition, values, { command = null, shell, placeholders = false, only } = {}) {
  const scope = scopeOf(definition, command);
  const parts = [definition.command + (command ? ' ' + command : '')];
  for (const item of scope.params) {
    const value = values[item.key];
    if (!applies(item, values) || only && !only.includes(item.key)) continue;
    const label = '--' + item.flag;
    const canComplete = placeholders && !isExcluded(scope, item, values);
    const isMissing = value === undefined;
    if (item.sensitive && !isMissing) parts.push(label + ' <' + item.argument + '>');
    else if (item.kind === 'secret') {
      if (!isMissing || item.required && !isExcluded(scope, item, values)) parts.push(label + ' ' + (isMissing ? '<' + item.argument + '>' : quoteArgument(value, shell)));
    } else if (item.kind === 'toggle') {
      if (value === true && item.default !== true || canComplete && item.confirms) parts.push(label);
      // Sin valor por defecto, omitirlo lo dejaría sin definir, que no es lo mismo que apagado.
      else if (value === false && item.default !== false) parts.push('--no-' + item.flag);
    } else if (!isMissing) {
      const written = writeValue(item, value);
      // Un valor que empieza con guion se confundiría con otro flag.
      parts.push(written.startsWith('-') && !NEGATIVE_NUMBER.test(written) && written !== '-'
        ? label + '=' + quoteArgument(written, shell) : label + ' ' + quoteArgument(written, shell));
    } else if (canComplete && item.required) {
      const options = item.options && !item.open ? item.options.map(option => option.value).join('|') : item.argument;
      parts.push(label + ' <' + options + '>');
    }
  }
  return parts;
}

/** Error de uso por datos faltantes, con todo lo necesario para reintentar. */
export function missingError(definition, values, command = null, reason = '') {
  const missing = missingParameters(scopeOf(definition, command), values);
  if (!missing.length) return null;
  const names = missing.map(item => '--' + item.flag);
  const codes = missing.map(item => item.confirms ? 'confirmation_required' : item.kind === 'secret' ? 'secret_missing' : 'missing_flags');
  const code = codes.every(item => item === codes[0]) ? codes[0] : 'missing_flags';
  const message = 'Falta' + (names.length > 1 ? 'n ' : ' ') + (names.length > 1 ? names.slice(0, -1).join(', ') + ' y ' + names.at(-1) : names[0]) + '.' + (reason ? ' ' + reason : '');
  return new UsageError([{ code, message }], {
    missing: missing.map(item => ({ flag: '--' + item.flag, ...(item.options ? { values: item.options.map(option => option.value) } : {}), description: item.description })),
    retryCommand: commandParts(definition, values, { command, placeholders: true }).join(' '),
  });
}

/** Documento de error de `--json`. */
export function usageDocument(error) {
  const [first] = error.problems;
  return { ok: false, error: { code: error.code, message: first.message,
    ...(error.problems.length > 1 ? { problems: error.problems } : Object.fromEntries(Object.entries(first).filter(([key]) => !['code', 'message'].includes(key)))),
    ...(error.missing ? { missing: error.missing, retry_command: error.retryCommand } : {}) }, done: [], resume_command: null };
}

/**
 * Separa un comando pegado como lo haría el shell, sin expandir variables ni ejecutar nada.
 * @returns {string[]}
 * @throws {UsageError} Si falta cerrar una comilla.
 */
export function splitCommand(line, shell = process.platform === 'win32' ? 'windows' : 'posix') {
  const isPosix = shell === 'posix';
  const characters = Array.from(line);
  const words = [];
  let word = null;
  let quote = '';
  for (let index = 0; index < characters.length; index += 1) {
    const character = characters[index];
    const next = characters[index + 1];
    if (quote === "'") {
      if (character !== "'") word += character;
      else if (!isPosix && next === "'") word += characters[++index];
      else quote = '';
    } else if (shell === 'windows' && character === '\\') {
      // Antes de una comilla, cada par de barras es una sola y la que sobra la vuelve literal. En el resto son texto.
      let end = index;
      while (characters[end] === '\\') end += 1;
      const count = end - index;
      const isBeforeQuote = characters[end] === '"';
      const isLiteralQuote = isBeforeQuote && count % 2 === 1;
      word = (word ?? '') + '\\'.repeat(isBeforeQuote ? Math.floor(count / 2) : count) + (isLiteralQuote ? '"' : '');
      index = isLiteralQuote ? end : end - 1;
    } else if (isPosix && character === '\\' && next !== undefined && (!quote || '"\\$`\n'.includes(next))) {
      index += 1;
      if (next !== '\n') word = (word ?? '') + next;
    } else if (shell === 'powershell' && !quote && character === '`' && next === '\n') index += 1;
    else if (character === '"') {
      quote = quote ? '' : '"';
      word ??= '';
    } else if (character === "'" && !quote) {
      quote = "'";
      word ??= '';
    } else if (!quote && ' \t\r\n'.includes(character)) {
      if (word !== null) words.push(word);
      word = null;
    } else word = (word ?? '') + character;
  }
  if (quote) throw new UsageError([{ code: 'invalid_value', message: 'Falta cerrar una comilla.' }]);
  return word === null ? words : [...words, word];
}
