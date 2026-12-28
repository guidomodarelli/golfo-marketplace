/** El mismo menú de acciones que `menu_demo.py`, para las pruebas en PTY. */
import { createPromptSession } from '../node/index.mjs';

const sections = [
  { title: 'Recursos', actions: [
    { value: 'crear', label: 'Crear recurso', task: 'Crear', icon: '➕' },
    { value: 'editar', label: 'Modificar recurso', task: 'Modificar' },
    { value: 'buscar', label: 'Buscar recursos', task: 'Consultar',
      searches: [{ value: 'por-codigo', label: 'Por código' }, { value: 'por-nombre', label: 'Por nombre' }] },
    { value: 'borrar', label: 'Eliminar recurso', task: 'Eliminar' }] },
  { title: 'Accesos', actions: [
    { value: 'dar', label: 'Dar acceso a México', task: 'Crear' },
    { value: 'quitar', label: 'Quitar acceso', task: 'Eliminar' },
    { value: 'ver', label: 'Ver documentación del recurso', task: 'Consultar' }] },
];
const session = createPromptSession({ toolName: 'menu-demo', fixedHeader: true });
const steps = [() => session.menu({ message: '¿Qué querés hacer?', sections }), () => session.text({ message: 'Nombre' })];
const result = await session.capture(answers => steps[answers.length]?.());
session.close();
console.log('RESULTADO ' + JSON.stringify(result).replace(',', ', '));
