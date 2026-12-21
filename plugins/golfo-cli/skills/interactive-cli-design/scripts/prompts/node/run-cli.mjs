/**
 * Corre un CLI definido con `defineCli`: ayuda, versión, errores de uso, preguntas de lo que falta, secretos,
 * comando equivalente, `--json` y códigos de salida. Todo cambio va también en `cli_prompts/run_cli.py`.
 *
 * @module run-cli
 */
import { readFileSync } from 'node:fs';
import { commandParts, crossProblems, missingError, missingParameters, parseCommandLine, UsageError, usageDocument, withDefaults } from './command-line.mjs';
import { describeCli, readValue, scopeOf, valueProblem } from './definition.mjs';
import { cliHelp, usageReport } from './definition-help.mjs';
import { createPromptSession, PromptUnavailableError, showHelp } from './prompts.mjs';
import { EquivalentCommand } from './terminal-controls.mjs';
import { isAgentSession } from './terminal-env.mjs';
import { createTerminalUI, Notice, promptUI, Text } from './terminal-ui.mjs';

const EXIT_OK = 0;
const EXIT_FAILED = 1;
const EXIT_USAGE = 2;
const MAXIMUM_REPORT_COLUMNS = 80;

/** Un fallo esperado del CLI. `code` va en `errors` de la definición y `exitCode`, en `exitCodes`. */
export class CliError extends Error {
  constructor(code, message, { exitCode = EXIT_FAILED, done = [], resumeCommand = null, cause, ...details } = {}) {
    super(message, { cause });
    this.name = 'CliError';
    Object.assign(this, { code, exitCode, done, resumeCommand, details });
  }
}

class CancelledError extends Error {}

const resolved = (value, values) => typeof value === 'function' ? value(values) : value;

/** Pregunta un dato con el control que corresponde a su tipo y la misma validación que el flag. */
export async function askParameter(session, item, values, { destructive = false } = {}) {
  if (item.ask) return item.ask(session, values);
  const flag = '--' + item.flag;
  const message = resolved(item.question, values) ?? item.description;
  const { placeholder } = item;
  const validate = typed => readValue(item, typed, values).problem;
  const choices = item.options?.map(option => ({ label: option.value, ...option }));
  if (item.kind === 'choice') {
    return session.select({ message, choices, flag, ...(item.open ? { other: { placeholder, validate } } : {}) });
  }
  if (item.kind === 'many') return session.multiselect({ message, choices, minimum: item.minimum ?? 0, flag });
  if (item.kind === 'time') return session.time({ message, initial: item.initial, flag });
  if (item.kind === 'secret') return session.secret({ message, validate: typed => valueProblem(item, typed, values), flag });
  if (item.kind === 'toggle') return session.confirm({ message, destructive, flag });
  return readValue(item, await session.text({ message, placeholder, validate, flag }), values).value;
}

function readSecret(item, path, values) {
  const flag = '--' + item.flag;
  let value;
  try {
    value = readFileSync(path, 'utf8').trim();
  } catch (error) {
    throw new UsageError([{ code: 'invalid_value', message: 'no pude leer ' + flag + ' (' + (error.code ?? 'revisá la ruta y los permisos') + ').', flag }], { cause: error });
  }
  const problem = valueProblem(item, value, values);
  if (problem) throw new UsageError([{ code: 'invalid_value', message: flag + ': ' + problem, flag }]);
  return value;
}

/** Completa lo que falta en el orden de la definición. `given` son los flags que escribió la persona. */
async function resolveValues(session, scope, parsed) {
  let values = withDefaults(scope, parsed.values);
  const shown = { ...values };
  for (const item of scope.params.filter(candidate => candidate.kind === 'secret' && values[candidate.key] !== undefined)) {
    values[item.key] = readSecret(item, values[item.key], values);
  }
  let asked = false;
  for (let item; (item = missingParameters(scope, values)[0]);) {
    asked = true;
    const answer = await askParameter(session, item, values, { destructive: scope.effects === 'destroy' });
    if (item.confirms && answer !== true) throw new CancelledError();
    values = withDefaults(scope, { ...values, [item.key]: answer });
    const problems = crossProblems(scope, values, parsed.given);
    if (problems.length) throw new UsageError(problems);
  }
  for (const item of scope.params) if (item.kind !== 'secret') shown[item.key] = values[item.key];
  return { values, shown, asked };
}

/**
 * @param {object} definition Resultado de `defineCli`.
 * @param {object} options
 * @param {(context: { session: object, values: object, command: string|null }) => Promise<object|void>} options.run
 *   Hace el trabajo. Devuelve `text` para stdout, `data` y `warnings` para `--json`.
 * @param {(session: object) => Promise<void>} [options.prepare] Lecturas previas a las preguntas, sin efectos.
 * @param {string[]} [options.argv]
 * @param {object} [options.session] Opciones de `createPromptSession`, como `shortcuts` u `onInterrupt`.
 * @returns {Promise<number>} Código de salida. Asignalo a `process.exitCode`.
 */
export async function runCli(definition, { run, prepare, argv = process.argv.slice(2), session: sessionOptions = {} }) {
  const parsed = parseCommandLine(definition, argv);
  const { command, json } = parsed;
  const tool = { toolName: definition.name, version: definition.version, description: definition.description, ...sessionOptions };
  const writeDocument = document => process.stdout.write(JSON.stringify(document) + '\n');
  const report = component => process.stderr.write(createTerminalUI().text(component, MAXIMUM_REPORT_COLUMNS) + '\n');
  function failUsage(error) {
    if (json) writeDocument(usageDocument(error));
    else report(usageReport(definition, error, command));
    return EXIT_USAGE;
  }
  if (parsed.help) {
    if (json) process.stdout.write(JSON.stringify(describeCli(definition), null, 2) + '\n');
    else showHelp(cliHelp(definition, command), tool);
    return EXIT_OK;
  }
  if (parsed.version) {
    process.stdout.write(createTerminalUI().text(Text(definition.version)) + '\n');
    return EXIT_OK;
  }
  if (parsed.problems.length) return failUsage(new UsageError(parsed.problems));
  if (definition.commands.length && !command) {
    const names = definition.commands.map(entry => entry.name);
    return failUsage(new UsageError([{ code: 'missing_command', message: 'Falta el subcomando. Usá ' + names.join(', ') + '.', values: names }]));
  }

  const scope = scopeOf(definition, command);
  const session = createPromptSession({ ...tool, noInput: parsed.noInput });
  const missing = !session.canPrompt && missingError(definition, withDefaults(scope, parsed.values), command, 'No puedo preguntar: ' + session.blockerDescription + '.');
  if (missing) {
    session.close();
    return failUsage(missing);
  }
  try {
    await prepare?.(session);
    const { values, shown, asked } = await resolveValues(session, scope, parsed);
    const result = await run({ session, values, command }) ?? {};
    const { columns } = session;
    session.close();
    const parts = commandParts(definition, shown, { command });
    if (json) {
      writeDocument({ ok: true, data: result.data ?? null, warnings: result.warnings ?? [], equivalent_command: parts.join(' ') });
      return EXIT_OK;
    }
    if (asked && !isAgentSession(definition.name)) {
      const isTerminal = Boolean(process.stderr.isTTY);
      const repeat = EquivalentCommand(parts, { nerdFont: isTerminal && process.env.NERD_FONT !== '0',
        multiline: isTerminal && process.platform !== 'win32', indent: 2, margin: { top: 1 } });
      process.stderr.write(createTerminalUI().text(repeat, Math.max(5, columns)) + '\n');
    }
    if (result.text) process.stdout.write(result.text + '\n');
    return EXIT_OK;
  } catch (error) {
    session.close();
    if (error instanceof UsageError) return failUsage(error);
    if (error instanceof PromptUnavailableError) return failUsage(new UsageError([{ code: 'missing_flags', message: error.message }]));
    if (error instanceof CancelledError) {
      if (json) writeDocument({ ok: false, error: { code: 'cancelled', message: 'Cancelado: no se cambió nada.' }, done: [], resume_command: null });
      else process.stderr.write(promptUI(session.painter).text(Notice('Cancelado: no se cambió nada.', { mark: '↷' }), session.columns) + '\n');
      return EXIT_FAILED;
    }
    if (!(error instanceof CliError)) {
      if (json) writeDocument({ ok: false, error: { code: 'unexpected', message: 'Falló sin un motivo previsto. El detalle está en stderr.' }, done: [], resume_command: null });
      throw error;
    }
    if (json) writeDocument({ ok: false, error: { code: error.code, message: error.message, ...error.details }, done: error.done, resume_command: error.resumeCommand });
    else report(Notice('error: ' + error.message, { mark: '✗' }));
    return error.exitCode;
  }
}
