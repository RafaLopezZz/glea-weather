"""Recuenta los originales y audita la cobertura y calidad de los registros."""

import json
from collections import Counter
from datetime import timedelta
from pathlib import Path

import pandas as pd

from . import config, db
from .parsing import to_float

VARIABLES = ("tmin", "tmax", "tmed", "prec", "hrMedia")
SPECIAL_CATEGORIES = ("missing", "Acum", "Ip", "Varias", "other")
PHYSICAL_LIMITS = {"tmin": ("<", -15), "tmax": (">", 50), "prec": ("<", 0)}


def count_original_records(manifest: dict, raw_root: Path) -> int:
    """Cuenta las filas de cada fichero sin modificar los bytes originales."""
    root = raw_root.resolve()
    total = 0
    for entry in manifest["files"]:
        relative = Path(entry["relative_path"])
        original = (root / relative).resolve()
        if relative.is_absolute() or not original.is_relative_to(root):
            raise ValueError("La ruta del original debe ser relativa a data/raw y quedar dentro.")
        values = json.loads(original.read_bytes().decode("iso-8859-15"))
        if not isinstance(values, list):
            raise ValueError("El original debe contener una lista JSON.")
        total += len(values)
    return total


def calculate_audit(records: pd.DataFrame, manifest: dict, original_count: int) -> dict:
    """Calcula el informe a partir de las filas y del recuento ya leído."""
    total = len(records)
    dates = Counter()
    numbers = {name: [] for name in VARIABLES}
    specials = {name: {category: [] for category in SPECIAL_CATEGORIES} for name in VARIABLES}
    inversions = set()
    out_of_range = {name: [] for name in PHYSICAL_LIMITS}
    for record_date, payload in zip(records["record_date"], records["payload"]):
        day = None if pd.isna(record_date) else record_date.strftime("%Y-%m-%d")
        dates[day] += 1
        parsed = {}
        for name in VARIABLES:
            value, category = to_float(payload.get(name))
            if category == "numeric":
                numbers[name].append(value)
                parsed[name] = value
            else:
                specials[name][category].append(day)
        if day is not None and {"tmin", "tmax"} <= parsed.keys() and parsed["tmin"] > parsed["tmax"]:
            inversions.add(day)
        for name, (direction, limit) in PHYSICAL_LIMITS.items():
            if name in parsed:
                value = parsed[name]
                if (value < limit if direction == "<" else value > limit):
                    out_of_range[name].append({"date": day, "value": value})

    start = config.AUDIT_START
    end = config.AUDIT_END_EXCLUSIVE
    expected_days = (end - start).days
    null_dates = dates.pop(None, 0)
    expected = {(start + timedelta(days=i)).isoformat() for i in range(expected_days)}
    calendar = {
        "observed_start": min(dates, default=None),
        "observed_end": max(dates, default=None),
        "expected_start": start.isoformat(),
        "expected_end_exclusive": end.isoformat(),
        "expected_days": expected_days,
        "missing_dates": sorted(expected - dates.keys()),
        "duplicate_dates": sorted(day for day, count in dates.items() if count > 1),
        "null_record_dates": null_dates,
    }

    variables = {}
    for name in VARIABLES:
        counts = {"numeric": len(numbers[name])}
        counts.update({category: len(days) for category, days in specials[name].items()})
        variables[name] = {
            "categories": {
                category: {"n": count, "N": total, "percent": 100 * count / total if total else None}
                for category, count in counts.items()
            },
            "min": min(numbers[name], default=None),
            "max": max(numbers[name], default=None),
            "special_dates": specials[name],
        }

    source = {
        "run_id": config.RUN_ID,
        "db_records": total,
        "original_records": original_count,
        "counts_match": total == original_count,
        "chunks_planned": manifest["chunks_planned"],
        "chunks_obtained": manifest["chunks_obtained"],
    }
    return {
        "source": source,
        "calendar": calendar,
        "variables": variables,
        "physical_checks": {"tmin_gt_tmax_dates": sorted(inversions), "out_of_range": out_of_range},
        "limitations": _limitations(source, calendar, variables, inversions, out_of_range),
    }


def _limitations(source: dict, calendar: dict, variables: dict, inversions: set, out_of_range: dict) -> list[str]:
    limitations = []
    if not source["counts_match"]:
        limitations.append(
            f"El recuento en BD ({source['db_records']}) difiere del de los originales ({source['original_records']})."
        )
    if source["chunks_planned"] != source["chunks_obtained"]:
        limitations.append(
            f"Se obtuvieron {source['chunks_obtained']} de {source['chunks_planned']} bloques planificados."
        )
    for count, label in (
        (len(calendar["missing_dates"]), "Días esperados sin registros"),
        (len(calendar["duplicate_dates"]), "Fechas duplicadas"),
        (calendar["null_record_dates"], "Registros sin fecha"),
        (len(inversions), "Días con mínima superior a máxima"),
        (sum(map(len, out_of_range.values())), "Valores fuera de los límites plausibles"),
    ):
        if count:
            limitations.append(f"{label}: {count}.")
    for name, stats in variables.items():
        counts = stats["categories"]
        missing = counts["missing"]["n"]
        special = sum(counts[category]["n"] for category in SPECIAL_CATEGORIES if category != "missing")
        if missing or special:
            limitations.append(f"`{name}`: valores ausentes ({missing}); códigos u otros textos no numéricos ({special}).")
    return limitations


def _format_dates(dates: list) -> str:
    return ", ".join(day if day is not None else "NULL" for day in dates) or "ninguna"


def _render_markdown(report: dict) -> str:
    source, calendar = report["source"], report["calendar"]
    lines = [
        "# Auditoría de datos meteorológicos",
        "",
        "## Fuente",
        f"- Run: `{source['run_id']}`.",
        f"- Registros en BD: {source['db_records']}; en originales: {source['original_records']}.",
        f"- Coincidencia de recuentos: {'sí' if source['counts_match'] else 'no'}.",
        f"- Bloques planificados: {source['chunks_planned']}; obtenidos: {source['chunks_obtained']}.",
        "",
        "## Calendario",
        f"- Rango observado: {calendar['observed_start'] or '—'} a {calendar['observed_end'] or '—'}.",
        f"- Días esperados: {calendar['expected_days']} "
        f"([{calendar['expected_start']}, {calendar['expected_end_exclusive']})).",
        f"- Fechas faltantes ({len(calendar['missing_dates'])}): {_format_dates(calendar['missing_dates'])}.",
        f"- Fechas duplicadas ({len(calendar['duplicate_dates'])}): {_format_dates(calendar['duplicate_dates'])}.",
        f"- Registros con fecha NULL: {calendar['null_record_dates']}.",
        "",
        "## Variables",
        "",
        "El denominador es el total de registros de la BD, incluidos los que no tienen fecha.",
    ]
    for name, stats in report["variables"].items():
        low, high = (stats[key] if stats[key] is not None else "—" for key in ("min", "max"))
        lines += [
            "",
            f"### `{name}`",
            f"Mínimo numérico: {low}; máximo numérico: {high}.",
            "",
            "| Categoría | n / N (%) | Fechas no numéricas |",
            "| --- | ---: | --- |",
        ]
        for category, count in stats["categories"].items():
            percent = f"{count['percent']:.2f} %" if count["percent"] is not None else "no aplicable"
            dates = "—" if category == "numeric" else _format_dates(stats["special_dates"][category])
            lines.append(f"| `{category}` | {count['n']} / {count['N']} ({percent}) | {dates} |")

    physical = report["physical_checks"]
    lines += [
        "",
        "## Comprobaciones físicas",
        f"- Días con `tmin > tmax`: {_format_dates(physical['tmin_gt_tmax_dates'])}.",
    ]
    for name, (direction, limit) in PHYSICAL_LIMITS.items():
        values = ", ".join(
            f"{item['date'] or 'NULL'}: {item['value']}" for item in physical["out_of_range"][name]
        )
        lines.append(f"- Valores con `{name} {direction} {limit}`: {values or 'ninguno'}.")
    lines += ["", "## Limitaciones detectadas"]
    lines += [f"- {text}" for text in report["limitations"]] or ["No se detectaron limitaciones en estas comprobaciones."]
    return "\n".join(lines) + "\n"


def run_audit(output_dir: Path | None = None) -> dict:
    """Lee la adquisición, calcula la auditoría y guarda ambos informes."""
    if output_dir is None:
        output_dir = config.REPORTS_DIR
    manifest = json.loads(config.MANIFEST_PATH.read_bytes().decode("utf-8"))
    original_count = count_original_records(manifest, config.REPO_ROOT / "data" / "raw")
    report = calculate_audit(db.load_records(config.RUN_ID), manifest, original_count)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (output_dir / "audit.md").write_text(_render_markdown(report), encoding="utf-8")
    return report


if __name__ == "__main__":
    run_audit()
