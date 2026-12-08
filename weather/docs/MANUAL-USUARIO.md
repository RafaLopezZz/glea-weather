# GleaWeather: manual de usuario

GleaWeather descarga datos diarios de AEMET para la estación `7211B`, conserva los ficheros originales y carga los registros en PostgreSQL.

## Requisitos

- JDK 25.
- PostgreSQL con las migraciones 001–005 aplicadas en orden. Consulta [Base de datos: preparación y migraciones](DATABASE-SETUP.md).
- Una clave válida de AEMET OpenData para descargar.

## Configuración

Configura la aplicación **solo** mediante el fichero `.env` de `weather` o mediante variables de entorno.

| Variable | Qué indica | Ejemplo o valor por defecto |
|---|---|---|
| `SPRING_DATASOURCE_URL` | URL JDBC de PostgreSQL | `jdbc:postgresql://<servidor>:<puerto>/<base_de_datos>` |
| `SPRING_DATASOURCE_USERNAME` | Usuario de PostgreSQL | `<usuario>` |
| `SPRING_DATASOURCE_PASSWORD` | Contraseña de PostgreSQL | `<contraseña>` |
| `AEMET_API_KEY` | Clave de AEMET OpenData | `<clave>` |
| `GLEA_RAW_ROOT` | Carpeta raíz de los originales y manifiestos | `../data/raw` (por defecto) |

Las opciones de Spring en la línea de comandos (`--spring.*`, `--glea.*`) no se aceptan: dan un error de uso y no cambian la configuración.

## Comandos (PowerShell, desde `weather`)

Usa el Maven Wrapper; no necesitas un `.jar` (KAN-22 queda fuera de este paso).

### Descargar y cargar

Sintaxis: `--download --start=AAAA-MM-DD --end=AAAA-MM-DD`.

```powershell
.\mvnw.cmd spring-boot:run "-Dspring-boot.run.arguments=--download --start=2010-01-01 --end=2010-06-01"
```

El inicio se incluye y el fin se excluye (`[start, end)`). En el ejemplo, el 1 de junio no se incluye. El inicio debe ser anterior al fin.

La estación es siempre `7211B`. Se dejan al menos 2 s entre el inicio de una petición a AEMET y el de la siguiente, incluidas las de inventario, sobre y datos. No hay reintentos automáticos.

Los originales y `manifest.json` se guardan en la carpeta `<raíz RAW>/7211B/<run_id>/`, donde `<raíz RAW>` es el valor de `GLEA_RAW_ROOT` o su valor por defecto. Cuando la descarga se completa, se cargan en PostgreSQL las referencias a los ficheros y los registros meteorológicos. Si también se completa la carga, el comando imprime `run_id=<run_id>`.

### Recuperar una carga

Usa `--recover=<run_id>` cuando `result = complete` y `persistence_status = failed`. Sustituye `<run_id>` por el UUID de la ejecución que quieres recuperar.

```powershell
.\mvnw.cmd spring-boot:run "-Dspring-boot.run.arguments=--recover=<run_id>"
```

La recuperación vuelve a cargar los originales del mismo `run_id`, sin pedirlos de nuevo a AEMET ni modificar los ficheros. El cargador admite una descarga completa con `persistence_status` en `pending` o `failed`. Rechaza identificadores inexistentes, descargas con `result` distinto de `complete` y ejecuciones ya persistidas. También falla si no puede leer o verificar el manifiesto o los originales. Si termina bien, imprime `Ejecución persistida: <run_id>`.

## Códigos de salida y salida estándar

| Caso | Salida del comando | Código |
|---|---|---|
| Sin argumentos (`.\mvnw.cmd spring-boot:run`) | Ayuda por `stdout` | `0` |
| Argumentos inválidos (opción no admitida, fecha o UUID no válidos) | Ayuda por `stderr` | Distinto de `0` |
| Fallo de descarga o de carga | Error, sin mensaje de éxito | Distinto de `0` |

## Qué hacer ante fallos

| Situación | Qué hacer |
|---|---|
| HTTP 429 u otro fallo en el inventario o en la descarga de los tramos | Si falla el inventario, no se crea ninguna ejecución ni se genera un `run_id`; el comando termina con código distinto de 0. Si falla un tramo, se detiene la descarga y no se cargan registros. Solo se marca `result = failed` si se ha escrito el manifiesto. Vuelve a lanzar `--download` cuando decidas. |
| `result` es `NULL` | La ejecución se interrumpió sin cerrarse. Puede ocurrir si no se pudo escribir el manifiesto de una descarga completa o fallida, o si no se pudo registrar el resultado. El estado lo determina la BD: primero se escribe el manifiesto y después se actualiza la BD, en ese orden deliberadamente. Vuelve a lanzar `--download`; se creará otro `run_id`. |
| Descarga completa con `persistence_status = failed` | Corrige la causa del fallo y lanza `--recover=<run_id>` con el mismo identificador. |

## Limitaciones

- No hay reintentos automáticos ni continuación de una descarga fallida.
- No existe el estado `partial`.
- Solo se admite la estación `7211B`.
