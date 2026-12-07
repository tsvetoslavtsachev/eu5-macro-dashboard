"""
catalog/uk_series.py
====================
ПРОЛЕТР4С2 (Великобритания, 07.12.2026): каталогът на петата страна.

Евростат и ЕЦБ не носят Обединеното кралство след 2020 г., затова каталогът
не е от шаблона, а свой, със същите лещи, peer-групи и посоки. Ключовете носят
суфиксите на шаблона там, където понятието е същото (`UK_HICP` е CPI на ONS,
международно сравнимият индекс), за да ги виждат посоките, изведените серии и
температурата без втори код. Каналите и кодовете са проверени на живо
07.12.2026 (отчетът ПРОЛЕТР4С2, частта за Великобритания).

Съставът на оценката (22 серии; България и еврозоната имат 25):
- растеж 6: БВП, промишленост, потребление, търговия на дребно, бизнес и
  потребителско доверие (ОИСР). Няма анкета на услугите (PMI е лицензиран).
- инфлация 2: CPI и базисна. Няма цени на производител (ONS PPI спира 2025-01).
- труд 3, външен 2, бюджет 2: както еврозоната, по маастрихтската мярка за
  държавата (ONS EDP: салдо MDUK, лихви JNUS, дълг BKPX).
- кредит 5: 10г гилт, лихвата по ипотеките (2г фиксирана, 75% LTV; цената на
  кредита за фирми няма свободен канал), кредит за фирми и за домакинства,
  спред към Бунда.
- имоти 2: цените (Land Registry) и одобрените ипотеки (тръбата). Строителната
  продукция няма намерен канал.
"""
from __future__ import annotations

from typing import Any

ONS_PSF = "/economy/governmentpublicsectorandtaxes/publicsectorfinance/timeseries"
ONS_GDP = "/economy/grossdomesticproductgdp/timeseries"


def _row(source: str, sid: str, name_bg: str, name_en: str, *, lens: str | None, pg: str,
         transform: str, rate: bool, sched: str, hint: str, tags: list[str] | None = None,
         start: str = "2000-01-01", revision: bool = False) -> dict[str, Any]:
    row: dict[str, Any] = {
        "source": source, "id": sid, "region": "UK", "name_bg": name_bg, "name_en": name_en,
        "lens": [lens] if lens else [], "peer_group": pg if lens else "context",
        "tags": tags or ([] if lens else ["context"]), "transform": transform, "is_rate": rate,
        "historical_start": start, "release_schedule": sched, "typical_release": "mid_month",
        "revision_prone": revision, "narrative_hint": hint,
    }
    if not lens:
        row["context_only"] = True
    return row


UK_CATALOG: dict[str, dict[str, Any]] = {
    # ── РАСТЕЖ ────────────────────────────────────────────────────────────────
    "UK_GDP_YOY": _row("ons", f"{ONS_GDP}/ihyr/pn2@q", "БВП, реален (г/г)", "GDP, CVM, q-on-q4 growth",
                       lens="growth", pg="gdp", transform="level", rate=True, sched="quarterly",
                       hint="Реалният растеж спрямо същото тримесечие година по-рано (ONS IHYR).", revision=True),
    "UK_INDPRO": _row("ons", "/economy/economicoutputandproductivity/output/timeseries/k222/diop@m",
                      "Промишлено производство (г/г)", "Index of Production",
                      lens="growth", pg="production", transform="yoy_pct", rate=False, sched="monthly",
                      hint="Индексът на производството на ONS (K222)."),
    "UK_CONS": _row("ons", "/economy/nationalaccounts/satelliteaccounts/timeseries/abjr/pn2@q",
                    "Потребление на домакинствата (г/г)", "Household final consumption, CVM",
                    lens="growth", pg="consumption", transform="yoy_pct", rate=False, sched="quarterly",
                    hint="Реалното потребление на домакинствата (ONS ABJR).", revision=True),
    "UK_RETAIL": _row("ons", "/businessindustryandtrade/retailindustry/timeseries/j5ek/drsi@m",
                      "Продажби на дребно, обем (г/г)", "Retail sales volume",
                      lens="growth", pg="consumption", transform="yoy_pct", rate=False, sched="monthly",
                      hint="Обемът на продажбите на дребно (ONS J5EK)."),
    "UK_BUS_CONF": _row("oecd", "GBR.M.BCICP......", "Бизнес доверие (ОИСР, индекс)",
                        "Business confidence indicator (OECD)",
                        lens="growth", pg="sentiment", transform="level", rate=False, sched="monthly",
                        hint="Индикаторът на ОИСР за бизнес доверието (100 = дългосрочната средна). "
                             "На мястото на ESI на ЕК."),
    "UK_CONS_CONF": _row("oecd", "GBR.M.CCICP......", "Потребителско доверие (ОИСР, индекс)",
                         "Consumer confidence indicator (OECD)",
                         lens="growth", pg="sentiment", transform="level", rate=False, sched="monthly",
                         hint="Индикаторът на ОИСР за потребителското доверие (100 = дългосрочната средна)."),
    # ── ИНФЛАЦИЯ ──────────────────────────────────────────────────────────────
    "UK_HICP": _row("ons", "/economy/inflationandpriceindices/timeseries/d7g7/mm23@m",
                    "Инфлация, CPI (г/г)", "CPI annual rate, all items",
                    lens="inflation", pg="headline_inflation", transform="level", rate=True, sched="monthly",
                    hint="CPI на ONS, международно сравнимият индекс (HICP за Обединеното кралство)."),
    "UK_HICP_CORE": _row("ons", "/economy/inflationandpriceindices/timeseries/dko8/mm23@m",
                         "Базисна инфлация, CPI без енергия, храни, алкохол и тютюн (г/г)",
                         "CPI annual rate excl. energy, food, alcohol & tobacco",
                         lens="inflation", pg="core_inflation", transform="level", rate=True, sched="monthly",
                         hint="Базисният CPI на ONS (DKO8)."),
    # ── ТРУД ──────────────────────────────────────────────────────────────────
    "UK_UNRATE": _row("ons", "/employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgsx/lms@m",
                      "Безработица (%)", "Unemployment rate 16+",
                      lens="labor", pg="unemployment", transform="level", rate=True, sched="monthly",
                      hint="Безработицата по LFS (ONS MGSX), плъзгаща 3 месеца."),
    "UK_WAGES": _row("ons", "/employmentandlabourmarket/peopleinwork/earningsandworkinghours/timeseries/kai9/lms@m",
                     "Заплати, редовно възнаграждение (г/г, 3 месеца)", "AWE regular pay, 3m avg y/y",
                     lens="labor", pg="wages", transform="level", rate=True, sched="monthly",
                     hint="Средното седмично редовно възнаграждение, растеж (ONS KAI9)."),
    "UK_EMPLOYMENT": _row("ons", "/employmentandlabourmarket/peopleinwork/employmentandemployeetypes/timeseries/mgrz/lms@m",
                          "Заети, 16+ (г/г)", "Employment level 16+",
                          lens="labor", pg="employment", transform="yoy_pct", rate=False, sched="monthly",
                          hint="Броят на заетите по LFS (ONS MGRZ)."),
    # ── ВЪНШЕН ────────────────────────────────────────────────────────────────
    "UK_CA_GDP": _row("ons", "/economy/nationalaccounts/balanceofpayments/timeseries/aa6h/ukea@q",
                      "Текуща сметка (% от БВП, 4-тримесечна плъзгаща)", "Current account, % of GDP",
                      lens="external", pg="external_balance", transform="roll4q_mean", rate=True, sched="quarterly",
                      hint="Платежният баланс на ONS (AA6H).", revision=True),
    "UK_TRADE_GS": _row("derived", "UK_TRADE_MGBP ÷ UK_NGDP × 100",
                        "Търговско салдо, стоки и услуги (% от БВП, 4-тримесечна плъзгаща)",
                        "Trade balance goods & services, % of GDP",
                        lens="external", pg="external_balance", transform="roll4q_mean", rate=True, sched="quarterly",
                        hint="Салдото на търговията (ONS IKBJ) към номиналния БВП (YBHA).", tags=["derived"]),
    # ── КРЕДИТ ────────────────────────────────────────────────────────────────
    "UK_LT_RATE": _row("boe", "IUDMNZC@daily", "Гилт 10г, доходност (%)", "10Y nominal zero-coupon gilt yield",
                       lens="credit", pg="yields", transform="level", rate=True, sched="monthly",
                       hint="10-годишната номинална доходност по кривата на BoE, последният ден на месеца."),
    "UK_LENDING_RATE": _row("boe", "IUMBV34@monthly", "Лихва по ипотеките, 2г фиксирана, 75% LTV (%)",
                            "2Y fixed mortgage rate, 75% LTV (quoted)",
                            lens="credit", pg="lending_cost", transform="level", rate=True, sched="monthly",
                            hint="Цената на новия кредит за домакинствата (BoE IUMBV34). Цената на кредита "
                                 "за фирми няма свободен канал."),
    "UK_LOANS_NFC": _row("boe", "LPMBC57@monthly", "Кредит за фирми (г/г)", "MFI lending to PNFCs, outstanding",
                         lens="credit", pg="lending", transform="yoy_pct", rate=False, sched="monthly",
                         hint="Салдото на кредита за нефинансовите фирми (BoE LPMBC57)."),
    "UK_LOANS_HH": _row("derived", "UK_LOANS_SECURED + UK_CONSUMER_CREDIT", "Кредит за домакинства (г/г)",
                        "Lending to individuals (secured + consumer credit)",
                        lens="credit", pg="lending", transform="yoy_pct", rate=False, sched="monthly",
                        hint="Ипотеките и потребителският кредит заедно (BoE LPMVTXK + LPMBI2O).", tags=["derived"]),
    "UK_BUND_SPREAD": _row("derived", "(UK_LT_RATE − DE_LT_RATE) × 100", "Спред на гилта към Бунда, 10г (б.т.)",
                           "10Y gilt spread to Bund (bp)",
                           lens="credit", pg="spreads", transform="level", rate=True, sched="monthly",
                           hint="Колко повече плаща Обединеното кралство от Германия. Гилтът е zero-coupon "
                                "в края на месеца, Бундът е средната за месеца на Евростат.",
                           tags=["sovereign", "derived"]),
    # ── ИМОТИ ─────────────────────────────────────────────────────────────────
    "UK_HPI": _row("landreg", "United Kingdom", "Цени на жилищата (г/г)", "UK HPI average price",
                   lens="property", pg="prices", transform="yoy_pct", rate=False, sched="monthly",
                   hint="Средната цена по UK HPI на Land Registry."),
    "UK_MORTGAGE_APPROVALS": _row("boe", "LPMVTVX@monthly", "Одобрени ипотеки за покупка (г/г)",
                                  "Mortgage approvals for house purchase",
                                  lens="property", pg="pipeline", transform="yoy_pct", rate=False, sched="monthly",
                                  hint="Тръбата на жилищния пазар (BoE LPMVTVX). На мястото на разрешителните."),
    # ── БЮДЖЕТ (маастрихтската мярка за държавата, ONS EDP) ───────────────────
    "UK_GOV_BALANCE": _row("derived", "UK_GOV_BALANCE_MGBP ÷ UK_NGDP × 100",
                           "Бюджетно салдо (% от БВП, 4-тримесечна плъзгаща)", "GG net lending, % of GDP",
                           lens="fiscal", pg="fiscal_balance", transform="roll4q_mean", rate=True, sched="quarterly",
                           hint="Салдото на държавата по Маастрихт (ONS MDUK) към БВП.", tags=["derived"]),
    "UK_GOV_DEBT": _row("derived", "UK_GOV_DEBT_MGBP ÷ Σ4Q UK_NGDP × 100", "Държавен дълг (% от БВП)",
                        "GG gross consolidated debt (Maastricht), % of GDP",
                        lens="fiscal", pg="debt", transform="level", rate=True, sched="quarterly",
                        hint="Брутният дълг по Маастрихт (ONS BKPX) към 4-тримесечния БВП.", tags=["derived"]),

    # ── КОНТЕКСТ: съставки и наблюдения извън оценката ────────────────────────
    "UK_NGDP": _row("ons", f"{ONS_GDP}/ybha/pn2@q", "Номинален БВП (£ млн, г/г плъзгаща)", "Nominal GDP, £m SA",
                    lens=None, pg="", transform="yoy_roll4", rate=False, sched="quarterly",
                    hint="Знаменателят на съотношенията (ONS YBHA).", revision=True),
    "UK_TRADE_MGBP": _row("ons", "/economy/nationalaccounts/balanceofpayments/timeseries/ikbj/pn2@q",
                          "Търговско салдо, стоки и услуги (£ млн)", "Total trade balance, £m",
                          lens=None, pg="", transform="level", rate=False, sched="quarterly", hint="Съставка."),
    "UK_LOANS_SECURED": _row("boe", "LPMVTXK@monthly", "Ипотечен кредит, салдо (£ млн)",
                             "Secured lending to individuals, outstanding",
                             lens=None, pg="", transform="level", rate=False, sched="monthly", hint="Съставка."),
    "UK_CONSUMER_CREDIT": _row("boe", "LPMBI2O@monthly", "Потребителски кредит, салдо (£ млн)",
                               "Consumer credit to individuals, outstanding",
                               lens=None, pg="", transform="level", rate=False, sched="monthly", hint="Съставка."),
    "UK_CREDIT_GDP_HH": _row("derived", "UK_LOANS_HH ÷ Σ4Q UK_NGDP × 100", "Кредит за домакинства към БВП (%)",
                             "Household credit to GDP", lens=None, pg="", transform="level", rate=True,
                             sched="quarterly", hint="Задлъжнялостта на домакинствата."),
    "UK_GOV_BALANCE_MGBP": _row("ons", "/economy/governmentpublicsectorandtaxes/publicspending/timeseries/mduk/edp@q",
                                "Салдо на държавата (£ млн)", "GG net lending/borrowing, £m",
                                lens=None, pg="", transform="level", rate=False, sched="quarterly", hint="Съставка."),
    "UK_GOV_INTEREST_MGBP": _row("ons", f"{ONS_PSF}/jnus/edp@q", "Лихви, платени от държавата (£ млн)",
                                 "GG interest paid, £m", lens=None, pg="", transform="level", rate=False,
                                 sched="quarterly", hint="Съставка."),
    "UK_GOV_DEBT_MGBP": _row("ons", f"{ONS_PSF}/bkpx/pusf@q", "Брутен дълг на държавата (£ млн)",
                             "GG gross consolidated debt, £m", lens=None, pg="", transform="level", rate=False,
                             sched="quarterly", hint="Съставка."),
    "UK_GOV_INTEREST": _row("derived", "UK_GOV_INTEREST_MGBP ÷ UK_NGDP × 100",
                            "Лихвени разходи (% от БВП, 4-тримесечна плъзгаща)", "GG interest paid, % of GDP",
                            lens=None, pg="", transform="roll4q_mean", rate=True, sched="quarterly",
                            hint="Колко струва дългът на година, като дял от икономиката."),
    "UK_GOV_PRIMARY": _row("derived", "UK_GOV_BALANCE + UK_GOV_INTEREST",
                           "Първичен баланс (% от БВП, 4-тримесечна плъзгаща)", "GG primary balance, % of GDP",
                           lens=None, pg="", transform="roll4q_mean", rate=True, sched="quarterly",
                           hint="Салдото без лихвите."),
    "UK_GOV_AVG_RATE": _row("derived", "Σ4Q UK_GOV_INTEREST_MGBP ÷ UK_GOV_DEBT_MGBP(t−4) × 100",
                            "Средна лихва по дълга (%)", "Average interest rate on GG debt",
                            lens=None, pg="", transform="level", rate=True, sched="quarterly",
                            hint="Лихвите за годината към дълга, с който държавата е влязла в нея."),
    "UK_PSND": _row("ons", f"{ONS_PSF}/hf6x/pusf@m", "Нетен дълг на публичния сектор (% от БВП)",
                    "PSND ex banks, % of GDP", lens=None, pg="", transform="level", rate=True, sched="monthly",
                    hint="Британската заглавна мярка за дълга (ONS HF6X); оценката ползва маастрихтската."),
    "UK_CREDIT_SPREAD": _row("derived", "(UK_LENDING_RATE − UK_LT_RATE) × 100",
                             "Спред на ипотеките към гилта (б.т.)", "Mortgage rate spread to gilt (bp)",
                             lens=None, pg="", transform="level", rate=True, sched="monthly",
                             hint="Колко над държавата плащат домакинствата за нов кредит."),
    "UK_INFL_EXPECT": _row("boe", "IUDMIZC@daily", "Пазарни инфлационни очаквания, 10г (%)",
                           "10Y implied inflation, zero coupon", lens=None, pg="", transform="level", rate=True,
                           sched="monthly", hint="Номиналната минус реалната 10г (RPI основа), BoE IUDMIZC."),
    "UK_RENTS": _row("ons", "/economy/inflationandpriceindices/timeseries/d7gq/mm23@m", "Наеми, CPI (г/г)",
                     "CPI actual rents for housing", lens=None, pg="", transform="level", rate=True,
                     sched="monthly", hint="Наемите в CPI (ONS D7GQ)."),
    "UK_BANK_RATE": _row("boe", "IUDBEDR@daily", "Основна лихва на BoE (%)", "Bank Rate",
                         lens=None, pg="", transform="level", rate=True, sched="monthly",
                         hint="Паричната политика. Контекст: двигателят на България няма леща за нея."),
    "UK_SONIA": _row("boe", "IUDSOIA@daily", "SONIA, овърнайт (%)", "SONIA", lens=None, pg="",
                     transform="level", rate=True, sched="monthly", hint="Късата лихва на пазара."),
    "UK_GBP_ERI": _row("boe", "XUDLBK67@daily", "Ефективен курс на паунда (индекс, 01.2005 = 100)",
                       "Sterling effective exchange rate index", lens=None, pg="", transform="level", rate=False,
                       sched="monthly", hint="Паундът срещу кошница от търговски партньори."),
    "DE_LT_RATE": {
        "source": "eurostat", "id": "irt_lt_mcby_m?geo=DE", "region": "EU",
        "name_bg": "Дългосрочен лихвен процент, Германия (10г)", "name_en": "Long-term Interest Rate, Germany (10Y)",
        "lens": [], "context_only": True, "peer_group": "context", "tags": ["context", "sovereign"],
        "transform": "level", "is_rate": True, "historical_start": "2003-01-01", "release_schedule": "monthly",
        "typical_release": "mid_month", "revision_prone": False,
        "narrative_hint": "Котвата за спреда към Бунда. Контекст, не влиза в лещите.",
    },
}
