---
name: edit-android-demo-recording
description: Edita grabaciones de demos Android. Recorta esperas, conserva el toque inicial, quita audio o simula el cursor cuando se pide.
metadata:
  version: "1.0.0"
  tags: "android, video, ffmpeg, hyperframes"
---

# Editar grabaciones de demos Android

## Preparar una toma

- Si el usuario va a grabar, anuncia que la pantalla inicial está lista y
  espera su señal antes de ejecutar la primera acción. Si pide una toma por
  caso, avisa al terminar y espera la siguiente señal antes de cambiar de caso.
- Parte de la grabación manual o automatizada más completa disponible. Conserva
  el original y entrega la edición con otro nombre, salvo que el usuario pida
  actualizar una versión. Respeta sus preferencias de audio y formato.

## Editar y verificar

1. Ubica el primer toque y la reacción de la pantalla en el video completo,
   incluidos los primeros fotogramas. Identifica el objetivo, los cambios
   visibles y el resultado del caso antes de decidir los cortes.
2. Recorta esperas, pantallas ajenas y repeticiones. Conserva las interacciones
   y deja tiempo para leer cada texto. Usa [edición local](references/local-editing.md)
   para inspeccionar fotogramas y quitar audio con FFmpeg.
3. Si se pide un cursor, mantenlo visible durante toda la toma y deja que se
   lea cada opción antes de seleccionarla. Consulta [cursor con HyperFrames](references/hyperframes-cursor.md)
   para sincronizarlo con los toques y las transiciones.
4. Reproduce el archivo terminado de principio a fin, a velocidad normal y al
   tamaño de entrega. Comprueba el primer toque, la lectura de las opciones y
   el resultado final. Verifica duración, dimensiones y pistas con `ffprobe`.
   Entrega el archivo y menciona cualquier acción que falte en la grabación.
