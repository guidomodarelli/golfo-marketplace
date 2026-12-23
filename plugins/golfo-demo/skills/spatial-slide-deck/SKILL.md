---
name: spatial-slide-deck
description: "Crea presentaciones de cualquier tema como un único HTML sin conexión, con láminas en un mismo espacio 3D, transiciones que muestran cómo se relacionan (seguir, entrar en un detalle, volver) y elementos que se transforman de una lámina a otra, al nivel de Keynote o PowerPoint. Usar cuando pidan una presentación, un deck, slides, un pitch, una charla, una clase o convertir un documento en diapositivas, y también «algo como Keynote», «con Morph» o «con animaciones 3D», aunque no nombren un formato. No si el contenido es un PR, una API, endpoints o tracks para un equipo técnico (demo-tech-deck), si es una demo en vivo o el recorrido de una pantalla con casos y capturas para UX o Producto (demo-ux-product), ni si exigen un archivo .pptx, .key o Google Slides editable."
license: MIT
metadata:
  version: "1.0.0"
  author: "Guido Modarelli"
  category: "documentation"
  tags: "slides, presentation, deck, pitch, talk, keynote, 3d, transitions, html, offline"
---
# Presentaciones en un espacio 3D

Generás un archivo `.html` que se abre solo, sin red. La cámara viaja entre láminas y, al llegar, el texto y los datos quedan quietos y de frente.

Al crear o modificar un bloque, aplicá la [regla de composición de la biblioteca](../../AGENTS.md).

## Flujo

1. **Definí la idea central.** Audiencia, qué tiene que recordar o decidir y cuánto dura. Si falta un dato que no cambia la estructura, suponelo y decilo. Si faltan cifras o fuentes, pedilas o marcá el hueco: nunca inventes un dato, una cita ni un cliente.
2. **Escribí primero solo los títulos.** Cada título afirma algo, y leídos en orden cuentan la historia completa. Una idea por lámina. Para una charla corta suelen alcanzar de 5 a 10.
3. **Asigná a cada lámina su relación con la anterior.** Es lo que decide el movimiento ([tabla](#relaciones)). Si no podés explicar la relación en una frase, usá `advance`.
4. **Elegí un bloque por lámina** en el [catálogo](references/blocks.md) según lo que hay que entender: una cifra, una comparación, un orden, una pila de capas. El detalle que no entra se dice en voz alta o va a otra lámina, no a un texto más chico.
5. **Elegí el color y el objeto del tema.** `accent` es un solo color, propio del tema o de la marca. `art` es el objeto que lo representa, en la [portada](references/blocks.md#portada). Sin ellos, la presentación parece una plantilla.
6. **Mantené lo que se repite.** El mismo elemento en dos láminas lleva la misma clave con `keep`. Las barras con el mismo nombre y las imágenes iguales ya la traen.
7. **Verificá antes de entregar** con los dos [comandos](#verificar) y mirá cada lámina.

```bash
python3 -B -I examples/sunlight.py ./presentacion.html
```

El [ejemplo](examples/sunlight.py) recorre las relaciones y los bloques principales. Copialo como punto de partida: solo se declaran datos.

```python
from spatial_deck import Slide, bars, emblem, metric, write

write("ventas.html", [
    Slide("Vendimos más con menos visitas", "Resultados del trimestre.", tone="bold", art=emblem("×2")),
    Slide("La conversión se duplicó", "", metric("4,1 %", "de las visitas compra", "Era 2 % en marzo.")),
    Slide("El cambio vino del celular", "", bars([("Celular", 5.2), ("Escritorio", 2.8)], unit="%", highlight=["Celular"]),
          relation="detail"),
], brand="Tienda de ejemplo", accent="#0F766E")
```

## Relaciones

| `relation` | Cuándo | Qué se ve |
|---|---|---|
| `advance` | La idea siguiente. | La cámara se desplaza a la lámina de al lado. |
| `detail` | Ampliar algo de la lámina anterior. | La cámara se acerca al elemento que comparten. Baja un nivel. |
| `return` | Salir del detalle con una conclusión. | La cámara se aleja y vuelve al nivel anterior. |

Es un único gesto de cámara, con el mismo tiempo en toda la presentación. No hay un catálogo de transiciones para elegir: la variedad distrae y se nota improvisada. Para comparar dos estados de lo mismo usá `advance` y dejá el elemento común en el mismo lugar con `keep`: queda quieto mientras cambia lo demás. Retroceder deshace siempre el movimiento.

`tone="bold"` reserva el fondo de color para la apertura, el cierre y a lo sumo una frase clave: si todas las láminas gritan, ninguna se destaca.

No agregues otras animaciones, estilos sueltos ni tarjetas. Si falta un bloque, sumalo a la biblioteca según la regla de composición, así sirve para las tres skills.

## Verificar

Desde la carpeta de la skill:

```bash
python3 -B -I ../../tools/check_presentation.py <presentacion.html>
node ../../tools/check_stage.mjs <presentacion.html>
```

El primero revisa que el archivo sea autocontenido, que no tenga secretos y que cada lámina tenga título. El segundo abre Chromium a 1280 × 720 y revisa desbordes, contraste, foco, consola, red, navegación rápida, viajes interrumpidos y movimiento reducido. Necesita `playwright-core` en la carpeta desde donde lo corrés. Los dos salen con 1 si algo falla.

Los verificadores no juzgan la historia ni la composición. Mirá las láminas y corregí títulos que no afirman, texto de más y datos sin fuente. Si falta Node o un navegador, entregá el HTML y decí qué revisión quedó pendiente. Si falta Python, entregá el guion con título, relación y bloque de cada lámina.

## Entregar

Dale a la persona la ruta del archivo y cómo se maneja: flechas, espacio, `Inicio` y `Fin`, o los botones del pie, que aparecen al mover el mouse. Para PDF se imprime desde el navegador. Publicarlo es un paso aparte, solo si lo pide.
