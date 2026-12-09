---
name: edit-android-demo-recording
description: "Edita grabaciones de pantalla de demos Android (MP4 o MOV del emulador o del teléfono): recorta esperas y pantallas de carga sin perder el primer toque, quita el audio, deja leer cada opción, marca con una cinta si la demo usa mocks o el flujo E2E real, la comprime para subirla rápido a GitHub sin pérdida visible y, si se pide, suma un cursor animado con HyperFrames sincronizado con los clics. Usar cuando pidan recortar, acortar, limpiar o preparar un video o screen recording de una app Android para una demo, un PR o GitHub, sacarle el audio o agregarle un puntero o la cinta mock/E2E; también para preparar la toma antes de grabar."
license: MIT
metadata:
  version: "1.4.0"
  author: "Guido Modarelli"
  category: "media"
  tags: "android, video, screen recording, ffmpeg, hyperframes, cursor, mock, e2e"
---

# Editar grabaciones de demos Android

## Preparar una toma

- Si el usuario va a grabar, anuncia que la pantalla inicial está lista y
  espera su señal antes de ejecutar la primera acción. Si pide una toma por
  caso, avisa al terminar y espera la siguiente señal antes de cambiar de caso.
- Parte de la grabación manual o automatizada más completa disponible y
  respeta las preferencias de audio y formato del usuario.

## Carpeta de trabajo

Antes de editar, corre `python3 scripts/demo_workspace.py <video>`. Crea la
carpeta del video en Documentos (`Demos Android/<nombre>/`, en Windows, macOS
y Linux), copia ahí la grabación como `<nombre>-ORIGINAL` y devuelve en JSON
la ruta de cada etapa: `-RECORTE` (paso 2), `-CURSOR` (paso 3), `-FINAL`
(paso 4), la línea de tiempo y el proyecto de HyperFrames. Guarda cada etapa
en esa ruta y nada en carpetas temporales, así el usuario encuentra todas las
versiones juntas y puede rehacer una etapa sin repetir las anteriores. Al
reeditar el mismo video, reutiliza su carpeta; nunca pisa la de otro video
con el mismo nombre.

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
2. Recorta esperas, pantallas ajenas y repeticiones, y quita todas las cargas
   (spinners, skeletons, splash y barras de progreso) para que la demo fluya:
   del toque pasa directo a la pantalla ya cargada. Conserva las interacciones
   y deja tiempo para leer cada texto, pero no dejes el cursor quieto
   antes de moverse más de lo necesario para verlo (el compilador lo exige). Usa [edición local](references/local-editing.md)
   para inspeccionar fotogramas y quitar audio con FFmpeg. El resultado es la
   etapa `-RECORTE`.
3. Si se pide un cursor, genera el proyecto con `compile_timeline.py
   --hyperframes-project` y ajusta solo tiempos, punto de partida y semilla en
   la línea de tiempo. Consulta [cursor con HyperFrames](references/hyperframes-cursor.md).
   El render es la etapa `-CURSOR`.
4. Antes de entregar, pregunta al usuario si la demo usa mocks o el flujo E2E
   real (o si va sin cinta), salvo que ya lo haya dicho. Cierra siempre con
   `scripts/finish_demo.py <entrada> <salida> --ribbon mock|e2e|none`, con
   `-FINAL` como salida, el último
   paso sobre el video terminado: estampa la cinta en la esquina superior
   derecha y comprime para GitHub en una sola codificación, para no perder
   calidad dos veces. Antes reduce el video para que entre en 1760×1000 px:
   una demo vertical de teléfono queda en 450 px de ancho y una horizontal
   conserva hasta 1760 (nunca lo agranda, y `--keep-size` conserva el
   original si el usuario lo pide). Elige el archivo más liviano cuyo peor
   fragmento, del doble del cursor, se sigue leyendo como el original a ese
   tamaño (SSIM; acepta un borde del cursor apenas suave) y entra en `--max-mb`
   (10 por defecto, el límite de GitHub gratis; 100 en planes pagos). Si
   nada entra, informa el motivo y las salidas: acortar la demo o subir
   `--max-mb`.
5. Reproduce el archivo terminado de principio a fin, a velocidad normal y al
   tamaño de entrega. Comprueba el primer toque, la lectura de las opciones y
   el resultado final. Verifica duración, dimensiones y pistas con `ffprobe`.
   Entrega el archivo y menciona cualquier acción que falte en la grabación.

## Componentes

La cinta (`scripts/demo_ribbon.py`, estampada por `finish_demo.py`) y el cursor
(`assets/hyperframes/demo-cursor.html`, montado por `hyperframes_project.py`) son
componentes reutilizables: úsalos tal cual, pasándoles solo sus parámetros, y
no los rediseñes en cada demo. Si una edición necesita otro elemento visual,
súmalo a la skill como componente con sus pruebas antes de usarlo.
