"""
tests/test_proletr4s2_uk.py
===========================
ПРОЛЕТР4С2 (Великобритания, 07.12.2026): каналите, каталогът и изведените
серии на петата страна. Парсерите се пускат върху малки примери от формата на
всеки канал (без мрежа); каталогът и изведените серии в отделен процес с
`EU5_COUNTRY=UK`, защото страната се чете при импорта.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from sources.uk_adapters import parse_boe, parse_landreg, parse_oecd, parse_ons

ROOT = Path(__file__).resolve().parents[1]
T = pd.Timestamp


# ── каналите ──────────────────────────────────────────────────────────────────

def test_ons_months_and_quarters_land_on_the_first_day_and_skip_blanks():
    payload = {
        "months": [{"date": "2026 JUL", "value": "1.5"}, {"date": "2026 AUG", "value": ""},
                   {"date": "2026 SEP", "value": "2.0"}],
        "quarters": [{"date": "2026 Q1", "value": "-3"}, {"date": "2026 Q2", "value": "x"},
                     {"date": "2026 Q3", "value": "4"}],
    }
    m = parse_ons(payload, "m")
    assert list(m.index) == [T(2026, 7, 1), T(2026, 9, 1)] and list(m) == [1.5, 2.0]
    q = parse_ons(payload, "q")
    assert list(q.index) == [T(2026, 1, 1), T(2026, 7, 1)] and list(q) == [-3.0, 4.0]


BOE_DAILY = """DATE,IUDMNZC
28 Oct 2026,4.10
31 Oct 2026,4.20
02 Nov 2026,4.30
30 Nov 2026,4.40
01 Dec 2026,4.90
"""


def test_boe_daily_takes_the_last_day_of_each_month_and_drops_the_current_month():
    s = parse_boe(BOE_DAILY, "IUDMNZC", daily=True, today=date(2026, 12, 7))
    assert list(s.index) == [T(2026, 10, 1), T(2026, 11, 1)]
    assert list(s) == [4.20, 4.40]


def test_boe_monthly_keeps_the_last_month():
    s = parse_boe("DATE,LPMBC57\n30 Sep 2026,100\n31 Oct 2026,101\n", "LPMBC57", daily=False,
                  today=date(2026, 10, 15))
    assert list(s.index) == [T(2026, 9, 1), T(2026, 10, 1)] and s.iloc[-1] == 101


def test_oecd_rows_come_unsorted_and_leave_sorted():
    text = ("DATAFLOW,REF_AREA,TIME_PERIOD,OBS_VALUE\n"
            "x,GBR,2026-04,98.9\nx,GBR,2026-02,99.5\nx,GBR,2026-03,99.3\n")
    s = parse_oecd(text)
    assert list(s.index) == [T(2026, 2, 1), T(2026, 3, 1), T(2026, 4, 1)]
    assert list(s) == [99.5, 99.3, 98.9]


def test_land_registry_reads_only_the_named_region():
    text = ("Date,Region_Name,Area_Code,Average_Price\n"
            "2026-08-01,England,E1,290000\n2026-08-01,United Kingdom,K1,270000\n"
            "2026-09-01,United Kingdom,K1,272000\n")
    s = parse_landreg(text, "United Kingdom")
    assert list(s.index) == [T(2026, 8, 1), T(2026, 9, 1)] and list(s) == [270000, 272000]


# ── каталогът и изведените серии, с EU5_COUNTRY=UK ────────────────────────────

_PROBE_UK = r"""
import json, sys
sys.path.insert(0, '.')
import pandas as pd
import config
from catalog.series import SERIES_CATALOG, validate_catalog
from catalog.polarity import polarity_for
from sources.derived import derive_series
from export.series_data import build_series_data

q = lambda vals: pd.Series(vals, index=pd.date_range('2024-01-01', periods=len(vals), freq='QS'), dtype=float)
m = lambda vals: pd.Series(vals, index=pd.date_range('2024-01-01', periods=len(vals), freq='MS'), dtype=float)
snap = {
    'UK_NGDP': q([100.0] * 12),
    'UK_GOV_BALANCE_MGBP': q([-5.0] * 12),
    'UK_GOV_INTEREST_MGBP': q([3.0] * 12),
    'UK_GOV_DEBT_MGBP': q([400.0] * 12),
    'UK_TRADE_MGBP': q([-1.0] * 12),
    'UK_LOANS_SECURED': m([90.0] * 36),
    'UK_CONSUMER_CREDIT': m([10.0] * 36),
    'UK_LENDING_RATE': m([5.0] * 36),
    'UK_LT_RATE': m([4.0] * 36),
    'DE_LT_RATE': m([3.0] * 36),
}
out = derive_series(snap)
last = lambda k: (round(float(out[k].iloc[-1]), 6) if k in out else None)
scored = {k: v for k, v in SERIES_CATALOG.items() if v.get('lens')}
lenses = {}
for v in scored.values():
    lenses[v['lens'][0]] = lenses.get(v['lens'][0], 0) + 1
print(json.dumps({
    'country': config.COUNTRY, 'errors': validate_catalog(), 'n': len(SERIES_CATALOG), 'n_scored': len(scored),
    'lenses': lenses, 'sources': sorted({v['source'] for v in SERIES_CATALOG.values()}),
    'api_dir': str(config.API_DIR.relative_to(config.BASE_DIR)).replace('\\', '/'),
    'region': build_series_data(snapshot={}, lens_reports=None)['region'],
    'pol': {k: polarity_for(k) for k in ('UK_BUS_CONF', 'UK_MORTGAGE_APPROVALS', 'UK_HICP', 'UK_BUND_SPREAD',
                                          'UK_GOV_DEBT', 'UK_GOV_BALANCE', 'UK_LENDING_RATE', 'UK_CREDIT_SPREAD')},
    'derived': {k: last(k) for k in ('UK_GOV_BALANCE', 'UK_GOV_INTEREST', 'UK_GOV_PRIMARY', 'UK_GOV_DEBT',
                                     'UK_TRADE_GS', 'UK_LOANS_HH', 'UK_CREDIT_SPREAD', 'UK_BUND_SPREAD',
                                     'UK_GOV_AVG_RATE', 'UK_CREDIT_GDP_HH')},
}))
"""


@pytest.fixture(scope="module")
def uk():
    env = {**os.environ, "EU5_COUNTRY": "UK", "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-c", _PROBE_UK], cwd=ROOT, env=env,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_the_uk_catalog_is_its_own_and_valid(uk):
    assert uk["country"] == "UK" and uk["region"] == "UK" and uk["errors"] == []
    assert uk["api_dir"] == "output/api/uk"
    assert uk["n"] == 41 and uk["n_scored"] == 22
    assert uk["lenses"] == {"growth": 6, "inflation": 2, "labor": 3, "external": 2,
                            "credit": 5, "property": 2, "fiscal": 2}
    assert uk["sources"] == ["boe", "derived", "eurostat", "landreg", "oecd", "ons"]


def test_the_uk_directions(uk):
    p = uk["pol"]
    assert p["UK_BUS_CONF"] == 1 and p["UK_MORTGAGE_APPROVALS"] == 1
    assert p["UK_HICP"] == ["U", "target", 2.0]
    assert p["UK_BUND_SPREAD"] == -1 and p["UK_GOV_DEBT"] == -1 and p["UK_LENDING_RATE"] == -1
    assert p["UK_GOV_BALANCE"] == 1
    assert p["UK_CREDIT_SPREAD"] == 1          # контекстът няма посока


def test_the_uk_pounds_become_the_same_percentages_as_the_euro_area(uk):
    d = uk["derived"]
    assert d["UK_GOV_BALANCE"] == pytest.approx(-5.0)        # -5 ÷ 100
    assert d["UK_GOV_INTEREST"] == pytest.approx(3.0)
    assert d["UK_GOV_PRIMARY"] == pytest.approx(-2.0)        # салдо + лихви
    assert d["UK_GOV_DEBT"] == pytest.approx(100.0)          # 400 ÷ (4 × 100)
    assert d["UK_TRADE_GS"] == pytest.approx(-1.0)
    assert d["UK_LOANS_HH"] == pytest.approx(100.0)          # 90 + 10
    assert d["UK_CREDIT_GDP_HH"] == pytest.approx(25.0)      # 100 ÷ (4 × 100)
    assert d["UK_GOV_AVG_RATE"] == pytest.approx(3.0)        # 4 × 3 ÷ 400 година по-рано


def test_the_uk_credit_spread_is_against_the_gilt_and_the_bund_spread_against_germany(uk):
    d = uk["derived"]
    assert d["UK_CREDIT_SPREAD"] == pytest.approx(100.0)     # (5,0 − 4,0) × 100: гилтът, не Бундът
    assert d["UK_BUND_SPREAD"] == pytest.approx(100.0)       # (4,0 − 3,0) × 100
