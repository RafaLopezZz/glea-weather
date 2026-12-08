# Encargo: métricas posteriores al congelado (análisis "a")

Fecha: 2026-12-08 · Decide: Rafael López · Implementa: OpenCode · Orquesta y audita: Claude Code
Complementa `2026-12-08-especificacion-python.md`; todas sus reglas de la sección 0 siguen vigentes.

## 0. Reglas específicas
- **No se entrena ni se selecciona nada.** Solo se calculan métricas nuevas sobre las predicciones ya congeladas (`reports/test_predictions.csv`).
- **Antes de leer**, comprobar que el SHA-256 de `test_predictions.csv` y de los CSV del dataset coincide con `reports/protocol_frozen.json` (si `protocol_frozen.json` no registra el de `test_predictions.csv`, calcularlo y anotarlo en la salida, sin modificar el protocolo). Si no coinciden → error.
- **No modificar** ningún fichero existente de `reports/` ni `figures/` (salvo lo indicado en la sección 3). Las salidas nuevas llevan el prefijo `post_`.
- Todas las salidas llevan la cabecera: *"Análisis posterior al congelado del protocolo (8-12-2026). No interviene en la selección de modelos ni en la conclusión principal."*
- Git: solo comandos de lectura (`status`, `diff`, `log`), para la auditoría.

## 1. Métricas (por objetivo × modelo: M0, Ridge-M1, Ridge-M2, HGB-M1, HGB-M2)
Convención: error `e = predicho − observado`.
1. **Sesgo** = media de `e` (°C). Positivo = el modelo sobreestima.
2. **Skill score frente a M0** = `1 − MAE(modelo) / MAE(M0)` (M0 → 0).
3. **Extremos** (subconjuntos definidos por el valor **observado**):
   - `tmin` observada < 5 °C (riesgo de helada) y `tmax` observada > 35 °C (calor).
   - Para cada subconjunto: N, MAE y sesgo. Si N < 20, marcarlo "muestra pequeña".
   - Umbrales en `config.py` (`EXTREME_TMIN_BELOW = 5.0`, `EXTREME_TMAX_ABOVE = 35.0`).
4. **Por estación** (por mes de la fecha objetivo: DJF, MAM, JJA, SON): N, MAE y sesgo.
5. **ΔMAE M2−M1 en los extremos**, con IC 95 % por bootstrap pareado (B = 2000, semilla 42, misma función que en `evaluate.py`). Si N < 20 → no calcular IC y decirlo.

## 2. Salidas
- `reports/post_metrics.csv` (formato largo: target, model, subset, n, mae, bias, skill).
- `reports/post_metrics.md` (tablas legibles en español + cabecera).
- `reports/post_metrics.json`.
- `figures/post_mae_by_season.png`: MAE por estación de M0, Ridge-M1 y Ridge-M2, un panel por objetivo (barras agrupadas; títulos y ejes en español; fuente al pie, como las otras figuras).
- `figures/post_bias_extremes.png`: sesgo en todo el test frente a sesgo en extremos para Ridge-M1, por objetivo (muestra la regresión a la media).

## 3. Figura existente (pendiente de decisión del alumno)
`figures/predicted_vs_observed.png` dibuja Ridge-M2 (mejor en validación). **No tocar hasta que el alumno decida** entre (a) mantenerla y aclarar el pie, o (b) dibujar Ridge-M1.

## 4. Pruebas mínimas (sin BD)
1. Sesgo y skill con datos sintéticos conocidos (M0 → skill 0; modelo perfecto → skill 1, sesgo 0).
2. Subconjuntos de extremos definidos por el **observado** (no por el predicho).
3. Estaciones: diciembre pertenece a DJF.
4. Si el hash de `test_predictions.csv` no coincide con el registrado → error y ninguna salida.
5. N < 20 → sin IC y con la marca "muestra pequeña".

## 5. Integración y auditoría
- Módulo `glea/post_metrics.py` + `glea/plots.py` (dos funciones nuevas). `run_all.py` lo ejecuta al final, después de las figuras, solo si el protocolo está congelado.
- Lista de auditoría: ningún fichero congelado cambia de hash; ninguna llamada a `fit`; salidas con cabecera; pytest en verde (salida en `reports/pytest.txt`); informe en `analysis/docs/2026-12-08-auditoria-metricas-post.md`.

## 6. Fuera de alcance
Modelos o variables nuevos (eso es el análisis "b", con su propia especificación).
