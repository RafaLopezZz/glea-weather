# Análisis de GleaWeather

El análisis usa el run configurado de la estación 7211B de AEMET. Para regenerar los informes y las figuras sin repetir la evaluación final, ejecuta `run_all.py`.

## Instalación

Desde `analysis/`, con Python 3.11 y PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

La conexión a PostgreSQL toma de `weather/.env` el host y el puerto de `SPRING_DATASOURCE_URL`, y lee `SPRING_DATASOURCE_USERNAME` y `SPRING_DATASOURCE_PASSWORD`. El nombre de la base de datos lo controla `GLEA_DB_NAME` y por defecto es `gleaweather`; no se toma del `.env`. Se rechazan nombres que terminen en `_test`. El análisis solo realiza consultas `SELECT` y no registra credenciales.

## Ejecución

```powershell
.\.venv\Scripts\python run_all.py
```

- **Primera ejecución:** auditoría → dataset → selección en validación → congelación del protocolo → evaluación del test → figuras → análisis posterior. El test de 2024–2025 se evalúa una sola vez, después de congelar el protocolo. No interviene en la selección de modelos.
- **Protocolo ya congelado:** se rehacen la auditoría y el dataset en una carpeta temporal y se comparan los SHA-256 de los dos CSV regenerados con los del protocolo. Si coinciden, se actualizan `audit.md`, `audit.json` y `dataset_summary.json` y se omiten selección, congelación y test. `run_all.py` siempre regenera las figuras a partir de las entradas congeladas en cada ejecución correcta; las figuras no forman parte de la evidencia congelada y no se comprueban sus hashes. Si los hashes de los datasets regenerados no coinciden, el script termina con error, sin copiar informes ni generar figuras. En ambos casos se elimina la carpeta temporal y el resultado queda en `reports/run_log.txt`.

En una ejecución inicial también puedes lanzar los módulos por separado, en este orden:

```powershell
.\.venv\Scripts\python -m glea.audit
.\.venv\Scripts\python -m glea.dataset
.\.venv\Scripts\python -m glea.models
.\.venv\Scripts\python -m glea.evaluate
.\.venv\Scripts\python -m glea.plots
```

`glea.evaluate` congela y evalúa en el mismo comando. Una vez congelado el protocolo, usa `run_all.py` para comprobar la reproducibilidad, o solo `glea.plots` si ya existen los informes y únicamente necesitas las figuras.

Si falta el protocolo pero ya hay datasets, resultados de selección o salidas del test, `run_all.py` no los sobrescribe.

## Análisis posterior al congelado

Para calcular el sesgo, la habilidad frente a M0 y el MAE por estación y en extremos sobre las predicciones existentes, sin conectar a la base de datos ni volver a entrenar:

```powershell
.\.venv\Scripts\python -m glea.post_metrics
```

Los datasets y las predicciones congeladas no se sobrescriben. El módulo comprueba por SHA-256 ambos datasets congelados y también las predicciones si el protocolo registra su hash; si no lo registra, anota el hash calculado sin modificar el protocolo. Solo escribe las salidas `post_*` en `reports/` y `figures/`. Los extremos con menos de 20 fechas se marcan como muestra pequeña y no llevan intervalo de confianza. `run_all.py` ejecuta este paso después de las figuras cuando existe el protocolo congelado. Las métricas nuevas no intervienen en la selección ni en la conclusión principal.

## Análisis posterior por desfase

Mide cuánto cambia la ventaja sobre la persistencia cuando la fecha estimada D se aleja de la última fecha con datos L (desfase `k = D − L`, en días naturales). Desde `analysis/`:

```powershell
.\.venv\Scripts\python -m glea.horizons
```

Para cada k ∈ {2, 3, 4, 5} se construye un dataset con entradas L, L−1, …, L−6 y se entrena un modelo directo que estima D. No es recursivo: nunca usa la estimación de un día intermedio. Solo se evalúan M0(k) (el valor observado en D − k) y M1, con Ridge y HGB. Se aplica la regla de ausentes del protocolo: las fechas sin precipitación en la ventana también se descartan, aunque M1 no la use. La selección usa la rejilla congelada en validación; los modelos se reajustan con entrenamiento y validación y se hace una única evaluación en test por k. Con k = 2, el comando exige reproducir el dataset, los hiperparámetros y las métricas del test congelado (tolerancia de 1e-9).

Las salidas están en `reports/posthoc-horizons/`: `horizons.csv` (k, variable, modelo, N, MAE, RMSE, habilidad frente a M0, y ΔMAE M1 − M0 con su IC del 95 % por bootstrap pareado), `horizons.md`, `horizons.json`, `selection.csv`, `predictions.csv` y `lead_contrasts.csv`. Este último compara k = 5 con k = 2 sobre las fechas comunes, con bootstrap pareado: el cambio de habilidad de Ridge-M1 y la diferencia entre lo que crece el MAE de M0 y lo que crece el de Ridge-M1. Los doce modelos finales de k = 3, 4 y 5 (`<objetivo>-<familia>-M1-k<k>.joblib`) se registran con `lead_days` y su SHA-256 en `models/models_manifest_posthoc.json`, cuya cabecera indica que son de un análisis posterior al congelado. `models/models_manifest.json` no cambia: los modelos de k = 2 solo salen de ese manifiesto, los de k ≥ 3 solo del posterior, y ningún modelo puede aparecer en los dos. `run_all.py` ejecuta este paso al final y después verifica ambos manifiestos. Si las salidas ya existen, solo comprueba que el resultado regenerado coincide byte a byte y que los modelos conservan su hash.

## Figuras con narrativa

Desde `analysis/`, sin conectar a la base de datos ni reajustar modelos:

```powershell
.\.venv\Scripts\python -m glea.story
```

Genera siete figuras (F1–F7) a partir de `audit.json`, `test_predictions.csv`, `test_results.csv` y `posthoc-horizons/`. El título de cada figura enuncia la conclusión, el subtítulo indica el periodo y N, y el pie cita la fuente. Los intervalos se calculan por bootstrap sobre las predicciones ya publicadas, con los mismos B y semilla que el protocolo. Las salidas están en `reports/figures/story/`: SVG para la web, PNG de 1600 × 900 para diapositivas y memoria, e `index.json` (id, orden, sección, título, subtítulo, pie, ficheros y SHA-256), validado contra `docs/viewer/story-index.schema.json`. `run_all.py` regenera las figuras al final. No forman parte de la evidencia congelada, así que sus hashes se registran en `index.json` y no se comprueban.

## Exploración de precipitación y rejilla HGB

Desde `analysis/`, ejecuta este análisis por separado del protocolo:

```powershell
.\.venv\Scripts\python -m glea.explore
```

Selecciona los hiperparámetros por validación cruzada temporal dentro del entrenamiento y mide solo en validación, sobre las mismas fechas para M0, M1, M2 y M3 por objetivo. M3 añade la racha seca y dos acumulados estrictos de precipitación (30 y 90 días, sin imputación). Consulta `reports/explore_results.md` para ver la cobertura y las comparaciones. Solo se crean salidas `explore_*`; no se sobrescriben informes existentes. No forma parte de `run_all.py`, no usa el test ni modifica la conclusión principal.

## Exportación del visor

Con el protocolo congelado, `run_all.py` exporta los datos del visor después de `post_metrics`. También puedes generar solo la exportación desde `analysis/`, sin volver a evaluar el test:

```powershell
.\.venv\Scripts\python -m glea.export_viewer
```

`reports/viewer/v1/` contiene el catálogo de experimentos y las predicciones y evaluaciones de Tmin y Tmax de Ridge y HGB para validación y test.

- **Validación (2022–2023):** las observaciones se leen de PostgreSQL en modo de solo lectura y se contrastan con el dataset en las fechas comunes. Los modelos se ajustan solo con entrenamiento (2010–2021) y los hiperparámetros elegidos. Solo se publican predicciones en las fechas comunes del protocolo, aunque haya observaciones en otras fechas. Las métricas se contrastan con `validation.csv`.
- **Test (2024–2025):** se reutilizan las predicciones congeladas y las métricas se contrastan con `test_results.csv`.

El exportador comprueba los hashes de entrada y valida todos los cuerpos contra el OpenAPI antes de publicarlos. Las observaciones y predicciones ausentes se representan como `null`.

## Modelos finales para la estimación

Desde `analysis/`, con los informes congelados y sin conexión a la base de datos:

```powershell
.\.venv\Scripts\python -m glea.final_models
```

El comando reajusta Ridge y HGB (M1 y M2 para Tmin y Tmax) con entrenamiento y validación y los hiperparámetros congelados. Solo publica `models/` si los ocho modelos reproducen `reports/test_predictions.csv` por fecha y objetivo, con una tolerancia absoluta de `1e-9 °C`. `models/models_manifest.json` recoge la procedencia, las columnas de entrada, las versiones, los SHA-256 y la diferencia máxima por modelo.

Si `models/` ya existe, se comprueba su integridad y se reutiliza sin sobrescribirlo. Carga solo modelos y manifiestos de confianza: comprobar los hashes no autentica su origen.

## Emitir y verificar estimaciones

La estimación es para **hoy y mañana** con los últimos datos que AEMET ha publicado. **No es un pronóstico oficial.** Desde `analysis/`, sustituye los marcadores por los UUID de los runs de adquisición:

```powershell
.\.venv\Scripts\python -m glea.estimate --run <uuid_del_run_nuevo>
.\.venv\Scripts\python -m glea.estimate --verify --run <uuid_del_run_mas_reciente>
```

T es la fecha actual en Europe/Madrid y L, la última fecha con Tmin y Tmax numéricas, común a las dos variables. Para cada objetivo D ∈ {T (`today`), T + 1 (`tomorrow`)}, el desfase es k = D − L:

- k ∈ {2, 3, 4, 5}: se emite con el modelo directo de ese k. El de k = 2 sale de `models/models_manifest.json` y los de k ≥ 3, de `models/models_manifest_posthoc.json`. El error típico de cada modelo es su MAE de test para ese k: `test_results.csv` para k = 2 y `posthoc-horizons/horizons.csv` para k ≥ 3. También se aplica a M0, el valor observado en L.
- k = 1 o k > 5: no se emite (`lead_not_supported`).
- k ≤ 0: no se emite (`already_observed`), porque el dato de D ya está publicado.
- Si falta cualquier valor de la ventana L−6…L, no se emite ningún objetivo (`missing_input`) y no se retrocede a otra ventana.

No reentrena. El comando termina con error solo si no emite ningún objetivo, y no se puede emitir dos veces para el mismo run, la misma fecha objetivo y el mismo rol. Ridge-M1 es el modelo de referencia (`reference_model`).

En `reports/estimates/`, los tres registros JSONL solo añaden líneas y se escriben en LF:

- `estimates.jsonl`: una emisión por run, fecha objetivo y rol. Desde el contrato 1.2.0 incluye `contract_version`, `target_role`, `lead_days`, `reference_model`, `models_manifest_file` y `models_manifest_sha256`. `inputs` es una lista ordenada de `{date, tmin, tmax}`; `predictions` contiene listas por variable de `{model, family, predicted_c, typical_error_c, extreme_warning, model_sha256}`. `family` y `model_sha256` son `null` para M0. La primera emisión (8-dic, 17:28:40 UTC) es anterior a 1.2.0 y no tiene rol ni desfase.
- `attempts.jsonl`: fecha del intento, run, corte, objetivo, rol, desfase y motivo cuando no se emite. `reason_code` es `missing_input`, `no_published_data`, `lead_not_supported` o `already_observed`; `missing` es la lista de `{date, variables}` ordenada por fecha, vacía salvo con `missing_input`.
- `verifications.jsonl`: una verificación por `estimate_id` cuando el run contiene ambas temperaturas observadas. `observed_c` contiene `tmin` y `tmax`; `absolute_errors_c` contiene listas por variable de `{model, family, abs_error_c}`. Si falta una observación, la emisión sigue pendiente.

`glea.export_viewer` lee las emisiones, verificaciones e intentos sin modificar los registros. Publica con el resto del visor `reports/viewer/v1/estimates/{tmin,tmax}/history.json` (emisiones en orden descendente y el mismo `lastAttempt` para ambas variables) y `latest.json` (solo si hay emisiones). Sin emisiones ni intentos fallidos, cada historial contiene `{"estimates":[],"lastAttempt":null}`. Una verificación duplicada o sin emisión, o un intento sin `reason_code`, impiden publicar y dejan intacta la salida anterior. Cada cuerpo incluye `leadDays`, `targetRole`, `referenceModel` y el `modelSha256` de cada predicción, que se comprueban contra el manifiesto registrado en la emisión. Si el manifiesto no conserva el hash registrado, no se publica. `targetRole` solo puede ser `null` en emisiones anteriores a 1.2.0, con `issued_at` igual o anterior a 2026-12-08T17:28:40.059969Z.

## Salidas y pruebas

- `reports/`: auditoría, datasets, resumen de descartes, selección, protocolo congelado, resultados y predicciones del test, y registro de ejecución en UTC.
- `figures/`: residuos de Ridge en el tiempo, predicción frente a observación de Ridge-M1 (`FIGURE_MODEL`) para ambas temperaturas y correlaciones de retardos calculadas solo con entrenamiento. El pie de la figura identifica Ridge-M1 como el modelo recomendado e indica que Ridge-M2 es visualmente indistinguible.

Los ficheros de texto cuyo SHA-256 se registra en otro fichero (datasets, protocolo, predicciones del test, manifiestos, `posthoc-horizons/` y SVG de `figures/story/`) se escriben siempre en CRLF con `glea/textio.py`, sea cual sea el sistema operativo. Los registros `estimates/*.jsonl` se escriben en LF. `tests/test_line_endings.py` comprueba los hashes registrados y estos finales de línea.

Las pruebas con pytest no necesitan conexión a la base de datos:

```powershell
.\.venv\Scripts\python -m pytest -q
```
