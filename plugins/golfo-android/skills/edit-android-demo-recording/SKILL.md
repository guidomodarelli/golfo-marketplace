---
name: edit-android-demo-recording
description: "Edita grabaciones de pantalla de demos Android (MP4 o MOV del emulador o del teléfono): recorta esperas y pantallas de carga sin perder el primer toque, quita el audio, deja leer cada opción, marca con una cinta si la demo usa mocks o el flujo E2E real, la comprime para subirla rápido a GitHub sin pérdida visible y, si se pide, suma un cursor animado con HyperFrames sincronizado con los clics; si el agente maneja el dispositivo con ADB, graba él mismo la toma. Usar cuando pidan grabar, recortar, acortar, limpiar o preparar un video o screen recording de una app Android para una demo, un PR o GitHub, sacarle el audio o agregarle un puntero o la cinta mock/E2E; también para preparar y grabar la toma."
license: MIT
metadata:
  version: "1.5.0"
  author: "Guido Modarelli"
  category: "media"
  tags: "android, adb, video, screen recording, ffmpeg, hyperframes, cursor, mock, e2e"
---

# Editar grabaciones de demos Android

## Grabar una toma

- Si manejas el dispositivo con ADB, graba tú la toma sin esperar a que el
  usuario la inicie: deja la pantalla inicial lista, corre
  `python3 scripts/record_demo.py start --name <demo>` (con `--serial` si hay
  más de un dispositivo) justo antes de la primera acción y, cuando el
  resultado del caso quedó en pantalla un par de segundos,
  `python3 scripts/record_demo.py stop`. `stop` deja la toma como
  `<demo>-ORIGINAL` en la carpeta de la demo y devuelve el mismo JSON que
  `demo_workspace.py`, así que sigues editando desde ahí. Con una toma por
  caso, repite start y stop en cada caso con su propio `--name`. Si devuelve
  `"hit_time_limit": true`, el `screenrecord` del dispositivo cortó a los
  180 s: graba el resto en otra toma. Si `start` avisa que hay una toma
  pendiente, recupérala con `stop` (o, si no sirve, bórrala con `discard`)
  antes de grabar otra.
- Espera la señal del usuario solo si él graba o maneja el dispositivo a mano:
  anuncia que la pantalla inicial está lista y no ejecutes la primera acción
  hasta que avise.
- Parte de la grabación manual o automatizada más completa disponible y
  respeta las preferencias de audio y formato del usuario.

## Carpeta de trabajo

Antes de editar un video que no grabaste con `record_demo.py` (ese ya la
crea), corre `python3 scripts/demo_workspace.py <video>`. Crea la
carpeta del video en Documentos (`Demos Android/<nombre>/`, en Windows, macOS
y Linux), copia ahí la grabación como `<nombre>-ORIGINAL` y devuelve en JSON
la ruta de cada etapa: `-RECORTE` (paso 2), `-CURSOR` (paso 3), `-FINAL`
(paso 4), la línea de tiempo y el proyecto de HyperFrames. Guarda cada etapa
en esa ruta y nada en carpetas temporales, así el usuario encuentra todas las
versiones juntas y puede rehacer una etapa sin repetir las anteriores. Al
reeditar el mismo video, reutiliza su carpeta; nunca pisa la de otro video
con el mismo nombre.

## Herramientas

Antes de grabar o editar, corre `python3 scripts/ensure_tools.py --install`
(más `--record` si vas a grabar con ADB y `--project <carpeta>` si se pide
cursor), sin pedir permiso: el usuario ya decidió que se instale lo que haga
falta. La excepción es una máquina de trabajo (existe `~/.work`): ahí corre
primero sin `--install` y pregunta una vez antes de instalar. El script detecta primero e instala solo lo que falta, así que con todo
presente no toca nada. FFmpeg, unzip y adb van por el gestor del sistema
(Homebrew primero, así se actualizan con `brew upgrade` o el gestor de cada
sistema); adb, solo si no hay gestor, se baja de las Platform-Tools oficiales
del SDK de Android a la carpeta del SDK. HyperFrames y GSAP, en su última versión, y el Chrome de HyperFrames
quedan en el proyecto y en `~/.cache/hyperframes`. Si `sudo` pide una
contraseña, pásale al usuario el comando para que lo corra con `! <comando>` y
sigue cuando termine. Si una instalación falla, informa cuál y qué parte de la
edición queda sin hacer.

## Editar y verificar

1. Ubica el primer toque y la reacción de la pantalla en el video completo,
   incluidos los primeros fotogramas. Identifica el objetivo, los cambios
   visibles y el resultado del caso antes de decidir los cortes.
2. Recorta esperas, pantallas ajenas y repeticiones, y quita todas las cargas
   (spinners, skeletons, splash y barras de progreso) para que la demo fluya:
   del toque pasa directo a la pantalla ya cargada. Conserva las interacciones
   y deja tiempo para leer cada texto, sin dejar el cursor quieto de más antes
   de moverse ([tiempo quieto](references/timeline.md#tiempo-quieto-antes-de-moverse)).
   Usa [edición local](references/local-editing.md)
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
   `--max-mb`. `finish_demo.py` deja en el video una marca de procedencia
   (tag `comment`: skill, cinta y versión de la cinta) que el paso 5 comprueba.
5. Corre `python3 scripts/verify_demo.py <-FINAL> --ribbon mock|e2e|none
   --source <etapa previa>` (la misma cinta del paso 4 y, como `--source`, el
   video que le diste a `finish_demo.py`: `-CURSOR` o, sin cursor, `-RECORTE`;
   si el paso 4 usó `--keep-size` o otro `--max-mb`, pásale los mismos)
   antes de entregar: comprueba con píxeles reales
   la marca de procedencia, que la cinta esté en la esquina superior derecha y
   sea translúcida, que no haya audio y que entre en 1760×1000 px y en
   `--max-mb`. Si sale con código 1, rehaz el paso 4 con `finish_demo.py`
   (si la marca habla de una cinta vieja, actualiza antes la skill con
   `ensure_tools.py`); nunca parches el video a mano. No entregues sin código 0.
   Con `--source` la cinta se compara con los píxeles de origen (también
   `none`, aunque la app tenga un encabezado del color de la cinta); sin él,
   si la pantalla junto a la banda es de su color, esos checks salen
   `inconclusive` con aviso y no fallan.
   Después reproduce el archivo terminado de principio a fin, a velocidad normal y al
   tamaño de entrega. Comprueba el primer toque, la lectura de las opciones y
   el resultado final. Verifica duración, dimensiones y pistas con `ffprobe`.
   Entrega el archivo y menciona cualquier acción que falte en la grabación.

## Componentes

La cinta, la compresión y el cursor se usan solo a través de
`scripts/finish_demo.py` y `scripts/compile_timeline.py`, una línea de CLI con
sus parámetros; no los recrees con FFmpeg (`drawbox`, `drawtext`, `overlay`) ni
los rediseñes por demo. `verify_demo.py` lo comprueba. Si una edición necesita
otro elemento visual, súmalo a la skill como componente con sus pruebas antes
de usarlo.
