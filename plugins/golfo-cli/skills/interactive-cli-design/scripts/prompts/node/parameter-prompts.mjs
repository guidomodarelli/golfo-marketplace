/**
 * El control que corresponde a cada tipo de parámetro. Lo usan la corrida y el armador de comandos.
 * Todo cambio va también en `cli_prompts/parameter_prompts.py`.
 *
 * @module parameter-prompts
 */
import { existsSync } from 'node:fs';
import { readValue, valueProblem, writeValue } from './definition.mjs';

const resolved = (value, values) => typeof value === 'function' ? value(values) : value;

/** Pregunta un dato con el control de su tipo y la misma validación que el flag. `current` es el valor a editar. */
export async function askWithControl(session, item, values, { destructive = false, current } = {}) {
  const flag = '--' + item.flag;
  const message = resolved(item.question, values) ?? item.description;
  const { placeholder } = item;
  const validate = typed => readValue(item, typed, values).problem;
  const choices = item.options?.map(option => ({ label: option.value, ...option }));
  if (item.kind === 'choice') {
    const isCustom = item.open && current !== undefined && !choices.some(option => option.value === current);
    return session.select({ message, choices, flag, defaultValue: current,
      ...(item.open ? { other: { placeholder, validate } } : {}), ...(isCustom ? { initialText: current } : {}) });
  }
  if (item.kind === 'many') return session.multiselect({ message, choices, minimum: item.minimum ?? 0, defaultValue: current, flag });
  if (item.kind === 'time') return session.time({ message, initial: current ?? item.initial, flag });
  if (item.kind === 'secret') return session.secret({ message, validate: typed => valueProblem(item, typed, values), flag });
  if (item.kind === 'toggle') return session.confirm({ message, destructive, flag });
  const typed = await session.text({ message, placeholder, validate, flag, initialValue: current === undefined ? '' : writeValue(item, current) });
  return typed === undefined ? undefined : readValue(item, typed, values).value;
}

/** Pregunta un dato de la corrida. Respeta el control propio de la definición, si lo hay. */
export async function askParameter(session, item, values, options) {
  return item.ask ? item.ask(session, values) : askWithControl(session, item, values, options);
}

/** Edita un flag en el armador. De un secreto se pide la ruta, porque su valor no va en un comando. */
export function editParameter(session, item, values, current) {
  if (item.kind !== 'secret') return askWithControl(session, item, values, { current });
  return session.text({ message: item.description + ' · ruta del archivo', flag: '--' + item.flag, initialValue: current ?? '',
    validate: typed => existsSync(typed) ? undefined : 'No encuentro ese archivo. Acá va la ruta, no el secreto.' });
}
