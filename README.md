# Glea Weather

Glea Weather descarga los datos diarios de la estación 7211B de AEMET y entrena y evalúa modelos de temperatura mínima y máxima.
Con ellos estima los días que AEMET aún no ha publicado; un visor web muestra la evaluación, las figuras y la estimación de hoy y mañana, que no es un pronóstico oficial.

[![CI](https://github.com/RafaLopezZz/glea-weather/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/RafaLopezZz/glea-weather/actions/workflows/ci.yml)

Visor público (instantánea diaria): <https://rafalopezzz.github.io/glea-weather/>

**Arquitectura:** Java (Spring Boot) descarga de AEMET y guarda en PostgreSQL → Python entrena, evalúa, estima y exporta los cuerpos de la API → Angular los muestra desde `--serve` en local o como instantánea estática en GitHub Pages.

## Partes

- [`weather/`](weather/README.md): adquisición, base de datos y API del visor (Java).
- [`analysis/`](analysis/README.md): análisis, modelos, estimación y exportación (Python).
- [`frontend/`](frontend/README.md): visor web (Angular).

Datos: AEMET OpenData
