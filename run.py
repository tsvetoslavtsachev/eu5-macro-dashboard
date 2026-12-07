"""
run.py
======
Входът на eu5-macro-dashboard (ПРОЛЕТР4С2, реш. Б2).

    python run.py --country DE --briefing --refresh   # една страна
    python run.py --all --briefing --refresh          # четирите, всяка в свой процес

Страната се слага в `EU5_COUNTRY` ПРЕДИ импортите на двигателя: каталогът,
посоките и пътищата се сглобяват при импорта (`config.COUNTRY`). Затова
`--all` пуска всяка страна в отделен процес, а не в цикъл в един.
"""
import argparse
import os
import subprocess
import sys
import logging
from datetime import date
from pathlib import Path

# Windows конзолата е cp1252 по подразбиране — без това print-овете гърмят.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

# Add to path
BASE_DIR = Path(__file__).parent
sys.path.insert(0, str(BASE_DIR))


def _country_from_argv(argv: list[str]) -> str | None:
    for i, a in enumerate(argv):
        if a == "--country" and i + 1 < len(argv):
            return argv[i + 1].upper()
        if a.startswith("--country="):
            return a.split("=", 1)[1].upper()
    return None


_cc = _country_from_argv(sys.argv[1:])
if _cc:
    os.environ["EU5_COUNTRY"] = _cc

from config import API_DIR, COUNTRIES, COUNTRY, COUNTRY_NAME_BG  # noqa: E402

from sources import build_adapters
from sources.derived import derive_series
from analysis.temperature import temperature
from analysis.tension import annihilation, ratio_str
from catalog.series import SERIES_CATALOG, series_by_source, validate_catalog
from core.primitives import apply_transform
from core.scorer import (
    compute_composite_score,
    compute_lens_reports,
    get_regime,
)

def _build_snapshot(adapters: dict, force: bool = False) -> dict:
    """
    Сглобява snapshot от всички серии.
    fetch_many сам решава кеш или мрежа по TTL (_is_stale) — затова минава
    през него ВИНАГИ, не само при липсваща серия.
    """
    snapshot = {}
    for source_name, adapter in adapters.items():
        specs = series_by_source(source_name)
        if not specs:
            continue

        results = adapter.fetch_many(specs, force=force)
        snapshot.update(results)

    return snapshot


def _score_everything(force: bool = False) -> tuple[dict, dict, float | None, dict]:
    """snapshot → лещови доклади → композит → режим. Единният път на всички команди."""
    adapters = build_adapters()
    snapshot = _build_snapshot(adapters, force=force)
    # Изведените серии се раждат СЛЕД сплайса — редът е задължителен: кредитът
    # домакинства/БВП стъпва на ДЪЛГИЯ (сплайснат, тримесечен) сток, иначе би
    # мерил само късия прозорец на ЕЦБ портала (мандат №54).
    snapshot = derive_series(snapshot)
    lens_reports = compute_lens_reports(SERIES_CATALOG, snapshot)
    module_scores = {lens: rep["score"] for lens, rep in lens_reports.items()}
    composite = compute_composite_score(module_scores)
    regime = get_regime(composite)
    return snapshot, lens_reports, composite, regime


def _fmt(score) -> str:
    return f"{score:.1f}" if score is not None else "—"


def cmd_status(args):
    """Показва статуса на данните."""
    print(f"📊 Catalog: {len(SERIES_CATALOG)} series")

    snapshot, lens_reports, composite, regime = _score_everything(force=args.refresh)

    print(f"\n📈 Извлечени: {len(snapshot)} / {len(SERIES_CATALOG)} серии")

    print("\n" + "="*40)
    print(f"🌍 ТЕКУЩ МАКРО РЕЖИМ: {regime['name']} (Score: {_fmt(composite)}/100)")
    print("="*40)
    print("Скала: 50 = близката 10-годишна норма (робастен z, tanh); "
          "инфлацията се мери като отклонение от 2%.")

    # Температурният слой (мандат №47) — колко бум-серии са над зоната си.
    temp = temperature(SERIES_CATALOG, snapshot)
    hot_str = " · ".join(
        f"{e['key']} {e['value']:.1f} > {e['hi']:.0f}" for e in temp["hot"]
    ) or "нито една над зоната си"
    print(f"🌡 Прегряване: {temp['n_hot']}/{temp['n_total']} ({hot_str})")

    # Тензионният слой (мандат №51) — колко от лещовата енергия се погасява.
    tension = annihilation(lens_reports)
    print(f"⚖ Погасяване (К1): {ratio_str(tension)} — {tension['sentence']}")

    for lens, rep in lens_reports.items():
        z = rep["health_z"]
        z_str = f"z={z:+.2f}" if z is not None else "няма данни"
        n = rep["n_series"]
        print(f"  • {lens.capitalize():<10}: {_fmt(rep['score']):>5}   ({z_str}, "
              f"{n} {'серия' if n == 1 else 'серии'})")

    print("\nПоследни данни по серии (след трансформацията от каталога):")
    for key, spec in SERIES_CATALOG.items():
        res = next(
            (s for rep in lens_reports.values() for s in rep["series"] if s["key"] == key),
            None,
        )
        if key in snapshot and not snapshot[key].empty:
            s = apply_transform(snapshot[key], spec["transform"]).dropna()
            if s.empty:
                print(f"  ✗ {key:<15} | {spec['name_bg']:<50} | ЛИПСВАТ ДАННИ")
                continue
            last_date = s.index[-1].strftime("%Y-%m-%d")
            last_val = s.iloc[-1]
            n_raw = len(snapshot[key].dropna())
            score_str = _fmt(res["score"]) if res else "—"
            print(f"  ✓ {key:<15} | {spec['name_bg']:<50} | {last_date}: {last_val:>8.2f} "
                  f"| score={score_str:>5} | n={n_raw}")
        else:
            print(f"  ✗ {key:<15} | {spec['name_bg']:<50} | ЛИПСВАТ ДАННИ")

    return 0


def cmd_briefing(args):
    """Файловете за другите уреди: журнал, история, macro_state и series_data.

    Страница няма (реш. Б2): лицата са досиетата. Редът на стъпките е този на
    България: история и журнал първо, после машинните файлове от СЪЩИЯ snapshot.
    """
    from export.macro_state import generate_macro_state
    from export.series_data import write_series_data
    from analysis.lens_history import append_journal, build_history, write_history

    snapshot, lens_reports, composite, regime = _score_everything(force=args.refresh)
    if not snapshot:
        print(f"❌ {COUNTRY}: snapshot-ът е празен, няма какво да се изнесе.")
        return 1
    history = build_history(SERIES_CATALOG, snapshot)
    write_history(history)
    temp = temperature(SERIES_CATALOG, snapshot)
    today = date.today()
    journal = append_journal(lens_reports, composite, today=today, temp=temp)
    generate_macro_state(
        str(API_DIR / "macro_state.json"),
        journal=journal,
        lens_reports=lens_reports,
        regime=regime,
        temp=temp,
        tension=annihilation(lens_reports),
        today=today,
    )
    data = write_series_data(
        str(API_DIR / "series_data.json"),
        snapshot=snapshot, lens_reports=lens_reports, today=today,
    )
    print(f"✓ {COUNTRY} ({COUNTRY_NAME_BG}): композит {_fmt(composite)}, режим {regime['name']}, "
          f"{data['series_count']} серии → {API_DIR / 'series_data.json'}")
    return 0


def _run_all(argv: list[str]) -> int:
    """Всяка страна в свой процес (виж докстринга на модула). Изход ≠ 0, ако падне някоя."""
    rest = [a for a in argv if a != "--all"]
    failed = []
    for cc in COUNTRIES:
        code = subprocess.call([sys.executable, str(BASE_DIR / "run.py"), "--country", cc, *rest])
        if code != 0:
            failed.append(cc)
    if failed:
        print(f"❌ Паднали страни: {', '.join(failed)}")
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description="eu5-macro-dashboard")
    parser.add_argument("--country", help=f"Страната: {', '.join(COUNTRIES)}")
    parser.add_argument("--all", action="store_true", help="Всички страни, всяка в свой процес")
    parser.add_argument("--status", action="store_true", help="Показва статуса на данните")
    parser.add_argument("--briefing", action="store_true",
                        help="Записва журнала, историята, macro_state.json и series_data.json")
    parser.add_argument("--refresh", action="store_true", help="Форсира обновяване на данните")
    args = parser.parse_args()

    if args.all:
        return _run_all(sys.argv[1:])

    catalog_errors = validate_catalog()
    if catalog_errors:
        print("❌ Каталогът не е валиден:")
        for err in catalog_errors:
            print(f"  • {err}")
        return 1

    if args.briefing:
        return cmd_briefing(args)
    return cmd_status(args)


if __name__ == "__main__":
    sys.exit(main())
