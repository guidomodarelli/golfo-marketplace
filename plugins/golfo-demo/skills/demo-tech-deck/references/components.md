# Componentes de demo-tech-deck

El generador incorpora el [sistema visual compartido por las tres skills de presentaciones](../../../assets/) en cada HTML: estilos, motor de transiciones y fuente. Mantené el plugin completo al generar las slides. Una vez generadas, funcionan sin conexión.

Biblioteca Python estándar en [scripts/deck_components.py](../scripts/deck_components.py). Corre con Python 3.9 o posterior. Usá la misma biblioteca desde cualquier agente con acceso a archivos y terminal. El render escribe HTML autocontenido en un lienzo de 1280×720.

## Probar sin red

Desde la carpeta de la skill:

```bash
python3 -B -I examples/offline_deck.py ./demo-local
```

Verificá el resultado con `python3 -B -I scripts/check_deck.py ./demo-local` (sale con 1 y lista cada problema si una slide carga recursos sin incrustar (remotos o archivos locales, también en `srcset`, que solo acepta imágenes JPEG, PNG, WebP, GIF, AVIF o SVG en base64), si los títulos o el contador no coinciden o si queda un secreto sin reemplazar por un placeholder como `<TOKEN>` o `$TOKEN`). Abrí `demo-local/deck.html` en un navegador. Genera el deck completo, siete HTML sueltos en `slides/` y `titles.json`. Todos los datos son sintéticos, incluso la captura que ilustra los puntos numerados. El cURL ilustrativo usa un dominio reservado. El script no ejecuta requests ni publica.

Si el agente no tiene Python, puede leer esta referencia y componer el guion con los mismos bloques; entregá el guion y avisá que quedó pendiente generar el HTML. Si tiene Python pero no navegador, puede generar las slides y dejar pendiente la revisión visual. Publicar es un paso independiente, sujeto a las herramientas y autorización de la sesión.

## Elegir piezas

Cada función devuelve un fragmento HTML, salvo `configure`, `write_deck` y `curl_text`. Componé los fragmentos, pasá el resultado a `Slide` y escribí el deck con `write_deck`.

| Bloque | API | Entrada y uso |
|---|---|---|
| Marco y fuentes | `configure(total, blob_base, brand="DEMO", accent="")`, `Slide(kicker, title, lead, body, sources=(), tone="paper", art="")`, `write_deck(output, slides)`, `slide(index, kicker, title, lead, body, sources)`, `link(path, label, line=None)` | Configurá cada deck una vez. `accent` es el color de marca (`#RRGGBB`): de él salen la portada y los acentos. `write_deck` escribe `deck.html`, `slides/` y `titles.json`; `slide` devuelve una sola diapositiva suelta. `body` y `lead` admiten fragmentos de confianza. `sources` admite los enlaces de `link` o `[]`. `link` arma `blob_base + path`: con `blob_base=""`, pasá la URL HTTPS completa. Usá URLs HTTPS verificadas. |
| Portada | `route_art(method, path)` | Va en `art` de una `Slide` con `tone="bold"`. Muestra la ruta principal en grande. |
| Pasos y decisión | `flow_overview(steps, decision, outcomes, legend=True)` | `FlowStep(title, service, endpoint)` se numera por posición. `FlowOutcome(tone, title, description, screen, is_new=False)` usa `ok`, `warn` o `bad`. Preferí hasta cuatro pasos y tres ramas para conservar espacio. |
| Captura y controles | `device_screenshot(jpeg_path, display_width, dots=(), caption="")`, `annotated_screen(screenshot, controls, thumbnails=(), context="")` | Solo JPEG local (se incrusta en la slide; otro formato da `ValueError`). Cada punto es `(número, x, y)` con valores de posición de 0 a 1 desde arriba a la izquierda. Cada `ScreenControl(number, title, description, primary=False)` explica qué hace el punto. Miniaturas opcionales para entrada y salida. [Cómo numerar los controles](#numerar-los-controles). |
| Mapa HTTP | `endpoint_map(endpoints)` | `Endpoint(step, action, method, path, service, evidence, focus=False)`. Paso como texto, método HTTP en mayúsculas (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD` u `OPTIONS`) y evidencia `real` o `contract`. Marcá `real` cuando exista captura asociada. |
| Pedido y respuesta | `request_panel(method, url, headers, body=None, curl=None, label="Copiar cURL", focus=())`, `response_panel(status, meta, text, source, capture=..., focus=())` | Headers como pares `(nombre, valor)` y body como texto. `pretty(objeto)` formatea JSON. El botón copia un comando para shells POSIX. Usá datos aprobados para difusión y placeholders para credenciales. El panel `real` deriva método, estado, entorno y fecha de la captura; `contract` usa el estado ilustrativo. |
| Notas y composición | `columns(left, right, wide_right=False)`, `stack(*fragments, title="", subtitle="", compact=False)`, `card(title, body_html)`, `chips(*labels, html_labels=())`, `callout(text="", warning=False, body_html="")`, `code(value)` | Componé HTML generado por otros componentes. Usá `code` para texto técnico y `callout` para decisiones sobre evidencia o datos omitidos. |
| Datos entre pasos | `data_flow(links)` | `DataLink(value, source, target, note="", focus=False)`: el parámetro, de dónde sale (una pantalla o el campo de una respuesta, como `GET /v1/slots · slots[].id`) y qué pedido o decisión alimenta. Una fila por dato relevante; sin filas da `ValueError`. |
| Telemetría | `telemetry_table(tracks)` | `Track(path, kind, description, is_new=False, focus=False)`. `kind` suele ser «Vista» o «Evento». El componente marca los tracks agregados con «Nuevo». |

Los campos de texto se escapan al renderizar. Parámetros de composición como `body`, `body_html`, `description_html`, `html_labels`, `thumbnails`, `extra` y `lead` aceptan HTML de confianza escrito para la slide o devuelto por los componentes. Para mostrar texto externo dentro de esos fragmentos, escapalo con `esc` o `code`. Revisá visualmente desbordes cuando una captura o un payload sea largo.

## Paso entre diapositivas

Las diapositivas están una al lado de la otra y todas pasan igual: la siguiente entra entera por la derecha y volver la trae por la izquierda. No hay acercamientos, fundidos ni palabras que se muevan por su cuenta, porque acá se leen rutas, JSON y tablas. No sumes animaciones. `tone="bold"` pone el fondo de color: reservalo para la portada y el cierre.

## Foco

Cuando una tabla o un JSON tiene más de lo que vas a explicar, marcá el foco: esa parte conserva el color y el resto se apaga sin dejar de leerse. En las tablas es `focus=True` en la fila. En los paneles, `focus=("status",)` nombra las claves del JSON y usa `pretty(valor, inline_limit=0)`, que deja una clave por línea. Marcá una sola cosa por diapositiva. Si todo importa lo mismo, no marques nada.

## Numerar los controles

Ubicá cada número en el margen de la captura, al costado del control, sin tapar su texto, icono ni valor. Si el control ocupa todo el ancho, usá el borde izquierdo. Dejá espacio para que el círculo quede entero dentro del marco. Antes de publicar, revisá la diapositiva renderizada y comprobá que se lean tanto el número como el contenido.

## Importar una captura ya obtenida

`scripts/import_capture.py` lee un archivo HAR local (la exportación de las herramientas de desarrollo o de un proxy) y no ejecuta pedidos. Elegí la entrada con `--match "MÉTODO /ruta"` y los campos de la respuesta con `--keep` (rutas con puntos; un número indexa listas: `slots.0.id`):

```bash
python3 -B -I scripts/import_capture.py examples/sample-capture.har --environment test \
  --match "POST /v1/reservations" --keep reservation_id --keep status --output extracto.json
```

El JSON resultante trae `capture` (los metadatos de `response_panel(..., "real", capture=...)`), `request` (método, URL sin credenciales ni query string y solo los headers `Accept`, `Content-Type` e `Idempotency-Key`) y `excerpt` (los campos pedidos; un cuerpo en base64 se decodifica antes). Sale con 1 si el entorno no es de prueba, si un campo no existe o si el extracto parece llevar un secreto. Renderizá el panel con `response_panel("", "", pretty(extract["excerpt"]), "real", capture=extract["capture"])`. `examples/sample-capture.har` es sintético. Las capturas reales quedan en tu extensión local, fuera del checkout publicado.

Para evidencia REAL, pasá solamente metadatos sanitizados obtenidos con una herramienta externa autorizada: `status`, `method`, `environment` (dev, lab, qa, release, staging o test), `captured_at` (ISO 8601 con zona, `Z` incluida), `body_retained` y `body_received`. Un 401/403 se rotula «Intento bloqueado». Si no tenés evidencia, usá `contract` y explicá la procedencia. Una entrada inválida da `ValueError` con la función y el valor rechazado: corregí el dato, no lo fuerces a `contract` para esquivar el error.
