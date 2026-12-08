# Encargo: estimación con los últimos datos publicados (verificación diferida)

Fecha: 2026-12-08 · Decide: Rafael López · Implementa: OpenCode · Orquesta y audita: Claude Code
**Lanzar solo después de cerrar `2026-12-08-especificacion-visor-validacion.md`** (tocan los mismos ficheros).
Siguen vigentes las reglas de las especificaciones de Java, Python y API (secciones 0). Git solo lectura.

## 0. Reglas que no se negocian
- **No se reentrena ni se selecciona nada nuevo.** Se usan los modelos finales ya evaluados en el test (entrenamiento + validación, hiperparámetros de `selected.json`), **tras comprobar que reproducen exactamente `test_predictions.csv`** (tolerancia 1e-9). Si no lo reproducen → error y nada se emite.
- Ningún fichero congelado cambia (hashes antes y después). El run de entrenamiento `755bbf9d…` no se toca.
- **Honestidad en la interfaz:** la fecha estimada es un día **ya pasado cuyo dato AEMET aún no ha publicado**. Nunca se presenta como "mañana" ni como pronóstico en directo.
- **Registro inmutable:** solo se añaden líneas; ninguna línea existente se modifica ni se borra (prueba de hash del prefijo del fichero).
- Python solo lee la BD (`SELECT`, `db.py`, BD `gleaweather`).

## 1. Decisiones del alumno (8-12, 13:07)
1. **Datos nuevos:** run nuevo `--download --start=2026-11-01 --end=<mañana>` contra `gleaweather` (lo lanza el alumno). Riesgo asumido: comportamiento con días no publicados no probado con datos reales; si aparece un problema, se documenta como incidencia.
2. **Contrato y frontend:** se autoriza ampliar `docs/viewer/openapi-v1.json` (versión 1.1.0, cambio solo aditivo) y añadir una pestaña en `frontend/`, ajustando gráficos si hace falta.
3. **Registro:** cada emisión se guarda en un registro de solo añadir.

## 2. Semántica de la estimación
- `L` = último día publicado por AEMET en el run nuevo con `tmin` **y** `tmax` presentes.
- Entradas = días `L−6 … L` (7 días), que el modelo usa como `D−2 … D−8`. Fecha estimada **`D = L + 2`**. Estacionalidad (sin/cos) del día del año de D.
- Si falta algún dato de la ventana → **no se emite**; se registra y se muestra el motivo (qué día y qué variable faltan). No se retrocede a otra ventana sin decirlo.
- Publicación esperada del dato real: **hacia `D + 4`** (retardo documentado en los metadatos de AEMET; es una aproximación y se rotula como tal).
- Modelos: **Ridge-M1 (principal)**, **HGB-M1 (comparación)** y **M0** (= valor de `L`, es decir D−2). M1 porque la conclusión del proyecto es que la lluvia no aporta mejora demostrable.
- Junto a cada valor: **error típico = MAE del test** de ese modelo y objetivo (p. ej. Ridge-M1 tmin ±1,51 °C). Si la estimación es > 35 °C (tmax) o < 5 °C (tmin): aviso "en extremos el modelo tiende a quedarse corto" (resultado de `post_metrics`).

## 3. Python
### 3.1 `glea/final_models.py`
- Reajusta los modelos finales (Ridge y HGB, M1 y M2, tmin y tmax) con entrenamiento + validación y los hiperparámetros de `selected.json`; **comprueba** que sus predicciones en test coinciden con `test_predictions.csv`; los guarda en `analysis/models/` (`joblib`) con un `models_manifest.json` (SHA-256 de cada fichero, versiones de librerías, fecha). Si ya existen y sus hashes coinciden, se reutilizan.
### 3.2 `glea/estimate.py` (`python -m glea.estimate --run <run_id_nuevo>`)
- Lee del run nuevo (solo `SELECT`) la serie, calcula `L`, construye la fila de inferencia **con la misma función de variables que `dataset.py`** (sin exigir el objetivo), carga los modelos del manifiesto y emite.
- Registro `analysis/reports/estimates/estimates.jsonl` (una línea JSON por emisión): `estimate_id` (UUID), `issued_at` (UTC), `acquisition_run_id`, `training_run_id` (`755bbf9d…`), `data_cutoff` (L), `target_date` (D), `expected_publication` (D+4), ventana de entradas (fechas y valores), y por variable y modelo: valor, error típico, aviso de extremo si procede. Si ya existe una emisión con el mismo `acquisition_run_id` y `target_date` → no se duplica (mensaje y salida 0).
- Si no se puede emitir: línea en `analysis/reports/estimates/attempts.jsonl` con el motivo.
### 3.3 Verificación diferida (`python -m glea.estimate --verify --run <run_id_más_reciente>`)
- Para cada emisión sin verificar cuya `target_date` ya tenga observación en el run indicado: añade una línea a `analysis/reports/estimates/verifications.jsonl` con `estimate_id`, `verified_at`, run usado, observado y error absoluto por modelo. Nunca modifica `estimates.jsonl`.
### 3.4 Exportación
- `export_viewer.py` genera **un fichero por variable** (decisión del alumno, 8-12): `estimates/<variable>/latest.json` (`Estimate`) y `estimates/<variable>/history.json` (`Estimates`, emisiones + verificaciones unidas, más reciente primero), con `<variable>` = `tmin` | `tmax` (4 ficheros). Validados contra los esquemas nuevos del OpenAPI.
- Cada cuerpo lleva `context` {`stationId`: `7211B`, `horizonDays`: 1, `variable`}, mismo criterio que el `Context` de v1 pero **sin** `runId` ni `split`.

## 4. Contrato (OpenAPI 1.1.0, solo aditivo)
- `GET /estimates/latest?stationId=7211B&horizonDays=1&variable=tmin|tmax` → `Estimate` (200) o 404 si no hay emisión.
- `GET /estimates?stationId=7211B&horizonDays=1&variable=tmin|tmax` → `Estimates` (lista, más reciente primero; 200 con lista vacía si no hay).
- Los tres parámetros son obligatorios: si falta alguno o es inválido → 400 con `Problem`. Java comprueba que el `context` del fichero coincide con la petición antes de servirlo; si no coincide → 500 con `Problem`.
- `horizonDays = 1`: el modelo predice a +1 día respecto al origen `t = L + 1` (entradas ≤ `L`, objetivo `D = L + 2`). Se documenta en `docs/viewer/README.md`.
- Esquemas: `EstimateContext` {`stationId`, `horizonDays`, `variable`}; `Estimate` (`context`, ids, fechas `issuedAt`, `dataCutoff`, `targetDate`, `expectedPublication`, `inputs[]` {date, observedC|null}, `predictions[]` {model: M0|M1, family: ridge|hgb, predictedC, typicalErrorC, extremeWarning: boolean}, `verification` {observedC, absErrorC por predicción} | null). Mismas reglas que v1: null = ausente, nunca 0; `additionalProperties: false`.
- `Estimates` lleva además `lastAttempt` (decisión del alumno, 8-12): **obligatorio y nullable** (null = no hay intentos fallidos), `additionalProperties: false`. `lastAttempt` = {`attemptedAt` (date-time), `reason`: {`code`: `missing_input` | `no_published_data` (enum cerrado), `date`: date | null, `variable`: `tmin` | `tmax` | null}, `message`}. Sale del último intento de `attempts.jsonl`.
- El visor muestra `lastAttempt` solo si `attemptedAt` es posterior al `issuedAt` de la emisión más reciente; si no hay emisiones, siempre.
- `/estimates/latest` sigue devolviendo 404 (`Problem` genérico) cuando no hay emisión; el visor obtiene el motivo de `/estimates`.
- Las tres operaciones v1 no cambian. Actualizar `docs/viewer/README.md` (sección nueva) y añadir fixtures de estimación a `demo.json` para el modo `mock` (rotuladas como simuladas).

## 5. Java
- Endpoints nuevos en el paquete `viewer`, mismas reglas: parámetros validados (400), 404 si no hay fichero, `Problem`, CORS, rutas protegidas. Solo con `--serve`. Pruebas WebMvc.

## 6. Angular
- Pestaña nueva **«Estimación»**:
  - Cabecera fija: *"Estimación para el {D} con datos publicados por AEMET hasta el {L} · AEMET publicará el dato real hacia el {D+4} · No es un pronóstico de mañana"*.
  - Tarjetas Tmin y Tmax: Ridge-M1 destacado con su error típico (±), HGB-M1 y M0 como comparación; aviso de extremo si procede.
  - Gráfico de la ventana de entradas (7 días observados) y el punto estimado en D (diferenciado visualmente: estimado ≠ observado).
  - Historial: emisiones anteriores con su estado ("pendiente de publicación" o error real cuando está verificado).
  - Estados: sin emisión (con motivo), error de transporte visible con reintento manual; sin caída a datos simulados en modo `http`.
- Pruebas del frontend en verde (`test:contract`, `test`, `build`, `test:e2e` si es posible).

## 7. Pruebas mínimas
1. Fila de inferencia: ninguna entrada con fecha ≥ D−1; usa exactamente L−6…L.
2. Ventana incompleta → sin emisión y motivo registrado.
3. Registro de solo añadir: tras una segunda emisión, el prefijo del fichero conserva su hash; emisión duplicada → no se escribe.
4. Los modelos finales reproducen `test_predictions.csv` (si no → error).
5. Verificación: solo cuando hay observación; no modifica `estimates.jsonl`.
6. Esquemas nuevos: los cuerpos exportados y los fixtures validan; las operaciones v1 siguen validando.
7. Java: 200/400/404 de los endpoints nuevos; CORS.

## 8. Ejecución real (la hace el alumno, con Claude Code)
1. `$env:SPRING_DATASOURCE_URL='jdbc:postgresql://localhost:5432/gleaweather'; .\mvnw.cmd -q spring-boot:run "-Dspring-boot.run.arguments=--download --start=2026-11-01 --end=<mañana>" 2>&1 | Tee-Object docs\evidence\2026-12-08-descarga-2026.txt; Remove-Item Env:SPRING_DATASOURCE_URL`
2. `python -m glea.estimate --run <run_id>` y `python run_all.py` (o solo la exportación).
3. `--serve` + visor: pestaña «Estimación» con datos reales. Capturas.

## 9. Auditoría
- [ ] Hashes de ficheros congelados y del run de entrenamiento intactos.
- [ ] Modelos finales reproducen el test; manifiesto con hashes.
- [ ] Prueba 1 (corte) revisada a mano.
- [ ] Registro de solo añadir comprobado.
- [ ] Contrato 1.1.0 aditivo (v1 intacto); README del visor actualizado.
- [ ] Interfaz: ningún texto que presente la estimación como "mañana".
- [ ] Todas las suites en verde; evidencias guardadas; informe en `docs/tasks/2026-12-08-auditoria-estimacion.md`.

## 10. Incidencias
(vacío)
