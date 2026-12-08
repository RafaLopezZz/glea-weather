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

- **Primera ejecución:** auditoría → dataset → selección en validación → congelación del protocolo → evaluación del test → figuras. El test de 2024–2025 se evalúa una sola vez, después de congelar el protocolo. No interviene en la selección de modelos.
- **Protocolo ya congelado:** se rehacen la auditoría y el dataset en una carpeta temporal y se comparan los SHA-256 de los dos CSV regenerados con los del protocolo. Si coinciden, solo se actualizan `audit.md`, `audit.json` y `dataset_summary.json`; se omiten selección, congelación y test, y se generan las figuras a partir de los resultados existentes. Si no coinciden, el script termina con error, sin copiar informes ni generar figuras. En ambos casos se elimina la carpeta temporal y el resultado queda en `reports/run_log.txt`.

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

## Salidas y pruebas

- `reports/`: auditoría, datasets, resumen de descartes, selección, protocolo congelado, resultados y predicciones del test, y registro de ejecución en UTC.
- `figures/`: residuos de Ridge en el tiempo, predicción frente a observación del modelo elegido por MAE de validación y correlaciones de retardos calculadas solo con entrenamiento.

Las pruebas con pytest no necesitan conexión a la base de datos:

```powershell
.\.venv\Scripts\python -m pytest -q
```
