# Viewer API v1 — proposal, not an implemented service

[`openapi-v1.json`](openapi-v1.json) defines contract version 1.3.0 in OpenAPI 3.1. [`demo.json`](demo.json) contains the simulated response bodies used by the viewer. Neither file represents real model output or a live forecast.

## Three experiment read operations

Base URL: `http://localhost:8080/api/v1` (configurable).

| GET | Response | Purpose |
|---|---|---|
| `/runs` | `Runs` | Executions available for the requested context |
| `/runs/{runId}/predictions` | `Predictions` | Daily observations and M0/M1/M2 predictions |
| `/runs/{runId}/evaluation` | `Evaluation` | Full-partition metrics and paired comparisons |

All three reads require `stationId=7211B`, `horizonDays=1`, `split=test` or `validation`, and `variable=tmin` or `tmax`. `runId` is the opaque path identifier for the two execution reads, not a query parameter. Response context must match the request. Run IDs identify modeling experiments; their relationship to Java acquisition runs is **not confirmed**.

Example: `/runs/demo-2025-01/predictions?stationId=7211B&horizonDays=1&split=test&variable=tmax`.

Dates and model filters are local view filters, not API query parameters. The API returns the complete selected partition; changing the prediction period never recomputes or narrows evaluation metrics. There are no write operations, pagination or authentication mechanisms in this phase.

## Estimate read operations

These estimates fill the gap between the latest observation published by AEMET and today or tomorrow. They are **not official forecasts**.

| GET | Response | When no estimate has been issued |
|---|---|---|
| `/estimates/latest` | `200` with the `Estimate` with the most recent `issuedAt`; on a tie, the one with `targetRole` `today` | `404` with a generic `Problem` |
| `/estimates` | `200` with `Estimates`, ordered from most recent to oldest by `issuedAt`, with `today` first on a tie | `200` with an empty `estimates` array and `lastAttempt` |

Both require `stationId=7211B`, `horizonDays=1`, and `variable=tmin` or `tmax`. Estimate context contains only these three fields, not `runId` or `split`. Missing or invalid parameters return `400`; server errors, including a mismatch between the export context and the request, return `500`. Both use `Problem`.

Example: `/estimates/latest?stationId=7211B&horizonDays=1&variable=tmin`.

Both roles of one issuance share the same `issuedAt`, so `latest` is today's estimate whenever the run issues both. Earlier registry lines keep their recorded timestamps.

- `L` is the latest published day in the acquisition run with both Tmin and Tmax present. Inputs cover the seven days `L − 6` through `L`; the target is `D = L + leadDays`, with `leadDays` (k) between 2 and 5 and a direct model trained for each k.
- `targetRole` is `today` (D = T) or `tomorrow` (D = T + 1), with T the issuance date in Europe/Madrid. It is `null` only for the retrospective emissions issued before 1.2.0, which all have `leadDays = 2`.
- `referenceModel` (`Ridge-M1`) supplies the headline value. Each prediction carries `modelSha256`, `null` only for M0, and `typicalErrorC`, the test MAE for the estimate's k.
- AEMET is expected to publish the observation around `D + 4`. This date is approximate. Verification is `null` until the observation is available; a zero value is never used to represent missing data.
- The history always includes `lastAttempt`, shared by both variables. It is `null` if there has been no failed issuance. Otherwise it includes the attempt timestamp, a message, and the reason (`missing_input`, `no_published_data`, `lead_not_supported` for k = 1 or k > 5, or `already_observed` for k ≤ 0). For a missing input, the reason identifies the first affected date and its missing variable, or `null` for the variable if both are missing. If no day has both observations, both fields are `null`. The viewer displays the attempt only if it is newer than the latest issuance or there have been no issuances.

## Narrative figures

Added in 1.3.0; no earlier operation changes. The `/figures` response schema is a `$ref` to [`story-index.schema.json`](story-index.schema.json).

| GET | Response |
|---|---|
| `/figures` | `200` with `analysis/reports/figures/story/index.json`, unchanged |
| `/figures/{id}.svg`, `/figures/{id}.png` | `200` with the figure file listed for that `id` in the index |

- Only the ids listed in the index are served, and the file name is taken from the index, never from the request. The bytes must match the SHA-256 recorded in the index; otherwise the response is `500`.
- An unknown id, an unsupported extension or a missing file returns `404`. A file name with path separators, backslashes or `..` returns `400`. Both use `Problem`, with the same CORS rules as the other reads.
- Responses use `image/svg+xml` or `image/png` with `X-Content-Type-Options: nosniff`. SVG responses also send `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; sandbox`, so a figure opened on its own cannot run scripts.
- The directory is `GLEA_FIGURES_ROOT` (default `../analysis/reports/figures/story`, relative to `weather/`).

## Experiment temperature and time semantics

- `targetDate`, `period.from` and `period.to` are ISO `YYYY-MM-DD` dates, with no time or timezone conversion. Bounds are inclusive and `from <= to`. Target dates must be unique and chronological.
- `createdAt` is the execution metadata timestamp, not a target date.
- `observedC` and `predictedC` are °C; MAE, RMSE and ΔMAE are also °C. Zero is a valid value.
- `observedC=null` means no observation. A missing prediction is `predictedC=null`. Every point explicitly contains M0, M1 and M2 exactly once. Missing values are not interpolated or converted to zero.
- `period` always identifies the **complete partition**, including dates without pairs; it must not be inferred from the first/last observed point.
- `200` with empty `runs` or `points` is valid. An unknown run or an unavailable partition is `404`; invalid query context is `400`. Errors use the proposed `Problem` schema. Transport and schema errors are visible; HTTP mode never falls back to fixtures.

## Metrics, denominators and availability

Each model metric has `available`, `n`, `maeC`, and `rmseC`. Its `n` counts dates with both the model prediction and the observation; denominators may differ between models.

Each comparison identifies `model`, `referenceModel`, `available`, and **its own common `n`**. Both MAEs are recomputed on that exact intersection of dates, not copied from the model summary cards:

`deltaMaeC = modelMaeC − referenceMaeC`

A negative delta favors the model; zero means equal MAE. RMSE is the square root of the mean squared error, not the mean of daily RMSE values. No metric is calculated after rounding; rounding is display-only.

For `available=false`, `n=0` and all corresponding metrics are `null`. Comparison reasons are `model_unavailable`, `reference_unavailable`, or `no_common_observations`. A missing reference must never be treated as MAE=0. Partially available comparisons can remain valid with their actual positive paired `n`; availability does not imply full calendar coverage or statistical significance.

The OpenAPI schemas enforce structure, enum values, nullability, non-negative counts, availability/metric consistency and model identities. Cross-field numerical and chronological invariants are checked for the demo by executable tests, and remain producer obligations for the future API. No statistical confidence or ranking claim is made.

## Simulated data

`demo.json` groups response bodies as `runs`, `predictions[]`, `evaluations[]`, `estimates`, and `figures` (a simulated `/figures` index plus its SVG files); this envelope is a fixture container, **not an API response**. Each body validates against its operation's OpenAPI schema using Ajv 2020 and date formats.

- One illustrative run; validation: 2024-12-01…14; test: 2025-01-01…14.
- Two variables, +1 day, AEMET 7211B; 14 target dates per context, 12 observations and two missing observations.
- M2 is intentionally absent for Tmax. Tmin includes a valid M2/M1 comparison with ΔMAE=0.
- All metrics and paired denominators are derived from the simulated daily values and independently recomputed in tests. No Python or Java is executed.
- M0/M1/M2 labels are provisional roles (reference, thermal, precipitation); they do not prove any implemented algorithm or trained artifact exists.
- `estimates.latest` and `estimates.history` are keyed by `tmin` and `tmax`. Each simulated history includes a pending estimate, a verified one, and a later failed attempt.

## Confirm with the Python export and Spring Boot implementation

1. Actual experiment identifiers, provenance, creation timestamps and mapping (if any) to acquisition runs.
2. Exact M0 algorithm and M1/M2 definitions, features, artifacts, frozen versions and training protocol.
3. Target-date alignment at +1 day, station identity, units and audited Tmin/Tmax missing-value encoding.
4. Full partition boundaries selected by **target date**, train/validation/test protocol and leakage protections.
5. Prediction file format, uniqueness/order, missing predictions, available models and per-variable coverage.
6. Metric formulas, actual precision, model-specific `n`, common paired dates and denominators, and explicit unavailable-reference reasons. Export paired MAEs, not only global model MAEs.
7. Mapping export files to these three response schemas; HTTP status details, CORS for the viewer origin, deployment URL and eventual access policy.

These are pending integration decisions, not changes requested of the existing backend or pipeline.
