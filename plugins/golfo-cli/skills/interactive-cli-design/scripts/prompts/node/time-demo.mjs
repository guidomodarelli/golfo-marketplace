#!/usr/bin/env node
/** Demo ejecutable del selector de tiempo. Desde la raíz del repositorio, pnpm demo:time. */
import { relative } from 'node:path';
import { parseArgs } from 'node:util';
import { createPromptSession, isAgentSession, parseTime, showHelp, timeInput, timePattern } from './index.mjs';
import { printPage } from './terminal-page.mjs';
import { EquivalentCommand, Flag, Help } from './terminal-controls.mjs';
import { createTerminalUI, Detail, Feedback, Paragraph, Text } from './terminal-ui.mjs';

const TOOL = { toolName: 'tiempo', version: '1.0.0', description: 'Elegí la hora de inicio y la duración de la pausa.' };
const QUESTIONS = [
  { name: 'start', message: 'Hora de inicio', initial: { hours: 2, minutes: 15 } },
  { name: 'pause', message: 'Duración de la pausa', initial: { minutes: 15, seconds: 30 } },
];
const script = relative(process.cwd(), process.argv[1]);
const quotedScript = /^[A-Za-z0-9_./-]+$/.test(script) ? script
  : process.platform === 'win32' ? '"' + script + '"' : "'" + script.replaceAll("'", "'\\''") + "'";
const COMMAND = process.env.npm_lifecycle_event === 'demo:time' ? 'pnpm demo:time' : 'node ' + quotedScript;
const EXIT_USAGE = 2;
const ui = createTerminalUI();

function help() {
  const options = QUESTIONS.map(({ name, message, initial }) => [
    Flag(name, { argument: timePattern(initial) }), message + ' (inicial ' + timeInput(initial) + ').',
  ]);
  return Help(COMMAND + ' [opciones]', [
    ...options,
    [Flag('no-input'), 'Exige ambos valores sin preguntar.'],
    [Flag('json'), 'Devuelve JSON sin interacción.'],
    [Flag('version'), 'Muestra la versión.'],
    [Flag('fixed-header'), 'Fija el encabezado y habilita sus selectores.'],
    [Flag('help', { short: 'h' }), 'Muestra esta ayuda.'],
  ], {
    indent: 2, intro: Paragraph(COMMAND + ' --start 2:15 --pause 15:30', { tone: 'accent', margin: { bottom: 1 } }),
    footer: Paragraph('Sin flags pregunta ambos valores. Horas de 0 a 23, minutos y segundos de 0 a 59. Salida 0 al confirmar, 2 por uso incorrecto y 130 al cancelar.', { margin: { top: 1 } }),
  });
}

function usageError(message) {
  if (process.argv.slice(2).includes('--json')) process.stdout.write(JSON.stringify({ error: { code: 'usage', message } }) + '\n');
  else process.stderr.write(ui.text(Feedback(message)) + '\n');
  process.exitCode = EXIT_USAGE;
}

async function main() {
  let flags;
  try {
    const options = Object.fromEntries(QUESTIONS.map(({ name }) => [name, { type: 'string' }]));
    flags = parseArgs({ options: { ...options, 'fixed-header': { type: 'boolean' }, 'no-input': { type: 'boolean' }, json: { type: 'boolean' },
      version: { type: 'boolean' }, help: { type: 'boolean', short: 'h' } } }).values;
  } catch (error) {
    return usageError(error.message);
  }
  const presentation = { ...TOOL, fixedHeader: flags['fixed-header'] };
  if (flags.help) return showHelp(help(), presentation);
  if (flags.version) return void process.stdout.write(TOOL.version + '\n');

  const values = {};
  const missing = QUESTIONS.filter(({ name }) => flags[name] === undefined);
  for (const { name, initial } of QUESTIONS) {
    if (flags[name] === undefined) continue;
    try {
      values[name] = parseTime(flags[name], initial);
    } catch (error) {
      if (!(error instanceof RangeError)) throw error;
      return usageError('--' + name + ' · ' + error.message);
    }
  }
  if (missing.length) {
    const session = createPromptSession({ ...presentation, noInput: flags['no-input'] || flags.json });
    try {
      if (!session.canPrompt) {
        return usageError('Pasá ' + missing.map(({ name }) => '--' + name).join(' y ') + ' o usá --help.');
      }
      const answers = await session.capture(previous => {
        const question = missing[previous.length];
        if (question) return session.time({ message: question.message, initial: question.initial, flag: '--' + question.name });
      });
      missing.forEach(({ name }, index) => { values[name] = answers[index]; });
      const parts = QUESTIONS.map(({ name }) => '--' + name + ' ' + timeInput(values[name]));
      session.print(EquivalentCommand([COMMAND, ...parts], { indent: 2, margin: { top: 1 } }));
    } finally {
      session.close();
    }
  }
  const result = Detail([Text('Inicio ' + timeInput(values.start)), Text('Pausa ' + timeInput(values.pause))]);
  if (!missing.length && !flags.json && process.stdout.isTTY && !isAgentSession(TOOL.toolName)) {
    return printPage(result, { name: TOOL.toolName, version: TOOL.version, description: TOOL.description });
  }
  process.stdout.write((flags.json ? JSON.stringify(values) : ui.text(result)) + '\n');
}

await main();
