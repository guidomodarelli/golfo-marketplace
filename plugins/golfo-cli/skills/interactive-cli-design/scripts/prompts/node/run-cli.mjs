/**
 * Corre un CLI definido con `defineCli`: ayuda, versión, errores de uso, preguntas de lo que falta, secretos,
 * comando equivalente, `--json` y códigos de salida. Todo cambio va también en `cli_prompts/run_cli.py`.
 *
 * @module run-cli
 */
import { readFileSync, writeSync } from 'node:fs';
import { commandParts, crossProblems, equivalentCommands, missingError, missingParameters, parseCommandLine, UsageError, usageDocument, withDefaults } from './command-line.mjs';
import { describeCli, scopeOf, valueProblem } from './definition.mjs';
import { cliHelp, progressReport, usageReport } from './definition-help.mjs';
import { canOpenHelp, openHelp } from './interactive-help.mjs';
import { askParameter } from './parameter-prompts.mjs';
import { createPromptSession, PromptUnavailableError, showHelp } from './prompts.mjs';
import { sensitiveValues, unexpectedMessage } from './safe-message.mjs';
import { EquivalentCommand } from './terminal-controls.mjs';
import { isAgentSession } from './terminal-env.mjs';
import { exitAfterOutput } from './terminal-page.mjs';
import { createTerminalUI, Notice, promptUI, Stack, Text } from './terminal-ui.mjs';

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

function readSecret(item, path, values, remember) {
  const flag = '--' + item.flag;
  let value;
  try {
    value = readFileSync(path, 'utf8').trim();
  } catch (error) {
    throw new UsageError([{ code: 'invalid_value', message: 'no pude leer ' + flag + ' (' + (error.code ?? 'revisá la ruta y los permisos') + ').', flag }], { cause: error });
  }
  remember(item, value);
  const problem = valueProblem(item, value, values);
  if (problem) throw new UsageError([{ code: 'invalid_value', message: flag + ': ' + problem, flag }]);
  return value;
}

/**
 * Completa lo que falta en el orden de la definición. `given` son los flags que escribió la persona. Cada valor sensible
 * se suma a `secrets` antes de pasar por código del CLI: si una validación falla, el error ya sabe qué tapar.
 */
async function resolveValues(session, definedScope, parsed, secrets) {
  const remember = (item, value) => secrets.push(...sensitiveValues([item], { [item.key]: value }));
  const scope = { ...definedScope, params: definedScope.params.map(item => item.validate ? { ...item, validate(value, others) {
    remember(item, value);
    return item.validate(value, others);
  } } : item) };
  let values = withDefaults(scope, parsed.values);
  for (const item of scope.params) if (item.kind !== 'secret') remember(item, values[item.key]);
  const shown = { ...values };
  for (const item of scope.params.filter(candidate => candidate.kind === 'secret' && values[candidate.key] !== undefined)) {
    values[item.key] = readSecret(item, values[item.key], values, remember);
  }
  const answered = [];
  for (let item; (item = missingParameters(scope, values)[0]);) {
    const answer = await askParameter(session, item, values, { destructive: scope.effects === 'destroy' });
    if (item.confirms && answer !== true) throw new CancelledError();
    remember(item, answer);
    const problem = valueProblem(item, answer, values);
    if (problem) {
      // Un control propio puede devolver siempre lo mismo: repetirlo no terminaría.
      if (item.ask) throw new UsageError([{ code: 'invalid_value', message: '--' + item.flag + ': ' + problem, flag: '--' + item.flag }]);
      session.print(Notice(problem, { mark: '✖' }));
      continue;
    }
    answered.push(item.key);
    values = withDefaults(scope, { ...values, [item.key]: answer });
    const problems = crossProblems(scope, values, [...parsed.given, ...answered], parsed.given);
    if (problems.length) throw new UsageError(problems);
  }
  for (const item of scope.params) if (item.kind !== 'secret') shown[item.key] = values[item.key];
  return { values, shown, asked: answered.length > 0 };
}

/**
 * @param {object} definition Resultado de `defineCli`.
 * @param {object} options
 * @param {(context: { session: object, values: object, command: string|null, progress: { done: Array, resumeCommand: string|null } }) => Promise<object|void>} options.run
 *   Hace el trabajo. Devuelve `text` para stdout, `data` y `warnings` para `--json`. Lo que anota en `progress` se
 *   informa si la corrida se cancela o falla.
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
    else if (canOpenHelp(definition, parsed)) await openHelp(definition, { command, tool });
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
  // El encabezado se fija si va a preguntar. Con todo resuelto por flags alcanza con un renglón.
  const fixedHeader = missingParameters(scope, withDefaults(scope, parsed.values)).length > 0;
  const progress = { done: [], resumeCommand: null };
  const secrets = [];
  const failure = (code, message, { done = progress.done, resumeCommand = progress.resumeCommand, ...details } = {}) =>
    ({ ok: false, error: { code, message, ...details }, done, resume_command: resumeCommand });
  let notice;
  const session = createPromptSession({ fixedHeader, ...tool, noInput: parsed.noInput,
    onInterrupt() {
      const custom = sessionOptions.onInterrupt?.();
      notice = typeof custom === 'string' && custom ? custom : progress.done.length ? 'Cancelado: lo que ya se hizo queda hecho.' : undefined;
      return notice;
    },
    exit(code) {
      // El proceso termina acá: `writeSync` asegura que el documento salga completo.
      if (json) writeSync(process.stdout.fd, JSON.stringify(failure('cancelled', notice ?? 'Cancelado: no se cambió nada.')) + '\n');
      else {
        const pending = progressReport(progress.done, progress.resumeCommand);
        if (pending) report(pending);
      }
      (sessionOptions.exit ?? exitAfterOutput)(code);
    } });
  const missing = !session.canPrompt && missingError(definition, withDefaults(scope, parsed.values), command, 'No puedo preguntar: ' + session.blockerDescription + '.');
  if (missing) {
    session.close();
    return failUsage(missing);
  }
  try {
    await prepare?.(session);
    const { values, shown, asked } = await resolveValues(session, scope, parsed, secrets);
    const result = await run({ session, values, command, progress }) ?? {};
    const { columns } = session;
    session.close();
    const parts = commandParts(definition, shown, { command });
    if (json) {
      writeDocument({ ok: true, data: result.data ?? null, warnings: result.warnings ?? [], equivalent_command: parts.join(' ') });
      return EXIT_OK;
    }
    if (asked && !isAgentSession(definition.name)) {
      const isTerminal = Boolean(process.stderr.isTTY);
      for (const { title, parts: shownParts } of equivalentCommands(parts)) {
        const repeat = EquivalentCommand(shownParts, { title, nerdFont: isTerminal && process.env.NERD_FONT !== '0',
          multiline: isTerminal && process.platform !== 'win32', indent: 2, margin: { top: 1 } });
        process.stderr.write(createTerminalUI().text(repeat, Math.max(5, columns)) + '\n');
      }
    }
    if (result.text) process.stdout.write(result.text + '\n');
    return EXIT_OK;
  } catch (error) {
    session.close();
    if (error instanceof UsageError) return failUsage(error);
    if (error instanceof PromptUnavailableError) return failUsage(new UsageError([{ code: 'missing_flags', message: error.message }]));
    if (error instanceof CancelledError) {
      if (json) writeDocument(failure('cancelled', 'Cancelado: no se cambió nada.'));
      else process.stderr.write(promptUI(session.painter).text(Notice('Cancelado: no se cambió nada.', { mark: '↷' }), session.columns) + '\n');
      return EXIT_FAILED;
    }
    if (!(error instanceof CliError)) {
      const pending = progressReport(progress.done, progress.resumeCommand);
      if (json) writeDocument(failure('unexpected', unexpectedMessage(error, secrets)));
      else if (pending) report(pending);
      throw error;
    }
    const done = error.done.length ? error.done : progress.done;
    const resumeCommand = error.resumeCommand ?? progress.resumeCommand;
    if (json) writeDocument(failure(error.code, error.message, { ...error.details, done, resumeCommand }));
    else report(Stack([Notice('error: ' + error.message, { mark: '✗' }), progressReport(done, resumeCommand)]));
    return error.exitCode;
  }
}
