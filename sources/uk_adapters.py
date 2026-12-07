"""
sources/uk_adapters.py
======================
ПРОЛЕТР4С2 (Великобритания, 07.12.2026): четирите канала на Обединеното
кралство. Евростат и ЕЦБ не носят Великобритания след 2020 г., затова петата
страна има свой набор. Всички са публични и без ключ (проверено на живо
07.12.2026; ONS и BoE са каналите на `uk-macro-dashboard/scripts/ingest.mjs`):

- **ONS** (`ons`): evergreen JSON на сайта, `https://www.ons.gov.uk{uri}/data`.
  `source_id` е `"{uri}@m"` (месечните точки) или `"{uri}@q"` (тримесечните).
  Старият `api.ons.gov.uk/timeseries` е пенсиониран.
- **Bank of England IADB** (`boe`): CSV от `fromshowcolumns.asp`.
  `source_id` е `"{код}@daily"` или `"{код}@monthly"`. Дневните се снапват на
  последното наблюдение в месеца; текущият (незавършен) месец не влиза.
- **OECD SDMX** (`oecd`): `DSD_STES@DF_CLI`, ключът е `source_id`
  (напр. `GBR.M.BCICP......`). Директно, без FRED: `fredgraph` изтича от
  GitHub (паметта, 01.12.2026), а API-то на FRED иска ключ.
- **HM Land Registry UK HPI** (`landreg`): месечният CSV `Average-prices-YYYY-MM.csv`
  с датирано име; търси се назад до 8 месеца. `source_id` е името на региона.

Индексът на всяка серия е денят 1 на месеца; тримесечието е денят 1 на първия
му месец (конвенцията на Евростат в шаблона: 2-ро тримесечие = 2026-04-01).
"""
from __future__ import annotations

import io
import logging
import time
from datetime import date

import pandas as pd
import requests

from config import DATA_DIR
from sources._base import BaseAdapter

logger = logging.getLogger(__name__)

UA = {"User-Agent": "eu5-macro-dashboard/1.0 (analytical dashboard ingest)"}
TIMEOUT = 60
RETRY_BACKOFF = [2, 5, 15, 30]

ONS_BASE = "https://www.ons.gov.uk"
BOE_BASE = "https://www.bankofengland.co.uk/boeapps/iadb/fromshowcolumns.asp"
OECD_BASE = "https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CLI,"
HPI_BASE = "http://publicdata.landregistry.gov.uk/market-trend-data/house-price-index-data"
HPI_LOOKBACK_MONTHS = 8

MONTHS_EN = {m: i for i, m in enumerate(
    ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"), start=1)}


def _get(url: str, headers: dict | None = None) -> requests.Response:
    """GET с повторни опити при преходна грешка (5xx, мрежа). 404 не се повтаря."""
    last: Exception | None = None
    for i, pause in enumerate([0] + RETRY_BACKOFF):
        if pause:
            time.sleep(pause)
        try:
            r = requests.get(url, headers={**UA, **(headers or {})}, timeout=TIMEOUT)
            if r.status_code < 500:
                r.raise_for_status()
                return r
            last = requests.HTTPError(f"HTTP {r.status_code}")
        except requests.HTTPError:
            raise
        except requests.RequestException as e:
            last = e
        logger.warning("%s: опит %d неуспешен (%s)", url[:90], i + 1, last)
    raise RuntimeError(f"{url[:90]}: изчерпани опити ({last})")


# ─── Чисти парсери (тестовете ги викат без мрежа) ────────────────────────────

def parse_ons(payload: dict, freq: str) -> pd.Series:
    """ONS JSON → серия. `freq` е `m` (`.months`, „2026 JUL“) или `q` (`.quarters`, „2026 Q2“)."""
    rows = payload.get("months" if freq == "m" else "quarters") or []
    out: dict[pd.Timestamp, float] = {}
    for row in rows:
        raw = str(row.get("value", "")).strip()
        if raw in ("", "x", ".."):
            continue
        try:
            v = float(raw)
        except ValueError:
            continue
        y, p = str(row.get("date", "")).split()[:2]
        if freq == "m":
            mm = MONTHS_EN.get(p.upper())
        else:
            mm = {"Q1": 1, "Q2": 4, "Q3": 7, "Q4": 10}.get(p.upper())
        if not mm:
            continue
        out[pd.Timestamp(int(y), mm, 1)] = v
    return pd.Series(out, dtype=float).sort_index()


def parse_boe(text: str, code: str, *, daily: bool, today: date | None = None) -> pd.Series:
    """BoE CSV (`CSVF=TN`, колони DATE и кодът) → месечна серия.

    Дневните: последното наблюдение в месеца; текущият месец не влиза, защото е
    непълен. Месечните: точката е на деня 1 на месеца.
    """
    df = pd.read_csv(io.StringIO(text))
    df.columns = [c.strip() for c in df.columns]
    if code not in df.columns:
        raise ValueError(f"BoE: колоната {code} липсва ({list(df.columns)})")
    d = pd.to_datetime(df["DATE"], format="%d %b %Y", errors="coerce")
    v = pd.to_numeric(df[code], errors="coerce")
    s = pd.Series(v.values, index=d).dropna()
    s = s[s.index.notna()].sort_index()
    if s.empty:
        return s
    month = s.index.to_period("M")
    s = s.groupby(month).last()
    s.index = s.index.to_timestamp(how="start")
    if daily:
        today = today or date.today()
        s = s[s.index < pd.Timestamp(today.year, today.month, 1)]
    return s


def parse_oecd(text: str) -> pd.Series:
    """OECD SDMX CSV → месечна серия (колоните TIME_PERIOD и OBS_VALUE; редовете не са подредени)."""
    df = pd.read_csv(io.StringIO(text))
    s = pd.Series(pd.to_numeric(df["OBS_VALUE"], errors="coerce").values,
                  index=pd.to_datetime(df["TIME_PERIOD"], format="%Y-%m", errors="coerce"))
    s = s[s.index.notna()].dropna().sort_index()
    return s[~s.index.duplicated(keep="last")]


def parse_landreg(text: str, region: str) -> pd.Series:
    """Land Registry `Average-prices-*.csv` → средната цена на региона по месеци."""
    df = pd.read_csv(io.StringIO(text))
    df = df[df["Region_Name"] == region]
    s = pd.Series(pd.to_numeric(df["Average_Price"], errors="coerce").values,
                  index=pd.to_datetime(df["Date"].astype(str).str[:7], format="%Y-%m", errors="coerce"))
    return s[s.index.notna()].dropna().sort_index()


# ─── Адаптерите ──────────────────────────────────────────────────────────────

class OnsAdapter(BaseAdapter):
    def __init__(self, cache_path: str | None = None):
        super().__init__(cache_path or str(DATA_DIR / "ons_cache.json"))

    def fetch_series(self, source_id: str) -> pd.Series:
        uri, freq = source_id.rsplit("@", 1)
        return parse_ons(_get(f"{ONS_BASE}{uri}/data").json(), freq)


class BoeAdapter(BaseAdapter):
    def __init__(self, cache_path: str | None = None):
        super().__init__(cache_path or str(DATA_DIR / "boe_cache.json"))

    def fetch_series(self, source_id: str) -> pd.Series:
        code, cadence = source_id.split("@", 1)
        url = (f"{BOE_BASE}?csv.x=yes&Datefrom=01/Jan/2000&Dateto=now&SeriesCodes={code}"
               f"&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N")
        return parse_boe(_get(url).text, code, daily=(cadence == "daily"))


class OecdAdapter(BaseAdapter):
    def __init__(self, cache_path: str | None = None):
        super().__init__(cache_path or str(DATA_DIR / "oecd_cache.json"))

    def fetch_series(self, source_id: str) -> pd.Series:
        url = f"{OECD_BASE}/{source_id}?startPeriod=2000-01"
        r = _get(url, {"Accept": "application/vnd.sdmx.data+csv; charset=utf-8"})
        return parse_oecd(r.text)


class LandRegistryAdapter(BaseAdapter):
    def __init__(self, cache_path: str | None = None):
        super().__init__(cache_path or str(DATA_DIR / "landreg_cache.json"))

    def fetch_series(self, source_id: str) -> pd.Series:
        today = date.today()
        for back in range(1, HPI_LOOKBACK_MONTHS + 1):
            p = pd.Period(year=today.year, month=today.month, freq="M") - back
            url = f"{HPI_BASE}/Average-prices-{p.year}-{p.month:02d}.csv"
            try:
                r = requests.get(url, headers=UA, timeout=TIMEOUT)
            except requests.RequestException:
                continue
            if r.status_code != 200:
                continue
            s = parse_landreg(r.text, source_id)
            if not s.empty:
                logger.info("UK HPI: файлът е %s", url.rsplit("/", 1)[1])
                return s
        raise RuntimeError(f"UK HPI: няма файл Average-prices в последните {HPI_LOOKBACK_MONTHS} месеца")
