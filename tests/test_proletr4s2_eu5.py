"""ПРОЛЕТР4С2 (07.12.2026, реш. Ц. „Б2, едно табло“ и „Да, приемам“ за Б2-1..Б2-7, ГЕ-1..ГЕ-3).

Пазят: шаблона и страната като параметър (Б2-2), корекциите `s_adj` (ГЕ-2),
кредитния спред на Германия на мястото на спреда към Бунда (ГЕ-1), фискалния
блок като контекст (Б2-4) и пътищата на файловете по страна (Б2-6).

Страната се чете при импорта (`config.COUNTRY`), затова проверките за
Франция, Италия и Испания пускат отделен процес с `EU5_COUNTRY`.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from catalog.series import _TEMPLATE, instantiate, validate_catalog
from sources.derived import (
    avg_interest_rate,
    credit_to_gdp,
    primary_balance,
    quarter_end_stock,
)

ROOT = Path(__file__).resolve().parents[1]
EURO4 = ("DE", "FR", "IT", "ES")


def _q(values, start="2020-01-01"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq="QS"), dtype=float)


def _m(values, start="2020-01-01"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq="MS"), dtype=float)


# ── шаблонът → каталогът на страната (чиста функция) ───────────────────────────

@pytest.mark.parametrize("cc", EURO4)
def test_every_key_and_id_carries_the_country_and_no_template_marker(cc):
    cat = instantiate(_TEMPLATE, cc)
    assert validate_catalog(cat) == []
    for key, spec in cat.items():
        assert "XX" not in key and "XX" not in spec["id"], key
        assert "geo=BG" not in spec["id"] and ".BG." not in spec["id"], key
        assert key.startswith(f"{cc}_") or key == "DE_LT_RATE", key
        if spec["source"] == "eurostat" and "geo=" in spec["id"] and key != "DE_LT_RATE":
            assert f"geo={cc}" in spec["id"], key


@pytest.mark.parametrize("cc", EURO4)
def test_the_scored_composition_is_the_one_of_bulgaria(cc):
    """Б2-4: съставът на оценката е този на България (25 серии в 7 лещи)."""
    cat = instantiate(_TEMPLATE, cc)
    scored = {k: v for k, v in cat.items() if not v.get("context_only")}
    assert len(scored) == 25
    assert {l for v in scored.values() for l in v["lens"]} == {
        "growth", "inflation", "labor", "credit", "external", "property", "fiscal"}


def test_germany_swaps_the_bund_spread_for_the_credit_spread():
    """ГЕ-1: в Германия спредът към самата себе си е нула, затова кредитният влиза на мястото му."""
    de = instantiate(_TEMPLATE, "DE")
    assert "DE_BUND_SPREAD" not in de
    assert de["DE_CREDIT_SPREAD"]["lens"] == ["credit"]
    assert de["DE_CREDIT_SPREAD"]["peer_group"] == "spreads"
    assert not de["DE_CREDIT_SPREAD"].get("context_only")
    # Собствената 10г е Бундът: в оценката, не контекстната котва.
    assert de["DE_LT_RATE"]["lens"] == ["credit"] and not de["DE_LT_RATE"].get("context_only")


@pytest.mark.parametrize("cc", ("FR", "IT", "ES"))
def test_the_others_keep_the_bund_spread_and_carry_the_credit_spread_as_context(cc):
    cat = instantiate(_TEMPLATE, cc)
    assert cat[f"{cc}_BUND_SPREAD"]["peer_group"] == "spreads"
    assert cat[f"{cc}_CREDIT_SPREAD"]["context_only"] is True
    assert cat[f"{cc}_CREDIT_SPREAD"]["lens"] == []
    assert cat["DE_LT_RATE"]["context_only"] is True


@pytest.mark.parametrize("cc,key,adj", [
    ("DE", "WAGES", "SA"), ("FR", "WAGES", "SA"), ("FR", "EMPLOYMENT", "SA"),
    ("IT", "WAGES", "SCA"), ("ES", "WAGES", "SCA"), ("DE", "EMPLOYMENT", "SCA"),
])
def test_the_seasonal_adjustment_override(cc, key, adj):
    """ГЕ-2: със `SCA` заплатите на DE и FR и заетостта на FR идват празни (пробата 07.12.2026)."""
    sid = instantiate(_TEMPLATE, cc)[f"{cc}_{key}"]["id"]
    assert f"s_adj={adj}" in sid


@pytest.mark.parametrize("cc", EURO4)
def test_the_fiscal_block_is_named_and_is_context(cc):
    """Б2-4: поименните фискални серии за ПРОЛЕТБ3, извън сбора."""
    cat = instantiate(_TEMPLATE, cc)
    for suffix in ("GOV_INTEREST", "GOV_PRIMARY", "GOV_AVG_RATE", "INFL_EXPECT"):
        assert cat[f"{cc}_{suffix}"]["context_only"] is True, suffix
        assert cat[f"{cc}_{suffix}"]["lens"] == [], suffix
    for suffix in ("GOV_DEBT", "GOV_BALANCE"):
        assert cat[f"{cc}_{suffix}"]["lens"] == ["fiscal"], suffix
    assert f"{cc}_HICP" in cat and f"{cc}_LT_RATE" in cat


# ── изведените серии ──────────────────────────────────────────────────────────

def test_avg_rate_is_the_four_quarter_interest_over_the_debt_a_year_earlier():
    interest = _q([10.0] * 12)
    debt = _q([1000.0] * 4 + [2000.0] * 8)
    r = avg_interest_rate(interest, debt)
    # Първата точка е 2021 Q1: Σ лихви 2020 Q2 до 2021 Q1 = 40, дългът 2020 Q1 = 1000.
    assert r.index[0] == pd.Timestamp("2021-01-01") and r.iloc[0] == pytest.approx(4.0)
    # 2022 Q1: дългът година по-рано (2021 Q1) е 2000.
    assert r.loc["2022-01-01"] == pytest.approx(2.0)
    assert avg_interest_rate(None, debt) is None


def test_primary_is_balance_plus_interest_only_where_both_exist():
    out = primary_balance(_q([-3.0, -2.0, -1.0]), _q([2.0, 2.0, 2.0, 2.0]))
    assert list(out.round(6)) == [-1.0, 0.0, 1.0]
    assert primary_balance(None, _q([1.0])) is None


def test_quarter_end_stock_takes_only_completed_quarters():
    s = _m(list(range(1, 11)))   # 2020-01 .. 2020-10
    q = quarter_end_stock(s)
    assert list(q.index.month) == [3, 6, 9] and list(q.values) == [3.0, 6.0, 9.0]


def test_monthly_stock_without_quarter_end_gives_no_ratio_with_it_gives_one():
    """Мутацията на поправката: месечният сток директно не ражда кредит/БВП."""
    stock = _m([100.0] * 24)
    ngdp = _q([25.0] * 8)
    assert credit_to_gdp(stock, ngdp) is None
    r = credit_to_gdp(quarter_end_stock(stock), ngdp)
    assert r is not None and r.iloc[-1] == pytest.approx(100.0)


# ── другите страни, в отделен процес ──────────────────────────────────────────

_PROBE = r"""
import json, sys
sys.path.insert(0, '.')
import config
from catalog.series import SERIES_CATALOG, validate_catalog
from catalog.polarity import polarity_for
from export.series_data import build_series_data
print(json.dumps({
    "country": config.COUNTRY,
    "api_dir": str(config.API_DIR.relative_to(config.BASE_DIR)).replace('\\', '/'),
    "data_dir": str(config.DATA_DIR.relative_to(config.BASE_DIR)).replace('\\', '/'),
    "errors": validate_catalog(),
    "n": len(SERIES_CATALOG),
    "credit_spread_polarity": polarity_for(config.COUNTRY + "_CREDIT_SPREAD"),
    "bund_spread_polarity": polarity_for(config.COUNTRY + "_BUND_SPREAD"),
    "hicp_polarity": polarity_for(config.COUNTRY + "_HICP"),
    "region": build_series_data(snapshot={}, lens_reports=None)["region"],
}))
"""


def _probe(cc: str) -> dict:
    env = {**os.environ, "EU5_COUNTRY": cc, "PYTHONIOENCODING": "utf-8"}
    out = subprocess.run([sys.executable, "-c", _PROBE], cwd=ROOT, env=env,
                         capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("cc", ("FR", "IT", "ES"))
def test_the_country_parameter_moves_everything(cc):
    p = _probe(cc)
    assert p["country"] == cc and p["region"] == cc and p["errors"] == []
    assert p["api_dir"] == f"output/api/{cc.lower()}"
    assert p["data_dir"] == f"data/{cc.lower()}"
    assert p["n"] == 37
    assert p["credit_spread_polarity"] == 1        # контекстът няма посока
    assert p["bund_spread_polarity"] == -1
    assert p["hicp_polarity"] == ["U", "target", 2.0]


def test_an_unknown_country_is_refused():
    env = {**os.environ, "EU5_COUNTRY": "BG"}
    r = subprocess.run([sys.executable, "-c", "import config"], cwd=ROOT, env=env,
                       capture_output=True, text=True)
    assert r.returncode != 0 and "EU5_COUNTRY" in r.stderr


def test_derive_series_turns_the_monthly_ecb_stock_into_credit_to_gdp():
    """Първият ход за Германия (07.12.2026) не роди кредит/БВП: BSI е месечен."""
    from sources.derived import derive_series
    snap = {"DE_LOANS_HH": _m([100.0] * 24), "DE_NGDP": _q([25.0] * 8)}
    out = derive_series(snap)
    assert "DE_CREDIT_GDP_HH" in out and out["DE_CREDIT_GDP_HH"].iloc[-1] == pytest.approx(100.0)


def test_the_saturday_run_names_only_known_countries_each_once():
    """ПРОЛЕТР4С2 (Франция): съботният ход чете `EU5_COUNTRIES` от workflow-а;
    непозната или повторена страна би счупила хода или би го пуснала два пъти."""
    import re

    from config import COUNTRIES

    wf = (ROOT / ".github" / "workflows" / "weekly_update.yml").read_text(encoding="utf-8")
    m = re.search(r'^\s*EU5_COUNTRIES:\s*"([^"]*)"', wf, re.M)
    assert m, "EU5_COUNTRIES липсва в workflow-а"
    listed = m.group(1).split()
    assert listed, "съботният ход е без нито една страна"
    assert len(listed) == len(set(listed)), f"повторена страна: {listed}"
    assert set(listed) <= set(COUNTRIES), f"непозната страна: {set(listed) - set(COUNTRIES)}"
    assert listed[0] == "DE" and "FR" in listed
