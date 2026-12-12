# Linter de CLIs existentes

Se ejecuta desde la raíz del plugin con Python 3.9 o superior. En Windows, la pseudoconsola requiere `pywinpty`. El mismo comando sirve para una implementación en cualquier lenguaje. No lee su código.

## Protocolo para agentes

1. Inventariar las pantallas y los comandos seguros. Ejecutar antes y después de editar con los mismos argumentos y dimensiones. Para un programa que pueda publicar, borrar o cobrar, usar fixtures aisladas, un modo de simulación o una captura. Una PTY ejecuta de verdad el comando. El linter no añade flags ni conoce los efectos de cada tecla.
2. Elegir los perfiles aplicables y agregar `--json`. Cada invocación prueba una sola ruta. Usar `--step "texto de la pregunta" enter` por cada paso previo, en orden. El linter espera `--at` antes de probar la pantalla. No usar secretos como argumentos ni como marcadores. En las pruebas interactivas de una herramienta que detecta agentes, usar el override propio de esa herramienta solo sobre el proceso de prueba.
3. Agrupar `findings` por `rule` y corregir el componente que genera la salida. Cada hallazgo entrega `step`, `row` (desde 1 cuando corresponde), `actual` si el dato es seguro, `message` y `fix`. Listar las reglas con `python3 tools/cli-audit/audit.py --rules`.
4. Repetir. 0 indica que pasaron las reglas evaluadas, 1 que hubo hallazgos y 2 que no se pudo hacer la prueba. Reportar los perfiles corridos y los límites. `unchecked` no acredita conformidad. La captura de una pantalla estática no prueba el comportamiento del teclado. La visibilidad, el color y el ancho son aproximaciones basadas en VT y Unicode, no una medición del contraste del monitor ni de la fuente.

## Contrato del encabezado fijo

Al crear o editar un CLI, conservar siempre la versión y la descripción en el lanzador humano. El encabezado fijo se ve así, con dos filas reservadas entre la leyenda y los datos.

```text
<animación del nombre>

 F2  brillo  F3  manual  F4  tokyo-night  F5  pausar
 Shift+F2  anterior  Ctrl+F2  efectos  Shift+F4  anterior  Ctrl+F4  paletas


v2.3.0 · Publica los servicios del monorepo.
```

- `VIS019` comprueba que los ocho atajos estén en la leyenda. F2 y F4 avanzan un efecto y una paleta respectivamente. Shift invierte el recorrido (`VIS020` para Shift+F4). Ctrl+F2 abre el modal de Efectos y Ctrl+F4 el de Paletas. Se superponen a la pregunta, centrados debajo del encabezado, sin reemplazar la lista original. Las flechas previsualizan, escribir filtra, Enter confirma y Esc restaura el estado previo sin perder el foco ni el filtro de la pregunta. Cada cambio explícito guarda efecto, modo y paleta en `launcher.json`. Esc, la vista previa, la pausa y las rotaciones automáticas no escriben. `VIS021` recorre ambos modales sin confirmar y `VIS022` comprueba el marco superpuesto.
- `VIS014` exige una fila vacía antes de la leyenda y dos después. La descripción continúa alineada si hace falta. La segunda fila siempre queda vacía. La primera queda vacía salvo al cambiar el efecto con F2 o Shift+F2. Ahí aparece temporalmente `✦ nombre del efecto` con el detalle si entra. La versión nunca se desplaza. En ventanas angostas se abrevian las acciones antes de quitar datos.
- `VIS015` compara las teclas por celdas visibles, con el mismo texto claro, fondo, negrita y un espacio interior a cada lado. Aplicar el estilo de F2–F5 a todas las teclas de las preguntas, incluidas ↑/↓, Enter, Espacio y escribí. El perfil reconoce las acciones habituales en español. Para otras etiquetas, usar `keys` con los nombres exactos, incluyendo una tecla de referencia.
- `VIS018` y `VIS023` comprueban los valores iniciales del encabezado fijo. Por defecto son brillo, modo manual y paleta Tokyo Night (`tokyo-night`). Para verificar elecciones explícitas, usar `--initial-mode auto`, `--initial-effect nombre` o `--initial-palette nombre` en el linter. `VIS016` prueba en vivo que los segundos restantes junto a F3 bajen en automático y desaparezcan en manual. F5 congela el contador y lo reanuda desde el valor pendiente.
- Aplicar solo perfiles compatibles. Una CLI con otras convenciones puede usar `keys`, `pipe` o `json` sin adoptar los atajos del lanzador. Con `keys`, cada etiqueta solicitada debe aparecer (`VIS017`). Usar una captura si Ctrl+C o las teclas de navegación tienen efectos. Para contratos distintos, agregar un perfil o una prueba local reproducible con un caso válido y uno inválido. Documentar comando, entradas, códigos de salida y corrección en términos que otro modelo pueda usar sin esta conversación.

El linter activa `GOLFO_LAUNCHER_READ_ONLY=1` en el proceso hijo para conservar las preferencias de los lanzadores compatibles. En otras implementaciones, usar una configuración temporal.

## Ejemplos

Sustituir la orden después de `--` por el punto de entrada real. El texto de ejemplo corresponde a las demos de los plugins.

```bash
PROMPTS_DEMO_AGENT=0 python3 tools/cli-audit/audit.py --json --profile checklist --step '¿A qué entorno' enter --at '¿Qué servicios' -- node skills/interactive-cli-design/scripts/prompts/node/example.mjs
python3 tools/cli-audit/audit.py --json --profile launcher --at '¿En qué entorno' -- python3 skills/vivid-visual-output/scripts/launcher/demo.py --fast
python3 tools/cli-audit/audit.py --json --profile keys --key F2 --key Ctrl+F2 --key Shift+F4 --key '↑/↓' --key Enter --key escribí --capture menu.ansi
python3 tools/cli-audit/audit.py --json --profile checklist --capture lista.ansi
python3 tools/cli-audit/audit.py --json --profile pipe --columns 40 -- mi-cli --help
python3 tools/cli-audit/audit.py --json --profile json -- mi-cli --json --list
python3 tools/cli-audit/audit.py --json --profile agent --exit 2 -- mi-cli
```

| Perfil | Qué verifica |
|---|---|
| `checklist` | Indicadores ◯ y ◉, puntero, guía, color, contador y alternancia real con Espacio, restauración y movimiento. Probar también una lista con filtro. |
| `launcher` | Contrato del encabezado fijo, cambio de modo con F3, cambio de paleta con F4, cuadros sincronizados, parpadeo por borrado, pausa con F5 y conservación de la pregunta. Usar al menos 80 columnas. |
| `keys` | Compara todas las apariciones de las etiquetas dadas con `--key` sin enviar F2–F5. |
| `prompt256` | La pregunta sigue visible en terminal de 256 colores. |
| `no-color` | Pregunta visible y sin ANSI con NO_COLOR. |
| `agent`, `ci`, `dumb` | Ejecución con PTY, salida plana, plazo y código de salida esperado. |
| `pipe`, `json` | Sin entrada, streams separados. Texto plano y ancho o documento JSON único en stdout. |

Los cinco primeros perfiles interactivos terminan con Ctrl+C y revisan el cursor. `--columns`, `--rows`, `--timeout` (segundos por espera) y `--exit` (0 por defecto) ajustan el escenario. Para capturas, guardar la salida original con escapes UTF-8 y sin datos sensibles. `--capture` solo analiza el archivo local. Los informes no reproducen la pantalla.
