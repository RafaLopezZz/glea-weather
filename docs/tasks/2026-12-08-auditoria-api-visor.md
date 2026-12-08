# Auditoría: API de lectura para el visor (opción A)

Fecha: 2026-12-08 · Especificación: [`2026-12-08-especificacion-api-visor.md`](2026-12-08-especificacion-api-visor.md) · Contrato: `docs/viewer/openapi-v1.json` · Implementa: OpenCode (lotes 1 y 2) · Orquesta y audita: Claude Code · Decide: Rafael López

Resultado: la sección 5 está en verde, salvo la verificación de extremo a extremo de la sección 4. Esa verificación la hace el alumno y queda pendiente. Java tiene 365 pruebas en verde y Python 72, en ambos casos repetidas por el auditor.

## 1. Lista de auditoría (sección 5)

| Punto | Estado | Evidencia |
|---|---|---|
| `frontend/`, `docs/viewer/` y los ficheros congelados sin cambios (hashes) | OK | Antes del lote 1, el auditor guardó el SHA-256 de 37 ficheros de `frontend/` (sin `node_modules`), 4 de `docs/viewer/` y 11 de `analysis/reports/`: protocolo, `test_*`, `validation.csv`, `selected.json`, los dos CSV del dataset y `post_metrics.*`. Después de los dos lotes, `sha256sum -c` no encuentra ninguna diferencia. Tampoco hay cambios en las migraciones `weather/src/main/resources/db/`. |
| Los cuerpos exportados validan contra el OpenAPI; las cifras coinciden con `test_results.csv` | OK | Son 9 ficheros, no 8: `runs.json` más 2 experimentos × 2 variables × predicciones y evaluación. El auditor los validó por su cuenta con `jsonschema` 4.25.1 (`Draft202012Validator`, `format_checker`, `$ref` resueltos sobre el OpenAPI completo) y todos validan. Cada `predictions.json` tiene 731 fechas únicas y ordenadas, del 2024-01-01 al 2025-12-31. MAE, RMSE y `n` de cada modelo, y ΔMAE M2−M1 de cada familia, coinciden con `test_results.csv` con una diferencia máxima de 8,9·10⁻¹⁶. ΔMAE M1−M0: Ridge tmin −0,3315 y tmax −0,4331; HGB tmin −0,3146 y tmax −0,4425. Las etiquetas están en UTF-8 («·», «ó»). |
| Sin `--serve` no se abre ningún puerto; con `--serve` no se llama a AEMET ni a la BD | OK | Por defecto, `spring.main.web-application-type=none`. `WeatherApplication` solo activa `SERVLET` con exactamente `["--serve"]`. Un oyente fija el modo para que `application.properties` no lo sobrescriba; así sigue la excepción autorizada en la sección 3 de la especificación. Todos los componentes del paquete `viewer` son `@ConditionalOnWebApplication(SERVLET)`. `WeatherApplicationModeTest` (4 pruebas) comprueba tres casos. Sin argumentos: `NONE` y sin servidor web. Con `--serve`: puerto real, y sondas que fallan si se abre una conexión JDBC o se pide algo a AEMET. Con `--serve` y otros argumentos: error de uso sin servidor. |
| Ninguna operación de escritura; errores sin detalles internos | OK | En el paquete `viewer` no hay JDBC, `DataSource`, `RestClient` ni AEMET. Solo hay lecturas (`Files.readAllBytes`) y solo con `GET`. Cualquier otro método recibe 405 `Problem`, y el CORS solo admite `GET` desde los orígenes configurados. Los errores son siempre `application/problem+json` con exactamente `title`, `status` y `detail`, con textos fijos en inglés y sin rutas, trazas ni contenido. Esto vale también para rutas inexistentes, errores de Tomcat y rechazos de CORS. |
| `test-all.ps1` y `pytest` en verde; salidas guardadas | OK | Java: `Tests run: 365, Failures: 0, Errors: 0, Skipped: 0` y `BUILD SUCCESS`, también en la repetición del auditor. Las trazas que aparecen en `WeatherApplicationModeTest` son esperadas: comprueban el rechazo de `--serve` con otros argumentos. Evidencia en `weather/docs/evidence/2026-12-08-suite-api-visor.txt`, sin coincidencias de `password=`, `jdbc:postgresql://` ni `api_key`. Python: `72 passed` en `analysis/reports/pytest.txt`, también en la repetición del auditor. |
| Informe | OK | Este documento. |

## 2. Lotes

| Lote | Contenido | Verificación |
|---|---|---|
| 1 (Python) | `glea/export_viewer.py`, con comprobación de SHA-256 como en `post_metrics`, validación `jsonschema`, contraste con `test_results.csv` y escritura atómica. `jsonschema==4.25.1` fijado. Integración al final de `run_all.py`, solo con el protocolo congelado. 14 pruebas nuevas. | `run_all.py` real: código 0, `reproducible: sí`, `export_viewer: correcto`. |
| 2 (Java) | Dependencias `spring-boot-starter-webmvc` y `spring-boot-starter-webmvc-test` (test). Arranque condicional. `--serve` en `GleaWeatherCommand` y en su ayuda. Paquete `com.glea.weather.viewer` con el controlador, `Problem`, filtro HTTP (CORS, método y `runId` antes del enrutado) y errores de Tomcat como `Problem`. `ViewerControllerTest` (59 casos) y `WeatherApplicationModeTest` (4). | Revisión del código y suite completa repetida por el auditor. |

## 3. Concreciones del orquestador (no fijadas en la especificación)

1. Un `runId` es «conocido» si figura en `runs.json`. Si falta o no se puede leer el fichero de un run conocido, la respuesta es 500 `Problem`.
2. El esquema `Problem` del contrato no admite más propiedades que `title`, `status` y `detail`. Por eso no se usa el `ProblemDetail` de Spring, que añade `type` e `instance`: se usa un registro propio en todas las rutas de error.
3. Los textos de `Problem` van en inglés y son genéricos, siguiendo la regla de mensajes de excepción en inglés del proyecto.
4. `horizonDays` solo admite el texto exacto `1`. `01` o `1.0` dan 400.
5. En la exportación, `createdAt` debe poder interpretarse como fecha-hora ISO 8601 con zona. Se comprueba en el código además de con `jsonschema`, porque su `format_checker` no valida `date-time` sin dependencias adicionales.
6. Las respuestas 403 de CORS también usan `Problem`, aunque el contrato no enumera el 403.

## 4. Incidencias

1. **Regeneración de `post_metrics.*`.** En el lote 1, OpenCode preguntó si el `run_all` real podía reescribir `post_metrics.*`. El auditor lo autorizó, porque es coherente con la decisión del alumno sobre `run_all`. Los tres ficheros se regeneraron byte a byte iguales; los hashes se han comprobado.
2. **Ampliación de `WeatherApplication`.** Además de fijar el tipo de aplicación, el código registra un oyente que reescribe `spring.main.web-application-type` en el entorno. Sin él, `application.properties` (`none`) anularía el modo decidido por el comando al vincular `spring.main.*`. El cambio sigue dentro de la excepción autorizada: `SERVLET` solo con `--serve`.
3. **Personalización del contenedor.** `ViewerTomcatErrors` sustituye la página de error HTML de Tomcat por `Problem` (por ejemplo, para barras codificadas `%2F` que Tomcat rechaza antes de MVC). Solo se activa con `--serve`.
4. **Uso de `git` por el auditor:** solo `status` y `diff` (lectura), como autoriza la especificación.

## 5. Pendiente del alumno

- **Verificación de extremo a extremo (sección 4).** El paso 3, que cambia `frontend/public/config.json`, es el único cambio permitido en `frontend/` y lo hace el alumno.
- **Capturas** para la memoria y la demo.
- **Commits:**
  - `analysis/`: `export_viewer.py`, sus pruebas, `requirements.txt`, `run_all.py`, `README.md` y `reports/viewer/`.
  - `weather/`: `pom.xml`, `application.properties`, `WeatherApplication.java`, `GleaWeatherCommand.java`, el paquete `viewer`, las pruebas y la evidencia.
  - Este informe.
