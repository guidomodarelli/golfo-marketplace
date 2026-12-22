/**
 * Estado y vista del armador de comandos de la ayuda. No lee el teclado, no toca archivos y nunca ejecuta el comando.
 * Todo cambio va también en `cli_prompts/command_builder.py`, con su caso en `tests/builder-parity.test.mjs`.
 *
 * @module command-builder
 */
import { commandParts, crossProblems, excludedBy, missingParameters, parseCommandLine, splitCommand, withDefaults } from './command-line.mjs';
import { applies, scopeOf, writeValue } from './definition.mjs';
import { parameterNote, shownFlag } from './definition-help.mjs';
import { filterChoices } from './filtering.mjs';
import { choicesShowIcons, displayLabel, shownCharacters } from './matching.mjs';
import { selectionPage } from './terminal-controls.mjs';
import { Command, Counter, CountLabel, Detail, EmptyState, Feedback, Legend, Notice, Option, Paragraph, Question, Search, Stack, Text, Wrap } from './terminal-ui.mjs';
import { editingLabels } from './terminal-keyboard.mjs';
import { editedText } from './text.mjs';

const COMMAND_ROW = Object.freeze({ key: '', kind: 'command', flag: 'subcomando', description: 'Qué acción armar.' });
const MAXIMUM_UNDO = 100;

const listed = values => values.length < 2 ? values.join('') : values.slice(0, -1).join(', ') + ' o ' + values.at(-1);

function searchable(item) {
  const label = item === COMMAND_ROW ? item.flag : '--' + shownFlag(item);
  return { value: label, description: item.description, icon: item.icon };
}

export class CommandBuilder {
  /**
   * @param {object} definition Resultado de `defineCli`.
   * @param {{ command?: string|null, shell?: string }} [options]
   */
  constructor(definition, { command = null, shell = process.platform === 'win32' ? 'windows' : 'posix' } = {}) {
    this.definition = definition;
    this.shell = shell;
    this.command = command;
    this.values = {};
    this.past = [];
    this.query = '';
    this.isSearching = false;
    this.cursor = 0;
    this.pageSize = 1;
    this.notice = null;
  }

  get scope() {
    return scopeOf(this.definition, this.command);
  }

  /** Lo elegido más los valores por defecto, que también deciden qué flags corresponden. */
  get effective() {
    return withDefaults(this.scope, this.values);
  }

  get selected() {
    return this.scope.params.filter(item => this.values[item.key] !== undefined).map(item => item.key);
  }

  /** Hay algo para copiar o guardar: un flag elegido o un subcomando, aunque no lleve flags. */
  get isStarted() {
    return this.selected.length > 0 || Boolean(this.command);
  }

  /** Las confirmaciones no cuentan: en una terminal, el CLI las pregunta. */
  get missing() {
    const needsCommand = this.definition.commands.length && !this.command ? [COMMAND_ROW] : [];
    return [...needsCommand, ...missingParameters(this.scope, this.effective).filter(item => !item.confirms)];
  }

  get problem() {
    return crossProblems(this.scope, this.values, this.selected)[0]?.message ?? '';
  }

  /** Partes del comando, ya citadas para el shell. */
  parts(shell = this.shell, { values = this.effective, only = this.selected } = {}) {
    return commandParts(this.definition, values, { command: this.command, shell, only });
  }

  /** El mismo comando como ensayo, o `null` si el CLI no declara `--dry-run` o ya está puesto. */
  dryRunParts() {
    const item = this.scope.params.find(candidate => candidate.kind === 'toggle' && candidate.flag === 'dry-run');
    if (!item || this.values[item.key]) return null;
    const excluded = new Set(this.scope.conflicts.filter(group => group.includes(item.key)).flat());
    const values = Object.fromEntries(Object.entries(this.values).filter(([key]) => !excluded.has(key)));
    values[item.key] = true;
    return this.parts(this.shell, { values: withDefaults(this.scope, values), only: Object.keys(values) });
  }

  /** Motivo por el que un flag no se puede sumar ahora. */
  blockReason(item) {
    if (item === COMMAND_ROW) return '';
    const { scope, effective } = this;
    const flagOf = key => '--' + scope.params.find(candidate => candidate.key === key).flag;
    const unmet = Object.entries(item.when ?? {}).find(([key, expected]) => !applies({ when: { [key]: expected } }, effective));
    if (unmet) return 'solo con ' + flagOf(unmet[0]) + ' ' + listed([].concat(unmet[1]).map(String));
    const other = excludedBy(scope, item, effective);
    return other === undefined ? '' : 'no va con ' + flagOf(other);
  }

  /** Todas las filas, sin filtrar. */
  get items() {
    return [...(this.definition.commands.length ? [COMMAND_ROW] : []), ...this.scope.params];
  }

  /** La búsqueda sobre el flag y su descripción, con la misma relevancia y las mismas sugerencias que un select. */
  found() {
    return filterChoices(this.items.map(searchable), this.query);
  }

  get rows() {
    const { items } = this;
    return this.found().indexes.map(index => items[index]);
  }

  get focused() {
    return this.rows[this.cursor];
  }

  remember() {
    this.past.push({ command: this.command, values: this.values });
    if (this.past.length > MAXIMUM_UNDO) this.past.shift();
  }

  undo() {
    const previous = this.past.pop();
    if (!previous) return;
    Object.assign(this, previous);
    this.cursor = Math.min(this.cursor, Math.max(0, this.rows.length - 1));
  }

  /** Cambia un valor y quita los que dejan de corresponder. `undefined` lo saca. */
  setValue(key, value) {
    this.remember();
    const values = { ...this.values };
    if (value === undefined) delete values[key];
    else values[key] = value;
    for (let stale; (stale = this.scope.params.find(item => values[item.key] !== undefined && !applies(item, withDefaults(this.scope, values))));) {
      delete values[stale.key];
    }
    this.values = values;
  }

  setCommand(name) {
    this.remember();
    this.command = name;
    const keys = this.scope.params.map(item => item.key);
    this.values = Object.fromEntries(Object.entries(this.values).filter(([key]) => keys.includes(key)));
  }

  /** Lee un comando existente para seguir editándolo. Devuelve los problemas, sin perder lo que sí se entendió. */
  load(line, shell = this.shell) {
    const words = splitCommand(line, shell).filter(word => word !== '--help' && word !== '-h');
    const program = splitCommand(this.definition.command, 'posix');
    const names = this.definition.commands.map(entry => entry.name);
    const isProgram = program.every((word, index) => words[index] === word);
    const start = words.findIndex(word => word.startsWith('-') || names.includes(word));
    const parsed = parseCommandLine(this.definition, words.slice(isProgram ? program.length : start < 0 ? 1 : start));
    this.remember();
    this.command = parsed.command;
    this.values = parsed.values;
    this.cursor = 0;
    return parsed.problems;
  }

  toggle(item) {
    const reason = this.blockReason(item);
    const isSelected = this.values[item.key] !== undefined;
    if (item === COMMAND_ROW) return { action: 'edit', item };
    if (isSelected) this.setValue(item.key, undefined);
    else if (reason) this.notice = { message: '--' + shownFlag(item) + ' ' + reason + '.', isProblem: true };
    else if (item.kind === 'toggle') this.setValue(item.key, item.default !== true);
    // El valor sensible se completa al usar el comando: acá solo queda su lugar.
    else if (item.sensitive) this.setValue(item.key, '');
    else return { action: 'edit', item };
    return undefined;
  }

  /** @returns {{ action: 'edit'|'copy'|'menu'|'exit', item?: object }|undefined} Lo que tiene que resolver la sesión. */
  handleKey(key) {
    const { rows } = this;
    const last = Math.max(0, rows.length - 1);
    const moves = { up: this.cursor > 0 ? this.cursor - 1 : last, down: this.cursor < last ? this.cursor + 1 : 0, home: 0, end: last,
      pageUp: Math.max(0, this.cursor - this.pageSize), pageDown: Math.min(last, this.cursor + this.pageSize) };
    this.notice = null;
    if (Object.hasOwn(moves, key.name)) {
      this.cursor = moves[key.name];
      return undefined;
    }
    if (this.isSearching) {
      if (key.name === 'enter') this.isSearching = false;
      else if (key.name === 'escape') this.leaveSearch();
      else {
        this.query = key.text ? this.query + key.text : editedText(this.query, key.name);
        this.cursor = 0;
      }
      return undefined;
    }
    const item = this.focused;
    const letter = key.text.toLowerCase();
    if (key.name === 'escape') return this.query ? this.leaveSearch() : { action: 'exit' };
    if (letter === '/') this.isSearching = true;
    else if (letter === 'u') this.undo();
    else if (letter === 'c' && this.isStarted) return { action: 'copy' };
    else if (letter === 'm') return { action: 'menu' };
    else if (key.name === 'space' && item) return this.toggle(item);
    else if (key.name === 'enter' && item) {
      return this.canEdit(item) ? { action: 'edit', item } : this.toggle(item);
    }
    return undefined;
  }

  /** Al limpiar la búsqueda, el foco queda en el mismo flag. */
  leaveSearch() {
    const { focused } = this;
    this.query = '';
    this.isSearching = false;
    this.cursor = Math.max(0, this.rows.indexOf(focused));
  }

  canEdit(item) {
    return item === COMMAND_ROW || item.kind !== 'toggle' && !item.sensitive && !this.blockReason(item);
  }

  describe(item) {
    if (item === COMMAND_ROW) return this.command ?? 'obligatorio · ' + listed(this.definition.commands.map(entry => entry.name));
    const value = this.values[item.key];
    if (value !== undefined && item.kind !== 'toggle') return item.sensitive ? 'se completa al usarlo' : writeValue(item, value);
    const reason = this.blockReason(item);
    if (reason) return reason;
    return (this.missing.includes(item) ? 'obligatorio · ' : '') + item.description;
  }

  legend(shortcuts) {
    if (this.isSearching) return Legend([['↑/↓', 'mover'], ['Enter', 'listo'], ['Backspace', 'borrar'],
      [editingLabels(process.platform).deleteWord, 'borrar palabra'], ['Esc', 'limpiar']], { gap: 3 });
    const item = this.focused;
    const isSelected = item && this.values[item.key] !== undefined;
    return Legend([
      ...(item && item !== COMMAND_ROW ? [['Espacio', isSelected ? 'quitar' : 'sumar']] : []), ...(item && this.canEdit(item) ? [['Enter', 'editar']] : []),
      ['/', 'buscar'], ...(this.isStarted ? [['C', 'copiar']] : []), ['M', 'más'], ...(this.past.length ? [['U', 'deshacer']] : []),
      ['Esc', this.query ? 'limpiar' : 'salir'], ...shortcuts,
    ], { gap: 3 });
  }

  /** Compone la página. En una ventana baja omite primero la explicación y después el comando. */
  view({ ui, columns, rows, painter = null, shortcuts = [] }) {
    const { rows: items, missing } = this;
    const found = this.found();
    const choices = items.map(searchable);
    const labels = choices.map(option => displayLabel(option, choicesShowIcons(choices, true)));
    const labelWidth = labels.reduce((width, label) => Math.max(width, ui.measure(label)), 0);
    const options = items.map((item, index) => Option(labels[index], { focused: index === this.cursor, painter, labelWidth,
      matched: shownCharacters(labels[index], choices[index], found.characters.get(found.indexes[index])),
      checked: item === COMMAND_ROW ? this.command !== null : this.values[item.key] !== undefined, description: this.describe(item) }));
    const pending = missing.length ? Text('falta' + (missing.length > 1 ? 'n ' : ' ') + missing.length, { tone: 'accent' }) : null;
    const heading = Stack([
      Detail([Question('Armá tu comando', painter), CountLabel(this.selected.length, 'flag', 'flags', { tone: 'muted' }), pending]),
      this.isSearching || this.query ? Search(this.query, { placeholder: 'nombre o descripción', count: Counter(found.matches, this.scope.params.length + (this.definition.commands.length ? 1 : 0)) }) : null,
    ]);
    const { focused, problem } = this;
    const note = focused && focused !== COMMAND_ROW ? Paragraph(parameterNote(this.scope, focused), { tone: 'muted', margin: { top: 1, left: 2 } }) : null;
    const command = Wrap(Command(this.parts(), { multiline: this.shell === 'posix' }), { margin: { top: 1, left: 2 } });
    const shownProblem = this.notice?.isProblem ? this.notice.message : problem;
    const status = shownProblem ? Feedback(shownProblem, painter, { margin: { left: 2 } })
      : this.notice ? Notice(this.notice.message, { mark: '✔', margin: { left: 2 } })
      : missing.length ? Notice('Falta ' + missing.map(item => item === COMMAND_ROW ? 'el subcomando' : '--' + item.flag).join(', '), { mark: '▲', margin: { left: 2 } }) : null;
    let page;
    for (const extra of [[note, command, status], [command, status], [status]]) {
      page = selectionPage(ui, columns, rows, { heading, items: options, cursor: this.cursor, indent: 2, groups: found.groups, navigation: Stack(extra),
        legend: Stack([this.legend(shortcuts)], { margin: { top: 1 } }),
        empty: EmptyState('Ningún flag coincide.', { margin: { left: 2 } }) });
      if (page.fits) break;
    }
    this.pageSize = page.size;
    return page.content;
  }
}

export { COMMAND_ROW };
