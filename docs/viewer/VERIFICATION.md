# Phase 1 verification — 2026-12-08

## Executed

| Check | Observed result |
|---|---|
| `npm run test:contract` | 6 passed: response schemas, negative cases, unique model identities, zero delta, period/date invariants, independently recomputed metrics and paired denominators |
| `npm test` | 11 passed in 3 files: adapters, validation, presentation rules and stale-request protection |
| `npm run build` | Successful production build; initial bundle 315.85 KB raw / 86.75 KB estimated transfer |
| `npm run test:e2e` | 12 passed: six scenarios at each of 1440×1000 and 390×844, Chromium desktop and mobile/touch emulation |
| `npm audit --omit=dev --json` | 0 reported vulnerabilities in production dependencies at verification time |
| Original asset comparison | Supplied isotipo and `frontend/public/isotipo-gleaweather.png` are byte-identical |
| Git scope | No tracked files modified; new implementation confined to `frontend/` and `docs/viewer/`. Separately supplied design reference folders preserved |

Browser checks use an actual ephemeral Node HTTP server with CORS, not only a stubbed fetch. All three routes, GET method and context query parameters are asserted. Loading, HTTP error/manual retry, empty runs/predictions, observation gaps, missing references, zero ΔMAE, valid M2/M1 despite missing M0, filters, full-partition evaluation, keyboard day selection and page overflow are covered. Desktop/mobile screenshots of both views were inspected visually. Temporary browser artifacts are removed after inspection.

The first contract run failed before the contract/fixture existed. Subsequent execution found and corrected a split lookup in the test. The first browser run passed 6/12 and exposed ambiguous select accessible names; explicit label references fixed them. Later runs passed 12/12. Visual inspection caught a damaged accent in the generated demo label, corrected and covered by an assertion. These initial failures are not counted as successful checks.

## Warnings and limits

- Angular reports CommonJS optimization warnings for Ajv and ajv-formats. Validation is intentionally retained rather than suppressing warnings.
- Development Angular warns that the unchanged 499 KB original isotipo is larger than its displayed dimensions. There are no remote image/font/CDN requests.
- Initial sandboxed compilation could not read ancestor directories; build and tests succeeded after approved execution outside that isolation. Security audit also required approved network access.
- CodeGraph initialization failed with access denied; normal file inspection was used. Git warned that the user's global ignore file was unreadable; repository status and local ignore behavior were still checked. The root `data/` ignore required a frontend-local exception for `src/app/data/`.
- No real Spring Boot API, Python export, AEMET, Java/Python execution, deployment, push, physical phone, Safari/Firefox or screen-reader session was exercised. The supplied local design exports were used; direct Stitch access remained unavailable.
- API/model semantics are still a proposal. See the [export confirmation checklist](README.md#confirm-with-the-python-export-and-spring-boot-implementation).

## Reversibility

Remove only the newly added `frontend/` and `docs/viewer/` to undo this phase. Do not remove the independently supplied `glea-weather-diseno/` or `stitch_glea_weather_wireframes/` reference folders. No commit was created.
