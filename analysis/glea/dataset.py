"""Construcción del dataset diario con el corte retrospectivo D−2."""

import json
from datetime import date, timedelta
from math import cos, pi, sin
from pathlib import Path

import pandas as pd

from . import config, db, parsing


_TARGETS = ("tmin", "tmax")
_LAG_COLUMNS = {
    variable: [f"{variable}_lag{k}" for k in config.LAGS]
    for variable in (*_TARGETS, "prec")
}
M1_FEATURES = [*_LAG_COLUMNS["tmin"], *_LAG_COLUMNS["tmax"], "doy_sin", "doy_cos"]
M2_FEATURES = [*M1_FEATURES, *_LAG_COLUMNS["prec"]]


def build_from_records(
    records: pd.DataFrame, target: str, *, calendar_end: date | None = None,
) -> pd.DataFrame:
    """Construye el calendario hasta el fin indicado y conserva los NaN."""
    if target not in _TARGETS:
        raise ValueError(f"El objetivo debe ser uno de estos: {', '.join(_TARGETS)}.")

    end = config.CALENDAR_END if calendar_end is None else calendar_end
    calendar = pd.date_range(config.CALENDAR_START, end, freq="D", name="record_date")
    values = pd.DataFrame(
        {
            variable: [parsing.to_float(payload.get(variable))[0] for payload in records["payload"]]
            for variable in _LAG_COLUMNS
        },
        index=pd.to_datetime(records["record_date"]),
    ).reindex(calendar)

    # Tras reindexar, cada posición de desplazamiento equivale a un día natural.
    frame = pd.DataFrame(
        {
            column: values[variable].shift(k)
            for variable, columns in _LAG_COLUMNS.items()
            for k, column in zip(config.LAGS, columns)
        },
        index=calendar,
    )
    angle = 2 * pi * calendar.dayofyear / 365.25
    frame["doy_sin"] = angle.map(sin)
    frame["doy_cos"] = angle.map(cos)
    frame["target"] = values[target]
    frame["split"] = pd.Series(index=calendar, dtype="object")
    for split, (start, end) in config.SPLIT_BOUNDS.items():
        frame.loc[pd.Timestamp(start):pd.Timestamp(end), "split"] = split
    return frame


def _complete_rows(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.dropna(subset=["target", *M2_FEATURES])


def build(target: str) -> pd.DataFrame:
    """Devuelve las fechas comunes para M0, M1 y M2 de un objetivo."""
    return _complete_rows(build_from_records(db.load_records(config.RUN_ID), target))


def main(output_dir: Path | None = None) -> None:
    """Exporta ambos datasets y el resumen de particiones y descartes."""
    if output_dir is None:
        output_dir = config.REPORTS_DIR
    records = db.load_records(config.RUN_ID)
    output_dir.mkdir(parents=True, exist_ok=True)
    summary = {}
    first_with_history = pd.Timestamp(config.CALENDAR_START + timedelta(days=max(config.LAGS)))
    for target in _TARGETS:
        frame = build_from_records(records, target)
        common = _complete_rows(frame)
        reasons = {
            "objetivo ausente": int(frame["target"].isna().sum()),
            **{
                f"retardo ausente: {variable}": int(frame[columns].isna().any(axis=1).sum())
                for variable, columns in _LAG_COLUMNS.items()
            },
            "sin historial suficiente": int((frame.index < first_with_history).sum()),
        }
        summary[target] = {
            "rows_by_split": {split: int(common["split"].eq(split).sum()) for split in config.SPLIT_BOUNDS},
            "discarded_total": len(frame) - len(common),
            "discarded_by_reason": reasons,
        }
        common.to_csv(output_dir / f"dataset_{target}.csv")

    (output_dir / "dataset_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
