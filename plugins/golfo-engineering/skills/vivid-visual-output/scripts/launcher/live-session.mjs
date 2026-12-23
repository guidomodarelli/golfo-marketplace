/** Un solo lector y una sola superficie para las preguntas y los pasos del lanzador. */
import { setTimeout as wait } from 'node:timers/promises';
import { TimePrompt, TimeSelection, timeLabel } from './terminal-time.mjs';
export { exitAfterOutput, printPage } from './terminal-page.mjs';
import { ENTER_KEYS } from './keyboard.mjs';
import { Confirmation, ConfirmLegend, IconLabel, Options, Prompt } from './terminal-controls.mjs';
import { Answer, Inline, Legend, Question, Step } from './terminal-ui.mjs';

export const ARROW_UP = '\x1b[A';
export const ARROW_DOWN = '\x1b[B';

/** En cada resize se compone el mismo árbol con el ancho nuevo. */
export function createLiveSession({ header, keyboard, ui, columns }) {
  function live(component) {
    const draw = () => ui.render(component, Math.max(4, columns() - 1));
    header.live(draw(), draw);
  }
  const print = component => header.print(ui.text(component, Math.max(4, columns() - 1)) + '\n');

  /** Cada pregunta se libera antes de resolver su valor o propagar un error. */
  function ask({ render, onKey }) {
    return new Promise((resolve, reject) => {
      let done = false;
      function finish(value, summary) {
        if (done) return;
        done = true;
        keyboard.setActivePrompt(null);
        header.live([]);
        print(summary);
        resolve(value);
      }
      function draw(key) {
        try {
          if (key != null) onKey(key, finish);
          if (!done) live(render());
        } catch (error) {
          keyboard.setActivePrompt(null);
          reject(error);
        }
      }
      keyboard.setActivePrompt({ onKey: draw });
      draw();
    });
  }

  function select(question, choices, { initial, answerProps } = {}) {
    if (!choices.length) throw new RangeError('LiveSession.select necesita al menos una opción');
    const items = choices.map(choice => ({ ...choice, label: ui.text(IconLabel(choice.icon, choice.label)) }));
    let cursor = Math.max(0, choices.findIndex(choice => choice.value === initial));
    const legend = Legend([['↑/↓', 'mover'], ['Enter', 'elegir']], { layout: 'row', gap: 3, margin: { top: 1 } });
    return ask({
      render: () => Prompt(Question(question), Options(items, cursor), legend),
      onKey(key, finish) {
        if (key === ARROW_UP || key === ARROW_DOWN) {
          cursor = (cursor + choices.length + (key === ARROW_UP ? -1 : 1)) % choices.length;
        } else if (ENTER_KEYS.includes(key)) {
          const choice = items[cursor];
          finish(choice.value, Answer(question, choice.label, null, answerProps));
        }
      },
    });
  }

  /** El mismo selector declarativo que usa PromptSession, con el teclado del lanzador. */
  function time({ message, initial, answerProps, ...props }) {
    const selection = new TimeSelection(initial);
    return ask({
      render: () => TimePrompt(message, selection, props),
      onKey(key, finish) {
        const value = selection.input(key);
        if (value) finish(value, Answer(message, timeLabel(value), null, answerProps));
      },
    });
  }

  function confirm(question, { answerProps, ...props } = {}) {
    return ask({
      render() {
        const title = Inline([Question(question), Confirmation(true, { tone: 'muted' })], { gap: 1 });
        return Prompt(title, null, ConfirmLegend(true, { layout: 'row', gap: 3, margin: { top: 1 } }), props);
      },
      onKey(key, finish) {
        if (['s', 'n'].includes(key.toLowerCase()) || ENTER_KEYS.includes(key)) {
          const accepted = key.toLowerCase() !== 'n';
          finish(accepted, Answer(question, accepted ? 'sí' : 'no', null, answerProps));
        }
      },
    });
  }

  /** Los ejemplos simulan trabajo. Step recibe el cuadro y el tiempo como datos. */
  async function step(index, total, title, durationMs, { intervalMs, frames }) {
    const started = performance.now();
    let frame = 0;
    const elapsed = () => ((performance.now() - started) / 1000).toFixed(1) + ' s';
    try {
      while (performance.now() - started < durationMs) {
        live(Step(index, total, title, { frame, frames, elapsed: elapsed(), clip: true }));
        frame += 1;
        await wait(Math.min(intervalMs, Math.max(0, durationMs - (performance.now() - started))));
      }
    } finally {
      header.live([]);
    }
    print(Step(index, total, title, { elapsed: elapsed() }));
  }

  return { live, print, ask, select, time, confirm, step };
}
