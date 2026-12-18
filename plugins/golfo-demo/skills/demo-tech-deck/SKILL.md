---
name: demo-tech-deck
description: "Genera diapositivas HTML autocontenidas (1280x720) para explicar un PR, una API o una integración: flujo con bifurcaciones, capturas anotadas, mapa de endpoints, pares de pedido y respuesta con «Copiar cURL» y tablas de telemetría, distinguiendo evidencia REAL observada de ejemplos de CONTRATO. Usar cuando pidan una demo técnica, un deck o slides para mostrar cómo funciona un flujo, un endpoint o los tracks que agrega un cambio, aunque no digan «deck». No para presentaciones comerciales ni para grabar video."
license: MIT
metadata:
  version: "1.1.0"
  author: "Guido Modarelli"
  category: "documentation"
  tags: "demo, slides, deck, html, api, http, curl, telemetry, evidence, presentation"
---
# Demo técnica en HTML

Este deck muestra endpoints, pedidos, respuestas y telemetría a Ingeniería. Si también presentás a UX y Producto, conservá el deck técnico intacto y armá otro visual con `demo-ux-product`.

Prepará un deck local de 4–6 diapositivas para explicar el recorrido y sus resultados. Si el pedido exige evidencia detallada, agregá pares de pedido y respuesta o un apéndice. Usá [el catálogo de componentes](references/components.md) para componer flujo, controles, mapa HTTP, paneles de evidencia, notas y tracks.

Al crear o modificar componentes de las diapositivas HTML, aplicá la [regla de composición de la biblioteca](../../AGENTS.md).

## Flujo

1. **Identificá qué sucede en cada paso.** Separá procesamiento y decisiones de pantallas y redirecciones. Distinguí el caso principal de las alternativas relevantes. Procedencia de lo que se afirma: commit verificado, especificación o fixture.
2. **Mostrá solo evidencia aprobada.** Una imagen aporta cuando aclara qué ve o hace la persona. Usá capturas que puedan difundirse e identificá su origen. Si no hay imagen, describí la pantalla. Omití secretos, cookies, sesiones, datos privados y URLs firmadas.
3. **Clasificá lo que muestra la demo.** Un extracto **REAL** exige una ejecución observada y metadatos correspondientes a esa llamada. Si la captura ya existe como archivo HAR, sacá el extracto con `python3 -B -I scripts/import_capture.py <captura.har> --environment <entorno> --match "MÉTODO /ruta" --keep <campo>`: lee el archivo sin ejecutar pedidos, conserva solo los campos pedidos y los headers de formato, y rechaza entornos productivos y secretos. Si se usa código, documentación o datos sintéticos, rotulá **CONTRATO** y citá su origen. Un 401/403 observado se muestra como intento bloqueado, sin inferir la respuesta esperada.
4. **Componé con la biblioteca.** Armá un concepto por diapositiva. Para el mapa HTTP, indicá paso, método, ruta, servicio y evidencia. Cuando una llamada depende de otra, mostrá con `data_flow` de dónde sale cada parámetro relevante y qué campo de la respuesta alimenta la llamada o decisión siguiente. En telemetría, incluí nombre, tipo, momento de emisión y datos que se envían. Marcá cambios con «Nuevo».
5. **Verificá la entrega.** Corré `python3 -B -I scripts/check_deck.py <carpeta-del-deck>` y corregí cada problema que informe: comprueba que las slides sean autocontenidas (también cada candidato de `srcset`), que títulos y contador coincidan y que no queden tokens, cookies ni URLs firmadas. Después revisá en un navegador el render a 1280 × 720, los desbordes, la legibilidad de los payloads y el botón «Copiar cURL», si se incluye. Cuando falte navegador, informá qué comprobación visual queda pendiente.

## Empezar sin red

Desde el directorio de la skill, ejecutá con Python 3.9 o posterior:

```bash
python3 -B -I examples/offline_deck.py ./demo-local
python3 -B -I scripts/check_deck.py ./demo-local
```

El ejemplo genera seis HTML en `demo-local/slides/` y un archivo `titles.json`. La biblioteca usa Python estándar. La captura, el endpoint y los datos del ejemplo son sintéticos. Si no hay Python en la sesión, entregá el guion con los mismos bloques y explicá que falta renderizarlo.

## Integraciones opcionales

El alcance por defecto es entregar el HTML local. La biblioteca arma paneles de evidencia y comandos para copiar, sin ejecutar HTTP ni publicar. Para una captura real o una publicación solicitada, usá una integración externa disponible que tenga acceso al entorno autorizado. Comprobá el destino, la audiencia y el resultado por separado. Si la integración no está disponible, entregá el HTML local y detallá qué quedó pendiente. Esta skill es la base pública y portable: guardá las capturas reales, configuraciones y datos privados en una extensión local fuera del checkout que se publica, y pasale esos archivos (por ejemplo, el HAR al importador) al armar la demo.
