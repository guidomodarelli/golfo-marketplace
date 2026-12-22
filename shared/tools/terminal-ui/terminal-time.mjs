/**
 * Provides a time picker for both terminal readers. Keep terminal_time.py in sync
 * and exercise every change in time-parity.test.mjs.
 * @module terminal-time
 */
import { readFileSync } from 'node:fs';
import { navigationKey, Prompt } from './terminal-controls.mjs';
import { editedText } from './terminal-text.mjs';
import { Feedback, Field, Inline, Legend, Question, Row, Stack, Text, Wrap } from './terminal-ui.mjs';

/** @typedef {{hours?: number, minutes?: number, seconds?: number}} TimeValue */
const units = JSON.parse(readFileSync(new URL('./time-units.json', import.meta.url), 'utf8'));
const order = Object.keys(units);
const digits = unit => String(units[unit].maximum).length;

function rangeMessage(unit) {
  return 'Ingresá ' + units[unit].label + ' de 0 a ' + units[unit].maximum + '.';
}

/** Select fields in clock order regardless of the caller's object insertion order. */
function fields(value) {
  const names = order.filter(unit => value != null && Object.hasOwn(value, unit));
  if (!names.length || names.length !== Object.keys(value).length ||
      order.indexOf(names.at(-1)) - order.indexOf(names[0]) + 1 !== names.length) {
    throw new RangeError('TimePicker necesita unidades consecutivas de hours, minutes y seconds.');
  }
  for (const unit of names) {
    if (!Number.isInteger(value[unit]) || value[unit] < 0 || value[unit] > units[unit].maximum) {
      throw new RangeError(rangeMessage(unit));
    }
  }
  return names;
}

function partError(unit, text) {
  if (text && !/^[0-9]+$/.test(text)) return 'Solo números del 0 al 9.';
  return !text || text.length > digits(unit) || Number(text) > units[unit].maximum ? rangeMessage(unit) : '';
}

/**
 * Parses the same colon-separated value for a flag and a plain prompt.
 * @param {string} text - One or more numeric fields, e.g. "2:15".
 * @param {TimeValue} initial - Units to expect, including fields set to zero.
 * @returns {TimeValue} Values in clock order.
 * @throws {RangeError} If the field count, digits or range are invalid.
 */
export function parseTime(text, initial) {
  const names = fields(initial);
  const parts = typeof text === 'string' ? text.split(':') : [];
  if (parts.length !== names.length) throw new RangeError('Usá el formato ' + timePattern(initial) + '.');
  return Object.fromEntries(names.map((unit, index) => {
    const error = partError(unit, parts[index]);
    if (error) throw new RangeError(error);
    return [unit, Number(parts[index])];
  }));
}

/** Formats the current selection for the equivalent command or the plain prompt. */
export const timeInput = value => fields(value).map((unit, index) =>
  index && value[unit] < 10 ? '0' + value[unit] : value[unit]).join(':');
export const timePattern = value => fields(value).map(unit => units[unit].symbol).join(':');
export const timeLabel = value => fields(value).map(unit => value[unit] + ' ' + units[unit].symbol).join(' ');

/** Owns the pending edit independently of the committed fields. Never reads the keyboard. */
export class TimeSelection {
  /** @param {TimeValue} initial - The fields to present and their starting values. */
  constructor(initial) {
    this.names = fields(initial);
    this.value = Object.fromEntries(this.names.map(unit => [unit, initial[unit]]));
    this.focus = this.names[0];
    this.draft = null;
    this.error = '';
  }

  /**
   * Handles one normalized prompt key or one raw launcher sequence.
   * @param {string} sequence - Named key, escape sequence or printable character.
   * @returns {TimeValue|undefined} A snapshot only when the whole question is confirmed.
   */
  input(sequence) {
    const key = navigationKey(sequence);
    if (this.draft !== null) {
      this.edit(key);
    } else if (key === 'enter') {
      return { ...this.value };
    } else if (key === 'e' || key === 'E') {
      this.draft = '';
    } else if (key === 'left' || key === 'right') {
      const count = this.names.length;
      this.focus = this.names[(this.names.indexOf(this.focus) + (key === 'left' ? -1 : 1) + count) % count];
    } else if (key === 'up' || key === 'down') {
      const count = units[this.focus].maximum + 1;
      this.value[this.focus] = (this.value[this.focus] + (key === 'up' ? 1 : -1) + count) % count;
    }
  }

  edit(key) {
    if (key === 'escape') {
      this.draft = null;
    } else if (key === 'enter') {
      this.error = partError(this.focus, this.draft);
      if (this.error) return;
      this.value[this.focus] = Number(this.draft);
      this.draft = null;
    } else if (['backspace', 'deleteWord', 'clearLine'].includes(key)) {
      this.draft = editedText(this.draft, key);
    } else if ([...key].length === 1 && !/[\x00-\x1f\x7f-\x9f]/.test(key)) {
      // Preserve invalid input and one excess character so a paste like -5 or 123 never commits as 5 or 12.
      if (this.draft.length <= digits(this.focus)) this.draft += /^[ -~]$/.test(key) ? key : '?';
    } else {
      return;
    }
    this.error = this.draft ? partError(this.focus, this.draft) : '';
  }
}

/**
 * Renders a single bracketed unit, keeping the caret inside the active edit.
 * @param {string} unit - Key in time-units.json.
 * @param {number} value - Confirmed number.
 * @param {object} [props] - Per-field focus, draft, painter and layout.
 * @returns {object} Declarative terminal component.
 */
export function TimeField(unit, value, { focused, draft, painter, ...props } = {}) {
  fields({ [unit]: value });
  const tone = focused ? 'strong' : 'plain';
  const number = draft == null ? Text(value, { tone }) : Field(draft, painter, { pointer: false });
  return Inline([Text('[', { tone }), number, Text(units[unit].symbol + ' ]', { tone })], { gap: 1, ...props });
}

/**
 * Draws just the requested units. A narrow row wraps between whole fields.
 * @param {TimeValue} value - For example, { hours: 2, minutes: 15 }.
 * @param {object} [props] - Focused unit, draft, painter and local layout or theme.
 * @returns {object} A row of TimeField components.
 */
export function TimePicker(value, { focus, draft, painter, gap = 1, ...props } = {}) {
  return Row(fields(value).map(unit => TimeField(unit, value[unit], {
    focused: unit === focus, draft: unit === focus ? draft : null, painter,
  })), { gap, ...props });
}

/**
 * Composes the question, fields, validation and only the actions available in this state.
 * @param {string} message - Question shown above the fields.
 * @param {TimeSelection} selection - State held by the session.
 * @param {object} [props] - Optional session painter, additional legend and local layout.
 * @returns {object} A complete time prompt.
 */
export function TimePrompt(message, selection, { painter, extra = [], navigation, ...props } = {}) {
  const { value, focus, draft, error, names } = selection;
  const actions = draft == null
    ? [['↑/↓', units[focus].label], ...(names.length > 1 ? [['←/→', 'unidad']] : []), ['E', 'editar'], ['Enter', 'confirmar']]
    : [['Enter', 'aplicar'], ...(draft ? [['Backspace', 'borrar']] : []), ['Esc', 'cancelar']];
  const legend = Legend([...actions, ...extra], { gap: 3, margin: { top: 1 } });
  return Prompt(Wrap(Question(message, painter)), TimePicker(value, { focus, draft, painter, margin: { top: 1 } }),
    Stack([legend, navigation]), { error: error ? Wrap(Feedback(error, painter)) : null, ...props });
}
