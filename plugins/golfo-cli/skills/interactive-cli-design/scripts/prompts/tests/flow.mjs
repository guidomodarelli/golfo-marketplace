import { createPromptSession } from '../node/index.mjs';

const [, , url, operation, input] = process.argv;
const validate = value => /^\d{3}$/.test(value) ? undefined : 'Faltan tres dígitos';
const details = { plan: '🛡️ Destino\n' + 'Dato largo 🗑️ '.repeat(100) + '\nÚltimo dato' };
const session = createPromptSession({ toolName: 'demo' });

function step(answers) {
  if (!answers.length) return session.select({ message: 'Sección', choices: [
    { value: 'alta', label: 'Crear', icon: '🛡️', description: process.env.LONG_OPTION ? 'dato '.repeat(200) : '' }, { value: 'baja', label: 'Borrar', icon: '🗑️' },
  ], defaultValue: 'alta' });
  if (answers.length === 1) return session.text({ message: 'Código', placeholder: '000', validate, local: true });
  if (answers.length === 2) return session.select({ message: 'Revisar', choices: [
    { value: 'plan', label: 'Ver plan' }, { value: 'run', label: 'Ejecutar' },
  ], details, transient: true });
  if (answers.length === 3) return session.confirm({ message: '¿Aplicar?', destructive: answers[0] === 'baja', transient: true });
}

const [action, code, , accepted] = operation ? [operation, input, null, true] : await session.capture(step);
session.close();
if (!accepted) process.exit(0);
if (validate(code) || (operation && !process.argv.includes('--yes'))) process.exit(2);
const method = action === 'alta' ? 'POST' : 'DELETE';
const response = await fetch(url, { method, body: JSON.stringify({ code }),
  headers: { Authorization: 'Bearer ficticio', 'Content-Type': 'application/json' } });
if (response.ok) console.log(response.status);
else {
  console.error(method, '/demo', response.status, response.headers.get('x-request-id'));
  process.exitCode = 1;
}
