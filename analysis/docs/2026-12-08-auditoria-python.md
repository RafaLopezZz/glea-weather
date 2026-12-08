# Auditoría: encargo Python (KAN-13 a KAN-17)

Fecha: 2026-12-08 · Especificación: `analysis/docs/2026-12-08-especificacion-python.md` · Implementa: OpenCode (7 encargos) · Orquesta y audita: Claude Code · Decide: Rafael López

Resultado: los 7 puntos de la lista de la sección 5 están en verde. Pytest: 47 pruebas, 0 fallos. El test (2024–2025) se ha evaluado una sola vez, después de congelar el protocolo.

## 1. Lista de auditoría (sección 5)

| Punto | Estado | Evidencia |
|---|---|---|
| Solo cambios en `analysis/`; sin credenciales en código, logs ni informes | OK | Los ficheros que declaran los encargos están todos en `analysis/`. Los cambios en `weather/docs/` (4 evidencias de `2026-12-08-*.txt` y 2 líneas en la especificación del paso 6, entre las 07:54 y las 08:53) son del alumno, de la recarga de la serie (sección 4). La búsqueda de `password=`, `jdbc:postgresql` y `SPRING_DATASOURCE_PASSWORD=` en `reports/`, `docs/`, `figures/` y `README.md` no encuentra nada. Los mensajes de error de `db.py` y de `run_all.py` no incluyen usuario, contraseña ni URL. |
| Ninguna operación que no sea `SELECT` contra la BD | OK | Hay un único `cursor.execute` en todo el código (`glea/db.py:84`), con la consulta de 3.1 y el run como parámetro. La conexión se abre con `read_only = True`. La BD sale de `GLEA_DB_NAME` (por defecto `gleaweather`) y se rechaza `*_test` antes de conectar (prueba 9). |
| Prueba 3 (corte) en verde y revisada a mano en `dataset.py` | OK | Revisión manual: `values` se reindexa al calendario completo `[2010-01-01, 2025-12-31]` antes de aplicar `shift(k)`, con k = 2…8; `target` es el valor del propio día D. Ninguna entrada usa D ni D−1. La prueba usa una serie en la que el valor es el ordinal del día y la pasa en orden inverso, de modo que la posición de fila no puede pasar por una fecha. |
| El test no se toca antes de `protocol_frozen.json` | OK | `models.load_dataset` descarta las filas `test` al leer el CSV, antes de convertir nada. `freeze()` se negaba a escribir si el fichero ya existía, así que no podía repetirse en silencio. `evaluate()` comprueba el SHA-256 de los CSV antes de leer el test. Horas de modificación: `protocol_frozen.json` a las 09:22:17 y `test_*` a las 09:22:18. `run_all.py` no repite selección, freeze ni test cuando el protocolo existe. Antes y después de `run_all` coinciden los SHA-256 de 8 ficheros: protocolo, `test_results.csv`/`.md`, `test_predictions.csv`, `validation.csv`, `selected.json` y los dos CSV del dataset. |
| Los recuentos de la auditoría coinciden con lo observado el 8-12 | OK | `reports/audit.md`, run `755bbf9d…`: 5844 registros en la BD y 5844 en los originales (39/39 tramos); 0 huecos, 0 duplicados, 0 `record_date` NULL. Ausentes: `tmin` 13, `tmax` 11, `prec` 159; un `Acum` en `prec`. Sin `tmin > tmax` ni valores fuera de rango. |
| `pytest` en verde; salida en `analysis/reports/pytest.txt` | OK | `47 passed`. El auditor lo ha repetido con el mismo resultado. |
| Informe en `analysis/docs/2026-12-08-auditoria-python.md` | OK | Este documento. |

## 2. Lotes y verificación

| Lote | Contenido | Pruebas | Verificación del auditor |
|---|---|---:|---|
| 1 | `requirements.txt` (versiones fijadas), `.gitignore`, `.venv`, `config.py`, `parsing.py`, `db.py`, pruebas 1 y 9 | 14 | Consulta idéntica a 3.1, solo lectura, rechazo de `_test` antes de conectar |
| 2 | `audit.py` (KAN-13) | 20 | Recuentos contrastados con la sección 5 |
| 3 | `dataset.py` (KAN-14/15), pruebas 2–6 | 31 | Corte revisado a mano. Filas conservadas más descartadas = 5844 (tmin 5595 + 249; tmax 5596 + 248) |
| 4 | `models.py` (KAN-16), prueba 7 | 35 | 58 filas en `validation.csv`. El alumno revisó la validación antes del test |
| 5a | `evaluate.py` (KAN-17), prueba 8 | 41 | Test único, freeze antes que test, bootstrap pareado |
| 5b | `plots.py`, `run_all.py`, `README.md` | 47 | Hashes sin cambios, `reproducible: sí`, 3 figuras revisadas |

Versiones fijadas: pandas 2.2.3, numpy 2.2.6, scikit-learn 1.7.1, matplotlib 3.10.8, psycopg[binary] 3.2.10, pytest 8.3.5. Python 3.11.9.

## 3. Resultados

Dataset (`reports/dataset_summary.json`), en filas por partición:

| Objetivo | Entrenamiento | Validación | Test | Descartadas |
|---|---:|---:|---:|---:|
| tmin | 4260 | 604 | 731 | 249 |
| tmax | 4262 | 603 | 731 | 248 |

Test 2024–2025 (`reports/test_results.md`), MAE y RMSE en °C:

| Objetivo | M0 | Ridge-M1 | Ridge-M2 | HGB-M1 | HGB-M2 |
|---|---:|---:|---:|---:|---:|
| tmin MAE | 1.8383 | 1.5068 | 1.5045 | 1.5237 | 1.5379 |
| tmax MAE | 2.8245 | 2.3914 | 2.3852 | 2.3820 | 2.3814 |

| Objetivo | Familia | ΔMAE (M2 − M1) | IC 95 % | Conclusión |
|---|---|---:|---|---|
| tmin | Ridge | −0.0024 | [−0.0075, 0.0032] | sin mejora demostrable |
| tmin | HGB | +0.0142 | [−0.0039, 0.0331] | sin mejora demostrable |
| tmax | Ridge | −0.0062 | [−0.0140, 0.0013] | sin mejora demostrable |
| tmax | HGB | −0.0006 | [−0.0226, 0.0214] | sin mejora demostrable |

- **Frente a M0:** todos los modelos superan la persistencia. Tomando Ridge-M1 como referencia, el MAE baja 0,33 °C en tmin (1,8383 → 1,5068) y 0,43 °C en tmax (2,8245 → 2,3914).
- **Efecto de la precipitación (M2):** no hay mejora demostrable en ninguna familia ni objetivo. Los cuatro IC contienen el 0.
- **Correlaciones con el objetivo (solo entrenamiento):** las de los retardos de temperatura están entre 0,79 y 0,91; las de la precipitación, entre −0,09 y −0,03 (`figures/lag_correlation.png`).

## 4. Incidencias

1. **El run 363325aa estaba en `gleaweather_test`.** Ya está anotada por el alumno en la sección 7 de la especificación. La ejecución real del lote 2 devolvió 0 filas. El auditor lo diagnosticó con un único `SELECT` de solo lectura contra `gleaweather`, sin mostrar credenciales: allí solo estaba el run de prueba `789ee503…`, con 151 registros. No se consultó `gleaweather_test`. El alumno recargó la serie (run `755bbf9d…`) y actualizó la especificación (1.1 y 7). OpenCode cambió `RUN_ID` y la búsqueda de `363325aa` en los `.py` no encuentra nada.
2. **Exceso de celo con `.env`.** En la reanudación del lote 2, OpenCode se detuvo porque entendió que ejecutar `db.py`, que lee `weather/.env`, incumplía la regla. El auditor aclaró que la especificación (3.1) prevé esa lectura dentro de `db.py` y que lo prohibido es que el agente abra o imprima el fichero.
3. **Corrección de cifra.** En un resumen intermedio para el alumno, el auditor redondeó a «unos 0,44 °C» la mejora frente a M0 en tmax. Esa cifra corresponde a HGB-M2. Tomando Ridge-M1 como referencia, que es la que se usa en este informe, la mejora es de 0,43 °C.
4. **Uso de `git` por el auditor (desviación de la regla).** Para comprobar el punto «solo cambios en `analysis/`», el auditor ejecutó `git status --short` y `git diff --stat` en modo de solo lectura. El encargo prohibía `git` sin excepciones. Ningún comando escribió en el repositorio. Ningún encargo de OpenCode usó `git`.

## 5. Decisiones del alumno durante el encargo

1. `RUN_ID = 755bbf9d-e888-4825-b2f0-a8e39cb4b9b6`. El run 363325aa no se usa, no se toca y no se consulta.
2. Visto bueno a la validación antes del test.
3. **Limitación: rejilla de HGB.** La rejilla no cambia. Gana su borde simple (`max_depth = 3`, `max_iter = 200`; `learning_rate = 0.05`, salvo tmin-M2 con 0.1). Ampliar la rejilla hacia modelos más simples queda como vía futura. No afecta a la comparación M1/M2 dentro de cada familia, porque las dos configuraciones usan la misma rejilla.
4. **Limitación: empate de Ridge.** En tmin, el MAE de validación es prácticamente igual entre `alpha` 0.01 y 10 (1,448 con tres decimales en M1 y M2). La elección de 0.01 se debe a la regla de mínimo estricto, con desempate a favor de la primera combinación de la rejilla. No es una preferencia real del modelo.
5. **`run_all.py` con el protocolo congelado.** Ejecuta audit y dataset y compara el SHA-256 de los CSV con el protocolo; deja «reproducible: sí/no» en `run_log.txt`. Si no coinciden, se para con error sin sobrescribir nada. Salta selección, freeze y test; las figuras usan las salidas existentes. No se borra nada.
6. Las figuras se generan después de revisar `test_results.md`, por lo que el lote 5 se partió en 5a y 5b.

## 6. Concreciones del orquestador (no fijadas en la especificación)

| Lote | Concreción |
|---|---|
| 1 | Conexión de solo lectura. Las variables de entorno del proceso tienen prioridad sobre las del `.env`. Los mensajes de error no incluyen usuario, contraseña ni URL. |
| 3 | Nombres de columna `tmin_lag2` … `prec_lag8`, `doy_sin`, `doy_cos`, `target` y `split`. Día del año como `2π·dayofyear/365.25`. Motivos de descarte (pueden coincidir varios en una fila; el total no cuenta dos veces): objetivo ausente, retardo ausente por variable, sin historial suficiente. |
| 4 | En empate, gana la primera combinación de la rejilla. M0 aparece en `validation.csv` como referencia. Los modelos no se guardan en disco: `evaluate` los reajusta con `models.refit`, que es determinista con semilla 42. |
| 5a | IC por percentiles 2,5–97,5. Los mismos índices remuestreados para M1 y M2. Conclusión «M2 mejora/empeora a M1» solo si el IC no contiene el 0. |
| 5b | Con el protocolo congelado, audit y dataset escriben primero en una carpeta temporal. Así la comparación de hashes no puede sobrescribir los CSV congelados. Si coinciden, solo se copian `audit.*` y `dataset_summary.json`. En la figura 2, el «mejor modelo» se elige por MAE de validación (sección 0: ninguna decisión mira el test); resulta Ridge-M2 en los dos objetivos. Residuo = observado − predicho. |

## 7. Limitaciones

- **Retraso de publicación:** AEMET publica con unos 4 días de retraso, así que el experimento es retrospectivo (decisión 1.2 de la especificación).
- **Rejilla de HGB:** gana su borde simple (ver la decisión 3 de la sección 5).
- **Empate de Ridge:** la elección de `alpha` se debe a la regla de mínimo estricto (ver la decisión 4 de la sección 5).
- **Validación más corta:** la validación (2022–2023) tiene 604/603 filas de 730 días. La causa principal son los 89 días de 2022 sin `prec` (de 159 en total: 31 en 2011, 39 en 2021 y 89 en 2022). Cada día sin `prec` deja sin retardo completo a las 7 fechas siguientes. Se suman algunos días sin temperatura en 2022–2023. El test (2024–2025) conserva sus 731 fechas.
- **Figura 1:** los residuos de Ridge-M1 y Ridge-M2 casi se superponen. Es coherente con un ΔMAE de milésimas de grado, pero las dos curvas se distinguen poco.

## 8. Pendiente del alumno

- Revisar este informe, `README.md` y las tres figuras.
- Los commits: `analysis/` (`.venv/`, `__pycache__/` y `.pytest_cache/` quedan excluidos por `.gitignore`) y las evidencias de `weather/docs/evidence/2026-12-08-*.txt`. Decidir si `reports/` y `figures/` se versionan.
- Opcional (KAN-22): `weather/scripts/run.ps1` apuntando siempre a `gleaweather` (sección 7 de la especificación).
