# Auditoría: partición de validación en el visor

Fecha: 2026-12-08 · Especificación: [`2026-12-08-especificacion-visor-validacion.md`](2026-12-08-especificacion-visor-validacion.md), que complementa [`2026-12-08-especificacion-api-visor.md`](2026-12-08-especificacion-api-visor.md) · Implementa: OpenCode (lotes 1–3) · Orquesta y audita: Claude Code · Decide: Rafael López

Resultado: la lista de la sección 6 está en verde, con `npm run test:e2e` 12/12 en modo `mock` (incidencia 2). Quedan pendientes los criterios de aceptación de la sección 5 en modo HTTP, que comprueba el alumno.

## 1. Lista de auditoría (sección 6)

| Punto | Estado | Evidencia |
|---|---|---|
| Hashes de ficheros congelados idénticos; ninguna fila de test leída | OK | El auditor guardó los SHA-256 antes del lote 1. **Sin cambios:** los 15 ficheros congelados (protocolo, `test_*`, `validation.csv`, `selected.json`, `dataset_*.csv`, `post_metrics.*`, `explore_*`), los 4 de `docs/viewer/` y los 8 cuerpos de test de la exportación, byte a byte. **Cambio previsto:** solo `runs.json` (`splits: ["validation","test"]`). En los cálculos nuevos no entra ninguna fila de test: los registros de la BD se filtran a 2022-01-01…2023-12-31 justo después de leerlos y las filas del modelo salen de `models.load_dataset`, que ya descarta el test. Hay prueba para ello. |
| Las comprobaciones de MAE/RMSE/N frente a `validation.csv` pasan | OK | Son 10 comprobaciones: M0, Ridge-M1/M2 y HGB-M1/M2, por cada objetivo. La especificación habla de 8; las 2 de más corresponden a M0. Diferencia máxima: 4,4·10⁻¹⁶. El ajuste usa `models._fit`, la misma función que la selección, solo con `train` y con los hiperparámetros de `selected.json`. No se usa `models.refit`. Además, el auditor recalculó por su cuenta las cifras desde los JSON y coinciden con `validation.csv`. |
| Los cuerpos nuevos validan contra el OpenAPI | OK | El auditor validó por su cuenta los 8 cuerpos nuevos y `runs.json` con `jsonschema` (Draft 2020-12, `$ref` sobre el OpenAPI completo). Cada `predictions.json` de validación tiene 730 fechas únicas y ordenadas, del 2022-01-01 al 2023-12-31; `period` y `context.split` son correctos. |
| `test-all.ps1`, `pytest` y pruebas del frontend en verde; evidencias guardadas | OK, salvo e2e | **Java:** `Tests run: 370, Failures: 0, Errors: 0, Skipped: 0`, `BUILD SUCCESS` (`ViewerControllerTest` 64/64), repetido por el auditor. La evidencia está en `weather/docs/evidence/2026-12-08-suite-visor-validacion.txt`, sin coincidencias de credenciales. **Python:** `92 passed` (`analysis/reports/pytest.txt`), repetido por el auditor. **Frontend:** `test:contract` 6/6, `npm test` 14/14 y `npm run build` correcto, todo repetido por el auditor. El build da dos avisos CommonJS de `ajv` que ya existían. `test:e2e` no se ejecutó (incidencia 2). |
| Informe | OK | Este documento. |

## 2. Decisión del alumno: opción (b), observaciones reales

Está anotada en la sección 2 de la especificación.

- **Observaciones:** `observedC` se lee de la BD mediante `db.py` sin cambios (solo `SELECT`, conexión de solo lectura, rechazo de `_test`, run `755bbf9d…`).
- **Coherencia:** en las fechas comunes, el valor de la BD coincide exactamente con el `target` del CSV del dataset. Si no coincidiera, se lanza un error y no se exporta nada; hay prueba para ello.
- **Predicciones:** M0, M1 y M2 solo se rellenan en las fechas comunes.

Recuento por objetivo de las 730 fechas de validación (es el mismo para Ridge y HGB):

| Objetivo | Fechas comunes (con predicciones) | Con observación real pero predicciones `null` (no comunes) | Sin observación real (`observedC` `null`) |
|---|---:|---:|---:|
| tmin | 604 | 119 | 7 |
| tmax | 603 | 120 | 7 |

Las fechas sin observación coinciden con los objetivos ausentes de la auditoría de datos en 2022–2023. Las fechas no comunes se deben sobre todo a los retardos de `prec` sin dato en 2022.

## 3. Cifras de validación publicadas

MAE en °C (`n` de modelos y comparaciones: 604 en tmin, 603 en tmax):

| Experimento | Objetivo | M0 | M1 | M2 |
|---|---|---:|---:|---:|
| Ridge | tmin | 1,6916 | 1,4483 | 1,4479 |
| Ridge | tmax | 2,5474 | 2,3421 | 2,3404 |
| HGB | tmin | 1,6916 | 1,4744 | 1,4592 |
| HGB | tmax | 2,5474 | 2,4117 | 2,4101 |

Coinciden con los valores de la sección 5 de la especificación.

## 4. Cambios por lote

| Lote | Cambios |
|---|---|
| 1 (Python) | `export_viewer.py` publica los cuerpos de validación (ajuste con `train`, comprobaciones frente a `validation.csv` y frente a la BD), `runs.json` declara las dos particiones, se añaden pruebas y el README se actualiza. |
| 2 (Java) | En `ViewerController` ya no hay un 404 fijo para `validation`: se sirve el fichero si existe. Si falta el fichero de un run conocido, la respuesta es 404 (antes, 500). `/runs` filtra por las `splits` que declara cada run (antes solo devolvía runs con `test`). `ViewerControllerTest` pasa de 59 a 64 casos. |
| 3 (Angular) | Etiquetas «Validación · usada para elegir hiperparámetros» y «Test reservado · evaluado una vez» en el selector y en la cabecera de Evaluación. `runId` vacío cuando la lista de runs queda vacía (rótulo `—`). Pruebas en `app.spec.ts`. Ficheros: `app.html`, `app.ts`, `evaluation.html` y `app.spec.ts`. |

## 5. Concreciones del orquestador

1. **`/runs` con validación.** Sin este cambio, la validación seguiría saliendo vacía en el visor. No estaba en la sección 3, pero es necesario para cumplir la sección 1.
2. **Fichero ausente.** La respuesta pasa a ser 404 en cualquier partición, como pide la sección 3. Esto sustituye la concreción 1 de la auditoría de la API (500).
3. **Lo que no cambia en el frontend.** Se conservan tal cual tus cambios sin commit en `frontend/public/config.json`, `src/app/format.ts` y `src/app/panels.spec.ts`; OpenCode no los tocó, y sus hashes se han comprobado.

## 6. Incidencias

1. **Servidor anterior en ejecución.** Durante la auditoría había procesos escuchando en `:8080` y en `127.0.0.1:4200`. No se han detenido. El servidor `--serve` que ocupa `:8080` se arrancó antes del lote 2, así que todavía no sirve validación: hay que reiniciarlo para la verificación de la sección 5.
2. **`npm run test:e2e`: 10/12 en verde, ejecutado por el alumno.**
   - *Primer intento de OpenCode:* el puerto 4200 estaba ocupado por el `npm start` del alumno. Nadie detuvo ese proceso.
   - *Primer intento del alumno:* faltaba el navegador de Playwright 1.65.2. El alumno lo instaló con `npx playwright install chromium`, que se instala fuera del repositorio.
   - *Segundo intento:* 10 pruebas en verde. Las 2 que fallan son `demo: chart, filters…` (desktop y mobile): esperan el aviso «Datos simulados», pero reciben «Modo HTTP · Evaluación retrospectiva…».
   - *Causa, comprobada en el código:* esa prueba no intercepta `config.json` (las HTTP sí, en `viewer.spec.ts:50`), así que carga el fichero real. `frontend/public/config.json` está en `"mode": "http"`, que es un cambio local del alumno para la verificación HTTP; en el último commit está en `"mode": "mock"`.
   - *Conclusión:* el fallo no viene del lote 3.
   - *Confirmación del alumno:* con `config.json` en `mock`, `npm run test:e2e` da **12/12 en verde** (desktop y mobile, 8,3 s).
   - *Recomendación:* no hacer commit de `config.json` en modo `http`.
3. **Uso de `git` por el auditor:** solo `status` y `diff` (lectura).

## 7. Pendiente del alumno

- **Sección 5:** reiniciar `--serve` y comprobar en modo HTTP los criterios de aceptación.
- **Commits.** Siguen sin commit:
  - La parte Java de la API del visor (`pom.xml`, `WeatherApplication`, `GleaWeatherCommand`, `application.properties`, el paquete `viewer`, sus pruebas y las dos evidencias).
  - Los cambios de este encargo en `analysis/` y `frontend/`.
  - Este informe, el de la API y la especificación.
