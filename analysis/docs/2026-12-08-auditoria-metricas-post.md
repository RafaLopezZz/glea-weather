# Auditoría: métricas posteriores al congelado (análisis «a»)

Fecha: 2026-12-08 · Especificación: [`2026-12-08-especificacion-metricas-post.md`](2026-12-08-especificacion-metricas-post.md), que complementa [`2026-12-08-especificacion-python.md`](2026-12-08-especificacion-python.md) · Implementa: OpenCode (un lote) · Orquesta y audita: Claude Code · Decide: Rafael López

Resultado: los 5 puntos de la lista de la sección 5 están en verde. Pytest: 57 pruebas en el lote y 58 después del ajuste de la sección 6, sin fallos. Ningún fichero congelado ha cambiado. `figures/predicted_vs_observed.png` no se tocó durante el lote; después se redibujó con Ridge-M1 por decisión del alumno (sección 6).

## 1. Lista de auditoría (sección 5)

| Punto | Estado | Evidencia |
|---|---|---|
| Ningún fichero congelado cambia de hash | OK | Antes de lanzar el lote, el auditor guardó el SHA-256 de los 16 ficheros de `reports/` y `figures/`. Después, `sha256sum -c` da 15/16 iguales. Solo cambia `reports/pytest.txt`, que la sección 5 autoriza. `test_predictions.csv` (`cefa84e1…`) tiene el mismo hash que el auditor registró justo después del test único, así que no ha cambiado desde que se generó. `predicted_vs_observed.png` (`85873613…`) no ha cambiado. |
| Ninguna llamada a `fit` | OK | `glea/post_metrics.py` solo importa `config`, `plots` y `evaluate.paired_bootstrap`. En el módulo no hay `fit`, `refit`, `models.*`, `freeze` ni `evaluate.evaluate`. Solo lee `test_predictions.csv` y el protocolo. |
| Salidas con cabecera | OK | La cabecera literal está como primera línea `# …` en `post_metrics.csv`, como primer párrafo de `post_metrics.md` y en la clave `header` de `post_metrics.json`. En las dos figuras se ve bajo el título. |
| `pytest` en verde; salida en `reports/pytest.txt` | OK | `57 passed`. El auditor lo ha repetido con el mismo resultado. |
| Informe en `analysis/docs/2026-12-08-auditoria-metricas-post.md` | OK | Este documento. |

Otras reglas de la especificación:

- **Hash antes de leer (sección 0).** Los CSV del dataset se verifican contra `dataset_sha256` del protocolo. El protocolo no registra el hash de `test_predictions.csv`, así que se calcula y se anota en `post_metrics.json` y `post_metrics.md` sin modificar el protocolo. Si el protocolo lo registrara y no coincidiera, se lanzaría un error sin generar ninguna salida (prueba 4).
- **Bootstrap.** Se usa `evaluate.paired_bootstrap` importada, no copiada, con B = 2000 y semilla 42.
- **Pruebas de la sección 4.** Las cinco están cubiertas, más una de integración: `run_all` con el protocolo congelado ejecuta `post_metrics` después de `plots`.
- **Comprobación independiente.** El auditor recalculó con pandas, directamente desde `test_predictions.csv`:
  - el sesgo de Ridge-M1 en todo el test (tmin −0,3622; tmax −0,2600) y en extremos (tmin +2,8800 con N = 18; tmax −2,3401 con N = 71);
  - el skill de Ridge-M1 (tmin 0,1803; tmax 0,1533);
  - la N de DJF (181).

  Todos coinciden con `post_metrics.md`.
- **Git.** El auditor solo ejecutó `git status`, `git log` y `git diff` (lectura). OpenCode no usó `git`.

## 2. Resultados principales

La cabecera vale para todo lo que sigue: es un análisis posterior al congelado y no interviene en la selección de modelos ni en la conclusión principal.

- **Sesgo global.** Los modelos aprendidos subestiman un poco: Ridge-M1 tiene un sesgo de −0,36 °C en tmin y −0,26 °C en tmax. M0 está prácticamente centrado (+0,01 °C).
- **Skill frente a M0 en todo el test.** Está entre 0,16 y 0,18 en tmin y entre 0,15 y 0,16 en tmax.
- **Extremos: regresión a la media.**
  - **Frío** (`tmin` observada < 5 °C): solo hay 18 días, con la marca «muestra pequeña». Todos los modelos sobreestiman mucho; Ridge-M1 se pasa en +2,88 °C.
  - **Calor** (`tmax` observada > 35 °C): hay 71 días. Ridge-M1 subestima −2,34 °C y su MAE (2,43) es peor que el de M0 (2,09), con skill −0,16. HGB queda a la par que M0 (skill entre 0,01 y 0,02).
- **Por estación.** Todos los modelos mejoran a M0 en las cuatro estaciones. El MAE más bajo está en JJA para tmin y para tmax.
- **ΔMAE M2−M1 en extremos.**
  - tmin, Ridge y HGB: sin IC por muestra pequeña.
  - tmax, HGB: −0,008 °C, IC [−0,041; 0,024].
  - tmax, Ridge: −0,0076 °C, IC [−0,0135; −0,0022], el único IC que no contiene el 0. El efecto es de menos de una centésima de grado. **Anotación del alumno:** es una comparación posterior al congelado, una entre varias, sin corrección por comparaciones múltiples, y no altera la conclusión principal («sin mejora demostrable»). No debe leerse como evidencia de que la precipitación ayude en los días de calor.

## 3. Concreciones del orquestador (no fijadas en la especificación)

1. El skill de cada subconjunto (extremos y estaciones) se calcula frente al M0 del mismo subconjunto.
2. El ΔMAE en extremos se da por familia (Ridge y HGB).
3. El formato de la cabecera depende de la salida: comentario `#` en el CSV, clave `header` en el JSON, primer párrafo en el MD y texto bajo el título en los PNG.
4. Se añadió una columna `note` al CSV largo para la marca «muestra pequeña».
5. Las estaciones se asignan por el mes de la fecha objetivo. El DJF de cada invierno mezcla diciembre de un año con enero y febrero del mismo año natural; con dos años de test, no se agrupan por invierno meteorológico.

## 4. Incidencias

1. **Conflicto entre la sección 5 y la sección 3.** La sección 5 pide que `run_all.py` ejecute `post_metrics` después de las figuras. Pero `run_all.py` regenera siempre las tres figuras existentes con `plots.main()`, también `predicted_vs_observed.png`, que no debe tocarse hasta que decida el alumno. Para no modificarla, el auditor prohibió ejecutar `run_all.py` real en este lote. La integración se verificó con mocks, y el cálculo real se lanzó con `python -m glea.post_metrics`, que solo genera las dos figuras nuevas.
   - **Resuelto por decisión del alumno (sección 6):** las figuras no son evidencia congelada y `run_all` las regenera siempre.
2. **Informe escrito por OpenCode sin encargo.** OpenCode creó una versión propia de este fichero a las 10:09. Este informe del auditor la sustituye.
3. **Cambios fuera de `analysis/` durante la sesión.** Son ajenos a este lote: `frontend/`, `docs/viewer/`, `docs/tasks/2026-12-08-especificacion-api-visor.md` y modificaciones en `docs/*.md`. Pertenecen a otro trabajo en curso (el visor). OpenCode no los tocó: no figuran en su informe y su registro no los menciona.

## 5. Observaciones menores

- En `post_mae_by_season.png`, panel de tmax, la leyenda tapa en parte la barra de M0 en SON. Es solo estético y no cambia los datos.
- `post_bias_extremes.png` no indica la N de cada barra. La barra de extremos de tmin se basa en 18 días («muestra pequeña»), y esa marca solo aparece en las tablas.

## 6. Decisiones del alumno tras la auditoría y verificación

1. **Figura `predicted_vs_observed.png`: opción (b).**
   - `config.FIGURE_MODEL = "Ridge-M1"`. Los dos paneles dibujan Ridge-M1 y el pie dice literalmente: «Ridge-M1 (configuración térmica), el modelo recomendado; Ridge-M2 es visualmente indistinguible».
   - Se ha eliminado la elección por MAE de validación de `plots.py`. Esto sustituye la concreción 5b de la [auditoría Python](2026-12-08-auditoria-python.md).
   - La prueba se ha actualizado y el auditor ha revisado la figura.
2. **`run_all.py` regenera siempre las figuras** a partir de las predicciones congeladas. Las figuras no son evidencia congelada y quedan fuera de la comprobación de hashes. Predicciones y datasets siguen protegidos por SHA-256. Esto resuelve la incidencia 1, y el `README.md` lo documenta.
3. **IC sin el 0 en Ridge-tmax extremos:** anotado en la sección 2.

Ejecución real de `run_all.py`: código 0, con `reproducible: sí` en `run_log.txt` (los dos CSV del dataset regenerados son idénticos a los congelados). Se omitieron selección, freeze y test, y después se ejecutaron plots y `post_metrics`. Antes y después de la ejecución coinciden 11 SHA-256: `protocol_frozen.json`, `test_results.csv`/`.md`, `test_predictions.csv`, `validation.csv`, `selected.json`, los dos CSV del dataset y `post_metrics.csv`/`.json`/`.md`, que se regeneraron byte a byte iguales. Pytest: 58 pruebas en verde, repetido por el auditor.

**Incidencia de proceso.** OpenCode propuso excluir de pytest las pruebas que ajustan modelos con datos sintéticos, porque entendió que la prohibición de llamar a `fit` también las alcanzaba. El auditor lo rechazó: la prohibición se refiere a los datos y salidas reales. Se ejecutó la suite completa.

## 7. Pendiente del alumno

- Commits: `analysis/` tiene cambios en `README.md`, `config.py`, `plots.py`, `run_all.py`, las pruebas, `reports/` y `figures/`. Son nuevos `post_metrics.py`, `tests/test_post_metrics.py`, las tres salidas `post_metrics.*`, las dos figuras `post_*`, la especificación y este informe.
- La API del visor: a la espera de tu aviso.
