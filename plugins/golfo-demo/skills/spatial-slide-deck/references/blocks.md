# Bloques de spatial-slide-deck

Todos se importan de [`spatial_deck`](../scripts/spatial_deck.py) y devuelven un fragmento para `body`. El texto se escapa. `lead` y `body` aceptan HTML de los bloques. Un dato inválido da `ValueError` con el bloque y el valor.

## Lámina

`Slide(title, lead="", body="", kicker="", relation="advance", tone="paper", sources=(), art="")`. `kicker` nombra la sección al pie. `sources` recibe fragmentos con las fuentes de los datos.

`write(path, slides, brand=..., lang="es", accent="#RRGGBB")` escribe el HTML. `accent` es el color del tema: de él salen la portada, los acentos y el fondo. Si no se lee bien, se oscurece solo lo necesario, así que un amarillo termina en ocre.

## Portada

`art` es el objeto del tema en una lámina `tone="bold"`. Se dibuja grande y cortado por el borde. Es decorativo: lo que haga falta entender va en el título.

| Si tenés | `art` |
|---|---|
| Una foto o captura | `figure(ruta, alt)` |
| Algo que se puede dibujar simple | `drawing("<svg …>")`, hecho para este tema |
| Solo una cifra o un signo | `emblem("8′")`, de 1 a 3 caracteres |

Envolvelo con `keep` y repetilo en la lámina siguiente, más chico y en su lugar: es lo que hace que la apertura parezca hecha a medida.

## Qué bloque usar

| Para mostrar | Bloque | Límite |
|---|---|---|
| Una cifra que sostiene la idea | `metric(value, label, note="")` | Una por lámina. |
| Cantidades comparables | `bars([(nombre, número)], unit="", highlight=[...])` | 7 filas. Arranca siempre en cero. |
| Ideas del mismo peso | `points([(título, detalle)])` | 4. Con más, dividí la lámina. |
| Un orden en el tiempo | `timeline([(momento, qué pasa)])` | 5. |
| Cosas apiladas o una dentro de otra | `layers([(nombre, detalle)])` | 5. Solo si de verdad son capas. |
| Lo que separa dos cosas | `distance(inicio, fin, label)` con dos `drawing` | Una distancia, un plazo o un costo. |
| Datos con varias columnas | `table(encabezados, filas, focus=None)` | Baja de tamaño sola desde 6 filas. `focus` es la fila que explicás. |
| Una imagen | `figure(ruta, alt, caption="")` | PNG o JPEG local. Se incrusta. |
| Palabras textuales de alguien | `quote(text, source)` | La fuente es obligatoria. |
| Código o texto exacto | `code_block(text, label="", focus=())` | `focus` lista las líneas que explicás. |
| Dos cosas lado a lado | `columns(izquierda, derecha)` y `stack(*bloques, title="")` | |
| Una aclaración | `callout(text, warning=False)` | |

## Continuidad

`keep("clave", fragmento)` marca un elemento que vuelve a aparecer en otra lámina. Con la misma clave viaja de un lugar al otro y cambia de forma, así se ve que es lo mismo. En `detail` también marca el punto desde el que crece la lámina. La clave usa minúsculas, números y guiones, y es única dentro de cada lámina.

Usalo cuando el elemento es el mismo. Dos cosas distintas con la misma clave sugieren una relación falsa.
