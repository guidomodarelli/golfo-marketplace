# Componentes HTML de las demos

Esta regla alcanza solo a la biblioteca de diapositivas y a las vistas que la usan en `demo-tech-deck` y `demo-ux-product`.

- Componé cada diapositiva a través de la API declarativa. La presentación aporta datos, propiedades e hijos. El HTML, los estilos y la interacción de cada control pertenecen a su implementación.
- Antes de modificar una vista, identificá el componente responsable. Cambiá ahí el comportamiento compartido. Pasá los ajustes propios del contexto, como los márgenes, en la instancia que los necesita.
- Si la modificación agrega otra responsabilidad o complica el componente, creá una pieza más pequeña con API declarativa y componela con las existentes. Por ejemplo, mantené el marco en `device_screenshot` y usá `annotated_screen` para combinar la captura y las explicaciones.
- Evitá duplicar marcado, superponer estilos locales o parchear el HTML generado. Verificá el resultado en la diapositiva y en otro uso del componente sin esa variante.
