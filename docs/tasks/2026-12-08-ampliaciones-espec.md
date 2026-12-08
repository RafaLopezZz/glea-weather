# Especificación — Ampliaciones del 8-12-2026 (noche)

Decisiones del alumno **[A]** (8-12, 19:03–19:13):
1. Arreglar el gráfico «Observado frente a predicho» en Angular y añadir una pestaña **«Resultados»** con figuras de Matplotlib que cuenten la historia del experimento.
2. **Modelos directos para k = 3, 4 y 5**, evaluados como **análisis posterior al congelado** (declarado como tal).
3. Despliegue **C**: GitHub Actions (CI y pipeline diario con PostgreSQL efímero) y publicación en GitHub Pages como **instantánea diaria**.

Redacción de la especificación: [C]. Orquestación y auditoría: [CC]. Implementación: [OC]. Revisión y explicación de vuelta antes de cada commit: [A].

**Reglas de siempre para los agentes:** git solo en lectura (salvo el bot de CI en la rama `data`, ver lote 6); sin credenciales; sin tocar migraciones, ficheros congelados ni ficheros de terceros (Maven Wrapper incluido). Si hay un hueco en la especificación, **parar y preguntar**.

---

## Decisiones cerradas

| Id | Decisión [A] (8-12) |
|---|---|
| D1 | Se entrena también **k = 5**, para cubrir el retardo documentado de AEMET de 4 días. Conjunto disponible: k ∈ {2, 3, 4, 5}. |
| D2 | El repositorio `RafaLopezZz/glea-weather` es **público**, así que se puede usar GitHub Pages gratis. Antes de activar Pages, [A] comprueba que ningún secreto (`.env`, clave de AEMET) aparece en el historial. |
| D3 | Los originales de las descargas diarias se guardan en la **rama `data`** con su manifiesto y sus hashes. Los artefactos de Actions caducan a los 90 días y no sirven. |
| D4 | **Opción 1 — instantánea diaria.** El pipeline completo (Java → PostgreSQL → Python → exportación validada) se ejecuta cada día en Actions y Pages publica el visor en modo `static` con los ficheros exportados. `--serve` queda como modo local, demostrado en el vídeo. Un servidor en línea con base de datos alojada pasa a vías futuras. |
| D5 | El bot de CI tiene permiso de escritura **solo en la rama `data`**, nunca en `master`. |

---

## Definición común: desfase k

- **L**: última fecha con datos de entrada (la más reciente que usa el modelo).
- **D**: fecha objetivo estimada.
- **k = D − L**, en días naturales.
- El experimento congelado es **k = 2** (corte B: entradas ≤ D−2).
- Nombre en código y en contrato: `leadDays`. **No reutilizar `horizonDays`**, que mantiene su significado actual (horizonte nominal = 1).

---

## Lote 1 — Python: modelos directos k = 3, 4 y 5 (análisis posterior)

**Objetivo:** medir cuánto se degrada la ventaja sobre la persistencia a medida que el objetivo se aleja de los últimos datos.

**Especificación:**
1. La función de variables del protocolo recibe `k` como parámetro (por defecto, 2). Retardos relativos a L = D − k (L, L−1, …, L−6), mismas reglas de ausentes.
2. Solo **M0 y M1**, con Ridge y HGB. M2 queda fuera porque la pregunta principal ya está respondida.
3. **M0(k)** = valor observado en D − k.
4. Mismas particiones por fecha objetivo (2010–2021 / 2022–2023 / 2024–2025). Para cada k y variable, todos los modelos se comparan sobre las mismas fechas.
5. Selección en validación **con la rejilla congelada, sin cambios**. Evaluación única en test para cada k.
6. ΔMAE M1 − M0 con bootstrap pareado (mismos B y semilla que el protocolo), por k, variable y familia.
7. Salidas en `analysis/reports/posthoc-horizons/`:
   - `horizons.csv`: k, variable, modelo, N, MAE, RMSE, skill frente a M0 e IC 95 % de ΔMAE.
   - Un informe con la cabecera **«Análisis posterior al congelado; no modifica el protocolo ni los resultados del test principal»**.
8. Modelos finales para k = 3, 4 y 5 en `analysis/models/`, añadidos a `models_manifest.json` con sus hashes. No se toca ninguna entrada existente.

**Pruebas obligatorias:**
- Con k = 2, el código nuevo **reproduce las métricas del test congelado** (tolerancia 1e-9).
- Para cada k, ninguna entrada tiene fecha posterior a D − k (prueba de corte).
- Los retardos se calculan por calendario, también cuando hay huecos.
- Las fechas son idénticas entre M0 y M1 para cada k y variable.
- El escalado se ajusta solo con entrenamiento.

**Criterio de cierre:** `horizons.csv` generado, pruebas en verde, `run_all` reproducible y explicación de vuelta de [A] (cómo funciona el corte con k y por qué no es recursivo).

---

## Lote 2 — Python: figuras con narrativa (Matplotlib)

**Objetivo:** siete figuras que cuenten la historia en orden. Sirven a la vez para la pestaña «Resultados», la memoria y las diapositivas.

**Reglas comunes:**
- El **título dice el mensaje**: no «MAE por modelo», sino lo que se concluye. El subtítulo indica periodo y N.
- Pie: «Fuente: elaboración propia con datos de AEMET OpenData (estación 7211B)». La normativa exige la fuente en cada imagen.
- Las figuras se generan **solo a partir de CSV ya producidos** (test, validación, `horizons.csv`), sin reajustar modelos.
- Paleta coherente con el visor (M0 gris punteado, M1 naranja, M2 marrón), legible para daltónicos y con texto grande para diapositivas.
- Salidas en `analysis/reports/figures/story/`: SVG para la web y PNG de 1600×900 para diapositivas y memoria.
- `index.json` con id, orden, sección, título, subtítulo, pie, ficheros y sha256.
- Las figuras son regenerables y quedan **fuera de la comprobación de hashes de `run_all`** (decisión ya tomada). Sus hashes se registran en `index.json`.

**Figuras** (títulos propuestos por [C]; **[A] los valida o los reescribe**):

| # | Mensaje propuesto | Contenido |
|---|---|---|
| F1 | 16 años de datos casi completos | Calendario de ausencias por año y variable (2010–2025) |
| F2 | Los modelos reducen el error un 15–18 % frente a la persistencia | MAE con IC por modelo y variable (test) |
| F3 | Añadir la lluvia no cambia el error | Forest plot de ΔMAE M2−M1: los 4 IC y la línea del 0 **(figura central)** |
| F4 | El error cambia con la época del año | MAE por mes: M0 frente a Ridge-M1 |
| F5 | En los extremos, el modelo se queda corto | Observado frente a predicho con diagonal; días > 35 °C y < 5 °C resaltados |
| F6 | La ventaja se reduce al alejarse de los datos | Skill frente a k = 2, 3, 4 y 5, con IC (lote 1) |
| F7 | Un verano en detalle | 90 días del test: observado, M0 y Ridge-M1 |

**Pruebas:** `index.json` valida contra un esquema; existen todos los ficheros; los hashes coinciden; título, subtítulo y pie no están vacíos.

**Criterio de cierre:** [A] revisa las siete figuras y aprueba los títulos.

---

## Lote 3 — Python: estimación dinámica «hoy» y «mañana»

**Especificación:**
1. En la emisión, T es la fecha actual en Europe/Madrid. Para cada variable, L es la última fecha con dato válido publicado.
2. Objetivos: D ∈ {T (hoy), T + 1 (mañana)}, con k = D − L para cada uno.
3. Si k ∈ {2, 3, 4, 5}, se emite con el modelo final de ese k y **con el MAE del test de ese k como error típico**.
4. Si k > 5 o falta algún dato de la ventana, no se emite y se registra el intento con su motivo (`lead_not_supported` o `missing_input`).
5. El registro es **de solo añadir**. Cada emisión guarda `leadDays`, `targetRole` (`today` | `tomorrow`), `issuedAt`, `modelId` (hash) y el `run_id` de origen.
6. `--verify` empareja cada emisión con el dato observado cuando AEMET lo publica y añade el error. Nunca reescribe emisiones.
7. Texto del visor (propuesta [C]; **[A] lo valida**): «Estimación para hoy, 8-dic, con datos publicados hasta el 5-dic (desfase de 3 días) · No es un pronóstico oficial».

**Contrato OpenAPI 1.2.0 (solo añade):** cada estimación gana los campos `leadDays`, `targetRole`, `issuedAt`, `modelId` y `errorTypicalC`. Ningún campo existente cambia de significado. Fixtures actualizados.

**Pruebas:**
- T = 8-dic, L = 5-dic → k = 3 (hoy) y k = 4 (mañana), cada uno con su modelo y su error.
- T = 8-dic, L = 4-dic → k = 4 y k = 5.
- T = 8-dic, L = 3-dic → «hoy» con k = 5; «mañana» no se emite (`lead_not_supported`).
- Ninguna entrada es posterior a L.
- El registro conserva el contenido anterior byte a byte.
- Las emisiones nuevas validan contra el contrato 1.2.0.

---

## Lote 4 — Java `--serve` (modo local)

1. Servir las figuras: `GET /figures` (el `index.json`) y `GET /figures/{id}.svg|png`, con la misma protección de rutas `toRealPath` que el resto.
2. Servir el contrato 1.2.0 en `/estimates/latest` y `/estimates`.
3. Errores en formato `Problem`, CORS y 404, como en las rutas existentes.

**Pruebas:** se rechaza un intento de path traversal en `/figures/`; los tipos MIME son correctos; 404 si falta una figura; las respuestas validan contra 1.2.0.

---

## Lote 5 — Angular

**5a. Gráfico «Observado frente a predicho»:**
- Ventana por defecto de 90 días, con botones 30 / 90 / 365 / Todo y un minimapa para desplazarse.
- Líneas sin marcadores; solo se marca el día seleccionado.
- Eje X con marcas mensuales («ene 24»).
- Selector M1 / M2 que muestra un modelo cada vez (casi coinciden), con M0 siempre como referencia gris punteada.
- Opcional: panel inferior con el error diario del modelo elegido.
- Tabla paginada (30 filas) con salto a fecha. Clic en el gráfico selecciona la fila y viceversa.

**5b. Pestaña «Resultados»:** muestra `index.json` en orden, con título, figura (SVG), pie y un bloque de texto breve **escrito por [A]**.

**5c. Pestaña «Estimación»:**
- Tarjetas «Hoy» y «Mañana» por variable, con `leadDays` visible y el error típico de su k.
- Gráfico de la ventana L−6…L más los puntos estimados con barras de error.
- Historial con columna de verificación.

**5d. Modo `static`:** lee los mismos cuerpos del contrato desde ficheros JSON con rutas que reproducen las de la API. Pie de página: «Instantánea generada el … por el pipeline diario (run …)», con enlace a la ejecución de Actions.

**Pruebas:** contrato, unitarias y e2e en los modos `mock` y `static`.

---

## Lote 6 — GitHub Actions y GitHub Pages

**6a. `ci.yml`** (en cada push a `master` y en cada pull request):
- Java con un servicio `postgres:18` (BD `gleaweather_test` y migraciones).
- pytest de Python.
- Frontend: contrato, unitarias y e2e en `mock`.
- Insignia de estado en el README.

**6b. `daily.yml`** (cron diario fuera de la hora en punto, p. ej. `23 9 * * *` UTC, más `workflow_dispatch`, con `concurrency`):
1. Checkout de `master` y de la rama `data` en `./deploy-data`.
2. Servicio PostgreSQL efímero y migraciones.
3. Java `--download` de [T−14, T) para 7211B, con el secreto `AEMET_API_KEY`. Si falla (429 u otro código de salida ≠ 0), se registra el intento y **se publica el último estado válido**: el despliegue no se rompe.
4. `python -m glea.estimate --run <id>` y `--verify`, con el registro en `./deploy-data/estimates`.
5. Exportar los cuerpos y validarlos contra OpenAPI. La evaluación histórica (run `755bbf9d`) se reutiliza tal cual, sin volver a entrenar.
6. Build de Angular en modo `static`.
7. Commit del bot **solo en la rama `data`**: registro, originales, manifiesto y resumen del run.
8. Publicación en Pages (`upload-pages-artifact` + `deploy-pages`).

**Seguridad:** la clave solo existe como secreto y aparece enmascarada en los logs (Java ya no la registra). Permisos mínimos: `contents: write` limitado a la rama `data`, `pages: write`, `id-token: write`. El pipeline diario nunca se dispara desde forks.

**Nota:** en los repositorios públicos, GitHub desactiva los workflows programados tras 60 días sin actividad. El commit diario en `data` cuenta como actividad, y la nota se publica el 27 de enero en cualquier caso.

**Plan de contingencia:** si no da tiempo a 6b, basta con 6a + Pages con el estado actual (modo `static`) para tener una URL pública.

**Criterio de cierre:** URL pública funcionando, al menos una ejecución correcta de `daily.yml` y otra con un fallo simulado y controlado, y las evidencias (enlaces a las ejecuciones) en `docs/tasks/`.

---

## Orden y dependencias

1 → 2 (F6 depende del lote 1) → 3 → 4 → 5 → 6a → 6b. El 6a puede adelantarse en paralelo con el estado actual.

## Para la memoria (lo registra [A] al cerrar cada lote)
- Análisis posterior por desfase (lote 1): en Pruebas y en Conclusiones.
- Figuras F1–F7 en Análisis, Diseño y Pruebas, con sus pies.
- CI/CD y despliegue en Tecnologías y en Despliegue. **GitHub Actions y GitHub Pages no aparecen en la tabla de tecnologías del ciclo, así que hay que justificarlos.** La versión pública es una instantánea diaria del pipeline completo; `--serve` se demuestra en local.
- Al cerrar cada lote, actualizar `PROCESO-DESARROLLO.md`, `DECISIONES-2026-11-15.md` y Jira.
