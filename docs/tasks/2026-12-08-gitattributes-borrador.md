# Borrador de `.gitattributes`: política de fin de línea (B)

Borrador para el lote 6. **No está aplicado.** Los comandos de git los ejecuta [A].

## Política

- Los ficheros de texto cuyo SHA-256 se registra en otro fichero se escriben siempre en **CRLF**, en cualquier sistema operativo. Lo fijan los generadores con `glea/textio.py`, y Git los extrae en CRLF también en Linux.
- Los registros de solo añadir (`analysis/reports/estimates/*.jsonl`) conservan **LF**, el fin de línea con el que escribe `glea.estimate`.
- Las dos guías históricas de `docs/history/` conservan **LF**, porque sus hashes registrados corresponden a LF.
- Los modelos y los PNG son binarios: Git no los convierte.

Con `eol=crlf`, el blob del repositorio sigue en LF y Git escribe CRLF al extraer el fichero. Los blobs actuales ya están en LF, así que no hay que reescribir el historial ni volver a subir el contenido de los ficheros congelados.

## Contenido propuesto

```gitattributes
# Text files whose SHA-256 is registered elsewhere: CRLF on every platform.
analysis/reports/dataset_tmin.csv eol=crlf
analysis/reports/dataset_tmax.csv eol=crlf
analysis/reports/protocol_frozen.json eol=crlf
analysis/reports/test_predictions.csv eol=crlf
analysis/models/models_manifest.json eol=crlf
analysis/models/models_manifest_posthoc.json eol=crlf
analysis/reports/posthoc-horizons/* eol=crlf
analysis/reports/figures/story/*.svg eol=crlf

# Append-only logs keep the LF written by glea.estimate.
analysis/reports/estimates/*.jsonl eol=lf

# Historical guides: their registered hashes are LF.
docs/history/HISTORICAL-*.md eol=lf

# Binary artifacts: never convert.
*.joblib binary
*.png binary
```

## Comandos para [A]

Desde la raíz del repositorio, después de crear `.gitattributes` con el contenido anterior:

```powershell
git add .gitattributes
git add --renormalize .
git status --short
```

`git status` no debería mostrar cambios de contenido en los ficheros congelados. Para que los ficheros con `eol=lf` se extraigan de nuevo en LF (hoy, con `core.autocrlf=true`, están en CRLF en disco):

```powershell
Remove-Item analysis/reports/estimates/estimates.jsonl, docs/history/HISTORICAL-*.md
git checkout -- analysis/reports/estimates/estimates.jsonl docs/history/
```

Comprobación:

```powershell
cd analysis
.\.venv\Scripts\python -m pytest -q tests/test_line_endings.py
$env:CI = "1"; .\.venv\Scripts\python -m pytest -q tests/test_line_endings.py; Remove-Item Env:CI
```

## Prueba para el CI

`analysis/tests/test_line_endings.py`:

- `test_registered_hash_matches_the_checked_out_file` comprueba cada SHA-256 registrado frente al fichero extraído: datasets, protocolo, ambos manifiestos y sus modelos, `post_metrics.json`, `estimates.jsonl` e `index.json` de las figuras.
- `test_hashed_text_files_use_crlf` exige CRLF en todos los ficheros de texto con hash.
- `test_append_only_logs_use_lf` exige LF en los registros. Solo se ejecuta si existe la variable `CI`, como en GitHub Actions; en local se omite hasta aplicar `.gitattributes`.
- Las pruebas de los generadores simulan un sistema con LF (`os.linesep = "\n"`) y exigen CRLF en la salida.

En Linux, estas pruebas fallarán mientras no se aplique `.gitattributes`.
