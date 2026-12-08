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

La estimación corresponde a **un día ya pasado cuyo dato AEMET aún no ha publicado**; no es un pronóstico de mañana. Desde `analysis/`, sustituye los marcadores por los UUID de los runs de adquisición:

```powershell
.\.venv\Scripts\python -m glea.estimate --run <uuid_del_run_nuevo>
.\.venv\Scripts\python -m glea.estimate --verify --run <uuid_del_run_mas_reciente>
```

La emisión usa los siete días hasta el último con ambas temperaturas numéricas. Estima dos días después de ese corte y sitúa la publicación aproximada cuatro días después de la fecha estimada. No reentrena: informa de Ridge-M1, HGB-M1 y M0 con el MAE de test de cada uno. Si falta algún dato de la ventana, no retrocede a otra.

En `reports/estimates/`, los tres registros JSONL solo añaden líneas:

- `estimates.jsonl`: una emisión por run y fecha objetivo. `inputs` es una lista ordenada de `{date, tmin, tmax}`; `predictions` contiene listas por variable de `{model, family, predicted_c, typical_error_c, extreme_warning}`. `family` es `null` para M0.
- `attempts.jsonl`: fecha del intento, run, corte, objetivo y motivo si faltan datos para emitir. Las nuevas líneas incluyen `reason_code` (`missing_input` o `no_published_data`) y `missing`: lista de `{date, variables}` ordenada por fecha, vacía si no hay ningún día con ambas observaciones.
- `verifications.jsonl`: una verificación por `estimate_id` cuando el run contiene ambas temperaturas observadas. `observed_c` contiene `tmin` y `tmax`; `absolute_errors_c` contiene listas por variable de `{model, family, abs_error_c}`. Si falta una observación, la emisión sigue pendiente.

`glea.export_viewer` lee las emisiones, verificaciones e intentos sin modificar los registros. Publica con el resto del visor `reports/viewer/v1/estimates/{tmin,tmax}/history.json` (emisiones en orden descendente y el mismo `lastAttempt` para ambas variables) y `latest.json` (solo si hay emisiones). Sin emisiones ni intentos fallidos, cada historial contiene `{"estimates":[],"lastAttempt":null}`. Una verificación duplicada o sin emisión, o un intento sin `reason_code`, impiden publicar y dejan intacta la salida anterior.

## Salidas y pruebas

- `reports/`: auditoría, datasets, resumen de descartes, selección, protocolo congelado, resultados y predicciones del test, y registro de ejecución en UTC.
- `figures/`: residuos de Ridge en el tiempo, predicción frente a observación de Ridge-M1 (`FIGURE_MODEL`) para ambas temperaturas y correlaciones de retardos calculadas solo con entrenamiento. El pie de la figura identifica Ridge-M1 como el modelo recomendado e indica que Ridge-M2 es visualmente indistinguible.

Las pruebas con pytest no necesitan conexión a la base de datos:

```powershell
.\.venv\Scripts\python -m pytest -q
```
