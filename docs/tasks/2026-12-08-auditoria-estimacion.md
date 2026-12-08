# Auditoría: estimación con los últimos datos publicados (verificación diferida)

Fecha: 2026-12-08 · Especificación: [`2026-12-08-especificacion-estimacion.md`](2026-12-08-especificacion-estimacion.md) · Implementa: OpenCode (lotes 1–5) · Orquesta y audita: Claude Code · Decide: Rafael López

Resultado: la lista de la sección 9 está en verde, salvo dos cosas:
- `npm run test:e2e` queda en 10/14 por una causa de entorno ajena al encargo (incidencia 2).
- Falta la ejecución real de la sección 8, que hace el alumno.

## 1. Lista de auditoría (sección 9)

| Punto | Estado | Evidencia |
|---|---|---|
| Hashes de ficheros congelados y del run de entrenamiento intactos | OK | El auditor guardó los SHA-256 antes del lote 1 y los comprobó tras cada lote con `sha256sum -c`. **Sin cambios:** los 15 ficheros congelados (protocolo, `test_*`, `validation.csv`, `selected.json`, `dataset_*.csv`, `post_metrics.*`, `explore_*`), los 40 ficheros RAW del run `755bbf9d…` y los 17 cuerpos v1 de `reports/viewer/v1/`, todos byte a byte. **Cambios previstos:** `openapi-v1.json`, `README.md` y `demo.json` de `docs/viewer/` (lote 3). `VERIFICATION.md` no cambia. |
| Modelos finales reproducen el test; manifiesto con hashes | OK | `final_models.py` reajusta los 8 modelos con `models.refit`: Ridge y HGB, M1 y M2, para tmin y tmax. Compara sus predicciones con `test_predictions.csv` con tolerancia 1e-9; si no coinciden, no guarda nada. El auditor comprobó por su cuenta que la diferencia máxima es 7,1·10⁻¹⁵. `models_manifest.json` recoge el SHA-256 de cada `.joblib`, del protocolo y del dataset, además de las versiones y la fecha. `load_final_models()` comprueba esos hashes antes de cargar. |
| Prueba 1 (corte) revisada a mano | OK | La revisión está en `estimate.py`, en las funciones `_issue` y `_features`. `L` es el último día con tmin y tmax numéricos, y `D = L + 2`. La fila de inferencia sale de `dataset.build_from_records(…, calendar_end=D)`, que es la misma función que usa el protocolo. Además, se comprueba uno a uno que `tmin_lag2…8` y `tmax_lag2…8` corresponden a `L … L−6`, así que nada de `D−1` ni de `D` entra como entrada. La prueba usa una serie sintética en la que cada valor es el ordinal de su día. |
| Registro de solo añadir comprobado | OK | Los tres `.jsonl` (`estimates`, `attempts`, `verifications`) se abren solo en modo `"a"` y reciben una línea completa por escritura. Las pruebas comprueban cuatro cosas: el SHA-256 del prefijo del fichero se conserva tras una segunda emisión; una emisión duplicada no escribe nada y sale con 0; la verificación no altera el hash de `estimates.jsonl` y no se duplica; y una ventana incompleta solo escribe en `attempts.jsonl` y sale con 1. |
| Contrato 1.1.0 aditivo (v1 intacto); README del visor actualizado | OK | El auditor lo comparó con `HEAD`: las tres rutas v1, sus parámetros y los 10 esquemas v1 son idénticos, y en `demo.json` las claves v1 no cambian. Lo nuevo es `info.version` 1.1.0, las rutas `/estimates/latest` y `/estimates`, y los esquemas `EstimateContext`, `Estimate` y `Estimates` (este último con `lastAttempt` obligatorio y nullable, y con el código del motivo como lista cerrada). Los fixtures y los dos `history.json` exportados validan con `jsonschema` contra el OpenAPI completo; esto lo repitió el auditor. El README documenta los endpoints, los códigos 400/404/500, la semántica `L`/`D`/`D+4` y que `horizonDays = 1` es +1 día respecto a `t = L + 1`. |
| Interfaz: ningún texto que presente la estimación como «mañana» | OK | Con `grep` sobre `src/app` (sin contar las pruebas), «mañana» o «pronóstico» aparecen solo en la cabecera literal «… · No es un pronóstico de mañana» y en el banner que ya existía, «No es un pronóstico en directo». Una prueba de vitest lo comprueba. El contrato y el README dicen «not forecasts for tomorrow». |
| Todas las suites en verde; evidencias guardadas; informe | OK, salvo e2e | **Python:** `118 passed` (`analysis/reports/pytest.txt`), repetido por el auditor. **Java:** `Tests run: 426, Failures: 0, Errors: 0, Skipped: 0`, `BUILD SUCCESS` (`ViewerEstimatesTest` 56/56, `ViewerControllerTest` 64/64), repetido por el auditor; evidencia en `weather/docs/evidence/2026-12-08-suite-estimacion.txt`, sin credenciales ni URL. **Frontend:** `test:contract` 15/15, `npm test` 28/28 y `npm run build` correcto, todo repetido por el auditor; el build da los dos avisos CommonJS de `ajv` que ya existían. **e2e:** 10/14, véase la incidencia 2. |

## 2. Cambios por lote

| Lote | Cambios |
|---|---|
| 1 (modelos finales) | Nuevo `glea/final_models.py`. Se crean `analysis/models/` (8 `.joblib` y el manifiesto) y `joblib==1.6.0` en `requirements.txt`; también hay pruebas y una sección en el README. |
| 2 (emisión, registro y verificación) | Nuevo `glea/estimate.py` con `--run` y `--verify --run`, y nuevo `tests/test_estimate.py`; también una sección en el README. Modelos: Ridge-M1 (principal), HGB-M1 y M0. El error típico es el MAE del test (`test_results.csv`). Hay aviso si tmax > 35 °C o tmin < 5 °C. |
| 3 (contrato, exportación y fixtures) | `openapi-v1.json` pasa a 1.1.0. `export_viewer.py` publica `estimates/<variable>/history.json` siempre y `latest.json` solo si hay emisiones, dentro de la misma publicación atómica. Se añaden fixtures `estimates` a `demo.json`, la sección nueva del README del visor y pruebas añadidas a `contract.test.mjs`. `estimate.py` gana dos campos en cada intento fallido: `reason_code` y `missing`. |
| 4 (Java) | `ViewerController` añade `/estimates/latest` y `/estimates`, con 400 si un parámetro falta, se repite o es inválido; 404 si no hay fichero; y 500 si el `context` no coincide o el cuerpo tiene otra forma. `ViewerHttpFilter` admite las dos rutas, devuelve 404 para el resto bajo `/estimates`, y aplica CORS y GET como en v1. Nueva clase `ViewerEstimatesTest`. |
| 5 (Angular) | Pestaña «Estimación»: `estimates.ts`, `.html` y `.css`, con cabecera literal, tarjetas, gráfico SVG con el punto estimado diferenciado, historial y estados. Los adaptadores HTTP y mock validan contra el contrato. `latest` 404 significa «sin emisión». Se aplica la regla de `lastAttempt`. Hay pruebas vitest y una e2e nueva, `tests/e2e/estimates.spec.ts`. |

## 3. Decisiones del alumno durante el encargo

1. **Un fichero por variable.** La exportación genera `estimates/<variable>/latest.json` y `history.json`. Cada cuerpo lleva `context` {`stationId`, `horizonDays`, `variable`}, sin `runId` ni `split`. Los tres parámetros son obligatorios: si falta alguno o es inválido, la respuesta es 400. Si el `context` no coincide, es 500. `horizonDays = 1` significa +1 día respecto al origen `t = L + 1`.
2. **`lastAttempt` en `Estimates`.** Es obligatorio y nullable, y tiene la forma {`attemptedAt`, `reason` {`code`, `date`, `variable`}, `message`}. `/estimates/latest` sigue dando 404 genérico cuando no hay emisión. El visor muestra `lastAttempt` solo si es posterior a la emisión más reciente, o siempre si no hay emisiones.

Las dos están anotadas en las secciones 3.4 y 4 de la especificación.

## 4. Concreciones del orquestador

1. **Motivo estructurado.** Para obtener `reason.code`, `date` y `variable`, `estimate.py` (lote 2) añade a cada intento `reason_code` y `missing`, que es la lista ordenada de {fecha, variables}. El texto anterior pasa a ser `message`. `reason.date` es el primer día al que le falta algo. `reason.variable` es la variable que falta ese día, o `null` si faltan las dos. El mismo `lastAttempt` va en las dos variables, porque cada intento cubre ambas. Un intento sin `reason_code` impide publicar, pero aún no existe ningún registro de intentos.
2. **`/estimates` sin fichero da 404.** La exportación siempre escribe `history.json`; si falta, no hay exportación. Con una exportación sin emisiones, la respuesta es 200 con la lista vacía.
3. **`family` es `null` en M0.** El esquema lo exige con `if`/`then`.
4. **Forma de `verification`.** Vale `null` o {`observedC`, `errors[]` con `absErrorC` por predicción}.

## 5. Incidencias

1. **`config.json` guardado en modo `http`.** El commit `4ad67cf` guardó `frontend/public/config.json` con `"mode": "http"`, a pesar de la recomendación de la auditoría del visor de validación. El auditor lo comprobó con `git show HEAD`. Tiene dos consecuencias:
   - En un clon limpio, el visor arranca contra `localhost:8080`.
   - Fallan las pruebas e2e que no interceptan `config.json`.
2. **`npm run test:e2e`: 10/14.**
   - *Pasan:* las 2 pruebas nuevas de «Estimación» (escritorio y móvil, HTTP interceptado) y las 8 HTTP que ya existían.
   - *Fallan:* `demo: …` (`viewer.spec.ts:57`) y `period errors and keyboard day selection…` (`viewer.spec.ts:143`), en escritorio y móvil.
   - *Causa:* ninguna de las dos intercepta `config.json`, así que cargan el real, que está en modo `http`. La primera espera el banner del modo mock. La segunda necesita una API real en `:8080`.
   - *Por qué la segunda pasaba antes:* había un `--serve` en `:8080` (incidencia 1 de la auditoría del visor de validación). Durante esta auditoría no había nada escuchando en ese puerto, cosa que comprobó el auditor.
   - *Conclusión:* no viene de los lotes del encargo, que no tocan esas pruebas ni `config.json`.
   - *Comprobación pendiente:* con `config.json` en `mock`, se esperan 14/14.
3. **Aviso de Angular en e2e.** Aparece un `NG0913` sobre el tamaño del isotipo, que ya existía y no bloquea nada.
4. **Uso de `git` por el auditor:** solo lectura (`status`, `diff`, `show`, `log`).

## 6. Pendiente del alumno

- **Sección 8, ejecución real:**
  - Descargar el run nuevo con `--download --start=2026-11-01 --end=<mañana>` contra `gleaweather`.
  - Ejecutar `python -m glea.estimate --run <run_id>`.
  - Exportar (`python -m glea.export_viewer` o `run_all.py`).
  - Arrancar `--serve` y abrir la pestaña «Estimación» con datos reales, con capturas.
  - Más adelante, ejecutar `--verify --run <run_más_reciente>`.
- **e2e:** poner `config.json` en `mock` y repetir `npm run test:e2e`; se esperan 14/14. Decidir en qué modo se guarda en el repositorio.
- **Commits:** el lote 1 (`final_models.py`, `models/`, `requirements.txt`) entró en el commit `4ad67cf`. El resto sigue sin commit: `analysis/` (`estimate.py`, la exportación y las pruebas), `docs/viewer/`, `weather/` (el paquete `viewer`, las pruebas y la evidencia), `frontend/` (la pestaña y las pruebas), esta especificación y este informe.
