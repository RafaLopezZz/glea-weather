# Encargo Python: auditoría, dataset, M0/M1/M2 y evaluación (KAN-13, 14, 15, 16, 17)

Fecha: 2026-12-08 · Decide: Rafael López · Implementa: OpenCode · Orquesta y audita: Claude Code
Plan B (entrega 11-12-2026 09:59). Única especificación: si algo no está aquí, se para y se pregunta.

## 0. Reglas que no se negocian
- NO ejecutar `git`. NO leer, imprimir ni registrar contraseñas (`weather/.env`). Ningún log ni informe contiene credenciales ni URLs con contraseña.
- NO tocar nada fuera de `analysis/` (ni `weather/`, ni `data/raw/`, que es inmutable).
- Python solo **lee** PostgreSQL (`SELECT`). Nunca escribe en la BD.
- Base de datos: `gleaweather` (real). **Nunca** `gleaweather_test`.
- El **test (2024–2025) se usa una sola vez**, después de congelar el protocolo (sección 5). Ninguna decisión (hiperparámetros, variables, preprocesado) mira el test.
- Toda transformación aprendida (escalado, etc.) se ajusta **solo** con la partición de entrenamiento correspondiente (usar `Pipeline` de scikit-learn).
- Semillas fijas (`random_state=42`). Resultados reproducibles.
- Comentarios y docstrings en español; nombres de código en inglés.
- Los ficheros de terceros no se editan.

## 1. Decisiones del alumno (8-12)
1. **Fuente:** PostgreSQL, `weather_records` del run `755bbf9d-e888-4825-b2f0-a8e39cb4b9b6` (flujo completo Java → PostgreSQL → Python). La auditoría contrasta los recuentos con `data/raw/7211B/<run_id>/manifest.json`.
2. **Corte retrospectivo (opción B):** `origin_cutoff` = día t a las 07:00 UTC; objetivo = `tmin` y `tmax` de **D = t+1**. Entradas: **solo días etiquetados ≤ t−1**, es decir, ≤ D−2. Motivo: simétrico para todas las variables (aísla el efecto de la lluvia), cumple el objetivo 5 y es válido sea cual sea la convención exacta del intervalo 07→07 de `prec`. Retraso de publicación de 4 días de AEMET = limitación documentada (experimento retrospectivo).
3. **Variables** (en función de la fecha objetivo D):
   - M1: `tmin` y `tmax` de D−2 … D−8 (7 retardos cada una) + `sin`/`cos` del día del año de D.
   - M2: M1 + `prec` de D−2 … D−8.
   - M0 (persistencia, mismo corte): `ŷ_tmin(D) = tmin(D−2)`, `ŷ_tmax(D) = tmax(D−2)`.
   - `Acum`, `Ip`, `Varias`, cualquier texto no numérico y los huecos → **ausente (NaN), nunca cero**. (`Ip` no aparece en el corpus; regla conservadora documentada.)
   - **Fechas comunes:** por cada objetivo, una fila D entra si el objetivo y **todas las variables de M2** están presentes. M0, M1 y M2 se evalúan sobre exactamente las mismas fechas.
4. **Particiones por fecha objetivo D:** entrenamiento 2010–2021, validación 2022–2023, test 2024–2025. Sin solape.
5. **Modelos y métricas:** Ridge y `HistGradientBoostingRegressor`, cada uno en M1 y M2, más M0. MAE principal, RMSE complementaria. **ΔMAE = MAE(M2) − MAE(M1)** por familia y objetivo, con IC 95 % por **bootstrap pareado** sobre las fechas del test (B = 2000, semilla 42). Si el IC incluye 0 → "sin mejora demostrable".

## 2. Estructura
```
analysis/
  requirements.txt        # pandas, numpy, scikit-learn, matplotlib, psycopg[binary], pytest (versiones fijadas)
  README.md               # instalación (venv) y orden de ejecución
  glea/
    config.py             # RUN_ID, fechas de partición, retardos, rejillas, semilla
    db.py                 # conexión y lectura
    parsing.py            # texto AEMET → float/NaN
    audit.py              # KAN-13
    dataset.py            # KAN-14/15
    models.py             # KAN-16 (M0, Ridge, HGB; selección en validación)
    evaluate.py           # KAN-17 (congelar protocolo, test único, bootstrap)
    plots.py              # 3 figuras
  run_all.py              # audit → dataset → select → freeze → test → plots
  tests/                  # pytest
  reports/  figures/      # salidas (generadas)
```

## 3. Piezas
### 3.1 `db.py`
- Lee de `weather/.env` solo `SPRING_DATASOURCE_URL` (para host y puerto), `SPRING_DATASOURCE_USERNAME` y `SPRING_DATASOURCE_PASSWORD`, sin imprimirlos. El nombre de la BD sale de `GLEA_DB_NAME` (por defecto `gleaweather`), **no** del `.env`, que apunta a la de pruebas. Si el nombre resultante termina en `_test`, error.
- `load_records(run_id) -> DataFrame`: `SELECT w.record_date, w.payload, f.relative_path, w.position FROM weather_records w JOIN raw_files f ON f.id = w.raw_file_id JOIN acquisition_runs r ON r.run_id = f.run_id WHERE r.run_id = %s AND r.result = 'complete' AND r.persistence_status = 'complete' ORDER BY w.record_date`. Si devuelve 0 filas → error claro.

### 3.2 `parsing.py`
- `to_float(value) -> float`: `None`/vacío → NaN; texto con coma decimal → float; `Acum`, `Ip`, `Varias` u otro texto → NaN. Devuelve también la **categoría** (`numeric`, `missing`, `Acum`, `Ip`, `Varias`, `other`) para la auditoría.

### 3.3 `audit.py` (KAN-13) → `reports/audit.md` + `reports/audit.json`
- Fuente: run_id, nº de registros en BD frente a la suma de registros de los originales según el manifiesto (leer el manifiesto; recontar registros de los JSON en ISO-8859-15 sin modificarlos).
- Calendario: rango observado, días esperados `[2010-01-01, 2026-01-01)`, fechas que faltan (lista), fechas duplicadas (lista), `record_date` NULL.
- Por variable (`tmin`, `tmax`, `tmed`, `prec`, `hrMedia`): recuento por categoría con **denominador explícito** (n / N y %), mínimo y máximo numéricos, fechas de los valores especiales.
- Comprobaciones físicas: días con `tmin > tmax` (lista), valores fuera de rangos plausibles (tmin < −15, tmax > 50, prec < 0).
- Limitaciones detectadas (texto generado a partir de los datos, sin cifras inventadas).
- No depende de cifras exploratorias anteriores.

### 3.4 `dataset.py` (KAN-14/15)
- Reindexar a calendario diario completo `[2010-01-01, 2025-12-31]`; los días ausentes quedan como NaN. Los retardos se calculan por **fecha de calendario** (`shift` sobre el índice completo), nunca por posición de fila.
- `build(target) -> DataFrame` indexado por D con columnas de M2 + objetivo + `split`.
- Guardar `reports/dataset_<target>.csv` y `reports/dataset_summary.json` (filas por partición y objetivo, filas descartadas y **motivo**).

### 3.5 `models.py` (KAN-16)
- M0 sin ajuste.
- Ridge: `Pipeline(StandardScaler, Ridge)`, `alpha ∈ {0.01, 0.1, 1, 10, 100, 1000}`.
- HGB: `max_depth ∈ {3, None}`, `learning_rate ∈ {0.05, 0.1}`, `max_iter ∈ {200, 500}`, `random_state=42`.
- Selección por objetivo × familia × configuración (M1/M2) con el **MAE de validación** (ajustando en entrenamiento). Después se reajusta con entrenamiento + validación usando los hiperparámetros elegidos.
- Guardar `reports/validation.csv` (todas las combinaciones) y `reports/selected.json`.

### 3.6 `evaluate.py` (KAN-17)
- `freeze()`: escribe `reports/protocol_frozen.json` (fecha, run_id, retardos, particiones, hiperparámetros elegidos, versiones de librerías, SHA-256 de los CSV del dataset) **antes** de predecir el test. Si ya existe, `evaluate` se niega a reevaluar salvo que se borre a mano (test único).
- `evaluate()`: MAE y RMSE en test por objetivo × modelo (M0, Ridge-M1, Ridge-M2, HGB-M1, HGB-M2), N de fechas; ΔMAE M2−M1 por familia con IC 95 % bootstrap pareado. → `reports/test_results.csv`, `reports/test_results.md`, `reports/test_predictions.csv`.

### 3.7 `plots.py` → `figures/*.png` (Matplotlib, 150 dpi, títulos y ejes en español, fuente indicada)
1. Residuos en el tiempo (test) de Ridge-M1 y Ridge-M2, por objetivo.
2. Predicción frente a observación (test) del mejor modelo por objetivo, con la diagonal.
3. Correlación de cada retardo con el objetivo (solo entrenamiento), mapa de calor.

## 4. Pruebas mínimas (pytest, sin BD)
1. `to_float`: `"12,3"` → 12.3; `"Acum"`, `"Ip"`, `"Varias"`, `None`, `""` → NaN con su categoría.
2. Retardos por calendario: si falta un día, el retardo de D−2 de la fecha siguiente es NaN (no se "salta" al día anterior disponible).
3. Corte: ninguna columna de entrada procede de una fecha ≥ D−1 (prueba con una serie sintética donde valor = número de día).
4. `Acum` no se convierte en 0 en el dataset.
5. Particiones sin solape y con los límites de fecha exactos.
6. M0, M1 y M2 comparten exactamente el mismo índice de fechas por objetivo.
7. El escalado se ajusta solo con entrenamiento (el `Pipeline` no ve validación ni test al ajustar).
8. Bootstrap: con dos vectores de error idénticos, ΔMAE = 0 y el IC contiene 0; con M2 claramente mejor, el IC queda por debajo de 0.
9. `db.py` rechaza un nombre de BD que termine en `_test`.

## 5. Orden de ejecución y auditoría
`python run_all.py` ejecuta audit → dataset → selección → freeze → test → plots y escribe `reports/run_log.txt`.

Lista de auditoría (Claude Code):
- [ ] Solo cambios en `analysis/`. Sin credenciales en código, logs ni informes.
- [ ] Ninguna operación que no sea `SELECT` contra la BD.
- [ ] Prueba 3 (corte) en verde y revisada a mano en `dataset.py`.
- [ ] El test no se toca antes de `protocol_frozen.json`.
- [ ] Los recuentos de la auditoría coinciden con lo observado el 8-12 (5844 registros, 0 huecos, 0 duplicados, tmin 13 / tmax 11 / prec 159 ausentes, 1 `Acum`).
- [ ] `pytest` en verde; salida guardada en `analysis/reports/pytest.txt`.
- [ ] Informe en `analysis/docs/2026-12-08-auditoria-python.md`.

## 6. Fuera de alcance
Angular, más estaciones, otras variables (humedad como predictor), redes neuronales, ajuste fino extenso.

## 7. Incidencias
- **2026-12-08 08:43 — La serie completa se cargó en la BD de pruebas.** El run `363325aa-db86-404a-9c8b-f1889d2d5401` (39/39 tramos, 5844 registros, originales y manifiesto válidos en `data/raw`) se lanzó en una sesión de PowerShell sin `SPRING_DATASOURCE_URL`, así que el programa usó el `.env`, que apunta a `gleaweather_test`. Detectado al comprobar `gleaweather` antes de Python (solo estaba el run de prueba `789ee503…`). Decisión del alumno: no mover ni insertar filas a mano (rompería la trazabilidad), no borrar (los originales siguen siendo evidencia; la BD de pruebas es desechable), relanzar `--download` contra `gleaweather` con la variable puesta en la misma línea del comando. El `.env` NO se cambia: `test-all.ps1` lo necesita apuntando a `gleaweather_test`. El `RUN_ID` de Python se actualiza al run nuevo.
- **Mejora pendiente (KAN-22, si sobra tiempo):** `weather/scripts/run.ps1` que apunte siempre a `gleaweather`, simétrico a `test-all.ps1`, para no depender de variables de sesión.
