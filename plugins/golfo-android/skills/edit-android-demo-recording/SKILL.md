---
name: edit-android-demo-recording
description: "Edita grabaciones de pantalla de demos Android (MP4 o MOV del emulador o del teléfono): recorta esperas y pantallas de carga sin perder el primer toque, quita el audio, deja leer cada opción, marca con una cinta si la demo usa mocks o el flujo E2E real y con el commit de la app, abre con una placa de título de HyperFrames que dice qué prueba, la comprime para subirla rápido a GitHub sin pérdida visible y suma un cursor animado con HyperFrames sincronizado con los clics; si el agente maneja el dispositivo con ADB, graba él mismo la toma. Usar cuando pidan grabar, recortar, acortar, limpiar o preparar un video o screen recording de una app Android para una demo, un PR o GitHub, sacarle el audio o agregarle un puntero, la cinta mock/E2E o un título; también para preparar y grabar la toma y para decir si una demo ya entregada quedó desactualizada contra el código."
license: MIT
metadata:
  version: "1.10.0"
  author: "Guido Modarelli"
  category: "media"
  tags: "android, adb, video, screen recording, ffmpeg, hyperframes, cursor, mock, e2e, title card, commit, provenance"
---

# Editar grabaciones de demos Android

## Grabar una toma

Para cada escenario Android (éxito, error u otra rama), entrega **un solo video**
con el mismo ritmo natural y cursor animado para producto y técnica. Cambia
la explicación externa según el público. Reutiliza el mismo archivo si sigue
vigente (verificación con `demo_provenance.py`), corresponde al mismo caso,
datos y modalidad mock/E2E y cumple la presentación. No dupliques la toma
por audiencia. Si ya recibiste la grabación, trabaja sobre ella.

Siempre que tú reproduzcas el recorrido, incluso en la primera toma y aunque
el usuario no mencione automatización, aplica la [regla de ejecución de
android-flow-automation](../android-flow-automation/SKILL.md#ejecución-obligatoria-con-maestro).
Para recorridos nuevos, inciertos o de un solo uso, seguí [Toma única](../android-flow-automation/SKILL.md#toma-única).
Grabá mientras actuás por ADB y escribís el YAML, sin ejecutar el caso de
nuevo. Si hay límite de tiempo, cortá entre pasos y continuá desde el estado
actual en otro segmento con nombre distinto. Uní los segmentos al editar.

Para una demo repetible con flujo conocido, entre el
inicio y el cierre de abajo ejecuta una sola vez el comando de esa skill en
el mismo dispositivo. Cierra la grabación incluso ante un fallo y conserva
el resultado de Maestro. Un fallo inesperado sirve para diagnóstico, no
como demo validada. No añadas demoras al YAML. Al editar aplica el
[ritmo de lectura](references/timeline.md#ritmo-de-lectura) a ambos públicos.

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

Para varios casos del mismo trabajo usa `--project <nombre o ticket>` en
`python3 scripts/record_demo.py start --name <caso>` o en `stop`. Si ya
tienes el video, corre `python3 scripts/demo_workspace.py <video>` con la
misma opción. Usa las rutas del JSON de `stop` o del importador.

En Documentos, cada caso de `Demos Android/<proyecto>/<caso>/` conserva
su `-FINAL-<commit>` en la raíz, los intermedios en `stages/`, HyperFrames
en `projects/` y los finales previos en `previous/`. En el paso 4,
`finish_demo.py` copia por defecto a `<proyecto>/00-FINALS/` (campo `finals`).
Usa `--finals <carpeta>` para elegir otro destino. Los nombres de proyecto
y caso usan guiones en lugar de espacios. Verifica el final de cada caso
junto a su material de origen.

Sin proyecto se mantiene la carpeta plana. Para ordenarla explícitamente
usa [la guía de rutas y migración](references/workspace.md).

## Herramientas

Antes de grabar o editar, corre `python3 scripts/ensure_tools.py --install`
(más `--record` si vas a grabar con ADB y `--project <title_project>` para la
placa de título) y córrelo otra vez con `--project
<carpeta del cursor>`: cada corrida prepara un solo proyecto. Hazlo sin pedir
permiso: el usuario ya decidió que se instale lo que haga
falta. La excepción es una máquina de trabajo (existe `~/.work`): ahí corre
primero con `--no-input` sin `--install` y pregunta una sola vez por todo
lo necesario, incluidos FFmpeg con `drawtext`, HyperFrames, GSAP y su Chrome. El script detecta primero e instala solo lo que falta, así que con todo
presente no toca nada. FFmpeg, unzip y adb van por el gestor del sistema
(Homebrew primero, así se actualizan con `brew upgrade` o el gestor de cada
sistema); adb, solo si no hay gestor, se baja de las Platform-Tools oficiales
del SDK de Android a la carpeta del SDK.

Cada demo con placa usa dos proyectos independientes
(`titulo-hyperframes` y `cursor-hyperframes`). Ambos leen GSAP de su propio
`node_modules` y escriben su propio `index.html`. Instala HyperFrames y GSAP en cada uno
(diez preparaciones para cinco demos) y comparte solo la caché de Chrome
en `~/.cache/hyperframes`.

Si falta `drawtext` en macOS, usa `brew install ffmpeg-full` y
`export PATH="$(brew --prefix ffmpeg-full)/bin:$PATH"`. Repite la comprobación
y conserva ese PATH para `finish_demo.py` y `verify_demo.py`. Si al actualizar
`x265` el FFmpeg normal deja de cargar `libx265`, usa `brew reinstall ffmpeg`.

Si `sudo` pide una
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
3. Antes de compilar, ejecuta `python3 scripts/ensure_tools.py --install --project <carpeta del cursor>`
   si aún no preparaste ese proyecto según [Herramientas](#herramientas). Genera siempre el cursor animado para las demos técnicas y de producto con `compile_timeline.py
   --original <grabación completa> --hyperframes-project` y ajusta solo tiempos, punto de partida y semilla en
   la línea de tiempo. Consulta [cursor con HyperFrames](references/hyperframes-cursor.md).
   El render es la etapa `-CURSOR`.
4. Antes de entregar, pregunta al usuario si la demo usa mocks o el flujo E2E
   real (o si va sin cinta), salvo que ya lo haya dicho. Cierra siempre con
   `scripts/finish_demo.py <entrada> <-FINAL> --ribbon mock|e2e|none
   --title "<qué muestra la demo>" --title-project <title_project>
   --repo <checkout de la app>`, el último paso sobre el video terminado:
   renderiza con HyperFrames la placa de título y la pone delante de la demo,
   estampa la cinta en la esquina superior derecha y comprime para GitHub en
   una sola codificación, para no perder calidad dos veces.
   - El título dice en una frase, en el idioma del usuario, qué prueba la
     demo (el caso, la historia o el PR: «Alta de turno con pago parcial»),
     no el nombre del archivo; `--subtitle` suma una línea opcional, como el
     caso o el número de PR. Sin placa solo si el usuario la descarta:
     `--no-title`.
   - `--repo` es el checkout de la app que se grabó, en el commit que se
     instaló en el dispositivo. Su commit corto va en la cinta, en la placa,
     en la marca y en el nombre del archivo (`-FINAL-<commit>.mp4`), para que
     la demo diga contra qué commit se verificó. Con cambios sin commitear el
     nombre termina en `-dirty` y la cinta en `*`: avísale al usuario que esa
     demo no corresponde a un commit exacto. `--no-commit` solo si la demo no
     sale de un repositorio git.
   - Entrega el archivo que nombra `finish_demo.py`, sin renombrarlo. Antes reduce el video para que entre en 1760×1000 px:
   una demo vertical de teléfono queda en 450 px de ancho y una horizontal
   conserva hasta 1760 (nunca lo agranda, y `--keep-size` conserva el
   original si el usuario lo pide). Elige el archivo más liviano cuyo peor
   fragmento, del doble del cursor, se sigue leyendo como el original a ese
   tamaño (SSIM; acepta un borde del cursor apenas suave) y entra en `--max-mb`
   (10 por defecto, el límite de GitHub gratis; 100 en planes pagos). Si
   nada entra, informa el motivo y las salidas: acortar la demo o subir
   `--max-mb`. `finish_demo.py` deja en el video una marca de procedencia
   (tag `comment`: skill, cinta, versión de la cinta, commit y placa de
   título) que el paso 5 comprueba.
5. Corre `python3 scripts/verify_demo.py <-FINAL-commit> --ribbon mock|e2e|none
   --source <etapa previa> --timeline timeline.json --original <grabación completa> --repo <checkout de la app>` (la misma cinta y el
   mismo `--repo` del paso 4 y, como `--source`, el video que le diste a
   `finish_demo.py`: `-CURSOR` para ambas audiencias; si el paso 4 usó
   `--keep-size`, otro `--max-mb`, `--no-title` o `--no-commit`, pásale los
   mismos) antes de entregar: comprueba con píxeles reales
   la llegada de la flecha al primer cambio de cada control, la marca de procedencia, que el commit de la marca y del nombre sea el del
   repo, que la placa esté delante de la demo, que la cinta esté en la esquina
   superior derecha y sea translúcida, que no haya audio y que entre en
   1760×1000 px y en `--max-mb`. Si falla un clic, corregí el plan y repetí desde el recorte. Para errores de acabado, rehaz el paso 4 con `finish_demo.py`
   (si la marca habla de una cinta vieja, actualiza antes la skill con
   `ensure_tools.py`); nunca parches el video a mano. No entregues sin código 0.
   Conserva juntos `<nombre>-RECORTE.mp4` y `<nombre>-CURSOR.mp4`. El control
   `cursor` exige el SHA-256 de la etapa usada al finalizar y contraste con
   el primer fotograma del recorte. Si falla, revisa el paso 3 antes de
   finalizar de nuevo. Verifica visualmente la flecha y su sincronización,
   porque otras diferencias entre videos también pueden producir contraste.
   Después reproduce el archivo terminado de principio a fin, a velocidad normal y al
   tamaño de entrega. Comprueba que la placa se lea, el primer toque, la
   lectura de las opciones y el resultado final. Verifica duración, dimensiones y pistas con `ffprobe`.
   Entrega el archivo y menciona cualquier acción que falte en la grabación.

## ¿La demo quedó desactualizada?

Cuando pregunten si una demo ya entregada sigue valiendo o hay que
regenerarla, corre `python3 scripts/demo_provenance.py <video> --repo
<checkout de la app>`. Devuelve en JSON qué muestra la demo (título, cinta,
commit y si se grabó con cambios sin commitear) y, contra el checkout, los
commits y los archivos que cambiaron desde ese commit. Decide tú si quedó
vieja: lo está si cambiaron las pantallas, el flujo o los datos que la demo
muestra (compáralo con el título y, si hace falta, con `git diff
<commit>..HEAD -- <archivos>`); un cambio en otra parte de la app no la
invalida. Responde con el commit de la demo, el de `HEAD`, los archivos que
la afectan y tu veredicto. Si el video no tiene marca, la skill no sabe
contra qué commit se hizo: dilo y ofrece regenerarla.

## Componentes

La cinta, la placa de título, la compresión y el cursor se usan solo a través
de `scripts/finish_demo.py` y `scripts/compile_timeline.py`, una línea de CLI
con sus parámetros; no los recrees con FFmpeg (`drawbox`, `drawtext`,
`overlay`, `concat`) ni los rediseñes por demo. `verify_demo.py` lo comprueba. Si una edición necesita
otro elemento visual, súmalo a la skill como componente con sus pruebas antes
de usarlo.
