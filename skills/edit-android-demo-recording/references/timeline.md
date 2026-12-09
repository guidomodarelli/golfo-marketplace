# Línea de tiempo de edición

Mantén un JSON junto a la fuente sin cursor. Usa fotogramas numerados desde
cero después de normalizar la fuente a la frecuencia `fps`. Obtén
`source_frames` de esa misma fuente normalizada. Conserva ancho y alto de
origen cuando la entrega sea para GitHub en tamaño original.

```json
{
  "fps": 30,
  "source_frames": 300,
  "segments": [
    { "start": 0, "end": 42, "hold_before": 6 },
    { "start": 120, "end": 202, "hold_after": 9 },
    { "start": 202, "end": 280 }
  ],
  "clicks": [
    { "frame": 24, "x": 300, "y": 700, "move_ms": 260 },
    { "frame": 217, "approach_frame": 202, "x": 240, "y": 560, "move_ms": 330 }
  ]
}
```

- `start` es inclusivo y `end` exclusivo. Un hueco entre segmentos es un
  corte. Las pausas opcionales `hold_before` y `hold_after` repiten el
  primer o el último fotograma real del segmento.
- `frame` referencia el toque en la fuente. `x` e `y` se miden en píxeles de
  esa fuente. `approach_frame` puede señalar cuándo queda abierto un menú.
  Usa `move_ms` para fijar la duración del movimiento si importa.
- Para insertar una pausa antes de un clic, corta el segmento al terminar
  un fotograma estable anterior al toque y agrega `hold_after`. El
  compilador desplaza los clics posteriores y rechaza un corte que borra
  un clic o su inicio de aproximación.

Ejecuta `python3 scripts/compile_timeline.py timeline.json` usando la
[ruta del compilador](../scripts/compile_timeline.py) de la skill. El JSON
devuelto contiene el filtro para `ffmpeg -filter_complex`, la duración, el
recuento de fotogramas y los clics trasladados al tiempo de salida.

1. Renderiza la base sin cursor con el filtro y `-map '[video]'`. El filtro
   genera solo la pista visual. Si se debe mantener el audio, corta sus
   pistas en los mismos rangos e inserta silencios en las pausas.
2. Conecta los clics compilados a la composición. Si usas una plantilla
   local, `--hyperframes-template cursor.html.template` emite HTML con
   `__TIMELINE_DURATION__` reemplazado por la duración en segundos y
   `__TIMELINE_CLICKS__` por la lista de clics. Usa `at` para el clic y
   `approach_at` para el inicio de movimiento cuando esté definido.
3. Guarda el JSON editable, la fuente sin cursor y la plantilla si se
   necesitan revisiones. Recompila cuando cambie cualquiera de los cortes o
   pausas y verifica que el MP4 resultante conserva la resolución acordada.
