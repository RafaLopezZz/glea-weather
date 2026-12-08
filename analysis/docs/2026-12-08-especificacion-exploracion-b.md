# Encargo: exploración (b) — lluvia más informativa y rejilla HGB ampliada, SOLO en validación

Fecha: 2026-12-08 · Decide: Rafael López · Implementa: OpenCode · Orquesta y audita: Claude Code
Complementa `2026-12-08-especificacion-python.md` (sus reglas de la sección 0 siguen vigentes). Git solo lectura.

## 0. Reglas específicas (no se negocian)
- **El test 2024–2025 no se usa.** El módulo descarta las filas de test al leer, antes de cualquier cálculo, y una prueba lo comprueba. No se toca `protocol_frozen.json`, ni `test_predictions.csv`, ni ningún fichero congelado (se comprueban sus hashes antes y después).
- Todo se entrena con **entrenamiento (2010–2021)** y se mide en **validación (2022–2023)**.
- Todas las salidas llevan la cabecera: *"Exploratorio (8-12-2026). Evaluado solo en validación; el test permanece reservado. No modifica la conclusión principal del proyecto."*
- Salidas con prefijo `explore_`. No se integra en `run_all.py` (se ejecuta aparte: `python -m glea.explore`), para que no se confunda con el protocolo oficial.
- Mismo corte B: toda variable nueva usa solo días etiquetados ≤ D−2.

## 1. Hipótesis (motivadas por el Estado del arte)
- H1: la lluvia de 7 días aporta poco porque la escala relevante es de **meses** (Mueller y Seneviratne, 2012; Huang y van den Dool, 1993). Variables de escala más larga podrían aportar algo, sobre todo en **calor extremo**.
- H2: la rejilla de HGB del protocolo era estrecha (ganó su borde simple). Una rejilla más amplia podría cambiar el orden Ridge/HGB.

## 2. Configuración M3 (nueva) = M2 + tres variables
1. `dry_days`: días consecutivos sin lluvia hasta D−2 inclusive (día "con lluvia" = `prec` ≥ 0,1 mm). Si se encuentra un día ausente antes de encontrar lluvia → NaN. Tope en 120 (valor 120 = "120 o más").
2. `prec_30`: lluvia acumulada en D−2 … D−31 (30 días).
3. `prec_90`: lluvia acumulada en D−2 … D−91 (90 días).
- **Regla de ausentes para los acumulados** (⚠ decisión del alumno, ver sección 6): opción por defecto = si falta **algún** día de la ventana → NaN (coherente con el protocolo: nunca se inventa lluvia).
- `Acum` sigue siendo ausente.
- Se calculan desde la serie diaria completa leída de la BD (mismo run `755bbf9d…`, solo `SELECT`), reindexada a calendario.

## 3. Comparaciones (todas en validación)
**Fechas comunes:** una fila entra si están el objetivo y todas las variables de **M3**. Sobre esas mismas fechas se reentrenan y miden M1, M2 y M3 (comparación pareada justa). Informar cuántas filas de validación quedan y cuántas se pierden por cada regla.

Para cada objetivo (`tmin`, `tmax`) y familia:
- **Ridge** (rejilla del protocolo) en M1, M2 y M3.
- **HGB ampliado**: `max_depth ∈ {2, 3, 4, 6}`, `learning_rate ∈ {0.02, 0.05, 0.1}`, `max_iter ∈ {100, 200, 400}`, `min_samples_leaf ∈ {20, 50}`, `random_state=42`, en M1, M2 y M3.
- Selección de hiperparámetros: como no hay más particiones, se usa **validación cruzada temporal dentro de entrenamiento** (`TimeSeriesSplit`, 5 pliegues) para elegir; validación solo mide al final. Documentar que así validación sigue sin intervenir en la elección.
- Métricas en validación: MAE, RMSE, sesgo; MAE en `tmax` > 35 °C y `tmin` < 5 °C con su N (marca "muestra pequeña" si N < 20).
- ΔMAE M3−M1 y M3−M2 por familia y objetivo con IC 95 % bootstrap pareado (B = 2000, semilla 42, misma función que `evaluate.py`).
- Para HGB: indicar si la combinación elegida vuelve a quedar en un borde de la rejilla ampliada.

## 4. Salidas
- `reports/explore_results.csv`, `reports/explore_results.md`, `reports/explore_results.json`.
- `reports/explore_coverage.json` (filas por regla de ausentes).
- `figures/explore_delta_mae.png`: ΔMAE (M2−M1 y M3−M1) con su IC por familia y objetivo (puntos con barras de error, línea en 0), con la cabecera exploratoria en el pie.

## 5. Pruebas mínimas (sin BD)
1. Ninguna fila de test llega a `fit` ni a las métricas (con un dataset sintético que incluye 2024).
2. Corte: `dry_days`, `prec_30` y `prec_90` no usan ningún día ≥ D−1 (serie sintética).
3. `dry_days`: casos con lluvia en D−2 (→ 0), sin lluvia en 10 días (→ 10), hueco antes de la lluvia (→ NaN), tope 120.
4. Acumulados: ventana completa → suma; con un ausente → NaN (regla por defecto).
5. `TimeSeriesSplit` sobre entrenamiento: ningún pliegue de prueba es anterior a su pliegue de ajuste.
6. Los hashes de los ficheros congelados no cambian tras ejecutar el módulo (prueba de integración con ficheros temporales).

## 6. Decisión pendiente del alumno (antes de lanzar)
Regla de ausentes en `prec_30`/`prec_90`. En 2022 faltan 89 días de `prec`; con la regla estricta, la validación de M3 puede quedar muy recortada.
- (a) Estricta: algún ausente → NaN. Coherente con el protocolo, pero puede dejar poca validación.
- (b) Cobertura mínima: si hay ≥ 90 % de días presentes, acumulado = suma × (días ventana / días presentes); si no, NaN. Más filas, pero **es una imputación** (supone que los días ausentes llovieron como la media de la ventana) y debe declararse como tal.

## 7. Auditoría (Claude Code)
- [ ] Hashes de los ficheros congelados idénticos antes y después.
- [ ] Ninguna fila de test en ningún cálculo (revisión de código + prueba 1).
- [ ] Cabecera exploratoria en todas las salidas y la figura.
- [ ] pytest en verde (`reports/pytest.txt`).
- [ ] Informe en `analysis/docs/2026-12-08-auditoria-exploracion-b.md`, con una sección "Qué dice y qué NO dice este resultado".
