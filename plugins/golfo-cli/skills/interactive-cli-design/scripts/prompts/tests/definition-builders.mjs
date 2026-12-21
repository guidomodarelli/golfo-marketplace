/** Arma las definiciones de definition-cases.json, compartidas por las suites de paridad. */
import * as kit from '../node/definition.mjs';

const validators = { firstService: (value, values) => value === values.services?.[0] ? undefined : 'Escribí el primer servicio.',
  atLeastMinimum: (value, values) => value < values.minimum ? 'Es menor que el mínimo.' : undefined };

function buildParameters(params = {}) {
  return Object.fromEntries(Object.entries(params).map(([key, [kind, ...rest]]) => {
    const props = { ...rest.at(-1) };
    if (props.validate) props.validate = validators[props.validate];
    return [key, kit[kind](...rest.slice(0, -1), props)];
  }));
}

export const build = source => kit.defineCli({ ...source, params: buildParameters(source.params),
  commands: Object.fromEntries(Object.entries(source.commands ?? {}).map(([name, entry]) => [name, { ...entry, params: buildParameters(entry.params) }])) });
