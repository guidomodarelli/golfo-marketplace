# Rutas y migración

Usa las rutas devueltas por el comando, incluso cuando el nombre del caso
recibe un sufijo numérico por coincidir con otra grabación.

- Conserva intacto `stages.ORIGINAL`. Escribe los pasos 2 y 3 en
  `stages.RECORTE` y `stages.CURSOR`. Guarda la línea de tiempo en `timeline`
  y la salida de `compile_timeline.py` en `compiled` (compilado.json).
- Prepara `hyperframes_project` para el cursor y `title_project` para la placa.
  El argumento `--project` de `ensure_tools.py` recibe estas rutas completas.
- Pasa `stages.FINAL` como salida. El nombre definitivo incluye el commit
  cuando está disponible. La copia en `finals` se llama `<caso>.mp4`.
  Al repetir el caso se actualiza esa copia y se archiva el final local previo.

Para reorganizar una carpeta plana en su ubicación actual ejecuta
`python3 scripts/demo_workspace.py --migrate <ruta al ORIGINAL>`.
Usa el mismo proyecto si corresponde. Solo se mueven las etapas y proyectos
conocidos. Si hay un conflicto, conserva ambas versiones y resuélvelo antes
de repetir el comando. Vuelve a usar las rutas del JSON después de migrar.
