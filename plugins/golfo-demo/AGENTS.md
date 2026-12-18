# Componentes HTML de las demos

Esta regla alcanza solo a la biblioteca de diapositivas y a las vistas que la usan en `demo-tech-deck` y `demo-ux-product`.

- Componé cada diapositiva a través de la API declarativa. La presentación aporta datos, propiedades e hijos. El HTML, los estilos y la interacción de cada control pertenecen a su implementación.
- Antes de modificar una vista, identificá el componente responsable. Cambiá ahí el comportamiento compartido. Pasá los ajustes propios del contexto, como los márgenes, en la instancia que los necesita.
- Si la modificación agrega otra responsabilidad o complica el componente, creá una pieza más pequeña con API declarativa y componela con las existentes.
- Evitá duplicar marcado, superponer estilos locales o parchear el HTML generado. Verificá el resultado en la diapositiva y en otro uso del componente sin esa variante.

En la demo técnica, `annotated_screen` combina una captura de `device_screenshot` con sus explicaciones. En la de producto, declarás cada recorrido con `choices` y sus destinos. La opción de texto y el punto sobre la captura comparten `routeButton`.
