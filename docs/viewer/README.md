# Viewer API v1 — proposal, not an implemented service

[`openapi-v1.json`](openapi-v1.json) is the OpenAPI 3.1 proposal. [`demo.json`](demo.json) contains the simulated response bodies used by the viewer. Neither file represents real model output or a live forecast.

## Three read operations

Base URL: `http://localhost:8080/api/v1` (configurable).

| GET | Response | Purpose |
|---|---|---|
| `/runs` | `Runs` | Executions available for the requested context |
| `/runs/{runId}/predictions` | `Predictions` | Daily observations and M0/M1/M2 predictions |
| `/runs/{runId}/evaluation` | `Evaluation` | Full-partition metrics and paired comparisons |

All three reads require `stationId=7211B`, `horizonDays=1`, `split=test` or `validation`, and `variable=tmin` or `tmax`. `runId` is the opaque path identifier for the two execution reads, not a query parameter. Response context must match the request. Run IDs identify modeling experiments; their relationship to Java acquisition runs is **not confirmed**.

Example: `/runs/demo-2025-01/predictions?stationId=7211B&horizonDays=1&split=test&variable=tmax`.

Dates and model filters are local view filters, not API query parameters. The API returns the complete selected partition; changing the prediction period never recomputes or narrows evaluation metrics. There are no write operations, pagination or authentication mechanisms in this phase.

## Temperature and time semantics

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

`demo.json` groups response bodies as `runs`, `predictions[]`, and `evaluations[]`; this envelope is a fixture container, **not a fourth API response**. Each body validates against its operation's OpenAPI schema using Ajv 2020 and date formats.

- One illustrative run; validation: 2024-12-01…14; test: 2025-01-01…14.
- Two variables, +1 day, AEMET 7211B; 14 target dates per context, 12 observations and two missing observations.
- M2 is intentionally absent for Tmax. Tmin includes a valid M2/M1 comparison with ΔMAE=0.
- All metrics and paired denominators are derived from the simulated daily values and independently recomputed in tests. No Python or Java is executed.
- M0/M1/M2 labels are provisional roles (reference, thermal, precipitation); they do not prove any implemented algorithm or trained artifact exists.

## Confirm with the Python export and Spring Boot implementation

1. Actual experiment identifiers, provenance, creation timestamps and mapping (if any) to acquisition runs.
2. Exact M0 algorithm and M1/M2 definitions, features, artifacts, frozen versions and training protocol.
3. Target-date alignment at +1 day, station identity, units and audited Tmin/Tmax missing-value encoding.
4. Full partition boundaries selected by **target date**, train/validation/test protocol and leakage protections.
5. Prediction file format, uniqueness/order, missing predictions, available models and per-variable coverage.
6. Metric formulas, actual precision, model-specific `n`, common paired dates and denominators, and explicit unavailable-reference reasons. Export paired MAEs, not only global model MAEs.
7. Mapping export files to these three response schemas; HTTP status details, CORS for the viewer origin, deployment URL and eventual access policy.

These are pending integration decisions, not changes requested of the existing backend or pipeline.
