# Encargo: paso 6–7 (KAN-20) + carga y recuperación (KAN-21)

Fecha: 2026-12-07 · Decide: Rafael López · Implementa: OpenCode · Orquesta y audita: Claude Code
Plan B (entrega 11-12-2026 09:59). Este documento es la única especificación: si algo no está aquí, se pregunta, no se inventa.

## 0. Reglas que no se negocian
- NO editar migraciones `src/main/resources/db/001..005`. NO crear migraciones nuevas salvo que el alumno lo apruebe.
- NO ejecutar `git` (ni add, ni commit, ni stash). Los commits los hace el alumno.
- NO leer, imprimir ni registrar `.env`, contraseñas ni `AEMET_API_KEY`. Ningún mensaje de error ni log incluye la clave, la URL `datos` ni el contenido descargado.
- NO reintentos automáticos de ningún tipo.
- Mantener: Java 25, Spring Boot 4.1.1, `JdbcClient`, Jackson 3 (`tools.jackson.*`), comentarios y Javadoc en español, mensajes de excepción en inglés (estilo actual).
- No tocar el comportamiento validado de `AemetOpenDataClient.fetchDaily`, `RawFileStore`, `AtomicFiles`, `ManifestWriter`, `AcquisitionManifest`, `ManifestFile`, `ChunkPlanner`. Solo se permite cambiar constructores para inyectar el limitador (punto 2). Excepción autorizada por el alumno (07-12): añadir `RawFileStore.readVerified(StoredRawFile)` (ver 2.4); `store` y `verify` no cambian.
- NO tocar ficheros de terceros: Maven Wrapper (`mvnw`, `mvnw.cmd`, `.mvn/`). Ni comentarios ni finales de línea (los fija `.gitattributes`).
- Excepción autorizada por el alumno (07-12): editar `WeatherApplication.java` solo para crear el `SpringApplication` y llamar a `setAddCommandLineProperties(false)` antes de `run`. Nada más en ese fichero. Motivo: Spring aplicaba las opciones `--clave=valor` como propiedades antes de que `GleaWeatherCommand` las validara. Configuración solo por `.env` / variables de entorno; se documenta en la ayuda del comando y en el manual de usuario. Prueba de humo manual (no automática): `--spring.datasource.url=jdbc:postgresql://nohost/x --download ...` debe terminar con error de uso sin intentar conectar.
- Read timeout sigue en 2 s (lo exige `AemetTransportTest`).
- Las pruebas existentes deben seguir en verde. Se ejecutan con `.\scripts\test-all.ps1` desde `weather`.

## 1. Decisiones del alumno (7-12)
1. **Arranque:** `AemetRunner` deja de implementar `CommandLineRunner`. Conserva su lógica (`importStationInventory`) pero la invoca el comando. Sin argumentos el programa imprime la ayuda y termina sin llamar a AEMET ni a la base de datos.
2. **Ritmo:** al menos **2 s entre el inicio de una petición HTTP a AEMET y el inicio de la siguiente**, contando todas (inventario, sobre y `datos`). Un HTTP 429 (o cualquier fallo) → el run queda `failed` con el error y el programa se detiene. El alumno decide cuándo relanzar; cada relanzamiento es un `run_id` nuevo.
3. **Carga:** Java conserva, Python interpreta. Cada elemento del array JSON original → una fila de `weather_records` con `position` (0..n-1), `payload` = el objeto tal cual (JSONB, sin convertir la coma decimal), `record_date` = campo `fecha`.

## 2. Piezas a implementar

### 2.1 `aemet/RequestPacer` (nuevo)
- `RequestPacer(Duration minInterval, Clock clock, Sleeper sleeper)`; `Sleeper` es una interfaz funcional (`void sleep(Duration)`), por defecto `Thread.sleep`.
- `void beforeRequest()`: si la petición anterior empezó hace menos de `minInterval`, duerme lo que falta; después registra el inicio actual. Seguro con un solo hilo (no hace falta concurrencia).
- `static RequestPacer none()` para pruebas (no espera).
- Bean único de 2 s en `AemetClientConfiguration`, compartido por `AemetOpenDataClient` y `AemetRunner`.
- Se llama a `beforeRequest()` justo antes de CADA petición HTTP de ambas clases (por eso basta tocar su método `request` privado).
- Actualizar los constructores y las pruebas existentes que los usan (`RequestPacer.none()`).

### 2.2 `AcquisitionRunRepository` (ampliar)
- `markResult(UUID runId, String result, Instant completedAt)` → `UPDATE ... SET result, completed_at WHERE run_id = ? AND result IS NULL`; si no actualiza 1 fila → `IllegalStateException`.
- `markPersistence(UUID runId, String status, Instant persistedAtOrNull)`; si no actualiza exactamente 1 fila → `IllegalStateException` (decisión del alumno, 07-12):
  - `complete`: `WHERE run_id = :runId AND result = 'complete' AND persistence_status IN ('pending','failed')`.
  - `failed`: `WHERE run_id = :runId AND persistence_status <> 'complete'`.
- `Optional<RunState> findState(UUID runId)` con `result` y `persistence_status`.
- Instantes con precisión de microsegundos y pasados como `OffsetDateTime` UTC (igual que `save`).

### 2.3 `acquisition/AcquisitionService` (nuevo) — orquestación
`UUID download(LocalDate start, LocalDate end)`; estación fija `7211B`, fuente `AEMET`.
0. `chunks = ChunkPlanner.plan(start, end)`, antes de cualquier llamada a red o BD (decisión del alumno, 07-12). Si falla → `IllegalArgumentException` al llamante, sin run, sin manifiesto y sin llamadas a AEMET. **Regla sin excepciones: todo run registrado tiene manifiesto.** Prueba: fechas que desbordan → excepción, 0 filas en `acquisition_runs`, ningún fichero creado, fetcher e inventario no invocados.
1. `stationDbId = aemetRunner.importStationInventory()`.
2. `runId = UUID.randomUUID()`, `requestedAt = now` (truncado a microsegundos); `runRepository.save(...)`.
3. Con los `chunks` del paso 0, para cada tramo: `payload = fetcher.fetch("7211B", chunk)` → `rawFileStore.store(...)` → `ManifestFile.of(stored, chunk, payload.contentType())`. `fetcher` es una interfaz funcional `DailyFetcher` (en producción `aemetOpenDataClient::fetchDaily`) para poder probar sin red.
4. Si todos OK → manifiesto `complete`; si cualquier excepción → manifiesto `failed` con `error` = mensaje de la excepción (ya saneado) y los ficheros obtenidos hasta ese momento. El manifiesto se escribe SIEMPRE que exista el run.
5. `runRepository.markResult(runId, complete|failed, completedAt)`.
6. Si `failed`: se registra en log el `run_id` y el error y se relanza la excepción (salida con código ≠ 0). No se carga nada en BD. En el camino de fallo se escribe el manifiesto `failed`; cualquier excepción se añade con `addSuppressed` a la excepción original y se relanza la original (decisión del alumno, 07-12; mismo criterio que `RunLoader`). **`markResult(failed)` solo se llama si el manifiesto se escribió con éxito**; si no, `result` queda NULL (ver limitación documentada) (decisión del alumno tras la auditoría, 07-12, opción b). Prueba: fallo de tramo + fallo de manifiesto → `result` NULL, excepción original con el error del manifiesto en `suppressed`.
7. Si `complete`: `runLoader.load(runId)`. Devuelve `runId`.
- **Limitación documentada (decisión del alumno, 07-12):** si falla la escritura del manifiesto `complete` o el `markResult(complete)` (p. ej., disco lleno), el run queda con `result` NULL. `result` NULL = run interrumpido sin cierre (igual que un corte de luz, ver pregunta 3.9); se relanza con un `run_id` nuevo. No se marca `failed`, porque sería cerrar un run sin manifiesto. Lo mismo si falla el manifiesto `failed` en el camino de fallo. El estado lo decide la BD: si se escribió el manifiesto `complete` pero falló `markResult(complete)`, el run queda NULL y se relanza con `run_id` nuevo; el orden manifiesto → BD es deliberado. Un 429 (o cualquier fallo) en el inventario ocurre antes de `save`: no hay run, código ≠ 0 (aceptado por el alumno, 07-12).
- Log (SLF4J) de una línea por tramo: `tramo i/39 inicio–fin OK bytes`. Nada de contenido ni URLs.

### 2.4 `acquisition/RunLoader` (nuevo) — KAN-21
`void load(UUID runId)`:
1. `findState`: exige `result = complete` y `persistence_status` en `pending|failed`. Si `complete` → `IllegalStateException("Run already persisted")` (no se recarga: así no hay duplicados). Si `result` no es `complete` → rechazo ("download again with a new run").
2. `manifest = manifestWriter.read("7211B", runId)`; comprueba que `manifest.runId()` y `result` coinciden con la BD.
3. Para cada `ManifestFile`: `bytes = rawFileStore.readVerified(...)` (decisión del alumno, 07-12, sustituye a `verify` + lectura por separado). `readVerified(StoredRawFile) → byte[]` reutiliza `resolve`, lee el fichero una sola vez y comprueba tamaño y SHA-256 sobre esos mismos bytes; si no coinciden o el fichero falta → `IllegalStateException` (estado del disco, mismo criterio que `ManifestWriter.read`), con mensaje sin contenido del fichero. Si falla → excepción, sin insertar nada. Pruebas: bytes correctos se devuelven idénticos; un byte alterado → excepción; fichero borrado → excepción; ruta que sale de la raíz → rechazada.
4. Con esos bytes, decodifica una COPIA con el charset del `contentType` (`charset=` del parámetro; si es nulo o no tiene charset → `ISO-8859-15`, documentado), parsea un array JSON de objetos.
5. **Una sola transacción** (`TransactionTemplate` con `DataSourceTransactionManager` sobre el `DataSource` existente; declarar el bean en una configuración): INSERT `raw_files` (por fichero) → INSERT `weather_records` (por posición, `payload` con `CAST(:payload AS jsonb)`, `record_date` = `fecha` parseada o NULL si falta) → `markPersistence(complete, now)`.
6. Si algo falla dentro: rollback y, FUERA de la transacción, `markPersistence(runId, "failed", null)`; relanza la excepción. Si `markPersistence(failed)` falla a su vez, esa excepción se añade con `addSuppressed` a la original y se relanza la original (decisión del alumno, 07-12). Los originales y el manifiesto no se tocan.
- Sin `ON CONFLICT DO NOTHING`: una clave repetida es un error explícito.

### 2.5 `cli/GleaWeatherCommand` (nuevo, `ApplicationRunner`)
- `--download --start=AAAA-MM-DD --end=AAAA-MM-DD` (fin exclusivo, convención `[start, end)`) → `AcquisitionService.download`. Imprime el `run_id`.
- `--recover=<run_id>` → `RunLoader.load(UUID)`. Imprime el resultado.
- Sin argumentos o argumentos inválidos → ayuda en español y salida sin efectos. Decisión del alumno (07-12):
  - Sin argumentos: ayuda por stdout, código 0.
  - Argumentos inválidos (fecha mal formada, `--download` sin `--start`/`--end`, `--download` y `--recover` a la vez, UUID inválido): ayuda por stderr, `IllegalArgumentException`, código ≠ 0, sin AEMET ni BD.
  - Opcional si no complica el lote: error de uso en una línea, sin traza, código 2 (`ExitCodeGenerator`).
- Fallo → excepción → Spring termina con código ≠ 0.
- Raíz de datos: propiedad `glea.raw-root=${GLEA_RAW_ROOT:../data/raw}` en `application.properties`; con ella se crean los beans `RawFileStore` y `ManifestWriter`.

## 3. Pruebas mínimas (nuevas)
PostgreSQL: mismo patrón que `AcquisitionRunRepositoryPostgresTest` (variables `GLEAWEATHER_TEST_*`, exige `/gleaweather_test`, sin contexto de Spring). Como `RunLoader` hace commit, limpiar en `finally` en orden de claves: `weather_records` → `raw_files` → `acquisition_runs` → `stations`, solo de los `run_id`/ids creados por la prueba. Ficheros en `@TempDir`.

1. `RequestPacerTest`: 1ª petición sin espera; 2ª a los 0,5 s espera 1,5 s; 3ª tras 3 s sin espera (reloj y sleeper falsos).
2. `AcquisitionServicePostgresTest` (fetcher falso, inventario falso o `stationDbId` inyectable):
   a. 3 tramos OK → manifiesto `complete`, 3 ficheros, BD `result=complete`, `persistence_status=complete`, 3 `raw_files`, N `weather_records` con `record_date` correcto.
   b. Falla el tramo 2 (simular 429) → manifiesto `failed` con 1 fichero y error; BD `result=failed`; 0 `raw_files`; la excepción llega al llamante.
3. `RunLoaderPostgresTest`:
   a. Original alterado tras la descarga → `load` falla, 0 filas insertadas, `persistence_status=failed`.
   b. Recuperación: run `complete` + `failed`, original intacto → `load` (= `--recover`) lo deja `complete` con el mismo `run_id`.
   c. Repetir `load` sobre un run ya `complete` → rechazado, el número de filas no cambia.
   d. `load` sobre un run `failed` → rechazado.
   e. Payload ISO-8859-15 con `Ñ` y coma decimal → en JSONB aparece `Ñ` y `"12,3"` como texto.
4. `GleaWeatherCommandTest`: sin argumentos no invoca ni servicio ni loader; `--start` mal formado → error de uso.

## 4. Lista de auditoría (Claude Code, antes de entregar al alumno)
- [ ] `git diff --stat`: solo se tocan los ficheros previstos; migraciones intactas; sin actuator.
- [ ] `grep -ri "api_key\|apiKey"` en código nuevo: la clave no aparece en logs ni mensajes.
- [ ] Cada petición HTTP pasa por `RequestPacer.beforeRequest()` (inventario incluido). Ningún bucle de reintento.
- [ ] Orden del run exactamente como en 2.3; manifiesto escrito también en fallo.
- [ ] La transacción de `RunLoader` abarca raw_files + weather_records + `persistence_status=complete`; el `failed` se marca fuera.
- [ ] Sin `ON CONFLICT`. Sin conversión de la coma decimal en Java.
- [ ] Sin argumentos: ni red ni BD.
- [ ] `.\scripts\test-all.ps1` en verde; número de pruebas anotado; salida guardada en `docs/evidence/2026-12-07-suite-paso6.txt`.
- [ ] Informe de auditoría en `docs/tasks/2026-12-07-paso6-auditoria.md`: qué se comprobó, qué se corrigió, dudas abiertas para el alumno.

## 5. Fuera de alcance (no hacer)
Refactor de `AemetRunner`, reintentos, estado `partial`, reconciliación avanzada, Python, `.jar` (KAN-22).

## 6. Después (lo hace el alumno, no los agentes)
1. Crear la BD `gleaweather` y aplicar 001–005 (`docs/DATABASE-SETUP.md`).
2. Prueba real con UN tramo: `--download --start=2010-01-01 --end=2010-06-01`.
3. Si va bien: serie completa `--start=2010-01-01 --end=2026-01-01` y guardar el log en `docs/evidence/`.

## 7. Incidencias
- **2026-12-07 19:08 — `mvnw.cmd` con LF bloquea `test-all.ps1`.** Detectado por Claude Code antes del lote 1 (cambio previo, sin confirmar). Causa real: `mvnw` y `mvnw.cmd` tenían los comentarios traducidos al español y guardados con LF (cmd.exe se come caracteres: `ET` por `SET`). El agente se detuvo y pidió permiso en vez de convertir el fichero. Decisión del alumno: no convertir; restaurar ambos con `git checkout -- weather/mvnw weather/mvnw.cmd` (versión del commit, finales de línea según `.gitattributes`). Se añade la regla de no tocar ficheros de terceros (sección 0).
- **2026-12-08 08:43 — La serie completa se cargó en la BD de pruebas.** El run `363325aa-db86-404a-9c8b-f1889d2d5401` (39/39 tramos, 5844 registros, originales y manifiesto válidos en `data/raw`) se lanzó en una sesión de PowerShell sin `SPRING_DATASOURCE_URL`, así que el programa usó el `.env`, que apunta a `gleaweather_test`. Detectado al comprobar `gleaweather` antes de Python (solo estaba el run de prueba `789ee503…`). Decisión del alumno: no mover ni insertar filas a mano (rompería la trazabilidad), no borrar (los originales siguen siendo evidencia; la BD de pruebas es desechable), relanzar `--download` contra `gleaweather` con la variable puesta en la misma línea del comando. El `.env` NO se cambia: `test-all.ps1` lo necesita apuntando a `gleaweather_test`. El `RUN_ID` de Python se actualiza al run nuevo.
- **Mejora pendiente (KAN-22, si sobra tiempo):** `weather/scripts/run.ps1` que apunte siempre a `gleaweather`, simétrico a `test-all.ps1`, para no depender de variables de sesión.
