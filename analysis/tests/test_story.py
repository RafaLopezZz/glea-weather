import json
from hashlib import sha256
from shutil import copyfile

import jsonschema
import matplotlib.image
import pandas as pd
import pytest

from glea import config, db, horizons, models, story, textio


FROZEN_REPORTS = config.REPORTS_DIR
INPUTS = (
    "audit.json", "dataset_tmin.csv", "dataset_tmax.csv", "protocol_frozen.json",
    "test_predictions.csv", "test_results.csv",
    "posthoc-horizons/horizons.csv", "posthoc-horizons/predictions.csv", "posthoc-horizons/lead_contrasts.csv",
)
APPROVED_TITLES = [
    "Temperaturas casi completas; la lluvia tiene huecos en 2011, 2021 y 2022",
    "Los modelos reducen el error un 15–18 % frente a la persistencia",
    "Añadir la lluvia no reduce el error de forma demostrable",
    "El modelo supera a la persistencia todos los meses; en agosto, por muy poco",
    "En los extremos, el modelo se queda corto",
    "Con más días de desfase, el modelo pierde menos acierto que la persistencia",
    "En verano, el modelo suaviza los picos y la persistencia los repite dos días tarde",
]


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    root = tmp_path_factory.mktemp("story")
    reports = root / "reports"
    (reports / "posthoc-horizons").mkdir(parents=True)
    for name in INPUTS:
        copyfile(FROZEN_REPORTS / name, reports / name)

    def forbidden(*args, **kwargs):
        pytest.fail("Las figuras no deben reajustar modelos ni consultar la base de datos")

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(config, "ANALYSIS_ROOT", root)
        monkeypatch.setattr(config, "REPORTS_DIR", reports)
        monkeypatch.setattr(models, "_fit", forbidden)
        monkeypatch.setattr(db, "load_records", forbidden)
        story.main()
    output = reports / "figures" / "story"
    return output, json.loads((output / "index.json").read_text(encoding="utf-8"))


def test_index_validates_and_lists_seven_figures_in_order(published):
    _, index = published
    jsonschema.validate(index, json.loads(story.SCHEMA.read_text(encoding="utf-8")))
    assert [figure["id"] for figure in index["figures"]] == [f"F{n}" for n in range(1, 8)]
    assert [figure["order"] for figure in index["figures"]] == list(range(1, 8))


def test_files_exist_with_matching_hashes_and_slide_size(published):
    output, index = published
    assert {path.name for path in output.iterdir()} == {
        "index.json", *(f"F{n}.{kind}" for n in range(1, 8) for kind in ("svg", "png")),
    }
    for figure in index["figures"]:
        for kind, name in figure["files"].items():
            assert sha256((output / name).read_bytes()).hexdigest() == figure["sha256"][kind]
        assert matplotlib.image.imread(output / figure["files"]["png"]).shape[:2] == (900, 1600)
        assert textio.only_crlf((output / figure["files"]["svg"]).read_bytes())


def test_titles_subtitles_and_captions_are_not_empty(published):
    _, index = published
    for figure in index["figures"]:
        assert all(figure[key].strip() for key in ("section", "title", "subtitle", "caption"))
        assert figure["caption"].endswith(story.SOURCE)
    assert [figure["title"] for figure in index["figures"]] == APPROVED_TITLES
    contrasts = index["figures"][5]["caption"]
    assert "(i) skill(k = 5) − skill(k = 2)" in contrasts and "(ii) [MAE_M0(5)" in contrasts
    assert "modelo de referencia del proyecto" in index["figures"][3]["caption"]


def test_schema_rejects_blank_texts_and_bad_hashes(published):
    _, index = published
    schema = json.loads(story.SCHEMA.read_text(encoding="utf-8"))
    for key, value in (("title", " "), ("caption", "")):
        broken = json.loads(json.dumps(index))
        broken["figures"][0][key] = value
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(broken, schema)
    broken = json.loads(json.dumps(index))
    broken["figures"][0]["sha256"]["png"] = "0" * 63
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(broken, schema)


def test_drawn_values_match_the_published_reports():
    inputs = story._inputs(FROZEN_REPORTS)
    figures = story.build(inputs)
    try:
        frozen = inputs["results"].dropna(subset=["model"]).set_index(["target", "model"])
        for (target, model), value in figures["F2"]["values"].items():
            assert value["mae"] == pytest.approx(frozen.loc[(target, model), "mae"], abs=1e-12)
            assert value["ci"][0] < value["mae"] < value["ci"][1]

        horizons = inputs["horizons"].set_index(["variable", "model", "k"])["skill"]
        for target, value in figures["F6"]["values"].items():
            for lead_days, skill in value["skill"].items():
                assert skill == pytest.approx(horizons.loc[(target, "Ridge-M1", lead_days)], abs=1e-12)
                low, high = value["interval"][lead_days]
                assert low < skill < high

        audit = inputs["audit"]["variables"]
        counts = figures["F1"]["counts"]
        for variable in counts.index:
            expected = sum(len(dates) for dates in audit[variable]["special_dates"].values())
            assert counts.loc[variable].sum() == expected
    finally:
        for built in figures.values():
            story.plt.close(built["figure"])


def test_lead_figure_uses_the_same_dates_for_every_k():
    predictions = pd.read_csv(FROZEN_REPORTS / "posthoc-horizons" / "predictions.csv")
    for target, rows in predictions.groupby("target"):
        dates = {k: tuple(group["record_date"]) for k, group in rows.groupby("k")}
        assert len(set(dates.values())) == 1, target


def test_lead_contrasts_pair_dates_across_leads_and_models():
    predictions = pd.read_csv(FROZEN_REPORTS / "posthoc-horizons" / "predictions.csv")
    rows = horizons.lead_contrasts(predictions)
    table = pd.read_csv(FROZEN_REPORTS / "posthoc-horizons" / "horizons.csv").set_index(["variable", "model", "k"])
    assert [(row["target"], row["unit"]) for row in rows] == [
        ("tmin", "proporción"), ("tmin", "°C"), ("tmax", "proporción"), ("tmax", "°C"),
    ]
    published = pd.read_csv(FROZEN_REPORTS / "posthoc-horizons" / "lead_contrasts.csv")
    pd.testing.assert_frame_equal(published, pd.DataFrame(rows), check_exact=False, rtol=0, atol=1e-12)
    for row in rows:
        target = row["target"]
        mae = {(k, model): table.loc[(target, model, k), "mae"] for k in (2, 5) for model in ("M0", "Ridge-M1")}
        skill = {k: table.loc[(target, "Ridge-M1", k), "skill"] for k in (2, 5)}
        expected = (skill[5] - skill[2] if row["unit"] == "proporción"
                    else (mae[5, "M0"] - mae[2, "M0"]) - (mae[5, "Ridge-M1"] - mae[2, "Ridge-M1"]))
        assert row["estimate"] == pytest.approx(expected, abs=1e-12)
        assert row["ci_lower"] < row["estimate"] < row["ci_upper"]
        assert row["n"] == 731

    shuffled = predictions.sample(frac=1, random_state=0)
    assert horizons.lead_contrasts(shuffled) == rows
    # Si falta una fecha en un desfase, los contrastes usan la intersección.
    dropped = predictions.index[(predictions["k"] == 5) & (predictions["target"] == "tmin")][0]
    reduced = horizons.lead_contrasts(predictions.drop(index=dropped))
    assert {row["n"] for row in reduced if row["target"] == "tmin"} == {730}
    assert {row["n"] for row in reduced if row["target"] == "tmax"} == {731}
