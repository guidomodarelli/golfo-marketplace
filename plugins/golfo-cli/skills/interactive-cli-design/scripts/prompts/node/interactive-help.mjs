/**
 * Ayuda interactiva: buscar flags, sumarlos con sus valores y llevarse el comando. Nunca lo ejecuta.
 * Todo cambio va también en `cli_prompts/interactive_help.py`.
 *
 * @module interactive-help
 */
import { chmodSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { copyText } from './clipboard.mjs';
import { COMMAND_ROW, CommandBuilder } from './command-builder.mjs';
import { UsageError } from './command-line.mjs';
import { editParameter } from './parameter-prompts.mjs';
import { launcherConfigFile } from './pinned-header.mjs';
import { createPromptSession } from './prompts.mjs';
import { createPainter, detectColorDepth, promptAvailability } from './style.mjs';

const MINIMUM_ROWS = 16;
const EXECUTABLE = 0o755;
/** Cómo se escribe un script en cada shell: citado, extensión, encabezado, corte de renglón y final. */
const SCRIPTS = {
  bash: { shell: 'posix', extension: 'sh', header: '#!/usr/bin/env bash\nset -euo pipefail\n\n', join: ' \\\n  ', footer: '\n' },
  zsh: { shell: 'posix', extension: 'zsh', header: '#!/usr/bin/env zsh\nset -euo pipefail\n\n', join: ' \\\n  ', footer: '\n' },
  // PowerShell 5.1 lee los acentos solo si el archivo trae BOM.
  powershell: { shell: 'powershell', extension: 'ps1', header: "\ufeff$ErrorActionPreference = 'Stop'\n\n", join: ' `\n  ', footer: '\nexit $LASTEXITCODE\n' },
};

/** Hace falta una terminal completa: con pipe, CI, agente o `--no-input` la ayuda sale en texto. */
export function canOpenHelp(definition, { noInput = false } = {}) {
  const { stdout, stderr } = process;
  return Boolean(stdout.isTTY) && (stderr.rows ?? 0) >= MINIMUM_ROWS && promptAvailability({ toolName: definition.name, noInput }).allowed
    && !createPainter(detectColorDepth(stderr, { toolName: definition.name })).plain;
}

/** Contenido del script para `bash`, `zsh` o `powershell`. */
export function scriptText(builder, kind) {
  const { shell, header, join: separator, footer } = SCRIPTS[kind];
  return header + builder.parts(shell).join(separator) + footer;
}

const templatesFile = name => join(dirname(launcherConfigFile(name, { overrideDirectory: process.env.VIVID_LAUNCHER_CONFIG_DIR })), 'templates.json');

function readTemplates(file) {
  if (!existsSync(file)) return {};
  const saved = JSON.parse(readFileSync(file, 'utf8'));
  if (!saved || typeof saved !== 'object' || Array.isArray(saved)) throw new SyntaxError('templates.json no es un objeto');
  return saved;
}

/** Acciones sobre el comando armado. Cada una devuelve el aviso que se muestra, o nada si se canceló. */
class HelpActions {
  constructor(definition, builder, session) {
    Object.assign(this, { definition, builder, session, templates: templatesFile(definition.name) });
  }

  copy(parts, message = 'Copiado.') {
    const target = copyText(parts.join(' '), sequence => process.stderr.write(sequence));
    return target === 'system' ? message : 'Enviado al portapapeles de la terminal. Si no lo tomó, usá «Mostrarlo y salir».';
  }

  async edit(item) {
    const { builder, session } = this;
    if (item !== COMMAND_ROW) {
      const value = await editParameter(session, item, builder.effective, builder.values[item.key]);
      if (value !== undefined) builder.setValue(item.key, value);
      return undefined;
    }
    const choices = this.definition.commands.map(entry => ({ value: entry.name, label: entry.name, description: entry.description, icon: entry.icon }));
    const name = await session.select({ message: '¿Qué subcomando?', choices, defaultValue: builder.command ?? undefined });
    if (name !== undefined) builder.setCommand(name);
    return undefined;
  }

  /** @returns {{ message: string, isProblem: boolean }|null} Lo que impide guardar un comando que tiene que correr solo. */
  get incomplete() {
    const { missing, problem, scope, selected } = this.builder;
    const sensitive = scope.params.filter(item => item.sensitive && selected.includes(item.key));
    const names = [...missing, ...sensitive].map(item => item === COMMAND_ROW ? 'el subcomando' : '--' + item.flag);
    if (names.length) return { message: 'Completá ' + names.join(', ') + ' antes de guardar.', isProblem: true };
    return problem ? { message: problem, isProblem: true } : null;
  }

  async saveScript() {
    if (this.incomplete) return this.incomplete;
    const { session, builder, definition } = this;
    const kind = await session.select({ message: '¿Para qué shell?', defaultValue: process.platform === 'win32' ? 'powershell' : 'bash',
      choices: [{ value: 'bash', icon: '🐚' }, { value: 'zsh', icon: '🐚' }, { value: 'powershell', label: 'PowerShell', icon: '🪟' }] });
    if (kind === undefined) return undefined;
    const path = await session.text({ message: '¿Dónde lo guardo?', defaultValue: './' + definition.name + '.' + SCRIPTS[kind].extension });
    if (path === undefined) return undefined;
    const exists = existsSync(path);
    if (exists && !await session.confirm({ message: 'Ya existe ' + path + '. ¿Lo reemplazo?', destructive: true })) return undefined;
    writeFileSync(path, scriptText(builder, kind), { flag: exists ? 'w' : 'wx' });
    if (SCRIPTS[kind].shell === 'posix') chmodSync(path, EXECUTABLE);
    return 'Guardado en ' + path + '.';
  }

  async saveTemplate() {
    const { session, builder } = this;
    if (builder.missing.includes(COMMAND_ROW)) return this.incomplete;
    const saved = readTemplates(this.templates);
    const name = await session.text({ message: 'Nombre de la plantilla', validate: typed => typed.trim() ? undefined : 'Escribí un nombre.' });
    if (name === undefined) return undefined;
    if (Object.hasOwn(saved, name) && !await session.confirm({ message: 'Ya existe «' + name + '». ¿La reemplazo?', destructive: true })) return undefined;
    // Un valor sensible no se guarda: se vuelve a sumar al abrir la plantilla.
    const only = builder.scope.params.filter(item => !item.sensitive && builder.selected.includes(item.key)).map(item => item.key);
    mkdirSync(dirname(this.templates), { recursive: true });
    writeFileSync(this.templates, JSON.stringify({ ...saved, [name]: builder.parts('posix', { only }).join(' ') }, null, 2) + '\n');
    return 'Plantilla «' + name + '» guardada.';
  }

  async openTemplate() {
    const saved = readTemplates(this.templates);
    const names = Object.keys(saved);
    if (!names.length) return { message: 'Todavía no hay plantillas guardadas.', isProblem: true };
    const name = await this.session.select({ message: '¿Qué plantilla abro?', choices: names.map(value => ({ value, icon: '📄', description: saved[value] })) });
    return name === undefined ? undefined : this.load(saved[name], 'posix');
  }

  async paste() {
    const line = await this.session.text({ message: 'Pegá el comando', placeholder: this.definition.command + ' …' });
    return line ? this.load(line) : undefined;
  }

  load(line, shell) {
    const [problem] = this.builder.load(line, shell);
    return problem ? { message: problem.message, isProblem: true } : 'Comando cargado.';
  }

  async menu() {
    const { builder, session } = this;
    const dryRun = builder.selected.length ? builder.dryRunParts() : null;
    const choices = [
      ...(builder.selected.length ? [{ value: 'finish', label: 'Mostrarlo y salir', icon: '✅' }, { value: 'copy', label: 'Copiar', icon: '📋' }] : []),
      ...(dryRun ? [{ value: 'dryRun', label: 'Copiar con --dry-run', icon: '🧪', description: 'para ver el plan sin cambios' }] : []),
      ...(builder.selected.length ? [{ value: 'script', label: 'Guardar como script', icon: '💾', description: 'bash, zsh o PowerShell' },
        { value: 'saveTemplate', label: 'Guardar como plantilla', icon: '⭐' }] : []),
      { value: 'openTemplate', label: 'Abrir una plantilla', icon: '📂' },
      { value: 'paste', label: 'Pegar un comando', icon: '📥', description: 'para entenderlo o editarlo' },
    ];
    const actions = { copy: () => this.copy(builder.parts()), dryRun: () => this.copy(dryRun, 'Copiado con --dry-run.'), script: () => this.saveScript(),
      saveTemplate: () => this.saveTemplate(), openTemplate: () => this.openTemplate(), paste: () => this.paste() };
    const picked = await session.select({ message: '¿Qué hago con el comando?', choices });
    return picked === 'finish' ? { action: 'exit' } : actions[picked]?.();
  }

  /** Un archivo ilegible o sin permiso se informa en la vista y no cierra lo armado. */
  async run({ action, item }) {
    try {
      return await (action === 'copy' ? this.copy(this.builder.parts()) : action === 'menu' ? this.menu() : this.edit(item));
    } catch (error) {
      if (error instanceof UsageError) return { message: error.message, isProblem: true };
      if (error instanceof SyntaxError) return { message: 'No pude leer ' + this.templates + ': no es un JSON válido.', isProblem: true };
      if (!error.code || !error.path) throw error;
      return { message: 'No pude usar ' + error.path + ' (' + error.code + ').', isProblem: true };
    }
  }
}

/**
 * Abre la ayuda y, al salir, escribe el comando armado en stdout.
 * @param {object} definition
 * @param {{ command?: string|null, tool: object }} options
 * @returns {Promise<void>}
 */
export async function openHelp(definition, { command = null, tool }) {
  const session = createPromptSession({ ...tool, shortcuts: [], onInterrupt: undefined });
  const builder = new CommandBuilder(definition, { command });
  const actions = new HelpActions(definition, builder, session);
  try {
    for (;;) {
      const request = await session.custom({ message: 'Armá tu comando', view: frame => builder.view(frame), handleKey: key => builder.handleKey(key) });
      if (request.action === 'exit') break;
      const outcome = await session.nested(() => actions.run(request));
      if (outcome?.action === 'exit') break;
      builder.notice = typeof outcome === 'string' ? { message: outcome, isProblem: false } : outcome ?? null;
    }
  } finally {
    session.close();
  }
  if (builder.selected.length || builder.command) process.stdout.write(builder.parts().join(' ') + '\n');
}
