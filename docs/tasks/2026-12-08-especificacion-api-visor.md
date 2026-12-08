# Encargo: API de lectura para el visor Angular (opción A: Python exporta, Spring Boot sirve)

Fecha: 2026-12-08 · Decide: Rafael López · Implementa: OpenCode · Orquesta y audita: Claude Code
Contrato: `docs/viewer/openapi-v1.json` (OpenAPI 3.1) y `docs/viewer/README.md`. **El contrato y el frontend no se modifican.**

## 0. Reglas que no se negocian
- Siguen vigentes las reglas de las especificaciones de Java (`weather/docs/tasks/2026-12-07-paso6-download-recover.md`, sección 0) y de Python (`analysis/docs/2026-12-08-especificacion-python.md`, sección 0). Git solo en lectura.
- **No tocar** `frontend/`, `docs/viewer/`, migraciones, ficheros congelados de `analysis/reports/` ni ficheros de terceros.
- **Nada se recalcula con el test**: la exportación lee las predicciones congeladas (`test_predictions.csv`) tras comprobar su SHA-256 (igual que `post_metrics`). No se entrena nada.
- La API es **solo lectura** (GET), sin credenciales, sin escritura, sin base de datos y sin llamadas a AEMET.
- `--serve` **no descarga ni carga nada**. Sin `--serve`, la aplicación sigue siendo de línea de comandos y **no abre ningún puerto**.

## 1. Decisiones del alumno (8-12)
1. **Opción A:** Python calcula y exporta los cuerpos exactos de las respuestas, validados contra el OpenAPI; Spring Boot los sirve. Se mantiene el reparto: Python calcula, Java sirve.
2. **Una familia = un experimento**, sin cambiar el contrato: `runId` = `755bbf9d-ridge` y `755bbf9d-hgb`. M0 = persistencia; M1 = familia con configuración térmica; M2 = misma familia con precipitación. `label` = "Ridge · adquisición 755bbf9d" / "HGB · adquisición 755bbf9d".
3. **Solo `test`**: `splits: ["test"]`; `split=validation` → 404 (partición no disponible, permitido por el contrato). Validación = vía futura.
4. `createdAt` = instante de congelado del protocolo (`protocol_frozen.json`), en UTC ISO 8601. El run de adquisición (`755bbf9d-e888-4825-b2f0-a8e39cb4b9b6`) se indica en `label`.

## 2. Parte Python: `analysis/glea/export_viewer.py`
- Entrada: `reports/test_predictions.csv` (SHA-256 comprobado), `reports/protocol_frozen.json`.
- Salida en `analysis/reports/viewer/v1/`:
  - `runs.json` → cuerpo `Runs` con los dos experimentos (`stationId` 7211B, `horizonDays` 1, `splits` ["test"], `variables` ["tmin","tmax"]).
  - `<runId>/test/<variable>/predictions.json` → cuerpo `Predictions`.
  - `<runId>/test/<variable>/evaluation.json` → cuerpo `Evaluation`.
- `period` = partición **completa** del test: `2024-01-01` a `2025-12-31` (inclusive). `points` = todas las fechas objetivo de la partición, en orden y sin repetir; `observedC`/`predictedC` = `null` si faltan (nunca 0 ni interpolados). Cada punto contiene M0, M1 y M2 exactamente una vez.
- `evaluation`: por modelo, `n` = fechas con predicción y observación; MAE y RMSE (RMSE = raíz del error cuadrático medio) **sin redondear**. Comparaciones: `M1` frente a `M0` y `M2` frente a `M1`, cada una recalculada sobre **su propia intersección** de fechas, con su `n`; `deltaMaeC = modelMaeC − referenceMaeC`. Las cifras deben coincidir con `test_results.csv` (tolerancia 1e-9).
- **Validación obligatoria**: cada fichero se valida con `jsonschema` (Draft 2020-12) contra el esquema de su operación en `docs/viewer/openapi-v1.json`, resolviendo los `$ref` de `components`. Si alguno no valida → error y no se escribe nada (escritura en carpeta temporal y renombrado al final).
- `run_all.py` lo ejecuta al final, solo con el protocolo congelado.
- Añadir `jsonschema` (versión fijada) a `requirements.txt`.

## 3. Parte Java: comando `--serve`
- Dependencias: `spring-boot-starter-webmvc` y, para pruebas, `spring-boot-starter-webmvc-test` (nombres de Spring Boot 4).
- Por defecto **sin servidor web**: `spring.main.web-application-type=none` en `application.properties`. `WeatherApplication` activa `WebApplicationType.SERVLET` **solo** si el primer argumento es exactamente `--serve` (sin más argumentos). Se mantiene `setAddCommandLineProperties(false)`.
- `GleaWeatherCommand` acepta `--serve` (no imprime ayuda ni error y no hace nada más). La ayuda lo documenta.
- Configuración solo por entorno/`.env`: `glea.viewer-root=${GLEA_VIEWER_ROOT:../analysis/reports/viewer/v1}`, `server.port=${SERVER_PORT:8080}`, `glea.viewer-origins=${GLEA_VIEWER_ORIGINS:http://127.0.0.1:4200,http://localhost:4200}`.
- Paquete nuevo `com.glea.weather.viewer`: controlador con las tres operaciones bajo `/api/v1`:
  - `GET /runs`, `GET /runs/{runId}/predictions`, `GET /runs/{runId}/evaluation`.
  - Parámetros obligatorios en las tres: `stationId`, `horizonDays`, `split`, `variable`. Valores válidos: `7211B`, `1`, `test|validation`, `tmin|tmax`. Ausente o inválido → **400**.
  - `runId`: solo `[a-z0-9-]{1,64}` (si no → 400). Desconocido → **404**. `split=validation` → **404**.
  - Sirve el fichero exportado correspondiente **tal cual** (bytes, `application/json`), tras comprobar que su `context` coincide con la petición (si no → 500 con `Problem`).
  - `/runs` filtra por el contexto pedido (para `split=validation` devuelve `{"runs": []}` con 200, como permite el contrato).
  - Errores: cuerpo `Problem` (`title`, `status`, `detail`), `application/problem+json`, sin rutas internas, trazas ni contenido de ficheros.
  - CORS: solo GET, solo los orígenes configurados.
  - La ruta del fichero se construye con valores ya validados y se comprueba que no sale de `glea.viewer-root`.
- Pruebas (`@WebMvcTest` + `MockMvcTester`, con una carpeta temporal de ficheros de ejemplo): 200 en las tres operaciones; 400 por cada parámetro ausente o inválido; 404 por `runId` desconocido y por `validation`; `runId` con `..` o `/` rechazado; CORS permitido para el origen configurado y denegado para otro; sin `--serve` no hay servidor web (prueba de arranque o de configuración).

## 4. Verificación de extremo a extremo (la hace el alumno, con Claude Code)
1. `python run_all.py` → genera `reports/viewer/v1/`.
2. `.\mvnw.cmd spring-boot:run "-Dspring-boot.run.arguments=--serve"` (desde `weather`).
3. `frontend/public/config.json` en modo `http` con `http://localhost:8080/api/v1` (fichero de configuración pública: es el único cambio permitido en `frontend/`, y lo hace el alumno).
4. `npm start` en `frontend/` y comprobar ambos experimentos, ambas variables, y que los ΔMAE coinciden con `test_results.md`.
5. Capturas para la memoria y la demo.

## 5. Auditoría (Claude Code)
- [ ] `frontend/`, `docs/viewer/` y los ficheros congelados sin cambios (hashes).
- [ ] Los 8 cuerpos exportados validan contra el OpenAPI; las cifras coinciden con `test_results.csv`.
- [ ] Sin `--serve` no se abre ningún puerto; con `--serve` no se llama a AEMET ni a la BD.
- [ ] Ninguna operación de escritura; errores sin detalles internos.
- [ ] `test-all.ps1` y `pytest` en verde; salidas guardadas en `weather/docs/evidence/` y `analysis/reports/`.
- [ ] Informe en `docs/tasks/2026-12-08-auditoria-api-visor.md`.

## 6. Fuera de alcance
Validación en el visor, autenticación, despliegue, datos en PostgreSQL (opción C), cambios en el frontend.
