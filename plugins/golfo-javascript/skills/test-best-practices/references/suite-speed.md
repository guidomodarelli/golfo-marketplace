# Acelerar una suite de tests lenta (Vitest y CI)

Guía para bajar el tiempo de una suite de Vitest y del job de CI que la corre, sin perder cobertura. La regla central: **medir antes de tocar y medir después**. Cada palanca de abajo ayuda en unos proyectos y empeora otros; solo la medición dice cuál conviene.

## Contenido

1. [Medir antes de tocar](#1-medir-antes-de-tocar)
2. [Sacar de jsdom los tests sin DOM](#2-sacar-de-jsdom-los-tests-sin-dom)
3. [`isolate: false` en jsdom](#3-isolate-false-en-jsdom)
4. [`pool`: `forks` o `threads`](#4-pool-forks-o-threads)
5. [CI: jobs paralelos y shards](#5-ci-jobs-paralelos-y-shards)
6. [Cuántos shards](#6-cuántos-shards)
7. [Costo](#7-costo)
8. [Lo que no se hace](#8-lo-que-no-se-hace)
9. [Reporte](#9-reporte)

## 1. Medir antes de tocar

Antes de cambiar config o workflow, juntar estos números y dejarlos escritos (en el PR o en el reporte):

- **Duración por archivo y por suite.** `vitest run --reporter=json --outputFile=vitest-report.json` deja la duración de cada archivo (`testResults[].startTime`/`endTime`); ordenarlos y mirar el top 10. El resumen de `vitest run` separa además `transform`, `setup`, `collect`, `tests` y `environment`: si `environment` y `setup` pesan más que `tests`, el costo está en levantar jsdom y el setup por archivo, no en los tests.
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
      extends: true,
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
    - uses: actions/checkout@v6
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

Vitest reparte los archivos entre shards por un hash de la ruta, no por duración: un shard puede quedar con varios archivos pesados. Elegir la cantidad con las duraciones medidas en el paso 1:

- Simular el reparto para 2 a 6 shards (o correr cada configuración) y comparar el shard más cargado contra el promedio. El tiempo de pared lo marca ese shard.
- Más shards no siempre es mejor: cada uno paga su propia instalación y arranque, y el desbalance puede crecer.
- Referencia: en Rumbora, con 4 shards el más cargado quedaba un 12 % arriba del promedio, contra 18 % con 3 y 40 % con 6; se eligieron 4.
- Volver a medir cuando la suite crece o cambia de forma.

## 7. Costo

Más runners bajan el tiempo de pared pero suben los minutos facturables: cada job paga checkout, instalación y arranque. En Rumbora el run pasó de 1 runner a 8. En un repo chico, o con un plan de minutos ajustado, puede no convenir: decirlo en el reporte y dejar que el usuario decida.

## 8. Lo que no se hace

- **Nunca borrar, saltear (`.skip`, `--exclude`) ni achicar tests para ganar tiempo.** La cantidad de tests tiene que ser la misma antes y después; comprobarla en el resumen de Vitest.
- No subir timeouts ni reintentos para tapar tests lentos o inestables.
- Del artículo «Cómo bajamos nuestro CI de +72 a 16 minutos con 81.000 tests», cambiar de runtime (Bun), mover la base a RAM o bajar el costo de bcrypt en tests dependen del stack: aplican solo si el proyecto tiene ese cuello de botella medido.

## 9. Reporte

Cerrar con los números medidos, no estimados:

- Antes y después del tiempo de CI (varias corridas) y, si cambió, del local.
- Cantidad de tests antes y después (tiene que ser la misma).
- Qué palancas se aplicaron, cuáles se probaron y se descartaron con su medición (por ejemplo `threads`), y cuáles quedan pendientes (por ejemplo arreglar la filtración para `isolate: false` en jsdom).
- Costo en runners o minutos si se sumaron jobs.

Resultado de referencia: Rumbora pasó de 4–4,5 min a ~1 min 37 s de CI (tres corridas: 1:39, 1:36 y 1:37) corriendo los mismos 628 tests.
