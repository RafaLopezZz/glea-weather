# Glea Weather — phase 1 viewer

Standalone Angular demo for AEMET 7211B, +1 day, Tmin/Tmax. Requires only Node.js and npm; it does not start Java, Python, a database or the acquisition pipeline. All demo results are simulated and labeled **Datos simulados · No es un pronóstico en directo**.

## Start locally

Use Node.js 24.x ≥24.15 (tested with 24.16) and the committed `package-lock.json`. Run inside `frontend/`:

```sh
npm ci
npm start
```

Open `http://127.0.0.1:4200`. On Windows PowerShell with a restrictive execution policy, use `npm.cmd` instead of `npm`. Nothing is installed globally.

Predictions includes an observed/predicted plot with a 90-day default window (30 / 90 / 365 / all), a minimap to move the window (drag, click or arrow, Page Up/Down, Home and End keys), monthly X-axis ticks and lines without markers except on the selected day. An M1 / M2 selector shows one model at a time, with M0 always drawn as the grey dotted reference. The table covers the whole partition in pages of 30 rows, with a jump to a date; selecting a day in the chart opens its table page, and selecting a row outside the window moves the window to it. Resultados shows the narrative figures of `/figures` in index order. Each SVG stands on its own, since it already carries its title, subtitle and caption: the page adds only a visually hidden heading with the title and the alternative text «title · subtitle». A figure that fails to load is replaced by a warning; the rest of the tab keeps working. The short text under each figure comes from `public/figure-notes.json` (keys `F1`–`F7`, written by [A] and empty by default); an empty or missing note shows nothing. In mock mode, the tab shows three simulated figures from `demo.json`. Estimación builds the «Hoy» and «Mañana» cards from the estimate history: for each role, its most recent emission, shown only if it shares the data cut-off L of the most recent emission. Each role is headed by «{Hoy|Mañana}, {d-mmm} · con datos publicados por AEMET hasta el {L} (desfase de {k} días) · AEMET publicará el dato real hacia el {D+4} · No es un pronóstico oficial», with a keyboard-reachable tooltip on «desfase». The cards show Ridge-M1 with the typical error of its k, plus HGB-M1 and M0. One chart per variable plots L−6…L and each estimate at its D with an error bar of ± its typical error. The history lists every emission with role, L, k and verification; the first emission, without a role, appears only there. Evaluation includes M0/M1/M2 MAE, RMSE and N, plus availability and paired ΔMAE over the complete partition. A zero delta is not a missing comparison.

## Switch to the future HTTP API

Edit `public/config.json` before serving/building (or `dist/viewer/browser/config.json` after building):

```json
{"mode":"http","apiBaseUrl":"http://localhost:8080/api/v1"}
```

Reload. The URL may also be a same-origin path such as `/api/v1`. It must include the version prefix. Use `"mode":"mock"` to restore the demo. This is public configuration, **never a place for secrets**. Configuration is fetched with `no-store`; invalid or missing configuration fails visibly, not silently into mock mode.

HTTP mode uses only the three proposed reads in [`../docs/viewer/openapi-v1.json`](../docs/viewer/openapi-v1.json). All adapters (mock, HTTP and static) implement `ViewerData`; components never fetch API data directly. Incoming bodies are validated against the shared schemas and execution context. No automatic retries or simulated fallback occur. A failed request has an explicit manual retry action. Both predictions and evaluation are needed to load an experiment in this initial viewer.

Configure the future server's CORS for the viewer origin (or use a same-origin reverse proxy). There is no backend endpoint implementation, credential handling or production deployment in this phase.

## Static snapshot mode

`"mode":"static"` reads the same contract bodies from files, with no API server. It is the mode of the daily GitHub Pages snapshot. The files keep the layout that the Python exporter writes and `--serve` reads, under `dataBaseUrl`:

| API read | File under `dataBaseUrl` |
|---|---|
| `/runs` | `v1/runs.json` (filtered in the browser by the query context, as the API does) |
| `/runs/{runId}/predictions`, `/runs/{runId}/evaluation` | `v1/{runId}/{split}/{variable}/predictions.json`, `…/evaluation.json` |
| `/estimates/latest`, `/estimates` | `v1/estimates/{variable}/latest.json`, `…/history.json` (a missing `latest.json` means no issuance) |
| `/figures`, `/figures/{id}.{svg,png}` | `figures/index.json`, `figures/{id}.{svg,png}` |

Copy `../analysis/reports/viewer/v1/` to `{dataBaseUrl}/v1/` and `../analysis/reports/figures/story/` to `{dataBaseUrl}/figures/` next to the built viewer, unchanged. Bodies are validated exactly as in HTTP mode. The configuration also names the snapshot shown in the footer («Instantánea generada el … por el pipeline diario (run …)», linked to the Actions run; the date is shown in Madrid time):

```json
{"mode":"static","dataBaseUrl":"data","snapshot":{"generatedAt":"2026-12-09T09:23:00Z","runId":"12345","runUrl":"https://github.com/RafaLopezZz/glea-weather/actions/runs/12345"}}
```

`runUrl` must be an `https:` URL. All URLs are relative to the page (`<base href="./">`), so the build works from a sub-path such as the GitHub Pages project path without rebuilding.

## Verify

```sh
npm run test:contract
npm test
npm run build
npm run test:e2e
```

E2E requires a local Playwright Chromium binary. If none is installed, install the browser locally with `npx playwright install chromium` (an additional download). An already installed compatible binary can be selected with `PLAYWRIGHT_CHROMIUM_EXECUTABLE`. No global CLI is required.

Tests cover shared adapter types/values, invalid HTTP bodies and context, HTTP errors without fallback, empty responses, missing observations, invalid and zero comparisons, complete-partition evaluation, chart window, minimap, month ticks, M1/M2 selector, paged table and linked selection, loading/retry, keyboard selection and no page-level horizontal overflow at 1440×1000 and 390×844. The E2E suite starts an actual local Node HTTP mock API and verifies all three request routes and their parameters. Mock-mode tests pin the mode by intercepting `config.json`, so they do not depend on the local copy. The `static-desktop` and `static-mobile` projects build the viewer and serve it under `/glea-weather/` with the repository's exported files in place (`tests/static-server.mjs`, port 4300), checking that every request stays under the sub-path. Test artifacts go to the OS temporary directory, not the worktree. Mobile checks use Chromium viewport/touch emulation, not real phone hardware.

Build output: `dist/viewer/browser/`. Angular reports CommonJS optimization warnings for Ajv and ajv-formats; validation is retained intentionally. In development, it also warns that the supplied original isotipo is oversized for its rendered dimensions (the 499 KB original is preserved without transformation). No UI, chart, icon or font dependency is used. System fonts and SVG keep the demo self-contained.

## Files and integration boundary

| Location | Role |
|---|---|
| `src/app/app.*` | Experiment context, loading/error/empty states, view navigation |
| `src/app/predictions.*`, `evaluation.*` | Presentational views; no data transport |
| `src/app/data/` | Shared types, mock/HTTP adapters and contract validation |
| `public/config.json` | Runtime data source and API base URL |
| `../docs/viewer/` | Proposed OpenAPI, validated fixture, semantics and export checklist |
| `tests/`, `src/**/*.spec.ts` | Contract, adapter and browser checks |

Direct Stitch access was unavailable. The design references in `../stitch_glea_weather_wireframes/` and `../glea-weather-diseno/` became available during implementation and were used for the header/tabs, slate/orange palette, differentiated chart lines/markers, MAE bars and paired delta summary. `public/isotipo-gleaweather.png` is an unmodified copy of the supplied original, displayed without cropping or distortion. The source reference files are untouched. System font fallbacks replace the reference's remotely hosted fonts so the demo has no font/CDN dependency. Nothing has been published.

Pending backend work: implement and agree the proposed API, export real predictions and paired metrics from Python, confirm temporal/model semantics, and configure hosting/CORS. See the [confirmation checklist](../docs/viewer/README.md#confirm-with-the-python-export-and-spring-boot-implementation). No existing backend, notebook or pipeline file is modified.
