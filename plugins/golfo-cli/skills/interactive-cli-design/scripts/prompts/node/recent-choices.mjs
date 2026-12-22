/**
 * Lo que se eligió antes en cada pregunta, para desempatar la búsqueda. Va en el archivo de preferencias del CLI y guarda
 * solo huellas: ni la pregunta ni la opción se pueden leer ahí. Todo cambio va también en `cli_prompts/recent_choices.py`.
 *
 * @module recent-choices
 */
import { createHash } from 'node:crypto';
import { readPreferences, savePreferences } from './pinned-header.mjs';

const PREFERENCE = 'recentChoices';
const MAXIMUM_QUESTIONS = 50;
const MAXIMUM_CHOICES = 10;
const FINGERPRINT_LENGTH = 16;

const fingerprint = (...parts) => createHash('sha256').update(parts.join('\0'), 'utf8').digest('hex').slice(0, FINGERPRINT_LENGTH);

/**
 * @param {string|null} configFile Archivo de preferencias, o `null` para no recordar nada.
 * @param {{ readOnly?: boolean }} [options]
 */
export function createRecentChoices(configFile, { readOnly = false } = {}) {
  /** Las preguntas guardadas. Una forma desconocida cuenta como vacía: el archivo se puede editar a mano. */
  function savedQuestions() {
    const saved = readPreferences(configFile)[PREFERENCE];
    if (!saved || typeof saved !== 'object' || Array.isArray(saved)) return new Map();
    return new Map(Object.entries(saved).filter(([, choices]) => Array.isArray(choices))
      .map(([question, choices]) => [question, choices.filter(choice => typeof choice === 'string')]));
  }

  return {
    /** Los valores ya elegidos en esta pregunta, del más nuevo al más viejo. */
    of(question, values) {
      const remembered = savedQuestions().get(fingerprint(question)) ?? [];
      const byFingerprint = new Map(values.map(value => [fingerprint(question, value), value]));
      return remembered.filter(choice => byFingerprint.has(choice)).map(choice => byFingerprint.get(choice));
    },

    /** Suma lo elegido adelante de lo anterior. Puede lanzar el error del sistema si el archivo no se puede escribir. */
    remember(question, values) {
      if (!configFile || readOnly || !values.length) return;
      const saved = savedQuestions();
      const key = fingerprint(question);
      const chosen = values.map(value => fingerprint(question, value));
      const previous = saved.get(key) ?? [];
      saved.delete(key);
      const updated = [...chosen, ...previous.filter(choice => !chosen.includes(choice))].slice(0, MAXIMUM_CHOICES);
      if (updated.join() === previous.join()) return;
      const questions = [[key, updated], ...[...saved].slice(0, MAXIMUM_QUESTIONS - 1)];
      savePreferences(configFile, { [PREFERENCE]: Object.fromEntries(questions) });
    },

    /** Deja de escribir después de un error, para avisar una sola vez. */
    stop() {
      readOnly = true;
    },
  };
}
