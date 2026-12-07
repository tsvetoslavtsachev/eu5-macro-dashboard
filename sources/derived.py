"""
sources/derived.py
==================
ИЗВЕДЕНИТЕ серии (мандат №54): раждат се от снапшота, не се фетчват.

Класът на серията е нов за този дашборд. Досега всяка серия имаше адрес в чужд
API; тази има РЕЦЕПТА. Затова:
  · `source: "derived"` в каталога — декларация, не източник;
  · никой адаптер не я търси (`build_adapters()` няма такъв ключ);
  · `derive_series` се вика в `run.py::_score_everything` СЛЕД `splice_loans` —
    изведеното стъпва на сплайснатия (дълъг, тримесечен) кредитен сток, иначе
    би мерило само късия прозорец на ЕЦБ портала.

──────────────────────────────────────────────────────────────────────────────
КОНВЕНЦИЯТА на `BG_CREDIT_GDP_HH` (кредит домакинства / БВП)
──────────────────────────────────────────────────────────────────────────────
    ratio(Q) = HH сток в края на тримесечие Q
               ─────────────────────────────────────────── × 100
               сумата на номиналния БВП за Q-3 … Q (4 тримесечия)

Числителят е СТОК (млн. EUR към един момент), знаменателят е ПОТОК (млн. EUR за
период) — затова потокът се анюализира с 4-тримесечна СУМА, не с плъзгаща
средна на темпове. Сумата сама гаси сезонността, което е и причината БВП да се
чете NSA (сезонно изгладеният отгоре би бил второ изглаждане на същото; живо
проверено 29.07.2026 — SCA дава същото ratio до 0.1пп).

Изравняването е по (година, тримесечие), не по дата: двата източника имат
РАЗЛИЧНИ датови конвенции — кредитният сток сяда на ден 1 на ПОСЛЕДНИЯ месец на
тримесечието (2026Q1 → 2026-03-01), а Eurostat тримесечията на ПЪРВИЯ
(2026Q1 → 2026-01-01). Изходната серия носи Eurostat конвенцията, защото
знаменателят е обвързващата съставка: последната ѝ точка НЕ може да изпревари
последното налично БВП тримесечие.

**Само тримесечия с ДВЕТЕ страни налични.** Днес кредитният сток стига едно
тримесечие по-напред от БВП — това тримесечие просто не ражда ratio. Именно
тази забрана е смисълът на модула: сдвояването на най-свеж кредит със застоял
БВП надува съотношението и ускорява привидния му темп.

**Право на отказ.** Липсва ли съставка (празен кеш, счупена заявка, нула общи
тримесечия) — серията просто НЕ СЕ РАЖДА. Без изключение, без warning-шум и
най-вече без фалшив ред: липсващо наблюдение е по-честно от изчислено от
половин рецепта.

──────────────────────────────────────────────────────────────────────────────
РЕВИЗИОННА ИСТОРИЯ — защо тази серия изобщо съществува (мандат №54 §0б)
──────────────────────────────────────────────────────────────────────────────
До 29.07.2026 числата за кредит/БВП в хипотезния блок идваха от РЪЧНА сверка с
дата. Живата, тримесечно изравнена конвенция ги ревизира надолу: днешното ниво е
ОКОЛО това от 2008 и ПОД цикличния връх от кризата (свит знаменател), а темпът и
разривът спрямо номиналния ръст са по-малки от ръчните. Вероятната причина е
точно сдвояването отгоре — най-свежият кредитен сток срещу по-стар БВП.

Следствие за разказа, записано тук, за да не се преоткрива: ливъриджната
хипотеза губи най-острата си реплика (днес не сме над върха от кризата), но
пази посоката — съотношението се качва и изпреварва номиналния ръст. Двете
хипотези остават РАВНОСТОЙНИ; уредът не отсъжда коя е причината.
"""
from __future__ import annotations

import logging
from typing import Optional

import pandas as pd

from config import COUNTRY, localize

logger = logging.getLogger(__name__)

# Каталожният ключ на изведената серия + двете ѝ съставки.
CREDIT_GDP_HH = localize("XX_CREDIT_GDP_HH")
CREDIT_STOCK_KEY = localize("XX_LOANS_HH")
NGDP_KEY = localize("XX_NGDP")

# Колко тримесечия се сумират, за да стане потокът годишен.
GDP_SUM_QUARTERS = 4


def _to_quarterly_periods(s: Optional[pd.Series]) -> Optional[pd.Series]:
    """Времева серия → серия по тримесечен ПЕРИОД (индекс `PeriodIndex[Q]`).

    Изравняването по период е това, което позволява на двете датови конвенции
    (край срещу начало на тримесечие) да се срещнат честно. Дубликат в един
    период е дефект на входа, не нещо за мълчаливо усредняване — тогава
    серията не се ражда.
    """
    if s is None or len(s) == 0:
        return None
    if not isinstance(s.index, pd.DatetimeIndex):
        return None
    clean = s.dropna().sort_index()
    if clean.empty:
        return None
    out = pd.Series(clean.values, index=clean.index.to_period("Q"), dtype="float64")
    if out.index.has_duplicates:
        return None
    return out


def credit_to_gdp(
    credit_stock: Optional[pd.Series],
    ngdp: Optional[pd.Series],
    *,
    quarters: int = GDP_SUM_QUARTERS,
) -> Optional[pd.Series]:
    """Кредитен СТОК ÷ 4-тримесечна СУМА на номиналния БВП × 100.

    Връща тримесечна серия в проценти (индексът е ден 1 на ПЪРВИЯ месец на
    тримесечието — Eurostat конвенцията) или None, ако рецептата не е пълна.
    """
    stock_q = _to_quarterly_periods(credit_stock)
    gdp_q = _to_quarterly_periods(ngdp)
    if stock_q is None or gdp_q is None:
        return None

    # Сумата иска ПЪЛНИ 4 тримесечия — `min_periods` по подразбиране е
    # прозорецът, така че непълното начало пада само.
    gdp_sum = gdp_q.rolling(quarters).sum()
    gdp_sum = gdp_sum[gdp_sum > 0].dropna()
    if gdp_sum.empty:
        return None

    common = stock_q.index.intersection(gdp_sum.index)
    if len(common) == 0:
        return None

    ratio = (stock_q.loc[common] / gdp_sum.loc[common] * 100.0).sort_index()
    ratio.index = ratio.index.to_timestamp(how="start")
    ratio.name = CREDIT_GDP_HH
    return ratio


# ПРОЛЕТР4 (БГ-2): спредът към Бунда в базисни точки, само за месеци с двете страни.
SPREAD_KEY = localize("XX_BUND_SPREAD")
BG_LT_KEY = localize("XX_LT_RATE")   # името е от България: собствената 10г на страната
DE_LT_KEY = "DE_LT_RATE"

# ПРОЛЕТР4С2 (07.12.2026, реш. Б2-4 и ГЕ-1): фискалните и кредитният спред.
BALANCE_KEY = localize("XX_GOV_BALANCE")
INTEREST_KEY = localize("XX_GOV_INTEREST")
PRIMARY_KEY = localize("XX_GOV_PRIMARY")
INTEREST_MEUR_KEY = localize("XX_GOV_INTEREST_MEUR")
DEBT_MEUR_KEY = localize("XX_GOV_DEBT_MEUR")
if COUNTRY == "UK":
    # ПРОЛЕТР4С2: съставките на Великобритания са в £ млн; ключът не лъже за валутата.
    INTEREST_MEUR_KEY, DEBT_MEUR_KEY = "UK_GOV_INTEREST_MGBP", "UK_GOV_DEBT_MGBP"
AVG_RATE_KEY = localize("XX_GOV_AVG_RATE")
LENDING_KEY = localize("XX_LENDING_RATE")
CREDIT_SPREAD_KEY = localize("XX_CREDIT_SPREAD")
# Котвата на кредитния спред: Бундът за еврозоната; за Великобритания собственият
# гилт (ипотеките на домакинствата срещу държавата, не срещу Германия).
CREDIT_ANCHOR_KEY = localize("XX_LT_RATE") if COUNTRY == "UK" else "DE_LT_RATE"

# ПРОЛЕТР4С2 (Великобритания): съставките в £ млн и изведените от тях проценти.
UK_FLOW_RATIOS = (
    ("UK_TRADE_GS", "UK_TRADE_MGBP"),
    ("UK_GOV_BALANCE", "UK_GOV_BALANCE_MGBP"),
    ("UK_GOV_INTEREST", "UK_GOV_INTEREST_MGBP"),
)
UK_DEBT_KEY, UK_DEBT_MGBP_KEY = "UK_GOV_DEBT", "UK_GOV_DEBT_MGBP"
UK_LOANS_PARTS = ("UK_LOANS_SECURED", "UK_CONSUMER_CREDIT")


def bund_spread(bg: Optional[pd.Series], de: Optional[pd.Series]) -> Optional[pd.Series]:
    """(BG 10г − DE 10г) × 100. Ражда се само месец с двете доходности; иначе None."""
    if bg is None or de is None:
        return None
    both = pd.concat([bg.dropna().rename("bg"), de.dropna().rename("de")], axis=1, sort=True).dropna()
    if both.empty:
        return None
    return ((both["bg"] - both["de"]) * 100.0).round(1)


def quarter_end_stock(s: Optional[pd.Series]) -> Optional[pd.Series]:
    """Месечен сток → стокът в края на всяко ЗАВЪРШЕНО тримесечие (март, юни, ...).

    В България сплайсът на БНБ подаваше готови тримесечия; тук ЕЦБ BSI е
    месечен и без това `credit_to_gdp` вижда три точки в едно тримесечие и
    отказва серията. Незавършеното последно тримесечие не влиза.
    """
    if s is None or len(s) == 0 or not isinstance(s.index, pd.DatetimeIndex):
        return s
    clean = s.dropna().sort_index()
    return clean[clean.index.month % 3 == 0]


def primary_balance(balance: Optional[pd.Series], interest: Optional[pd.Series]) -> Optional[pd.Series]:
    """Салдо + лихви, тримесечно в % от БВП, само за тримесечия с двете съставки.

    И двете съставки са суровите тримесечия на `gov_10q_ggnfa` (NSA, % от БВП);
    плъзгащата се прави от каталожната трансформация (`roll4q_mean`), както за
    салдото. Сборът на тримесечията и после средното е същото като средното на
    двете поотделно и после сборът.
    """
    b, i = _to_quarterly_periods(balance), _to_quarterly_periods(interest)
    if b is None or i is None:
        return None
    common = b.index.intersection(i.index)
    if len(common) == 0:
        return None
    out = (b.loc[common] + i.loc[common]).sort_index()
    out.index = out.index.to_timestamp(how="start")
    return out


def avg_interest_rate(interest_meur: Optional[pd.Series], debt_meur: Optional[pd.Series],
                      *, quarters: int = GDP_SUM_QUARTERS) -> Optional[pd.Series]:
    """Σ4Q лихви ÷ дълга `quarters` тримесечия по-рано × 100 (%).

    Сумата иска пълни 4 тримесечия; дългът е стокът в края на тримесечието
    година по-рано, затова числото казва колко струва дългът, с който
    държавата е влязла в годината.
    """
    i, d = _to_quarterly_periods(interest_meur), _to_quarterly_periods(debt_meur)
    if i is None or d is None:
        return None
    flow = i.rolling(quarters).sum().dropna()
    debt_lag = d.copy()
    debt_lag.index = debt_lag.index + quarters   # стокът от t−4 застава на датата t
    debt_lag = debt_lag[debt_lag > 0]
    common = flow.index.intersection(debt_lag.index)
    if len(common) == 0:
        return None
    out = (flow.loc[common] / debt_lag.loc[common] * 100.0).sort_index()
    out.index = out.index.to_timestamp(how="start")
    return out


def flow_to_gdp(flow: Optional[pd.Series], ngdp: Optional[pd.Series]) -> Optional[pd.Series]:
    """Тримесечен поток ÷ номиналния БВП на СЪЩОТО тримесечие × 100 (%).

    Така Евростат дава `gov_10q_ggnfa` в PC_GDP; 4-тримесечната плъзгаща идва от
    каталожната трансформация (`roll4q_mean`), както за еврозоната.
    """
    f, g = _to_quarterly_periods(flow), _to_quarterly_periods(ngdp)
    if f is None or g is None:
        return None
    g = g[g > 0]
    common = f.index.intersection(g.index)
    if len(common) == 0:
        return None
    out = (f.loc[common] / g.loc[common] * 100.0).sort_index()
    out.index = out.index.to_timestamp(how="start")
    return out


def stock_sum(*parts: Optional[pd.Series]) -> Optional[pd.Series]:
    """Сбор на салда, само за месеци с всички съставки."""
    if any(p is None or len(p) == 0 for p in parts):
        return None
    both = pd.concat([p.dropna() for p in parts], axis=1, sort=True).dropna()
    if both.empty:
        return None
    return both.sum(axis=1)


def derive_uk_inputs(snapshot: dict[str, pd.Series]) -> dict[str, pd.Series]:
    """Великобритания: процентите от £ млн преди общата верига (първичен, средна лихва и т.н.)."""
    ngdp = snapshot.get(NGDP_KEY)
    for key, part in UK_FLOW_RATIOS:
        _put(snapshot, key, flow_to_gdp(snapshot.get(part), ngdp), (part, NGDP_KEY))
    debt = credit_to_gdp(snapshot.get(UK_DEBT_MGBP_KEY), ngdp)
    if debt is not None:
        debt.name = UK_DEBT_KEY
    _put(snapshot, UK_DEBT_KEY, debt, (UK_DEBT_MGBP_KEY, NGDP_KEY))
    _put(snapshot, CREDIT_STOCK_KEY, stock_sum(*(snapshot.get(k) for k in UK_LOANS_PARTS)), UK_LOANS_PARTS)
    return snapshot


def _put(snapshot: dict, key: str, series: Optional[pd.Series], parts: tuple[str, ...]) -> None:
    if series is None or series.empty:
        logger.warning("%s: липсва съставка (%s) — изведената серия не се ражда.",
                       key, " или ".join(parts))
        snapshot.pop(key, None)
    else:
        snapshot[key] = series


def derive_series(snapshot: dict[str, pd.Series]) -> dict[str, pd.Series]:
    """Дописва изведените серии в снапшота (в eu5 няма сплайс на БНБ: ЕЦБ BSI е пълен).

    Мутира и връща същия речник (прецедентът е `splice_loans`), за да получат
    всички консуматори — `--status`, лицето, context експортът — едно и също
    число от едно място.
    """
    if COUNTRY == "UK":
        derive_uk_inputs(snapshot)
    _put(snapshot, PRIMARY_KEY,
         primary_balance(snapshot.get(BALANCE_KEY), snapshot.get(INTEREST_KEY)),
         (BALANCE_KEY, INTEREST_KEY))
    _put(snapshot, AVG_RATE_KEY,
         avg_interest_rate(snapshot.get(INTEREST_MEUR_KEY), snapshot.get(DEBT_MEUR_KEY)),
         (INTEREST_MEUR_KEY, DEBT_MEUR_KEY))
    # Кредитният спред: същата сметка като спреда към Бунда, с лихвата по новите
    # кредити за фирми на мястото на държавната доходност.
    _put(snapshot, CREDIT_SPREAD_KEY,
         bund_spread(snapshot.get(LENDING_KEY), snapshot.get(CREDIT_ANCHOR_KEY)),
         (LENDING_KEY, CREDIT_ANCHOR_KEY))

    if BG_LT_KEY == DE_LT_KEY:
        # Германия: спред към самата себе си няма (ГЕ-1), редът не е в каталога.
        spread = None
        snapshot.pop(SPREAD_KEY, None)
    else:
        spread = bund_spread(snapshot.get(BG_LT_KEY), snapshot.get(DE_LT_KEY))
    if spread is None and BG_LT_KEY != DE_LT_KEY:
        logger.warning("%s: липсва съставка (%s или %s) — изведената серия не се ражда.",
                       SPREAD_KEY, BG_LT_KEY, DE_LT_KEY)
        snapshot.pop(SPREAD_KEY, None)
    elif spread is not None:
        snapshot[SPREAD_KEY] = spread

    ratio = credit_to_gdp(quarter_end_stock(snapshot.get(CREDIT_STOCK_KEY)),
                          snapshot.get(NGDP_KEY))
    if ratio is None or ratio.empty:
        logger.warning(
            "%s: липсва съставка (%s или %s) — изведената серия не се ражда.",
            CREDIT_GDP_HH, CREDIT_STOCK_KEY, NGDP_KEY,
        )
        snapshot.pop(CREDIT_GDP_HH, None)
        return snapshot

    snapshot[CREDIT_GDP_HH] = ratio
    logger.info(
        "%s: %d тримесечия %s → %s (%s ÷ %d-тримесечна сума на %s)",
        CREDIT_GDP_HH, len(ratio), ratio.index[0].date(), ratio.index[-1].date(),
        CREDIT_STOCK_KEY, GDP_SUM_QUARTERS, NGDP_KEY,
    )
    return snapshot
