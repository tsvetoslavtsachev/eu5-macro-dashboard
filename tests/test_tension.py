"""
tests/test_tension.py
=====================
Тензионният слой К1 „Погасяването" + наемите като втора контекстна серия
(мандат №51).

Два гейта носят цялата писта:

1. **Формулата** — работният пример на живия ред (Скаут-факт на мандата, сметнат
   независимо от Fable) трябва да излиза ТОЧНО: ratio ≈ 0.493, външният +5.2,
   трудът −4.8, фискалът +2.7. Ако падне, вграденият К1 мери нещо друго от
   това, което П4 тества.
2. **Композитът е НЕДОКОСНАТ** — К1 е ПРОЧИТ върху лещовите score-ове, а
   наемите са контекст извън всяка леща. И двете добавки трябва да оставят
   композита и всеки лещов score бит-в-бит същите.

Всичко живо работи върху КОМИТНАТИЯ кеш (`get_snapshot` не пипа мрежата).
"""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from analysis import tension as tension_mod
from analysis.lens_history import (
    ROW_LIVE,
    ROW_QUARTER,
    append_journal,
    build_history,
    history_columns,
    journal_columns,
    load_journal,
)
from analysis.tension import (
    ENERGY_FLOOR,
    SIX_TO_SEVEN_NOTE,
    anchors_note,
    annihilation,
    epoch_ratio_stats,
    price_str,
    price_table,
    ratio_str,
)
from catalog.series import SERIES_CATALOG, series_by_source, validate_catalog
from config import MODULE_WEIGHTS
from core.scorer import compute_composite_score, compute_lens_reports
from sources import build_adapters
from sources.derived import derive_series
splice_loans = lambda snapshot: snapshot  # eu5: ЕЦБ BSI е пълен, сплайсът на БНБ няма място

RENTS = "DE_RENTS"

# Работният пример от Скаут-фактите на мандата — живият ред на 29.07.2026.
# Пинва се като ФИКСТУРА (не се чете от данните), за да съди формулата, а не
# седмичната порция числа.
WORKED_SCORES = {
    "inflation": 34.8, "labor": 75.8, "growth": 47.1, "credit": 40.8,
    "external": 2.3, "property": 62.3, "fiscal": 20.5,
}


def _reports(scores: dict) -> dict:
    return {lens: {"score": score} for lens, score in scores.items()}


# ═════════════════════════════════════════════════════════════════════════════
# ФОРМУЛАТА — работният пример
# ═════════════════════════════════════════════════════════════════════════════

def test_the_worked_example_from_the_mandate_comes_out_exactly():
    """L = (34.8, 75.8, 47.1, 40.8, 2.3, 62.3, 20.5) при теглата на №50.

    Сверка по веригата: нето 9.42 → композит 40.58 ≈ живото 40.6 · енергия
    18.56 · **ratio 0.493**. LOO цените: външният +5.2 · трудът −4.8 ·
    фискалът +2.7 (Скаут-факт, сметнат независимо от Fable).
    """
    t = annihilation(_reports(WORKED_SCORES))

    assert t["net"] == pytest.approx(9.42, abs=0.01)
    assert t["composite"] == pytest.approx(40.58, abs=0.01)
    assert t["energy"] == pytest.approx(18.56, abs=0.01)
    assert t["ratio"] == pytest.approx(0.493, abs=0.001)
    assert t["nd"] is False
    assert t["n_lenses"] == 7

    assert t["prices"]["external"] == pytest.approx(5.2, abs=0.05)
    assert t["prices"]["labor"] == pytest.approx(-4.8, abs=0.05)
    assert t["prices"]["fiscal"] == pytest.approx(2.7, abs=0.05)


def test_the_worked_example_names_the_payer_and_the_supporter():
    """Изречението е ЧЕТИМАТА част — то носи и двамата виновници с цените им."""
    t = annihilation(_reports(WORKED_SCORES))

    assert t["top_payer"]["lens"] == "external"
    assert t["top_supporter"]["lens"] == "labor"
    assert "външният сектор (+5.2 т.)" in t["sentence"]
    assert "пазарът на труда (-4.8 т.)" in t["sentence"]
    assert t["sentence"].startswith("49% от лещовата енергия се погасява")


def test_the_leave_one_out_price_is_the_composite_without_the_lens():
    """Цена = композит БЕЗ лещата − композит С нея, с ренормализирани тегла.

    Плюс значи „махнеш ли я, композитът се качва", т.е. лещата ТЕЖИ. Проверката
    е срещу независимо пресметнат композит без лещата, не срещу самата функция.
    """
    t = annihilation(_reports(WORKED_SCORES))
    rest = [l for l in MODULE_WEIGHTS if l != "external"]
    wsum = sum(MODULE_WEIGHTS[l] for l in rest)
    manual = sum(WORKED_SCORES[l] * MODULE_WEIGHTS[l] for l in rest) / wsum

    assert manual - t["composite"] == pytest.approx(t["prices"]["external"], abs=1e-3)
    assert manual > t["composite"], "външният тежи → без него композитът се качва"


def test_the_falsifier_marks_the_composite_corridor_of_the_pivot():
    """Под 0.50 напрежението престава да доминира — коридорът се смята, не гадае."""
    t = annihilation(_reports(WORKED_SCORES))
    f = t["falsifier"]

    assert f["net"] == pytest.approx(0.5 * t["energy"], abs=1e-6)
    assert f["composite_low"] == pytest.approx(50.0 - f["net"], abs=0.05)
    assert f["composite_high"] == pytest.approx(50.0 + f["net"], abs=0.05)
    # И числово: точно на границата съотношението е 0.50
    assert 1.0 - f["net"] / t["energy"] == pytest.approx(0.50, abs=1e-9)


# ═════════════════════════════════════════════════════════════════════════════
# ПОВЕДЕНИЕТО НА ПОКАЗАНИЕТО
# ═════════════════════════════════════════════════════════════════════════════

def test_a_consensus_reading_annihilates_nothing():
    """Всички лещи от една страна → нищо не се погасява (К1 = 0).

    Точно това прави К1 честен при срив: тогава композитът НЕ замазва.
    """
    t = annihilation(_reports({l: 20.0 for l in MODULE_WEIGHTS}))
    assert t["ratio"] == pytest.approx(0.0, abs=1e-9)
    assert t["composite"] == pytest.approx(20.0, abs=1e-9)


def test_perfectly_opposed_lenses_annihilate_everything():
    """Симетрично воюващи сили → композит точно 50 при максимална енергия."""
    scores = {"inflation": 90.0, "growth": 10.0, "labor": 90.0, "credit": 10.0,
              "external": 90.0, "property": 10.0, "fiscal": 50.0}
    t = annihilation(_reports(scores))
    assert t["composite"] == pytest.approx(50.0, abs=1e-9)
    assert t["ratio"] == pytest.approx(1.0, abs=1e-9)


def test_a_weak_field_refuses_to_produce_a_reading():
    """Енергия под прага → „н.д.", НЕ нула: малък знаменател не ражда показание."""
    t = annihilation(_reports({l: 51.0 for l in MODULE_WEIGHTS}))
    assert t["energy"] < ENERGY_FLOOR
    assert t["nd"] is True
    assert t["ratio"] is None
    assert "н.д." in t["sentence"]
    assert ratio_str(t) == "н.д."


def test_a_missing_lens_drops_out_and_the_weights_renormalize():
    """Празната леща изпада — същото правило като в композита, не „неутрално 50"."""
    scores = dict(WORKED_SCORES)
    del scores["fiscal"]
    reports = _reports(scores)
    reports["fiscal"] = {"score": None}

    t = annihilation(reports)
    assert t["n_lenses"] == 6
    assert "fiscal" not in t["prices"]

    wsum = sum(MODULE_WEIGHTS[l] for l in scores)
    manual = sum(scores[l] * MODULE_WEIGHTS[l] for l in scores) / wsum
    assert t["composite"] == pytest.approx(manual, abs=1e-3)


def test_an_empty_report_set_says_so_instead_of_inventing_a_number():
    t = annihilation({})
    assert t["ratio"] is None and t["nd"] is True
    assert t["prices"] == {}
    assert "мълчи" in t["sentence"]


def test_the_price_table_is_sorted_from_the_payer_to_the_supporter():
    rows = price_table(annihilation(_reports(WORKED_SCORES)))
    assert [r["lens"] for r in rows][0] == "external"
    assert [r["lens"] for r in rows][-1] == "labor"
    assert rows == sorted(rows, key=lambda r: r["price"], reverse=True)


def test_a_rounded_zero_price_is_shown_without_a_false_sign():
    """„-0.0" изглежда като дефект; смисълът е „тази леща не мести композита"."""
    assert price_str(-0.03) == "0.0"
    assert price_str(5.22) == "+5.2"
    assert price_str(-4.80) == "-4.8"
    assert price_str(None) == "—"


def test_the_six_to_seven_declaration_is_one_source_and_says_what_it_must():
    """Декларацията пътува с всяко показание — затова живее на ЕДНО място."""
    assert "6-лещовата" in SIX_TO_SEVEN_NOTE
    assert "7-лещовия" in SIX_TO_SEVEN_NOTE
    assert "не се сравняват 1:1" in SIX_TO_SEVEN_NOTE
    assert SIX_TO_SEVEN_NOTE in anchors_note(None)


# ═════════════════════════════════════════════════════════════════════════════
# ЖИВОТО СЪСТОЯНИЕ — от КОМИТНАТИЯ кеш
# ═════════════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="module")
def cache_snapshot():
    # Същият път като живия (мандат №54): fetch → splice → derive. Изведената
    # серия НЕ идва от адаптер, затова проверката за пълнота е СЛЕД деривацията.
    snapshot = {}
    for source_name, adapter in build_adapters().items():
        keys = [spec["_key"] for spec in series_by_source(source_name)]
        snapshot.update(adapter.get_snapshot(keys))
    snapshot = derive_series(splice_loans(snapshot))
    if len(snapshot) < len(SERIES_CATALOG):
        pytest.skip("кешът в data/ е непълен — тестът иска комитнатия кеш")
    return snapshot


@pytest.fixture(scope="module")
def live_history(cache_snapshot):
    return build_history(SERIES_CATALOG, cache_snapshot)


def test_the_history_carries_the_tension_column(live_history):
    assert "k1_ratio" in history_columns()
    assert "k1_ratio" in live_history.columns
    assert live_history["k1_ratio"].dtype == np.float64


def test_the_live_row_tension_equals_the_live_computation(cache_snapshot, live_history):
    """ГЕЙТЪТ: колоната на живия ред == `annihilation` върху живите доклади.

    Консистентност, не зашито число — така тестът съди двигателя всяка седмица,
    вместо да гърми при всяка нова порция данни.
    """
    reports = compute_lens_reports(SERIES_CATALOG, cache_snapshot)
    live = annihilation(reports)
    assert float(live_history["k1_ratio"].iloc[-1]) == live["ratio"]
    assert live_history["row_type"].iloc[-1] == ROW_LIVE


def test_every_row_tension_is_recomputable_from_its_own_score_columns(live_history):
    """Колоната не може да се разсинхронизира с реда — смята се от него."""
    for ts, row in live_history.iterrows():
        scores = {l: row[f"score_{l}"] for l in MODULE_WEIGHTS
                  if pd.notna(row[f"score_{l}"])}
        expected = annihilation(_reports(scores))["ratio"]
        stored = row["k1_ratio"]
        if expected is None:
            assert pd.isna(stored), ts
        else:
            assert float(stored) == pytest.approx(expected, abs=1e-9), ts




def test_the_measured_calm_epoch_travels_with_the_p4_anchors(live_history):
    """Котвите се цитират като 6-лещови, а живото се МЕРИ — двете едно до друго."""
    stats = epoch_ratio_stats(live_history)
    assert stats["label"] == "2015-19"
    assert stats["n"] == 20

    note = anchors_note(live_history)
    assert "0.008" in note and "0.995" in note
    assert f"{stats['mean']:.3f}" in note
    assert SIX_TO_SEVEN_NOTE in note


# ═════════════════════════════════════════════════════════════════════════════
# ЖУРНАЛЪТ
# ═════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def reports_and_composite(cache_snapshot):
    reports = compute_lens_reports(SERIES_CATALOG, cache_snapshot)
    composite = compute_composite_score(
        {lens: rep["score"] for lens, rep in reports.items()}
    )
    return reports, composite


def test_the_journal_records_the_tension_of_the_run(reports_and_composite, tmp_path):
    reports, composite = reports_and_composite
    path = tmp_path / "journal.csv"
    journal = append_journal(reports, composite, today=date(2026, 7, 29), path=path)

    assert "k1_ratio" in journal_columns()
    assert float(journal["k1_ratio"].iloc[0]) == annihilation(reports)["ratio"]


def test_the_new_column_leaves_the_old_journal_rows_empty_not_zero(
        reports_and_composite, tmp_path):
    """Нулата тук би значела „уредът е мерил и е намерил нула погасяване"."""
    import csv

    reports, composite = reports_and_composite
    path = tmp_path / "journal.csv"
    old_cols = [c for c in journal_columns() if c != "k1_ratio"]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(old_cols)
        w.writerow(["2026-07-28" if c == "date" else "" for c in old_cols])

    journal = append_journal(reports, composite, today=date(2026, 7, 29), path=path)
    assert list(journal.columns) == journal_columns()
    assert pd.isna(journal["k1_ratio"].iloc[0])          # старият ред мълчи
    assert not pd.isna(journal["k1_ratio"].iloc[1])      # новият говори
    assert pd.isna(load_journal(path)["k1_ratio"].iloc[0])


# ═════════════════════════════════════════════════════════════════════════════
# ГЕЙТЪТ-ЗВЕЗДА — композитът е БИТ-В-БИТ недокоснат
# ═════════════════════════════════════════════════════════════════════════════

def _synthetic_snapshot(n: int = 300, seed: int = 13) -> dict:
    idx = pd.date_range(end="2026-06-01", periods=n, freq="MS")
    rng = np.random.RandomState(seed)
    return {
        key: pd.Series(50.0 + np.cumsum(rng.normal(0, 0.6, n)), index=idx)
        for key in SERIES_CATALOG
    }


def test_the_rents_series_does_not_move_a_single_lens_or_the_composite():
    """Каталог СЪС и БЕЗ наемите → бит-в-бит равни. Не approx — ТОЧНО."""
    snapshot = _synthetic_snapshot()
    without = {k: v for k, v in SERIES_CATALOG.items() if k != RENTS}

    rep_with = compute_lens_reports(SERIES_CATALOG, snapshot)
    rep_without = compute_lens_reports(without, snapshot)

    for lens in rep_with:
        assert rep_with[lens]["score"] == rep_without[lens]["score"], lens
        assert rep_with[lens]["health_z"] == rep_without[lens]["health_z"], lens
        assert rep_with[lens]["n_series"] == rep_without[lens]["n_series"], lens

    comp_with = compute_composite_score({l: r["score"] for l, r in rep_with.items()})
    comp_without = compute_composite_score(
        {l: r["score"] for l, r in rep_without.items()})
    assert comp_with == comp_without


def test_the_rents_series_never_reaches_a_lens_report():
    reports = compute_lens_reports(SERIES_CATALOG, _synthetic_snapshot())
    scored = {s["key"] for rep in reports.values() for s in rep["series"]}
    assert RENTS not in scored
    assert "DE_HPI" in scored


def test_the_tension_layer_is_a_reading_not_an_input_to_the_composite():
    """К1 чете score-овете и не ги пипа — композитът е същият преди и след.

    Гейтът е механичен: докладите се сравняват с копие ПРЕДИ извикването и
    композитът се преизчислява след него.
    """
    snapshot = _synthetic_snapshot()
    reports = compute_lens_reports(SERIES_CATALOG, snapshot)
    before = {l: (r["score"], r["health_z"]) for l, r in reports.items()}
    comp_before = compute_composite_score({l: r["score"] for l, r in reports.items()})

    annihilation(reports)

    after = {l: (r["score"], r["health_z"]) for l, r in reports.items()}
    comp_after = compute_composite_score({l: r["score"] for l, r in reports.items()})
    assert after == before
    assert comp_after == comp_before


def test_the_reconstructed_composite_is_untouched_by_the_rents_series():
    """И филмът мери същия уред — колоната `composite` не мърда от контекста."""
    snapshot = _synthetic_snapshot()
    without = {k: v for k, v in SERIES_CATALOG.items() if k != RENTS}
    a = build_history(SERIES_CATALOG, snapshot, grid_start="2024-12-01")
    b = build_history(without, snapshot, grid_start="2024-12-01")
    pd.testing.assert_series_equal(a["composite"], b["composite"])
    pd.testing.assert_series_equal(a["k1_ratio"], b["k1_ratio"])


# ═════════════════════════════════════════════════════════════════════════════
# КАТАЛОГЪТ — наемите като ВТОРА контекстна серия
# ═════════════════════════════════════════════════════════════════════════════





def _assert_series_tail_is_sane(
    s: pd.Series, floor_date: str, lo: float, hi: float
) -> None:
    """Пази ФОРМАТА на опашката (мандат БГА2, 18.09.2026), не ден-снимка.

    31.08 (`353a90b`) внесе легитимна нова точка в DE_RENTS и оттогава всеки
    редовен fetch чупеше CI, защото гейтът пазеше точно число/дата от
    29.07.2026. Тук: индексът е монотонен и без дублирани дати, последната
    точка не е NaN, последната дата не е ПО-СТАРА от предишната комитната
    (долен праг, не таван — легитимен нов месец минава без редакция на теста),
    стойността е в правдоподобен диапазон за г/г промяна на наемите.
    """
    assert s.index.is_monotonic_increasing and s.index.is_unique
    assert pd.notna(s.iloc[-1])
    assert s.index[-1] >= pd.Timestamp(floor_date)
    assert lo < float(s.iloc[-1]) < hi




def test_the_rents_series_tail_check_catches_a_nan_last_point():
    """Мутация 1/2: последната точка е NaN — гейтът трябва да гръмне."""
    broken = pd.Series(
        [9.0, 9.5, float("nan")],
        index=pd.to_datetime(["2026-04-01", "2026-05-01", "2026-06-01"]),
    )
    with pytest.raises(AssertionError):
        _assert_series_tail_is_sane(broken, floor_date="2026-06-01", lo=-5.0, hi=30.0)


def test_the_rents_series_tail_check_catches_a_duplicated_date():
    """Мутация 2/2: последната дата се дублира — гейтът трябва да гръмне."""
    broken = pd.Series(
        [9.0, 9.5, 9.7],
        index=pd.to_datetime(["2026-04-01", "2026-05-01", "2026-05-01"]),
    )
    with pytest.raises(AssertionError):
        _assert_series_tail_is_sane(broken, floor_date="2026-04-01", lo=-5.0, hi=30.0)


def test_the_rents_series_tail_check_passes_a_legitimate_new_month():
    """Контрол: нормален следващ месец минава БЕЗ редакция на теста."""
    ok = pd.Series(
        [9.0, 9.5, 8.7],
        index=pd.to_datetime(["2026-06-01", "2026-07-01", "2026-08-01"]),
    )
    _assert_series_tail_is_sane(ok, floor_date="2026-06-01", lo=-5.0, hi=30.0)



@pytest.fixture(scope="module")
def rendered(cache_snapshot, live_history, tmp_path_factory):
    """Лицето, както го строи `run.py --briefing` (с тензия и история)."""
    from core.scorer import get_regime
    from export.weekly_briefing import generate_html

    reports = compute_lens_reports(SERIES_CATALOG, cache_snapshot)
    composite = compute_composite_score({l: r["score"] for l, r in reports.items()})
    out = tmp_path_factory.mktemp("html") / "index.html"
    generate_html(cache_snapshot, reports, composite, get_regime(composite), str(out),
                  history=live_history, wow=None,
                  tension=annihilation(reports))
    return out.read_text(encoding="utf-8")






@pytest.fixture(scope="module")
def methodology(cache_snapshot, live_history, tmp_path_factory):
    """Методологичната страница, както я строи `run.py --briefing` (мандат №52).

    Тензионните обяснения слязоха от лицето на собствената си страница —
    асерциите ги следват там, вместо да изчезнат. От мандат №54 страницата
    получава и ЖИВИЯ хипотезен блок, точно както в `run.py`.
    """
    from core.display import housing_hypotheses
    from export.methodology import generate_methodology

    out = tmp_path_factory.mktemp("methodology") / "methodology.html"
    generate_methodology(str(out), history=live_history,
                         housing=housing_hypotheses(cache_snapshot))
    return out.read_text(encoding="utf-8")










@pytest.fixture(scope="module")
def context_text(cache_snapshot, live_history, tmp_path_factory):
    from analysis.temperature import temperature
    from core.scorer import get_regime
    from export.briefing_context import generate_briefing_context

    reports = compute_lens_reports(SERIES_CATALOG, cache_snapshot)
    composite = compute_composite_score({l: r["score"] for l, r in reports.items()})
    out = tmp_path_factory.mktemp("ctx") / "ctx.md"
    generate_briefing_context(
        snapshot=cache_snapshot, lens_reports=reports, composite=composite,
        regime=get_regime(composite), output_path=str(out), today=date(2026, 7, 29),
        history=live_history, temp=temperature(SERIES_CATALOG, cache_snapshot),
        tension=annihilation(reports),
    )
    return out.read_text(encoding="utf-8")










def test_the_module_declares_its_semantics_in_the_docstring():
    """Мандатът иска семантиката ДЕКЛАРИРАНА при кода, не само в receipt-а."""
    doc = tension_mod.__doc__
    assert "ЛЪЖЛИВОТО СРЕДНО" in doc
    assert "6→7" in doc
    assert "ENERGY_FLOOR" in doc
