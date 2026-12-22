/** Preguntas para los tests de mouse y grupos. `mouse_demo.py` hace lo mismo en Python. */
import { createPromptSession } from '../node/index.mjs';

const choices = ['crear', 'copiar', 'importar', 'renombrar', 'pausar', 'borrar'].map(value => ({ value }));
const session = createPromptSession({ toolName: 'mouse-demo', fixedHeader: process.env.FIXED_HEADER === '1' });
const answers = [
  await session.select({ message: 'Acción', choices, groups: [[0, 'Crear'], [3, 'Cambiar']] }),
  await session.multiselect({ message: 'Zonas', choices: ['norte', 'sur', 'este'].map(value => ({ value })) }),
  await session.confirm({ message: '¿Borrar todo?', destructive: true }),
  await session.confirm({ message: '¿Crear otra?' }),
];
session.close();
console.log(JSON.stringify(answers));
