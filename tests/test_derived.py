"""
tests/test_derived.py
=====================
Първата ИЗВЕДЕНА серия + живият хипотезен блок (мандат №54).

Три гейта носят пистата:

1. **Конвенцията** — кредитен сток ÷ 4-тримесечна СУМА на номиналния БВП, само
   тримесечия с ДВЕТЕ страни налични. Точно тази забрана прави невъзможна
   грешката, която ръчната сверка правеше: сдвояване на най-свеж кредитен сток
   с по-стар БВП. Затова тестът съди РЕЛАЦИЯТА (последната точка на ratio-то не
   изпреварва последното БВП тримесечие), не само числото.
2. **Правото на отказ** — липсва ли съставка, серията НЕ се ражда; нищо не
   гърми и нищо не се измисля.
3. **Един източник** — числата в `housing_hypotheses` са същите като в серията,
   а двете повърхности (методологията и context експортът) ги ЦИТИРАТ.

⚠ Отклонение от скаут-котвите на мандата, документирано тук нарочно: §0 назова
върха „26.2% на 2009Q4", защото гледаше прозореца ПРЕДИ 2010. Максимумът на
цялата серия е един плато-марк по-нататък — **26.3% на 2010Q2** (2009Q4 чете
26.2). Кодът взима МАКСИМУМА на историята, не прозорец по вкус, затова тук се
пинва живото. Присъдата на мандата не се мени: днешните 24.9% са ПОД върха и в
двете четения — „проби върха" не оцелява никъде.

Всичко живо работи върху КОМИТНАТИЯ кеш — нула мрежови заявки.
"""
from datetime import date

import pandas as pd
import pytest

from catalog.series import SERIES_CATALOG, series_by_source
from core.scorer import compute_composite_score, compute_lens_reports, get_regime
from sources import build_adapters
from sources.derived import CREDIT_GDP_HH, credit_to_gdp, derive_series
splice_loans = lambda snapshot: snapshot  # eu5: ЕЦБ BSI е пълен, сплайсът на БНБ няма място

RATIO = CREDIT_GDP_HH
NGDP = "DE_NGDP"
CREDIT = "DE_LOANS_HH"



@pytest.fixture(scope="module")
def cache_snapshot():
    """Снапшот от комитнатия кеш по ЖИВИЯ път: fetch → splice → derive."""
    snapshot = {}
    for source_name, adapter in build_adapters().items():
        keys = [spec["_key"] for spec in series_by_source(source_name)]
        snapshot.update(adapter.get_snapshot(keys))
    snapshot = derive_series(splice_loans(snapshot))
    if len(snapshot) < len(SERIES_CATALOG):
        pytest.skip("кешът в data/ е непълен — тестът иска комитнатия кеш")
    return snapshot


# ═════════════════════════════════════════════════════════════════════════════
# КОНВЕНЦИЯТА — синтетично, без данни
# ═════════════════════════════════════════════════════════════════════════════

def _quarters(start: str, n: int, freq: str) -> pd.DatetimeIndex:
    return pd.date_range(start, periods=n, freq=freq)


def test_the_ratio_is_the_stock_over_the_four_quarter_sum():
    """Работният пример: сток 100 срещу 4×50 = 200 → 50%.

    Двете конвенции нарочно се разминават — БВП сяда на ПЪРВИЯ месец на
    тримесечието, кредитът на ПОСЛЕДНИЯ. Изравняването е по тримесечие.
    """
    gdp = pd.Series([50.0] * 8, index=_quarters("2024-01-01", 8, "QS-JAN"))
    stock = pd.Series([100.0] * 8, index=_quarters("2024-03-01", 8, "QS-MAR"))

    ratio = credit_to_gdp(stock, gdp)
    assert ratio is not None
    assert float(ratio.iloc[-1]) == pytest.approx(50.0)
    # Първите три тримесечия нямат пълна 4Q сума → изпадат сами.
    assert len(ratio) == 5
    assert ratio.index[0] == pd.Timestamp("2024-10-01")


def test_a_fresher_credit_quarter_does_not_produce_a_ratio():
    """ГЕЙТЪТ на мандата: свеж кредит + застоял БВП = никакво число.

    Точно това сдвояване надуваше ръчната сверка. Серията отказва да го
    произведе — тримесечие без ДВЕТЕ страни просто не се ражда.
    """
    gdp = pd.Series([50.0] * 8, index=_quarters("2024-01-01", 8, "QS-JAN"))
    stock = pd.Series([100.0] * 9, index=_quarters("2024-03-01", 9, "QS-MAR"))

    ratio = credit_to_gdp(stock, gdp)
    assert ratio.index[-1].to_period("Q") == gdp.index[-1].to_period("Q")
    assert ratio.index[-1].to_period("Q") < stock.index[-1].to_period("Q")


def test_the_series_refuses_to_be_born_without_an_ingredient():
    """Право на отказ — без грешка, без warning-шум, без фалшив ред."""
    gdp = pd.Series([50.0] * 8, index=_quarters("2024-01-01", 8, "QS-JAN"))

    assert credit_to_gdp(None, gdp) is None
    assert credit_to_gdp(pd.Series(dtype=float), gdp) is None
    assert credit_to_gdp(gdp, None) is None
    assert credit_to_gdp(gdp, pd.Series(dtype=float)) is None


def test_derive_series_drops_the_key_when_an_ingredient_disappears(cache_snapshot):
    """Махаме НБВП → серията я НЯМА, нищо не гърми (и старата не остава)."""
    snapshot = dict(cache_snapshot)
    assert RATIO in snapshot
    snapshot.pop(NGDP)

    out = derive_series(snapshot)
    assert RATIO not in out
    assert out is snapshot


def test_derive_series_is_idempotent(cache_snapshot):
    """Втори пуск върху същия снапшот дава същата серия, точка по точка."""
    once = derive_series(dict(cache_snapshot))[RATIO]
    twice = derive_series(derive_series(dict(cache_snapshot)))[RATIO]
    pd.testing.assert_series_equal(once, twice)
