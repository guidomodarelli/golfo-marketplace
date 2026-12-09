# Cursor opcional con HyperFrames

La composición no se escribe a mano: `scripts/compile_timeline.py
--hyperframes-project <carpeta> --video <base>` la genera desde la
[línea de tiempo](timeline.md). Las herramientas (Node.js, la última versión
de `hyperframes` y `gsap` y el Chrome de render) las detecta e instala
`scripts/ensure_tools.py --install --project <carpeta>`, sin pedir permiso
(ver «Herramientas» en `SKILL.md`).

1. Registra cada toque observado en la línea de tiempo con su fotograma de
   origen y el punto en píxeles de la fuente. Incluye los márgenes del
   emulador. Si la reacción es visible pero el punto exacto no, coloca el
   cursor sobre el control que produjo esa reacción y conserva esa distinción
   al reportar.
2. Renderiza la base sin cursor con el filtro compilado y genera el proyecto.
   El generador escribe `index.html` (una composición con el video silenciado
   debajo de una flecha discreta y una línea de tiempo GSAP pausada registrada
   en `window.__timelines`), copia la base a `assets/base.mp4` y GSAP a
   `assets/vendor/`. La flecha se ve desde el primer fotograma hasta el
   último y conserva su tamaño. Si el usuario pide una pulsación al hacer
   clic, activa `cursor.click_feedback: true` en el JSON.
3. El recorrido lo calcula `scripts/cursor_path.py`: curva Bézier con una
   oscilación senoidal que cae a cero en los extremos, aceleración y
   desaceleración, y en algunos recorridos largos una pasada de unos píxeles
   que se corrige antes del clic. Todo sale de la semilla (`cursor.seed`), así
   que dos renders de la misma línea de tiempo dibujan el mismo recorrido.
   Cada movimiento termina exacto en el punto del clic y queda quieto hasta él.
   - Sin `approach_frame`, el movimiento dura `move_ms` (300 ms por defecto) y
     llega 150 ms antes del clic.
   - Para un control común, toma 250–500 ms desde que está listo hasta que
     empieza a moverse la flecha como referencia. Si hace falta fijar ese
     instante, usa `approach_frame` en el fotograma elegido y conserva un
     breve reposo sobre el control antes del clic.
   - En un desplegable, menú o sección expandible, marca con `approach_frame`
     el fotograma en que queda abierto y deja unos 500 ms hasta el clic: el
     movimiento arranca ahí, dura `move_ms` y el resto es lectura sobre la
     opción. Si hace falta más lectura, prolonga el estado abierto en la base
     con `hold_after` y recompila; el compilador desplaza los clics siguientes.
   - No dejes la flecha quieta más de lo necesario: antes de moverse debe
     verse unos 300 ms y esperar como mucho 800 ms (desde el inicio o desde el
     toque anterior). El compilador lo mide (`idle_before_ms`) y rechaza la
     línea de tiempo con el tramo de la salida que hay que cortar; ver
     [línea de tiempo](timeline.md). El tiempo de lectura de un menú va
     después de que la flecha llega, no antes de que se mueva.
   - Para variar el recorrido, cambia la semilla; para que la flecha arranque
     fuera del texto, fija `cursor.start_x` y `cursor.start_y`.
4. Desde la carpeta del proyecto, con `DO_NOT_TRACK=1
   HYPERFRAMES_NO_TELEMETRY=1 HYPERFRAMES_NO_UPDATE_CHECK=1`, corre `npx
   --no-install hyperframes check --json` y corrige cualquier error. Después,
   `npx --no-install hyperframes render --quality standard -o <salida>.mp4`.
   Revisa hojas de contacto con fotogramas etiquetados antes y después de los
   clics: cada uno apunta al control correcto, el cursor sigue visible y el
   texto se lee antes de la selección.
