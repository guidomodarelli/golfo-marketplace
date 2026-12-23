# Componentes HTML de las demos

Esta regla alcanza solo a la biblioteca de diapositivas y a las vistas que la usan en `demo-tech-deck`, `demo-ux-product` y `spatial-slide-deck`.

- Componé cada diapositiva a través de la API declarativa. La presentación aporta datos, propiedades e hijos. El HTML, los estilos y la interacción de cada control pertenecen a su implementación.
- Antes de modificar una vista, identificá el componente responsable. Cambiá ahí el comportamiento compartido. Pasá los ajustes propios del contexto, como los márgenes, en la instancia que los necesita.
- Si la modificación agrega otra responsabilidad o complica el componente, creá una pieza más pequeña con API declarativa y componela con las existentes.
- Evitá duplicar marcado, superponer estilos locales o parchear el HTML generado. Verificá el resultado en la diapositiva y en otro uso del componente sin esa variante.

En la demo técnica, `annotated_screen` combina una captura de `device_screenshot` con sus explicaciones. En la de producto, declarás cada recorrido con `choices` y sus destinos. La opción de texto y el punto sobre la captura comparten `routeButton`. En `spatial-slide-deck`, cada lámina es un `Slide` con bloques de `tools/deck_blocks.py`.

## Sistema compartido

Las tres skills usan los mismos archivos, sin copias:

- `assets/deck.css`: tipografía, color y componentes. Cada presentación elige solo `--accent`; los demás tonos se derivan con `color-mix`. No escribas otro color de marca fijo.
- `assets/stage.css`: cámara, profundidad, duraciones y curvas como tokens, y el gesto de cámara.
- `assets/motion.js`: motor de transiciones. Todo viaje se puede interrumpir y cada elemento sigue desde donde se lo ve. Por eso no usa View Transitions, que corta de golpe la transición anterior.
- `assets/stage.js`: escala, controles, atajos y qué viaje corresponde.
- `assets/sections.js`: navegación de un deck con todas sus láminas en el documento.
- `assets/stage.html`: plantilla del documento. Los controles flotan al pie, sin barra, fuera de las láminas para que sigan activos durante un viaje. Al presentar solo queda la línea de progreso.
- `tools/deck_stage.py` y `tools/deck_blocks.py`: armado del HTML y bloques.
- `tools/check_presentation.py` y `tools/check_stage.mjs`: verificadores.

Una skill solo guarda lo que es propio de su interacción. Toda la presentación usa un único gesto de cámara, con tiempos según cuánto cambia (la escena entera, un teléfono que cambia de lugar, que es el más lento, o solo la pantalla de un teléfono que queda quieto): de costado para seguir y hacia adelante para un detalle. `demo-tech-deck` usa solo el paso de costado, con cada lámina entera y sin partes que viajen, porque ahí se lee código y datos. No sumes otras transiciones ni animaciones de entrada: la variedad se ve improvisada. Lo que se repite entre láminas queda anclado o viaja de un lugar al otro. El movimiento sale de la posición de las láminas (`relate` en `stage.js`), así volver deshace lo que hizo avanzar. La única animación aparte es el toque sobre una captura, porque explica qué causó el cambio. Al terminar, todo queda quieto y de frente, salvo el objeto decorativo de la portada. Cualquier cambio en estos archivos se prueba con `pnpm run test:demo-stage`, que revisa los tres ejemplos.
