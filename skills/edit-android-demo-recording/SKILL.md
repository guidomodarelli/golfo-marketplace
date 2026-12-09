---
name: edit-android-demo-recording
description: "Edita grabaciones de pantalla de demos Android (MP4 o MOV del emulador o del teléfono): recorta esperas sin perder el primer toque, quita el audio, deja leer cada opción y, si se pide, suma un cursor animado con HyperFrames sincronizado con los clics. Usar cuando pidan recortar, acortar, limpiar o preparar un video o screen recording de una app Android para una demo, un PR o GitHub, sacarle el audio o agregarle un puntero; también para preparar la toma antes de grabar."
license: MIT
metadata:
  version: "1.1.0"
  author: "Guido Modarelli"
  category: "media"
  tags: "android, video, screen recording, ffmpeg, hyperframes, cursor"
---

# Editar grabaciones de demos Android

## Preparar una toma

- Si el usuario va a grabar, anuncia que la pantalla inicial está lista y
  espera su señal antes de ejecutar la primera acción. Si pide una toma por
  caso, avisa al terminar y espera la siguiente señal antes de cambiar de caso.
- Parte de la grabación manual o automatizada más completa disponible. Conserva
  el original y entrega la edición con otro nombre, salvo que el usuario pida
  actualizar una versión. Respeta sus preferencias de audio y formato.

## Herramientas

Antes de editar, corre `python3 scripts/ensure_tools.py` (con
`--project <carpeta>` si se pide cursor). Solo detecta: lista lo que falta y el
comando exacto que lo instalaría. Si falta algo, pregunta al usuario una sola
vez si lo instalas, nombrando cada herramienta y si usa `sudo` (FFmpeg y unzip
van por el gestor del sistema; HyperFrames y GSAP, en su última versión, y el
Chrome de HyperFrames quedan en el proyecto y en `~/.cache/hyperframes`). Con
su sí, repite el comando con `--install`; sin él, no instales y explica qué
parte de la edición queda sin hacer.

## Editar y verificar

1. Ubica el primer toque y la reacción de la pantalla en el video completo,
   incluidos los primeros fotogramas. Identifica el objetivo, los cambios
   visibles y el resultado del caso antes de decidir los cortes.
2. Recorta esperas, pantallas ajenas y repeticiones. Conserva las interacciones
   y deja tiempo para leer cada texto. Usa [edición local](references/local-editing.md)
   para inspeccionar fotogramas y quitar audio con FFmpeg.
3. Si se pide un cursor, genera el proyecto con `compile_timeline.py
   --hyperframes-project` y ajusta solo tiempos, punto de partida y semilla en
   la línea de tiempo. Consulta [cursor con HyperFrames](references/hyperframes-cursor.md).
4. Reproduce el archivo terminado de principio a fin, a velocidad normal y al
   tamaño de entrega. Comprueba el primer toque, la lectura de las opciones y
   el resultado final. Verifica duración, dimensiones y pistas con `ffprobe`.
   Entrega el archivo y menciona cualquier acción que falte en la grabación.
