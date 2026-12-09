# Lote 6a — CI and GitHub Pages

Lote 6a from `docs/tasks/2026-12-08-ampliaciones-espec.md`: a CI workflow and the Pages publication of the static viewer.
Git is read-only for the agent; [A] commits, pushes and enables Pages.

## Specs

- S1: «.github/workflows/ci.yml (en cada push a master y en cada pull request; permissions: contents: read)».
- S2: «Java: JDK 25, servicio postgres:18 con la BD gleaweather_test y las migraciones aplicadas. Las pruebas de PostgreSQL que en local se omiten deben ejecutarse aquí. Indica cuántas se omiten en el CI y por qué.»
- S3: «Python: la misma versión que el .venv local, pip install desde los requisitos del proyecto y pytest con CI=1, para que se ejecute la prueba de LF en los registros.»
- S4: «Frontend: Node 24, npm ci, unitarias, contrato y e2e en mock y static, con Playwright y Chromium instalados en el runner.»
- S5: «.github/workflows/pages.yml (en cada push a master y con workflow_dispatch; concurrency para que no se pisen dos publicaciones; permisos mínimos pages: write e id-token: write)».
- S6: «Compila el visor y copia analysis/reports/viewer/v1/ a data/v1/ y analysis/reports/figures/story/ a data/figures/, como documentaste en frontend/README.md.»
- S7: «Escribe un config.json en modo static con su snapshot: generatedAt es la hora del build, runId el del run de Actions y runUrl su URL.»
- S8: «Publica con upload-pages-artifact y deploy-pages. En 6a no hay secretos ni descargas de AEMET.»
- S9: «Comprueba en la documentación oficial cuáles son las versiones vigentes de cada acción […]. No las pongas de memoria.»
- S10: «Añade al README la insignia del CI y la URL pública prevista.»

## Tasks

| ID | Specs | Route | Status | Commit |
|---|---|---|---|---|
| T1 | S1–S4, S9 | inline | done, first run pending | — |
| T2 | S5–S9 | inline | done, first run pending | — |
| T3 | S10, L5, L6 | inline | done, awaiting review by [A] | — |

## Log

- L1 (2026-12-09): lote 6a request as quoted in the specs; «Git solo en lectura. Los commits y el push los hago yo, [A].»
- L2: Action versions pinned to the exact release tags read on 2026-12-09 from each release page: checkout v7.0.1, setup-java v6.3.0, setup-python v7.1.0, setup-node v7.2.0, upload-pages-artifact v5.0.0, deploy-pages v5.0.1. The major tags of the two Pages actions could not be confirmed, so exact tags are used throughout.
- L3: `pages.yml` keeps `contents: read` at workflow level because `actions/checkout` needs it (as in GitHub's static Pages starter workflow); only the deploy job gets `pages: write` and `id-token: write`.
- L4: Migrations run with `psql` inside the `postgres:18` service container; the database credentials are throwaway values of the job, not secrets.
- L5: «Crea un README.md breve en la raíz con: qué es el proyecto (2 líneas), insignia del CI, URL pública, arquitectura en una línea, enlaces a los README de weather/, analysis/ y frontend/, y atribución «Datos: AEMET OpenData». Sin texto de la memoria.» weather/ has no README, so its link points to weather/docs/MANUAL-USUARIO.md until [A] decides.
- L6: «Crea un weather/README.md breve […] El README de la raíz enlaza a este. No toques HELP.md.»
- L7: setup-python could not find 3.11.9 for the Ubuntu 26.04 image behind ubuntu-latest. Every job now runs on ubuntu-24.04, and Python is '3.11': locally it is 3.11.9 (analysis/.venv), in the CI the latest 3.11 that setup-python provides for the runner.
