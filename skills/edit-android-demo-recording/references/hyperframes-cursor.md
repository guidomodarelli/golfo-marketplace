# Cursor opcional con HyperFrames

Usa el CLI local de [HyperFrames](https://hyperframes.heygen.com/quickstart).
Comprueba si está disponible antes de instalarlo. Confirma autorización para
instalar herramientas que falten. Consulta los requisitos de la versión
instalada para Node.js, Chromium y FFmpeg. Usa `hyperframes doctor` para
diagnosticar el render. Si FFmpeg no está en el PATH, localiza un binario
compatible ya instalado y usa las opciones de entorno que documenta esa
versión. Mantén video, HTML y dependencias de animación en el espacio de
trabajo local. Las opciones de publicación quedan fuera de una edición local.

1. Registra cada toque observado en la [línea de tiempo](timeline.md) con su
   fotograma de origen y el punto en píxeles de la fuente. Incluye los
   márgenes del emulador. Si la reacción es visible pero el punto exacto no,
   coloca el cursor sobre el control que produjo esa reacción y conserva esa
   distinción al reportar.
2. Crea una composición con las dimensiones y la duración del video.
   Coloca el clip del video debajo de una capa de gráficos y registra una
   línea de tiempo pausada que HyperFrames pueda buscar. Usa la
   [documentación de formato](https://hyperframes.heygen.com/guides/rendering)
   de la versión disponible. Guarda las dependencias de animación junto al
   proyecto para evitar cargarlas en cada render.
3. Mantén una sola flecha discreta visible desde el primer fotograma hasta el
   último. Déjala quieta entre acciones, fuera del texto cuando repose. Usa
   trayectorias suaves con aceleración y desaceleración, sin aros ni pulsos
   salvo que se pidan.
   - Usa 250–500 ms como referencia para la reacción **antes de empezar a
     mover** el puntero desde que el control está listo. Un desplazamiento
     fluido suele durar 250–350 ms. Ajusta cada intervalo a la distancia y al
     tiempo de lectura de la pantalla.
   - Para simular movimiento humano, combina una curva Bézier con una
     variación lateral suave. Puedes usar una oscilación senoidal cuya amplitud
     caiga a cero en los extremos. Varía la curva y el ritmo con una semilla fija
     para reproducir cada render. En algunos recorridos largos, deja que la
     flecha se pase unos píxeles y corrija antes del clic. Termina en el punto
     exacto y deja el cursor quieto durante la pausa de lectura.
   - En un desplegable, menú o sección expandible, deja unos 500 ms desde que
     queda abierto hasta el clic. Dentro de ese intervalo, lleva la flecha a
     la opción real y déjala un instante quieta encima, con la etiqueta
     legible. Si hace falta más tiempo de lectura, prolonga el estado abierto
     en la base y desplaza el clic y los siguientes. Conserva la velocidad
     del cursor al ajustar ese intervalo.
4. Previsualiza la composición y usa hojas de contacto con fotogramas
   etiquetados antes y después de los clics. Comprueba que cada uno apunta
   al control correcto. En la reproducción final comprueba que el cursor
   permanece visible y que el texto se lee antes de la selección.
