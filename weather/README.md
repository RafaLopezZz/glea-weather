# weather — adquisición y API del visor (Java)

Descarga los datos diarios de la estación 7211B desde AEMET OpenData, conserva los originales con su manifiesto, carga los registros en PostgreSQL y, con `--serve`, sirve la API de lectura del visor a partir de las exportaciones de `analysis/`.

## Requisitos

- Java 25. Se compila y ejecuta con el Maven Wrapper incluido (`mvnw`).
- PostgreSQL 18 (versión usada en desarrollo y en el CI) con las migraciones 001–005 aplicadas: [Base de datos: preparación y migraciones](docs/DATABASE-SETUP.md).
- La configuración (base de datos, clave de AEMET y `GLEA_RAW_ROOT`) solo se lee de `weather/.env` o de variables de entorno.

## Comandos (PowerShell, desde `weather`)

```powershell
# Descarga y carga el periodo indicado (fin exclusivo).
.\mvnw.cmd spring-boot:run "-Dspring-boot.run.arguments=--download --start=2010-01-01 --end=2010-06-01"
# Recupera la carga de una descarga completa cuya persistencia falló.
.\mvnw.cmd spring-boot:run "-Dspring-boot.run.arguments=--recover=<run_id>"
# Sirve la API de lectura del visor en http://localhost:8080/api/v1; no descarga ni carga datos.
.\mvnw.cmd spring-boot:run "-Dspring-boot.run.arguments=--serve"
```

## Pruebas

```powershell
# Todas menos las que usan PostgreSQL real, que se omiten.
.\mvnw.cmd test
# Todas, incluidas las de PostgreSQL; lee la conexión de weather/.env.
.\scripts\test-all.ps1
```

El CI (`.github/workflows/ci.yml`) ejecuta todas contra un PostgreSQL 18 temporal con las migraciones aplicadas.

Uso detallado, códigos de salida y recuperación: [Manual de usuario](docs/MANUAL-USUARIO.md).
