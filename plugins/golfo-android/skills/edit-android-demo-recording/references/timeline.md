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
    { "start": 0, "end": 30, "hold_before": 6 },
    { "start": 190, "end": 202, "hold_after": 6 },
    { "start": 202, "end": 280 }
  ],
  "clicks": [
    { "frame": 24, "x": 300, "y": 700, "move_ms": 260 },
    { "frame": 217, "approach_frame": 202, "x": 240, "y": 560, "move_ms": 330 }
  ],
  "cursor": { "seed": 7, "start_x": 520, "start_y": 980 }
}
```

- `start` es inclusivo y `end` exclusivo. Un hueco entre segmentos es un
  corte. Las pausas opcionales `hold_before` y `hold_after` repiten el
  primer o el último fotograma real del segmento.
- `frame` referencia el toque en la fuente. `x` e `y` se miden en píxeles de
  esa fuente. `approach_frame` fija el inicio del movimiento y puede marcar
  cuándo queda abierto un menú. Usa `move_ms` para ajustar su duración y
  `max_idle_ms` para subir el tope de espera de ese clic (ver abajo).
- `cursor` es opcional: `seed` fija el recorrido (7 por defecto) y
  `start_x`/`start_y`, juntos, el punto de reposo inicial. Sin ellos, la
  flecha arranca abajo y a la derecha del primer clic. Activa
  `click_feedback` (booleano) solo si el usuario pide que la flecha pulse
  al hacer clic.
- Para insertar una pausa antes de un clic, corta el segmento al terminar
  un fotograma estable anterior al toque y agrega `hold_after`. El
  compilador desplaza los clics posteriores y rechaza un corte que borra
  un clic o su inicio de aproximación.

- Tiempo quieto antes de moverse: el compilador mide, por clic, cuánto queda
  la flecha quieta antes de empezar a moverse (`idle_before_ms` en la salida;
  se cuenta desde el inicio del video o desde el fin del toque anterior). La
  primera flecha debe verse al menos 300 ms antes de moverse y ninguna espera
  puede pasar de 800 ms: si no, el video parece lento. Con una espera mayor
  falla con el clic y los segundos de la salida entre los que cortar (por
  ejemplo, `clicks[1]: the cursor stays still 1480 ms ... cut the still frames
  between 1.020 s and 2.500 s`): corta esos fotogramas quietos con otro
  segmento y recompila. Si el primer movimiento arranca antes de los 300 ms,
  agrega `hold_before` al primer segmento. Solo si el usuario pide ese tiempo
  para leer, sube el tope de ese clic con `max_idle_ms` (milisegundos).

Ejecuta `python3 scripts/compile_timeline.py timeline.json` usando la
[ruta del compilador](../scripts/compile_timeline.py) de la skill. El JSON
devuelto contiene el filtro para `ffmpeg -filter_complex`, la duración, el
recuento de fotogramas, los clics trasladados al tiempo de salida y el bloque
`cursor` validado. Un error nombra el campo que falta o sobra, o el clic que
un corte borra.

1. Renderiza la base sin cursor con el filtro y `-map '[video]'`. El filtro
   genera solo la pista visual. Si se debe mantener el audio, corta sus
   pistas en los mismos rangos e inserta silencios en las pausas.
2. Para el cursor, agrega `--hyperframes-project <carpeta> --video <base>`:
   escribe el proyecto completo de HyperFrames
   ([cursor con HyperFrames](hyperframes-cursor.md)).
3. Guarda el JSON editable y la fuente sin cursor si se necesitan
   revisiones. Recompila cuando cambie cualquiera de los cortes o
   pausas y verifica que el MP4 resultante conserva la resolución acordada.
