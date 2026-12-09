# Edición local con FFmpeg

Identifica el archivo exacto. Verifica qué pistas y duración tiene con
`ffprobe`. Si FFmpeg o FFprobe faltan, `scripts/ensure_tools.py` los detecta e
instala con el acuerdo del usuario (ver «Herramientas» en `SKILL.md`).

Para quitar únicamente el audio, copia la pista de video sin recodificar:

```sh
ffmpeg -nostdin -i "<fuente>" -map 0:v:0 -c:v copy -an "<copia-sin-audio>.mov"
```

Si hay otras pistas que el usuario necesita conservar, mapea esas pistas de
forma explícita. Confirma con `ffprobe` que no quedó audio y que las
propiedades de video esperadas se conservaron. Usa `streamhash` para comprobar
el contenido codificado cuando se hizo una copia sin recodificar.

Para recortar, usa una hoja de contacto general para ubicar las pantallas.
Luego agrupa los fotogramas de antes y después de cada corte en hojas con
marcas de tiempo. Abre fotogramas individuales cuando falte detalle. Una
muestra cada varios segundos puede ocultar el toque inicial, un desplegable
o una confirmación.
Corta el centro de las esperas largas y conserva las transiciones a velocidad
normal. Corta también el tiempo en que nada se mueve antes de cada toque: deja solo
lo necesario para ver la pantalla y la flecha y que se note su movimiento
(unos 300 a 800 ms), no 2 o 3 segundos de espera, porque el video parece
lento. Las cargas se quitan enteras: corta desde el último fotograma del
toque, o del estado previo estable, hasta el primero con el contenido ya
cargado, sin dejar spinners, skeletons, splash ni barras de progreso. Deja visible el botón de entrada antes del primer toque, el texto
necesario para entender el caso y el estado final. Si un menú emergente,
desplegable o panel expandido aparece fugazmente, prolonga un fotograma real
del estado abierto y estable, previo a la selección. Conserva la apertura, el
cambio de selección y su resultado tal como aparecen en la captura.

Para una edición con cursor, conserva una [línea de tiempo editable](timeline.md)
con los cortes, las pausas y los clics referidos a la fuente sin cursor. Al
cambiar un corte o una pausa, úsala para regenerar la base y los tiempos de
la composición.

Trabaja en un archivo temporal. En la revisión final a velocidad normal y al
tamaño de entrega, comprueba que se entiendan las opciones y sus resultados
sin pausar. Para una entrega en el tamaño original, comprueba con `ffprobe`
que ancho y alto coincidan con la fuente. Reemplaza una versión anterior
solo después de verificar la nueva.
