# Encargo: publicar la partición de validación en el visor

Fecha: 2026-12-08 · Decide: Rafael López · Implementa: OpenCode · Orquesta y audita: Claude Code
Complementa `docs/tasks/2026-12-08-especificacion-api-visor.md`; sus reglas de la sección 0 siguen vigentes. Git solo lectura.

## 0. Reglas específicas
- **El test no se toca.** Ningún cálculo lee filas de 2024–2025. Los ficheros congelados conservan su hash (comprobar antes y después).
- **Contrato sin cambios** (`docs/viewer/openapi-v1.json`). Los cuerpos de validación validan contra el mismo esquema.
- Las métricas de validación deben ser **las del protocolo**: las de modelos ajustados **solo con entrenamiento (2010–2021)** y los hiperparámetros elegidos (`selected.json`). **No** se usan los modelos finales reajustados con entrenamiento + validación (darían cifras distintas e incorrectas para esta partición).

## 1. Decisión del alumno (8-12)
Publicar la validación 2022–2023 en «Predicciones» y «Evaluación», identificada como la partición usada para elegir hiperparámetros.

## 2. Python (`export_viewer.py`)
- Para cada familia (Ridge, HGB), objetivo y configuración M1/M2: reajustar **con entrenamiento** usando los hiperparámetros de `selected.json` (misma ruta de código que la selección en `models.py`) y predecir 2022–2023. M0 = valor de D−2.
- **Comprobación obligatoria:** MAE, RMSE y N de cada modelo deben coincidir con la fila correspondiente de `validation.csv` (tolerancia 1e-9). Si alguna no coincide → error y no se exporta nada. Esto es además una prueba de reproducibilidad de la selección.
- Salidas nuevas: `<runId>/validation/<variable>/predictions.json` y `evaluation.json`, con `period` 2022-01-01 a 2023-12-31 (partición completa; fechas sin dato → `null`, nunca 0).
- `runs.json`: `splits: ["validation", "test"]` en los dos experimentos.
- Comparaciones como en test (M1 frente a M0, M2 frente a M1), sobre su propia intersección.
- Validar todos los cuerpos con `jsonschema`; escritura atómica.
- **Decisión del alumno (8-12): opción (b), observaciones reales.** En validación, `observedC` se lee de la BD para todas las fechas de 2022–2023. Las predicciones (M0, M1 y M2) solo se rellenan en las 604/603 fechas comunes del dataset del protocolo; en las demás quedan a `null`, de modo que N coincide con `validation.csv`.
  1. Se reutiliza `db.py` tal cual (solo `SELECT`, conexión de solo lectura, rechazo de `_test`) con el mismo `RUN_ID` (`755bbf9d…`).
  2. Comprobación de coherencia: en las fechas comunes, el `observedC` leído de la BD debe coincidir exactamente con el `target` del CSV del dataset. Si no coincide, se lanza un error y no se exporta nada.
  3. El informe de auditoría cuenta, por objetivo, las fechas con predicciones a `null` por no ser comunes, distinguiéndolas de los días sin observación real (objetivo ausente: 7 por objetivo en 2022–2023).

## 3. Java
- Quitar la regla "`split=validation` → 404": se sirve si el fichero existe; si no existe → 404 (`Problem`).
- Pruebas: 200 para validación con ficheros de ejemplo; 404 si falta el fichero.

## 4. Angular (`frontend/`) — cambios mínimos
- Etiqueta de la partición en los selectores: «Validación · usada para elegir hiperparámetros» y «Test reservado · evaluado una vez».
- Corregir: al cambiar de contexto, si la lista de ejecuciones queda vacía, limpiar el `runId` mostrado (hoy queda el rótulo `RUN 755bbf9d-ridge` con la lista vacía).
- Sin cambios en el modo `mock` ni en el contrato. `npm run test:contract`, `npm test` y `npm run build` en verde (y `npm run test:e2e` si el entorno lo permite).

## 5. Criterios de aceptación (modo HTTP)
- Evaluación → Validación → Ridge → Tmin: **N = 604**, MAE M0 **1,6916**, M1 **1,4483**, M2 **1,4479** (°C).
- Evaluación → Validación → Ridge → Tmax: N = 603, M0 según `validation.csv`, M1 **2,3421**, M2 **2,3404**.
- Evaluación → Validación → HGB → Tmin: M1 **1,4744**, M2 **1,4592**; → Tmax: M1 **2,4117**, M2 **2,4101**.
- Predicciones → Validación muestra la serie diaria 2022–2023.
- La vuelta a Test muestra exactamente lo mismo que antes (N = 731, mismas cifras).

## 6. Auditoría
- [ ] Hashes de ficheros congelados idénticos; ninguna fila de test leída.
- [ ] Las 8 comprobaciones de MAE/RMSE/N frente a `validation.csv` pasan.
- [ ] Los cuerpos nuevos validan contra el OpenAPI.
- [ ] `test-all.ps1`, `pytest` y las pruebas del frontend en verde; evidencias guardadas.
- [ ] Informe en `docs/tasks/2026-12-08-auditoria-visor-validacion.md`.
