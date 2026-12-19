# Componentes de terminal

Al crear o modificar cualquier control de terminal, usá siempre la API declarativa de la biblioteca.

- Identificá el componente responsable. Si cambia lo que hace o cómo se ve en todos sus usos, modificá ese componente. Si la diferencia depende de la vista, pasala como propiedad de esa instancia, incluidos los márgenes.
- Si el cambio añade otra responsabilidad o exige variantes que complican la API, extraé un componente pequeño y componelo con los existentes. Por ejemplo, `Shortcut` usa `KeyGroup` para separar alternativas y `Key` para cada tecla. El tema del renderizador inyecta su apariencia mediante `key` (por ejemplo, `keycap` en RGB).
- La vista declara componentes y datos. Dejá los estilos y el dibujo en los componentes y su renderizador. Evitá reconstruir un control con cadenas, escapes ANSI o retoques de la salida.
- Probá el resultado en el componente y en una vista que lo use. Verificá que las demás instancias mantengan su presentación y que Python y Node generen la misma salida.
