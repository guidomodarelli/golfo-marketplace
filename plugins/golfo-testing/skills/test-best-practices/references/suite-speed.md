# Acelerar una suite de tests lenta (Vitest y CI)

Guía para bajar el tiempo de una suite de Vitest y del job de CI que la corre, con el typecheck, el lint y el formato, sin perder cobertura. Los comandos se probaron con Vitest 5.1, TypeScript 7.1 y Bun 1.5; al sumar una herramienta o una action, usar su última versión estable (`npm view <paquete> version`) y fijarla. La regla central: **medir antes de tocar y medir después**. Cada palanca de abajo ayuda en unos proyectos y empeora otros; solo la medición dice cuál conviene.

## Contenido

1. [Medir antes de tocar](#1-medir-antes-de-tocar)
2. [Sacar de jsdom los tests sin DOM](#2-sacar-de-jsdom-los-tests-sin-dom)
3. [`isolate: false` en jsdom](#3-isolate-false-en-jsdom)
4. [`pool`: `forks` o `threads`](#4-pool-forks-o-threads)
5. [CI: jobs paralelos y shards](#5-ci-jobs-paralelos-y-shards)
6. [Cuántos shards](#6-cuántos-shards)
7. [Cachés de Vitest y Node](#7-cachés-de-vitest-y-node)
8. [Typecheck, lint y formato](#8-typecheck-lint-y-formato)
9. [Comprobar que corren los mismos tests](#9-comprobar-que-corren-los-mismos-tests)
10. [Costo](#10-costo)
11. [Lo que no se hace](#11-lo-que-no-se-hace)
12. [Reporte](#12-reporte)

## 1. Medir antes de tocar

Antes de cambiar config o workflow, juntar estos números y dejarlos escritos (en el PR o en el reporte):

- **Duración por archivo y por suite.** Correr `vitest run --reporter=json --outputFile=before.json` y pasarle el reporte a [`find-hidden-waits.mjs`](../scripts/find-hidden-waits.mjs), que lista los archivos más lentos. Guardar `before.json`: también sirve para la [comparación final](#9-comprobar-que-corren-los-mismos-tests). El resumen de `vitest run` reparte además el tiempo por fase (`tests`, `environment`, `import`, `setup`…): si `environment` y `setup` pesan más que `tests`, el costo está en levantar jsdom y el setup por archivo, no en los tests.
- **Esperas ocultas.** El mismo script señala los tests que pasan pero duran casi lo mismo que un timeout habitual (1, 5, 10 o 30 s). Suelen esperar algo que nunca llega, como una consulta a una base sin conectar o un request sin fixture, y un `catch` se traga el error. Son pistas: abrir cada test y corregir la causa. Bajar el timeout solo sirve para que la falla aparezca rápido. Si el proyecto define otros timeouts, sumarlos con `--timeout <ms>`.
- **Qué parte del job son los tests.** Tiempos de cada paso en el log de CI (instalación, typecheck, tests, build). Si los tests son el 20 % del job, acelerarlos no mueve la aguja.
- **Workers contra vCPU.** Cuántos workers usa Vitest (`maxWorkers`, por defecto según los núcleos disponibles) y cuántas vCPU tiene el runner (confirmarlo con `nproc` en el job: en GitHub cambia entre repos públicos y privados y según el plan). Un runner de 4 vCPU con 2 workers deja la mitad ociosa.
- **Qué corre en serie.** Pasos del job que no dependen entre sí (typecheck, tests de dominio, tests de componentes, build) y hoy van uno detrás de otro.

Repetir cada medición al menos 2 o 3 veces: el tiempo de CI varía entre corridas. Después de cada cambio, medir igual y comparar con la misma forma de medir.

## 2. Sacar de jsdom los tests sin DOM

Los tests de lógica pura (funciones, reducers, cálculos de layout, parsers) que no renderizan, no usan Testing Library ni React y no tocan `window` o `document` pagan el costo de crear jsdom y cargar el setup de componentes en cada archivo sin necesitarlo. Pasarlos a un project de Vitest con `environment: 'node'`:

```ts
// vitest.config.ts (o el bloque test de vite.config.ts)
test: {
  projects: [
    {
      extends: true, // valor por defecto desde Vitest 5
      test: {
        name: 'components',
        environment: 'jsdom',
        // Todo test que no sea de `logic` sigue acá: un `*.test.ts` sin renombrar no puede quedar afuera de los dos.
        include: ['src/**/*.test.{ts,tsx}'],
        exclude: ['src/**/*.node.test.ts'],
        setupFiles: ['tests/setup.ts'],
      },
    },
    {
      extends: true,
      test: {
        name: 'logic',
        environment: 'node',
        include: ['src/**/*.node.test.ts'],
        isolate: false, // solo después de verificar que no comparten estado
      },
    },
  ],
}
```

- **Sacar el setup de DOM del nivel raíz.** Con `extends: true` cada project hereda la config raíz y los `setupFiles` se suman, así que un setup de jsdom en la raíz también corre en `logic`: falla con `document is not defined` o le vuelve a cargar el costo que se quería sacar. Mover a `components` todo setup que use DOM (Testing Library, `jest-dom`, mocks de `window`) y dejar en la raíz solo el que no depende del entorno.
- Marcarlos con una convención de nombre que el `include` pueda distinguir, por ejemplo el sufijo `*.node.test.ts`. Renombrar el archivo sin cambiar su contenido: el test es el mismo, solo cambia dónde corre.
- **Verificar corriéndolo.** Un test puede tocar `window`, `document` o `localStorage` por un import indirecto (un módulo que al cargarse lee `window.matchMedia`, un store que se inicializa al importarse). Que el archivo no importe React no alcanza: correr el project `logic` y confirmar que pasa.
- En este project, `isolate: false` (reutilizar el worker entre archivos) suele ser seguro de probar, porque la lógica pura rara vez deja estado global. Igual se verifica: correr la suite completa varias veces y en otro orden (`--sequence.shuffle`).

## 3. `isolate: false` en jsdom

Sin aislamiento, los archivos comparten el worker y los módulos ya cargados: un store, un singleton, un timer o un mock de un archivo se filtra al siguiente. En jsdom eso rompe tests que pasaban solos, y a veces solo en cierto orden.

- Activarlo en el project de jsdom solo **después** de encontrar y arreglar la filtración (resetear el store en `afterEach`, limpiar timers, no inicializar estado al importar el módulo) y verificar con varias corridas y orden aleatorio.
- Si falla, dejar el aislamiento y anotar cuánto ahorraría arreglarlo, como hallazgo pendiente.

## 4. `pool`: `forks` o `threads`

`forks` (el default) aísla mejor; `threads` puede ser algo más rápido pero comparte proceso, y un timer o handle que sobrevive al desmontaje de jsdom aparece como error no manejado.

- Comparar los dos midiendo la suite completa varias veces. Elegir `threads` solo si la ganancia es clara y no aparecen errores no manejados ni flakes.
- Referencia: en Rumbora `threads` ganó un 4 % y en una corrida mostró un error no manejado de un temporizador del mapa; se quedó `forks`.

## 5. CI: jobs paralelos y shards

- **Jobs paralelos en lugar de pasos en serie.** Typecheck, tests de dominio, tests de componentes y build en jobs separados que corren a la vez. El tiempo de pared pasa a ser el del job más largo.
- **Shards de Vitest** para la suite pesada: una matriz con `vitest run --shard=N/M` y `fail-fast: false`, así un shard que falla no cancela los otros y se ven todos los errores.
- **Job agregador con el nombre del check requerido.** Si la protección de rama exige un check (`test`), crear un job con ese nombre que dependa de todos (`needs`), corra con `if: always()` y falle si alguno no terminó en `success` (falló, se canceló o se salteó). Sin él, el check requerido desaparece o queda verde aunque falle un shard.
- **Preparación común en una composite action** (`.github/actions/setup/action.yml`: pnpm, Node con caché y `pnpm install --frozen-lockfile`) para no repetirla en cada job.
- Los jobs que despliegan dependen de todos los anteriores.

```yaml
component-tests:
  strategy:
    fail-fast: false
    matrix:
      shard: [1, 2, 3, 4]
  steps:
    - uses: actions/checkout@v7
    - uses: ./.github/actions/setup
    - run: pnpm vitest run --shard=${{ matrix.shard }}/${{ strategy.job-total }}

test: # nombre del check requerido
  if: always()
  needs: [typecheck, domain-tests, component-tests, build]
  runs-on: ubuntu-latest
  steps:
    - env:
        RESULTS: ${{ toJSON(needs) }}
      run: |
        failed=$(echo "$RESULTS" | jq -r '[to_entries[] | select(.value.result != "success") | .key] | join(", ")')
        if [ -n "$failed" ]; then echo "::error::Fallaron o no terminaron: $failed"; exit 1; fi
```

## 6. Cuántos shards

Vitest ordena los archivos por un hash de la ruta y da a cada shard la misma cantidad, sin mirar la duración: un shard puede quedar con varios archivos pesados. Elegir la cantidad con las duraciones medidas en el paso 1:

- Simular el reparto para 2 a 6 shards (o correr cada configuración) y comparar el shard más cargado contra el promedio. El tiempo de pared lo marca ese shard.
- Más shards no siempre es mejor: cada uno paga su propia instalación y arranque, y el desbalance puede crecer.
- Referencia: en Rumbora, con 4 shards el más cargado quedaba un 12 % arriba del promedio, contra 18 % con 3 y 40 % con 6; se eligieron 4.
- Volver a medir cuando la suite crece o cambia de forma.

## 7. Cachés de Vitest y Node

Un runner de CI arranca vacío, así que una caché solo ayuda si el workflow la guarda entre corridas.

- **Módulos transformados.** Desde Vitest 5, `fsModuleCache` viene activado y guarda en `node_modules/.vitest-cache`. En Vitest 4 era `experimental.fsModuleCache` y había que activarlo: conviene actualizar antes que configurarlo.
- **Bytecode de V8.** `NODE_COMPILE_CACHE=<carpeta>` evita recompilar los módulos. Vitest lo desactiva en los workers con cobertura `v8`.

```yaml
- uses: actions/cache@v6
  with:
    path: |
      node_modules/.vitest-cache
      node_modules/.cache/node-compile-cache
    key: vitest-${{ runner.os }}-${{ matrix.shard }}-${{ hashFiles('pnpm-lock.yaml', 'vitest.config.*') }}-${{ github.sha }}
    restore-keys: vitest-${{ runner.os }}-${{ matrix.shard }}-${{ hashFiles('pnpm-lock.yaml', 'vitest.config.*') }}-
- run: pnpm vitest run --shard=${{ matrix.shard }}/${{ strategy.job-total }}
  env:
    NODE_COMPILE_CACHE: node_modules/.cache/node-compile-cache
```

- Poner el paso después de instalar dependencias, porque la instalación puede recrear `node_modules`.
- Vitest no registra todas las opciones de los plugins y puede reutilizar un módulo viejo. Por eso la clave incluye el lockfile y la config. Ante un resultado raro, `vitest --clearCache`.
- Medir una corrida con la caché ya guardada contra una sin ella, contando lo que tarda en bajar y subir. Si `import` pesa poco en el resumen, no conviene.

## 8. Typecheck, lint y formato

Si la medición muestra que pesan, atacarlos antes que los tests: es un cambio más chico y no toca la suite. Conservar la herramienta rápida que el proyecto ya usa; si no usa ninguna, elegir con esta tabla y fijar la última versión estable.

| Paso | Elegir | Cuándo otra |
| --- | --- | --- |
| Typecheck | `tsrs --noEmit` | `bun check --no-script` si el proyecto ya corre con Bun |
| Lint | `bun lint --no-script --type-aware` si hay una config de ESLint con plugins | `oxlint` con `tsrs` si alcanza con sus reglas nativas |
| Formato | `oxfmt` | `bun fmt --no-script` si el proyecto ya lo usa |

Referencia, medida en diciembre de 2026 en una máquina de 16 hilos: conviene repetirla en el proyecto antes de decidir.

- **Typecheck.** En tres proyectos, `tsc` 7.1.2 tardó entre 0,85 y 2,02 s; `tsrs` 7.1.0, entre 0,32 y 0,71 s, y `bun check` 1.5.0, entre 0,21 y 0,58 s. Con opciones más estrictas, los tres dieron los mismos errores (3.152, 1.374 y 1.881).
- **Lint.** Con `strictTypeChecked` sobre 459 archivos, ESLint tardó 25 s, `bun lint` 1,1 s y `oxlint` con `tsrs` 0,65 s. De 740 hallazgos, `bun lint` perdió 31 de `no-deprecated` y `oxlint` 12 de `no-unused-vars`. Con el preset de `@golfo/lint`, `@oxlint/migrate` dejó afuera 116 reglas, y por eso gana `bun lint`.
- **Formato.** `bun fmt` y `oxfmt` 0.84 tardaron menos de 0,1 s en 865 archivos y solo difirieron en 6 de CSS. Ahí `oxfmt` coincidió con Prettier 3.10 en 5 y `bun fmt`, que sigue a `oxfmt` 0.72, en ninguno.

### Typecheck

`tsrs` es el port a Rust de TypeScript 7.1, hecho por el equipo de oxc. No reemplaza al paquete `typescript`, que siguen usando el editor, ESLint y otras herramientas:

```bash
pnpm add -D --save-exact tsrs@latest
pnpm exec tsrs --noEmit
```

- **No usar `--fast` en el check que bloquea el merge.** Su documentación no promete los mismos errores que TypeScript y tiene casos abiertos en los que se le escapa uno. Sirve para el chequeo local.
- `tsrs --version` dice qué versión de TypeScript replica. Subirlo junto con `typescript` para no chequear con otra versión.
- **Si hace falta el `tsc` oficial 7.1 y el proyecto usa `typescript-eslint`**, mirar antes `npm view typescript-eslint peerDependencies.typescript`. La versión 8.77 pide `<6.1.0`: con npm, pedir TypeScript 7.1 a su lado falla, e instalar sin versión deja la 6 sin avisar. Mientras el rango no incluya la 7, instalar las dos: `tsc` queda en 7.1 y ESLint sigue con la 6.

```json
{
  "devDependencies": {
    "@typescript/native": "npm:typescript@7.1.2",
    "typescript": "npm:@typescript/typescript6@6.0.2"
  }
}
```

- Confirmar con `--version` qué binario corre, y no por lo que dice `package.json`.
- Antes de cambiar la CI, comparar los errores del verificador anterior y del nuevo en cada `tsconfig.json`. Si no hay errores, sumar una opción más estricta por línea de comandos, como `--noUncheckedIndexedAccess`: que los dos salgan limpios no prueba que vean lo mismo.

### Lint

Con el preset de `@golfo/lint`, correr `golfo-lint lint`: la adopción y sus particularidades son de `golfo-lint-adoption` (plugin `golfo-javascript`). En otro proyecto:

- Correr el linter anterior y el nuevo sobre el mismo código y comparar por regla, archivo y línea. Una regla sin implementar deja de aplicarse, a veces sin aviso. `bun lint --doctor` dice cuáles corren y `@oxlint/migrate`, cuáles saltea.
- Mantener ESLint solo para las reglas que se pierdan y que el proyecto necesite, o aceptar la pérdida con el usuario.
- `oxlint --type-aware` usa `tsrs` si está instalado; si no, necesita `oxlint-tsgolint`.

### Formato

Rara vez pesa en la CI. Cambiar de formateador reescribe archivos: hacerlo en un commit propio, sin otros cambios, y correrlo con `--check` en la CI. `oxfmt --migrate prettier` pasa la config existente.

## 9. Comprobar que corren los mismos tests

Dividir la suite en projects, jobs o shards puede dejar un archivo afuera o correrlo dos veces, y todo queda verde. Después de cada cambio, generar un reporte por shard o job y compararlos con el de antes usando [`check-suite-parity.mjs`](../scripts/check-suite-parity.mjs):

```bash
node <skill>/scripts/check-suite-parity.mjs --before before.json \
  --after shard-1.json --after shard-2.json \
  --rename .test.ts=.node.test.ts
```

- Sale con 1 si un archivo dejó de correr (`SUITE001`) o corre de más (`SUITE002`), o si un test desapareció (`SUITE003`), quedó salteado (`SUITE004`) o empezó a fallar (`SUITE005`), o si el archivo falla fuera de sus tests, por ejemplo en un `afterAll` (`SUITE006`). El reporte no incluye los errores no capturados: exigir también que Vitest salga con 0. Corregir y repetir hasta que salga con 0.
- `--rename` empareja los archivos renombrados para el project `logic`. `--root <carpeta>` saca el prefijo de las rutas cuando las corridas usaron carpetas distintas, como la máquina local y la CI.
- Comparar corridas del mismo código: un test agregado o borrado en otro commit también aparece como diferencia.

## 10. Costo

Más runners bajan el tiempo de pared pero suben los minutos facturables: cada job paga checkout, instalación y arranque. En Rumbora el run pasó de 1 runner a 8. En un repo chico, o con un plan de minutos ajustado, puede no convenir: decirlo en el reporte y dejar que el usuario decida.

## 11. Lo que no se hace

- **Nunca borrar, saltear (`.skip`, `--exclude`) ni achicar tests para ganar tiempo.** Tienen que correr los mismos tests antes y después, y lo comprueba el [paso 9](#9-comprobar-que-corren-los-mismos-tests).
- No subir timeouts ni reintentos para tapar tests lentos o inestables.
- Del artículo «Cómo bajamos nuestro CI de +72 a 16 minutos con 81.000 tests», cambiar de runtime (Bun), mover la base a RAM o bajar el costo de bcrypt en tests dependen del stack: aplican solo si el proyecto tiene ese cuello de botella medido.

## 12. Reporte

Cerrar con los números medidos, no estimados:

- Antes y después del tiempo de CI (varias corridas) y, si cambió, del local.
- Resultado de `check-suite-parity.mjs`, con la cantidad de archivos y tests de antes y de después.
- Versiones usadas de Vitest, Node y de cada herramienta que cambió.
- Qué palancas se aplicaron, cuáles se probaron y se descartaron con su medición (por ejemplo `threads`), y cuáles quedan pendientes (por ejemplo arreglar la filtración para `isolate: false` en jsdom).
- Costo en runners o minutos si se sumaron jobs.

Resultado de referencia: Rumbora pasó de 4–4,5 min a ~1 min 37 s de CI (tres corridas: 1:39, 1:36 y 1:37) corriendo los mismos 628 tests.
