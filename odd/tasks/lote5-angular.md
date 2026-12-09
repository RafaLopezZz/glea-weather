# Lote 5 — Angular

Implementation of lote 5 from `docs/tasks/2026-12-08-ampliaciones-espec.md`, in the order 5a → 5d → 5b → 5c.
Git is read-only for the agent; [A] commits each sublote after review.

## Specs

- S1 (5a): «ventana de 90 días por defecto, con botones 30/90/365/Todo y un minimapa».
- S2 (5a): «Líneas sin marcadores, salvo el día seleccionado».
- S3 (5a): «Marcas mensuales en el eje X» («ene 24»).
- S4 (5a): «Selector M1/M2, con M0 siempre visible» (M0 as a grey dotted reference).
- S5 (5a): «Tabla paginada (30 filas) con salto a una fecha y selección enlazada con el gráfico».
- S6 (5d): «modo static que lee los cuerpos de la API desde ficheros JSON cuyas rutas reproducen las de la API, figuras incluidas».
- S7 (5d): «Pie de página con la fecha y el run de la instantánea».
- S8 (5d): «Tiene que funcionar servido desde una subruta (base path de GitHub Pages)».
- S9 (5b): «pestaña «Resultados» que lee /figures y muestra F1–F7 en orden, cada una con su título, la figura en SVG y el pie».
- S10 (5b): «Deja un hueco para que [A] escriba un texto breve por figura, vacío por defecto».
- S11 (5c): «tarjetas «Hoy» y «Mañana» construidas desde el historial: para cada rol, la emisión más reciente. Se muestran las dos solo si comparten el dataCutoff de la emisión más reciente».
- S12 (5c): «{Hoy|Mañana}, {d-mmm} · con datos publicados por AEMET hasta el {L} (desfase de {k} días) · AEMET publicará el dato real hacia el {D+4} · No es un pronóstico oficial», tooltip on «desfase»: «días entre el último dato publicado y el día estimado».
- S13 (5c): «Añade un gráfico de la ventana L−6…L con los puntos estimados y su barra de error, y un historial con columna de verificación. La primera emisión (sin rol) aparece solo en el historial».
- S14: «Pruebas: contrato, unitarias y e2e en los modos mock y static. El config.json del repositorio se queda en mock».

## Tasks

| ID | Specs | Route | Status | Commit |
|---|---|---|---|---|
| T1 | S1–S5 | inline | done | ed81699 |
| T1b | L4, L6 | inline | done | committed by [A] |
| T2 | S6–S8, S14, L5 | inline | done | committed by [A] |
| T3 | S9, S10, S14, L7, L8 | inline | done; L8 awaiting review by [A] | b70be0a |
| T4 | S11–S13, S14, L9 | inline | done, awaiting review by [A] | — |

## Log

- L1 (2026-12-09): «Empieza el lote 5 según docs/tasks/2026-12-08-ampliaciones-espec.md. Precisiones: Orden: 5a (gráfico) → 5d (modo static) → 5b (Resultados) → 5c (Estimación). Al cerrar cada sublote, avísame: el commit lo hago yo, [A]. […] Al cerrar cada sublote, envíame capturas o rutas para revisarlo.»
- L2: 5a replaces the «Desde/Hasta» period filters with the window buttons and the minimap; the table covers the whole partition, and selecting a day outside the window moves the window to it.
- L3: The e2e suite pins mock mode by intercepting `config.json`, so it no longer depends on the working copy of `public/config.json`.
- L4 (5a adjustments): «en el panel del día, «Horizonte +1 día · datos hasta D−2»; eje Y con marcas cada 5 °C; formato de fecha único «d mmm aaaa» en panel y tabla».
- L5 (5d decision, option A): «El modo static usa tal cual la estructura que ya genera el exportador y lee --serve (v1/{runId}/{split}/{variable}/…, v1/estimates/{variable}/…), y añade las figuras en figures/ (index.json y F1–F7). El adaptador traduce cada llamada de la API a su fichero. No hay segunda copia ni código nuevo en Python.» The snapshot date and run come from `config.json` (`snapshot`), which the lote 6 workflow writes; `<base href="./">` makes the build work from any sub-path.
- L6: «Panel del día: cambia «datos hasta D−2» por la fecha calculada («datos hasta el 29 dic 2025»).» The viewer has no Angular router (tabs are a signal), so reloading on Pages needs neither HashLocationStrategy nor 404.html.
- L7 (5b): «Los textos de [A] van en frontend/public/figure-notes.json, con las claves F1–F7 y todas vacías por defecto. Si el texto de una figura está vacío, no se muestra nada. […] Si una figura falla al cargar, aparece un aviso en su lugar y la pestaña sigue funcionando. Pruebas: unitarias y e2e en mock, http y static.» Mock mode shows three simulated figures stored in demo.json.
- L8 (5b): «la figura se basta sola. En la página, sin título, subtítulo ni pie visibles fuera del SVG; el título queda como encabezado oculto para accesibilidad; texto alternativo «título · subtítulo»; la nota de [A] va debajo, si existe».
- L9 (5c): «Historial con columna de verificación (hoy vacía) y la primera emisión solo en el historial. E2E en mock, http y static con los datos reales: L = 5-dic, hoy 8-dic con k = 3 y mañana 9-dic con k = 4.» The panel now reads only `/estimates`; L and D+4 use the same d-mmm format as D. Mock mode gained simulated today/tomorrow emissions in demo.json.
