# Auditoría: paso 6–7 (KAN-20) + carga y recuperación (KAN-21)

Fecha: 2026-12-07 · Especificación: [2026-12-07-paso6-download-recover.md](2026-12-07-paso6-download-recover.md) · Implementa: OpenCode · Orquesta y audita: Claude Code

Resultado: **apto para revisión del alumno**. Suite final: **297 pruebas, 0 fallos, 0 errores, 0 omitidas** (base inicial: 210; 295 en la primera auditoría, +2 por el cierre de las dudas). Las dos dudas abiertas están resueltas por el alumno (sección 6).

## 1. Lista de auditoría (sección 4 de la especificación)

| Comprobación | Resultado | Evidencia |
|---|---|---|
| Solo se tocan los ficheros previstos; migraciones intactas; sin actuator | OK | `git diff --stat` + fecha de modificación: los ficheros modificados desde las 19:00 son solo los previstos o autorizados (lista en sección 2). `db/002`, `db/004`, `db/005` aparecen en el diff, pero su última modificación es de las 11:49 (antes de esta sesión, cambio previo del alumno). `pom.xml` (18:43) y `scripts/test-all.ps1` (11:49) tampoco se tocaron. Sin `actuator` en `pom.xml`. |
| La clave no aparece en logs ni mensajes | OK | `grep -i "api_key\|apiKey"` en `src/main/java`: solo campo, constructor, comprobación de vacío y cabecera `api_key` en `AemetOpenDataClient` y `AemetRunner`. El código nuevo no la referencia. Los dos únicos logs (`AcquisitionService`) imprimen tramo/fechas/bytes y `run_id`/error. |
| Cada petición HTTP pasa por `RequestPacer.beforeRequest()`; ningún reintento | OK | Hay un único `restClient.get()` por clase (`AemetOpenDataClient.java:168`, `AemetRunner.java:152`), y cada uno va precedido de `pacer.beforeRequest()` (líneas 166 y 150), también en el inventario. Pruebas: una invocación por petición (2 en inventario, 2 en `fetchDaily`). Los únicos `while` son la escritura del buffer en `AtomicFiles` y el troceado en `ChunkPlanner`. |
| Orden del run como en 2.3; manifiesto también en fallo | OK | `AcquisitionService.download`: plan (paso 0) → inventario → `save` → tramos → manifiesto → `markResult` → `load`. En el fallo: manifiesto `failed` con los ficheros obtenidos; `markResult(failed)` solo si el manifiesto se escribió; errores en `addSuppressed`. `AcquisitionServiceTest` (8) comprueba el orden y los dos fallos de cierre; `AcquisitionServicePostgresTest` (4) cubre 3.2a, 3.2b, el desbordamiento y el fallo del manifiesto en el cierre (`result` NULL). |
| La transacción de `RunLoader` abarca `raw_files` + `weather_records` + `persistence_status=complete`; `failed` fuera | OK | `TransactionTemplate.executeWithoutResult` contiene los dos INSERT y `markPersistence(complete)`. `markPersistence(failed)` se hace en el `catch`, fuera de la transacción. `RunLoaderPostgresTest` incluye un rollback real cuando falla el segundo registro. |
| Sin `ON CONFLICT`; sin conversión de la coma decimal | OK | Búsqueda en `src/main`: no hay coincidencias de `ON CONFLICT`, `replace(`, `parseDouble`, `NumberFormat` ni `DecimalFormat`. `RunLoaderPostgresTest` (3.3e) comprueba `"12,3"` como texto y `Ñ€` en JSONB. |
| Sin argumentos: ni red ni BD | OK | Prueba de humo manual: `.\mvnw.cmd spring-boot:run` sin argumentos → ayuda por stdout, código 0, sin excepciones ni conexiones. `GleaWeatherCommandTest` verifica que no se invocan ni el servicio ni el loader. `WeatherApplicationTests` arranca el contexto sin interactuar con `AemetRunner`. |
| `test-all.ps1` en verde; número de pruebas; salida guardada | OK | 297 pruebas, `BUILD SUCCESS` (ejecución final tras el cierre de las dudas). Salida en [`docs/evidence/2026-12-07-suite-paso6.txt`](../evidence/2026-12-07-suite-paso6.txt). Antes de guardarla se buscaron `password`, `jdbc:postgresql`, `api_key`, `AEMET_API_KEY` y `GLEAWEATHER_TEST_DB`: 0 coincidencias. Las pruebas PostgreSQL se ejecutaron (no omitidas): `AcquisitionRunRepositoryPostgresTest` 2, `RunLoaderPostgresTest` 6, `AcquisitionServicePostgresTest` 4, `StationRepositoryPostgresTest` 1. |
| Prueba de humo autorizada en la sección 0 | OK | `--spring.datasource.url=jdbc:postgresql://nohost/x --download --start=2010-01-01 --end=2010-06-01` → ayuda + `IllegalArgumentException: Invalid command options.`, código 1, sin `PSQLException` ni `UnknownHost` (no intentó conectar). |

## 2. Ficheros de esta sesión

- Nuevos: `aemet/RequestPacer`, `acquisition/RunState`, `acquisition/RunLoader`, `acquisition/AcquisitionService`, `acquisition/AcquisitionConfiguration`, `cli/GleaWeatherCommand`; pruebas `RequestPacerTest`, `RunLoaderTest`, `RunLoaderPostgresTest`, `AcquisitionServiceTest`, `AcquisitionServicePostgresTest`, `GleaWeatherCommandTest`; `docs/MANUAL-USUARIO.md`; este informe y la evidencia.
- Modificados: `AemetClientConfiguration` (bean del limitador), `AemetOpenDataClient` y `AemetRunner` (constructor + `beforeRequest`; `AemetRunner` deja de ser `CommandLineRunner` y `importStationInventory` pasa a `public`), `AcquisitionRunRepository` (3 métodos), `RawFileStore` (solo se añade `readVerified`, autorizado), `WeatherApplication` (solo `setAddCommandLineProperties(false)`, autorizado), `application.properties` (`glea.raw-root`), pruebas existentes adaptadas (`AemetOpenDataClientTest`, `AemetRunnerTest`, `AcquisitionRunRepositoryTest`, `AcquisitionRunRepositoryPostgresTest`, `RawFileStoreTest`, `WeatherApplicationTests`) y la especificación (decisiones anotadas).
- Nota: el diff de `AemetRunnerTest` (318 líneas) mezcla cambios anteriores a esta sesión con la adaptación de este encargo; con git no se pueden separar sin el commit del alumno.

## 3. Incidencias

1. **`mvnw`/`mvnw.cmd` con comentarios traducidos y LF (previa, resuelta por el alumno).** Antes del lote 1, `test-all.ps1` no arrancaba (`cmd.exe` leía `ET` en lugar de `SET`). El auditor se detuvo y no convirtió el fichero. El alumno restauró ambos ficheros con `git checkout` a la versión del commit y añadió la regla de no tocar ficheros de terceros (sección 0). Tras la restauración, la base quedó en 210 pruebas en verde.
2. **Fallo de orquestación (sin efecto en el código).** Orca rechazó un mensaje de seguimiento del lote 1 (`Dispatch ... does not belong to this worker or Run`). Ese dispatch se abandonó, sin borrar ni detener ningún proceso, y las correcciones se lanzaron como tarea nueva. A partir de ahí, cada lote y cada corrección se lanzó como tarea independiente.

## 4. Decisiones del alumno durante la sesión (anotadas en la especificación)

1. `markPersistence` exige actualizar exactamente 1 fila, con `WHERE` distintos para `complete` y `failed` (2.2).
2. `RunLoader`: si falla `markPersistence(failed)`, se añade con `addSuppressed` y se relanza la excepción original (2.4).
3. `RawFileStore.readVerified` (lectura única + verificación sobre los mismos bytes) sustituye a `verify` + lectura por separado. Es una excepción autorizada a la sección 0.
4. `AcquisitionService`, camino de fallo: se intentan el manifiesto y `markResult(failed)` y se usa `addSuppressed` (2.3.6).
5. `ChunkPlanner.plan` como paso 0, antes de red y BD. Regla: todo run registrado tiene manifiesto (2.3.0).
6. Códigos de salida del comando: sin argumentos → 0; inválidos → stderr + `IllegalArgumentException` (2.5).
7. Limitación documentada: `result` NULL = run interrumpido sin cierre (2.3).
8. `WeatherApplication`: `setAddCommandLineProperties(false)`. La configuración solo se toma de `.env` o de variables de entorno (sección 0).
9. Manual de usuario en `docs/MANUAL-USUARIO.md`.

## 5. Concreciones del orquestador (no cambian decisiones; revisar si no encajan)

- **Validación:** `RequestPacer`, `RunLoader` y `AcquisitionService` rechazan nulos con `IllegalArgumentException`. `RequestPacer` rechaza además los intervalos negativos.
- **`AcquisitionRunRepository`:** un `status` distinto de `complete`/`failed` lanza `IllegalArgumentException`, porque la especificación solo define esas dos variantes. Los instantes sin precisión de microsegundos se rechazan, igual que en `AcquisitionRun`.
- **Cuándo marca `failed` `RunLoader`:** cualquier fallo tras el paso 1 (manifiesto, `readVerified`, parseo, inserciones) marca `failed`, también antes de abrir la transacción. Lo exige la prueba 3.3a. Los rechazos del paso 1 no cambian el estado en BD.
- **Activación de las pruebas PostgreSQL:** las nuevas reutilizan la propiedad `acquisition.runs.postgres.test`, para no modificar `test-all.ps1`.
- **`importStationInventory()`:** pasa a `public`, sin cambiar su lógica, para poder llamarla desde `acquisition`.
- **Error vacío en el manifiesto `failed`:** si la excepción no tiene mensaje, se usa el nombre simple de su clase, porque `AcquisitionManifest` exige un error no vacío.
- **`DateTimeException` de `ChunkPlanner.plan`:** se envuelve en `IllegalArgumentException`, como pide la decisión 5.
- **Opcional del código 2 sin traza:** no se implementó, porque requería tocar la configuración de logging. Los argumentos inválidos terminan con código 1 y la traza de Spring.

### Correcciones pedidas a OpenCode
- **Lote 1:** faltaba Javadoc en español en `RequestPacer` y en el bean, y validación del constructor.
- **Lote 3** (aplicadas en el lote 4): `isTextual()` → `isString()`, Javadoc del constructor y de la configuración, y validación de nulos en `RunLoader`.
- **Lote 5:** Javadoc de los beans y del comando, línea de configuración en la ayuda y prueba explícita con `--spring.datasource.url`.
- **Lotes 2 y 4:** sin correcciones.
- **Tras la auditoría:** cierre de la duda 1 (`recordFailure`, pruebas y manual).

## 6. Dudas de la auditoría (resueltas por el alumno)

1. **Contradicción entre la decisión 4 y la regla de la decisión 5 / limitación 7.** Si en el camino de fallo no se podía escribir el manifiesto `failed`, el código seguía llamando a `markResult(failed)` y dejaba un run `failed` sin manifiesto.
   - **Decisión del alumno:** opción (b). `markResult(failed)` solo se llama si `writeManifest` tuvo éxito; si no, `result` queda NULL (limitación 7).
   - **Corrección aplicada** en `AcquisitionService.recordFailure` (OpenCode). Antes de corregirla, las dos pruebas nuevas fallaban (rojo); después pasan (verde).
   - **Pruebas:** unitaria (fallo del manifiesto → no se llama a `markResult`, el error queda en `suppressed`; fallo de `markResult` tras un manifiesto correcto → el error queda en `suppressed`) y PostgreSQL (fallo de tramo + fallo de manifiesto → `result` NULL, error del manifiesto en `suppressed`).
   - Se amplió la limitación 7: "el estado lo decide la BD; si se escribió el manifiesto complete pero falló markResult(complete), el run queda NULL y se relanza con run_id nuevo; el orden manifiesto→BD es deliberado".
2. **HTTP 429 en el inventario.** **Decisión del alumno:** aceptado. Un 429 en el inventario no crea ningún run y termina con código ≠ 0. Queda anotado en la especificación (2.3) y en el manual.

`docs/MANUAL-USUARIO.md` se actualizó en las filas de `result` NULL y del 429.

## 7. Pendiente para el alumno

- **Tildes en la ayuda:** comprobar en un terminal normal que la ayuda se ve bien. En la salida capturada desde PowerShell aparecía `configuraci�n`; parece un problema de codificación de la consola, no del código, pero no está verificado.
- **Sección 6 de la especificación:** crear la BD `gleaweather`, hacer la prueba real con un tramo y después lanzar la serie completa.
- **Commits:** los cambios están sin confirmar. Uso de git del auditor: solo de lectura (`git diff --stat`, `git diff --name-only`, `git status`, `git ls-files`, `git rev-parse`), como pide la sección 4.
