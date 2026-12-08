# Auditoría: exploración (b), solo en validación

Fecha: 2026-12-08 · Especificación: [`2026-12-08-especificacion-exploracion-b.md`](2026-12-08-especificacion-exploracion-b.md), que complementa [`2026-12-08-especificacion-python.md`](2026-12-08-especificacion-python.md) · Implementa: OpenCode (un lote y una corrección) · Orquesta y audita: Claude Code · Decide: Rafael López

> Exploratorio (8-12-2026). Evaluado solo en validación; el test permanece reservado. No modifica la conclusión principal del proyecto.

Resultado: los 5 puntos de la lista de la sección 7 están en verde. Pytest: 85 pruebas, dos ejecuciones seguidas en verde. Regla de ausentes (sección 6): **opción (a) estricta**, por decisión del alumno; no se imputa precipitación. El alumno revisó los resultados y la cobertura antes del cierre.

## 1. Lista de auditoría (sección 7)

| Punto | Estado | Evidencia |
|---|---|---|
| Hashes de los ficheros congelados idénticos antes y después | OK | Antes del lote, el auditor guardó el SHA-256 de los 29 ficheros existentes en `reports/` y `figures/`, sin `pytest.txt`. Después, `sha256sum -c` no da ninguna diferencia. `explore.py` también comprueba los hashes antes y después de escribir. El auditor regeneró el dataset en una carpeta temporal: `dataset_tmin.csv` y `dataset_tmax.csv` salen idénticos a los congelados, aunque `dataset.build_from_records` recibió un parámetro opcional (incidencia 3). |
| Ninguna fila de test en ningún cálculo | OK | Revisión del código: `run_experiment` filtra `record_date ≤ 2023-12-31` sobre los registros leídos, antes de construir variables. Tanto el calendario como `build_from_records` terminan en esa fecha (`calendar_end`), así que el test no llega ni a las variables, ni a `fit`, ni a las métricas. Lo comprueba la prueba 1, con espías sobre `fit` y `predict` y un dataset sintético que incluye 2024. |
| Cabecera exploratoria en todas las salidas y la figura | OK | La cabecera literal está como primera línea `# …` en `explore_results.csv`, como primer párrafo de `explore_results.md`, en la clave `header` de `explore_results.json` y `explore_coverage.json`, y en el pie de `figures/explore_delta_mae.png` (revisada visualmente). |
| pytest en verde (`reports/pytest.txt`) | OK | `85 passed` dos veces seguidas, repetido por el auditor. Antes de la corrección había 1 fallo (incidencia 2). |
| Informe con la sección «Qué dice y qué NO dice este resultado» | OK | Este documento, sección 4. |

Otras comprobaciones:
- **Corte B revisado a mano en `rain_features`:**
  - `prec_30` y `prec_90` son sumas móviles de 30 y 90 días, con `min_periods` igual a la ventana, desplazadas 2 días. Así cubren D−2…D−31 y D−2…D−91, y basta un ausente para dar NaN.
  - `dry_days` se calcula hacia delante y también se desplaza 2 días:
    - Es 0 si llueve en D−2.
    - Es NaN si hay un ausente o se llega al inicio del calendario antes de encontrar lluvia.
    - Se queda en 120 si hay 120 días secos sin ausentes.
  - Lo comprueban las pruebas 2 a 4.
- **Selección:** `TimeSeriesSplit(n_splits=5)` sobre el entrenamiento ordenado por fecha (prueba 5). La validación no interviene en la elección.
- **Bootstrap:** usa `evaluate.paired_bootstrap` importada, con B = 2000 y semilla 42.
- **Fuera del protocolo:** no se integra en `run_all.py`. Se ejecutó una sola vez (`python -m glea.explore`, salidas de las 11:32:33).
- **Git:** el auditor solo usó `status` y `diff` (lectura). OpenCode no usó `git`.

## 2. Cobertura (regla estricta)

| Objetivo | Partición | Calendario | Conservadas | Perdidas | Objetivo ausente | M2 | dry_days | prec_30 | prec_90 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| tmin | Entrenamiento | 4383 | 3927 | 456 | 6 | 119 | 105 | 194 | 434 |
| tmin | Validación | 730 | 521 | 209 | 7 | 122 | 91 | 120 | 180 |
| tmax | Entrenamiento | 4383 | 3929 | 454 | 4 | 119 | 105 | 194 | 434 |
| tmax | Validación | 730 | 520 | 210 | 7 | 122 | 91 | 120 | 180 |

Los motivos se solapan; «Perdidas» cuenta cada fecha una vez. La validación pasa de 604/603 fechas (M2 en el protocolo) a 521/520, el 71 % de los 730 días. La causa principal es `prec_90`, por los 89 días sin `prec` de 2022.

## 3. Resultados (validación)

MAE en °C, sobre las mismas fechas para M0–M3:

| Objetivo | M0 | Ridge M1 / M2 / M3 | HGB M1 / M2 / M3 |
|---|---:|---|---|
| tmin | 1,7094 | 1,4615 / 1,4633 / 1,4694 | 1,4591 / 1,4554 / 1,4535 |
| tmax | 2,4569 | 2,3237 / 2,3197 / 2,3185 | 2,3173 / 2,3179 / 2,3259 |

ΔMAE con IC del 95 %. Los 12 IC contienen el 0:

| Objetivo | Familia | M3−M1 | M3−M2 | M2−M1 |
|---|---|---|---|---|
| tmin | Ridge | +0,0079 [−0,0015; 0,0170] | +0,0062 [−0,0014; 0,0137] | +0,0017 [−0,0038; 0,0074] |
| tmin | HGB | −0,0056 [−0,0169; 0,0055] | −0,0019 [−0,0105; 0,0066] | −0,0037 [−0,0117; 0,0043] |
| tmax | Ridge | −0,0052 [−0,0235; 0,0112] | −0,0012 [−0,0179; 0,0145] | −0,0040 [−0,0120; 0,0021] |
| tmax | HGB | +0,0086 [−0,0112; 0,0286] | +0,0080 [−0,0042; 0,0198] | +0,0006 [−0,0156; 0,0175] |

Extremos (MAE en °C; sin IC, porque la especificación no lo pide):

| Subconjunto | N | M0 | Ridge M1 / M2 / M3 | HGB M1 / M2 / M3 |
|---|---:|---:|---|---|
| tmin < 5 °C | 30 | 1,66 | 1,94 / 1,92 / 1,98 | 2,32 / 2,30 / 2,38 |
| tmax > 35 °C | 75 | 2,03 | 2,70 / 2,70 / 2,77 | 2,53 / 2,54 / 2,64 |

Hiperparámetros elegidos por validación cruzada temporal:
- **Ridge:** `alpha = 10` en todos los casos.
- **HGB en tmin:** `max_depth` 3, `learning_rate` 0,05, `max_iter` 100 (borde inferior), `min_samples_leaf` 20.
- **HGB en tmax:** `max_depth` 2, `learning_rate` 0,02, `max_iter` 400, `min_samples_leaf` 50. Todos los parámetros caen en un extremo de la rejilla ampliada. `min_samples_leaf` solo tiene dos valores, así que siempre es un extremo.

## 4. Qué dice y qué NO dice este resultado

**Qué dice**

- **Dos pruebas independientes coinciden: añadir lluvia no mejora el pronóstico.** La lluvia de 7 días (M2) no mejora de forma demostrable en el test congelado. Las variables de escala larga (M3: `dry_days`, `prec_30`, `prec_90`) tampoco mejoran en validación: los 12 IC contienen el 0, en las dos familias y los dos objetivos.
- **La regresión a la media en los extremos se repite en un periodo independiente.** En validación (2022–2023), todos los modelos aprendidos tienen un MAE peor que M0, tanto en calor (`tmax` > 35 °C, N = 75) como en frío (`tmin` < 5 °C, N = 30). Es el mismo patrón observado en el test.

**Qué NO dice**

- **No demuestra que la lluvia a escala larga sea inútil.** Con la regla estricta, la validación solo conserva el 71 % de los días, por los huecos de `prec` de 2022. Los días de calor extremo son solo 75 y no tienen IC. La potencia para detectar un efecto pequeño, sobre todo en extremos, es limitada.
- **No contradice a Mueller y Seneviratne (2012).** Ellos estudian la frecuencia mensual de días cálidos tras sequías de meses a escala regional. Aquí se pronostica la temperatura diaria de una estación a un día vista, con acumulados de hasta 90 días. Son preguntas y escalas distintas.
- **H2 queda sin resolver.** HGB vuelve a caer en los bordes de la rejilla ampliada; en tmax, en todos sus parámetros. Ridge y HGB difieren en centésimas de grado y no se ha calculado un IC entre familias. No se puede afirmar que una sea mejor que la otra.
- **No es comparable con la selección del protocolo.** Aquí los hiperparámetros se eligen por validación cruzada temporal dentro del entrenamiento; en el protocolo se eligieron con la validación. Por ejemplo, Ridge elige ahora `alpha = 10`, frente a 0,01 (tmin) y 100 (tmax). Además, las fechas comunes son otras: 521/520 frente a 604/603.
- **Nada de esto sustituye la conclusión oficial.** La conclusión del proyecto sigue siendo la del test único congelado: sin mejora demostrable de M2 frente a M1.

## 5. Concreciones del orquestador (no fijadas en la especificación)

1. En la validación cruzada gana el menor MAE medio de los 5 pliegues; en caso de empate, la primera combinación de la rejilla.
2. `dry_days` es NaN si se llega al inicio del calendario sin encontrar lluvia, igual que si se encuentra un ausente.
3. La tabla de bordes de HGB indica que `min_samples_leaf` siempre está en un extremo, porque solo tiene dos valores.
4. M0 se incluye como referencia sobre las mismas fechas comunes.

## 6. Incidencias

1. **OpenCode terminó el turno sin `worker_done`** mientras la ejecución real (unos 2000 ajustes) seguía en marcha. El auditor le pidió que esperara a que acabase, sin relanzarla. Hubo una sola ejecución real.
2. **Prueba no aislada.** Al repetir pytest después de la ejecución real, `test_changed_frozen_input_prevents_writing` fallaba con `FileExistsError`. La prueba redirigía `REPORTS_DIR` a `tmp_path`, pero no `FIGURES_DIR`, así que veía la figura real y con otro código podría haber escrito en ella. OpenCode corrigió solo las pruebas, sin tocar `explore.py` ni las salidas, y pytest pasó dos veces seguidas. Las salidas exploratorias no cambiaron: todas son de las 11:32:33.
3. **Cambio en `dataset.py`.** `build_from_records` recibió un parámetro opcional `calendar_end` (por defecto `config.CALENDAR_END`) para no construir fechas de test. El comportamiento por defecto no cambia: el dataset regenerado es byte a byte igual al congelado.

## 7. Pendiente del alumno

- Commits:
  - Ficheros nuevos: `glea/explore.py`, `tests/test_explore.py`, `reports/explore_*`, `figures/explore_delta_mae.png`, la especificación y este informe.
  - Ficheros modificados: `glea/dataset.py`, `glea/plots.py`, `README.md` y `reports/pytest.txt`.
- Vías futuras, si se retoma:
  - Ampliar la rejilla de HGB hacia modelos aún más simples o lentos.
  - Comparar familias con un IC propio.
  - Estudiar los extremos con más años.
