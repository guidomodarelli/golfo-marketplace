/** Señales de sesión de agente, como en `vivid-visual-output` («Modo agente»): [variable, valor esperado o null]. */
export const AGENT_ENVIRONMENT_SIGNALS = Object.freeze([
  ['AI_AGENT', null],
  ['CLAUDECODE', '1'],
  ['CODEX_SESSION_ID', null],
  ['CODEX_THREAD_ID', null],
  ['HERMES_AGENT', 'true'],
]);

/**
 * Variable que fuerza o apaga el modo agente de una herramienta: `release-status` → `RELEASE_STATUS_AGENT`.
 * @param {string} toolName
 * @returns {string}
 */
export function agentOverrideVariable(toolName) {
  return `${String(toolName).toUpperCase().replace(/[^A-Z0-9]+/g, '_')}_AGENT`;
}

const isTruthyFlag = (value) => value === '1' || value === 'true';
export const isFalsyFlag = (value) => value === '0' || value === 'false';

/**
 * Si corre bajo un agente (Claude Code, Codex, Hermes), aunque haya pseudoconsola. `<TOOL>_AGENT` manda.
 * @param {string} toolName
 * @param {NodeJS.ProcessEnv} [env]
 * @returns {boolean}
 */
export function isAgentSession(toolName, env = process.env) {
  const override = (env[agentOverrideVariable(toolName)] ?? '').trim().toLowerCase();
  if (isFalsyFlag(override)) return false;
  if (isTruthyFlag(override)) return true;
  return AGENT_ENVIRONMENT_SIGNALS.some(([name, expected]) => {
    const value = (env[name] ?? '').trim().toLowerCase();
    return value !== '' && (expected === null || value === expected);
  });
}

/**
 * Si `CI` está definida y no vale `0` ni `false` (sin importar mayúsculas).
 * @param {NodeJS.ProcessEnv} env
 * @returns {boolean}
 */
export function isContinuousIntegration(env) {
  const value = (env.CI ?? '').trim().toLowerCase();
  return value !== '' && !isFalsyFlag(value);
}
