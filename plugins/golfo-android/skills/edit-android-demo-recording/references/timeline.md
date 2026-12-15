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
    { "start": 0, "end": 24 },
    { "start": 194, "end": 202 },
    { "start": 202, "end": 280 }
  ],
  "clicks": [
    { "frame": 20, "x": 300, "y": 700, "move_ms": 260 },
    { "frame": 217, "approach_frame": 202, "x": 240, "y": 560, "move_ms": 330 }
  ],
  "cursor": { "seed": 7, "start_x": 520, "start_y": 980 }
}
```

- `start` es inclusivo y `end` exclusivo. Un hueco entre segmentos es un
  corte. Las pausas opcionales `hold_before` y `hold_after` repiten el
  primer o el último fotograma real del segmento.
- `frame` referencia el toque en la fuente. `x` e `y` se miden en píxeles de
  esa fuente. `approach_frame` fija el inicio del movimiento salvo
  en `reading: option`, que lo calcula. Usa `move_ms` para ajustar su duración y
  `max_idle_ms` para subir el tope de espera de ese clic (ver
  [tiempo quieto antes de moverse](#tiempo-quieto-antes-de-moverse)).
- `cursor` es opcional: `seed` fija el recorrido (7 por defecto) y
  `start_x`/`start_y`, juntos, el punto de reposo inicial. Sin ellos, la
  flecha arranca abajo y a la derecha del primer clic. Activa
  `click_feedback` (booleano) solo si el usuario pide que la flecha pulse
  al hacer clic.
- Para insertar una pausa antes de un clic, corta el segmento al terminar
  un fotograma estable anterior al toque y agrega `hold_after`. El
  compilador desplaza los clics posteriores y rechaza un corte que borra
  un clic o su inicio de aproximación.

## Sincronizar cada toque

Anotá en `frame` el primer fotograma con el control presionado, no el último
estable antes de navegar. Usá `--original <grabación completa>` en las dos
compilaciones, para el recorte y para HyperFrames. El compilador informa por
stderr cuánto corrigió cada estimación sin modificar el JSON y conserva al
menos cuatro fotogramas desde la pulsación si hay espacio antes del próximo tramo.

Busca el primer cambio medio absoluto de brillo superior a 5 sobre 255 entre
fotogramas consecutivos en una zona de hasta 240 × 160 px alrededor del punto,
desde 45 fotogramas antes hasta 15 después de la estimación. Entre clics vecinos
la búsqueda se divide en el punto medio de sus estimaciones. Al repetir el punto,
se descarta la vuelta al aspecto previo a la pulsación anterior. Para un radio sutil
probá `"threshold": 0.3` en ese clic. Si falla o detecta una transición anterior,
revisá las coordenadas y aislá el control estable en su propio segmento.
En una opción mueve también el final de la lectura hasta la pulsación.

Pasá el mismo `--original`, `--timeline timeline.json` y `--source <demo-CURSOR.mp4>`
a `verify_demo.py`. Compara la zona de la punta con el recorte en el instante
detectado. Sin los argumentos nuevos se conserva el modo manual sin esta comprobación.

## Tiempo quieto antes de moverse

El compilador mide, por clic, cuánto queda la flecha quieta antes de empezar
a moverse (`idle_before_ms` en la salida). Se cuenta desde el inicio del video
o desde el fin del toque anterior (`PRESS_MS`), y no desde el toque. Los
límites viven en `CURSOR_FIRST_IDLE_MIN_MS` (300 ms) y `CURSOR_IDLE_MAX_MS`
(400 ms) de [`constants.py`](../scripts/constants.py):

- La primera flecha debe verse al menos 300 ms antes de moverse; si no,
  falla y pide agregar `hold_before` al primer segmento.
- Salvo los segmentos de lectura, ninguna espera puede pasar de 400 ms: si no, el video parece lento. Falla
  con el clic y los segundos de la salida entre los que cortar (por ejemplo,
  `clicks[1]: the cursor stays still 1480 ms ... cut the still frames between
  1.020 s and 2.500 s`); corta esos fotogramas quietos con otro segmento y
  recompila.
- Solo si el usuario pide ese tiempo para leer, sube el tope de ese clic con
  `max_idle_ms` (milisegundos).

Sin lectura ni inicio explícito, la flecha se mueve durante `move_ms`
(220 ms por defecto) y reposa 80 ms sobre el objetivo (`DEFAULT_DWELL_MS`).
Deja de 600 a 700 ms hasta el primer clic y hasta 700 ms desde el fin de
la pulsación anterior para los demás. En el ejemplo, el primer clic cae
a los 667 ms y la flecha espera 327 ms. Con `approach_frame` la espera
termina en ese fotograma.

Si el toque sigue inmediatamente a una lectura sin otros toques y omites
`move_ms` y `approach_frame`, la flecha recorre los últimos 700 ms de lectura
(`CURSOR_READING_OVERLAP_MS`) y llega al terminar. La primera flecha conserva
sus 300 ms iniciales. Por ejemplo, en una pantalla de 1600 ms empieza a los
900 ms. La superposición conserva los fotogramas y el instante del clic.
Para acortar el video, recorta las esperas fuera de la lectura. Los menús
siguen el tratamiento de [opciones](#ritmo-de-lectura).

Ejecuta `python3 scripts/compile_timeline.py timeline.json --original <grabación completa>` usando la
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

## Ritmo de lectura

En ambos públicos, separa cada estado estable en su propio segmento desde
que se puede leer, sin incluir cargas ni animaciones. Usa `reading` para
indicar el mínimo correspondiente de `READING_MS` en [constants.py](../scripts/constants.py).
El compilador cuenta el tiempo ya visible y añade solo lo que falta al
último fotograma. Para textos largos aumenta `hold_after` y comprueba a
velocidad normal que se entienda la elección y su resultado.

- `screen` para reconocer una pantalla o leer contenido expandido.
- `option` para un menú abierto. Termina el segmento justo en el fotograma
  del toque (excluido), conserva el toque al inicio del siguiente y omite
  `approach_frame`. Por ejemplo, con `{"start":45,"end":48,"reading":"option"}`
  el clic tiene `frame: 48`. La flecha espera, se mueve y permanece sobre
  la opción durante 450 ms (`OPTION_DWELL_MS`) antes de pulsar.
- `selection` para comprobar el valor elegido o escrito ya visible.
- `result` para entender la confirmación o el error final.

Los segmentos de lectura amplían el límite de inactividad para el clic
siguiente. Un `max_idle_ms` explícito prevalece.
