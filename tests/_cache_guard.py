"""
tests/_cache_guard.py
=====================
ПРОЛЕТР4С2 (Италия): пазачът на комитнатия кеш.

Тестовете върху кеша (лещите, тензията, температурата, `macro_state`, `derived`)
искат `data/<страна>/*_cache.json`. Две положения са различни и до тук се
броеха еднакво (тихо прескачане):

- **кешът го няма** (чист клонинг преди първата събота): прескачане, честно;
- **кешът е там, но снапшотът е непълен** (нечетим файл, `_load_cache` гълта
  грешката; повреден или орязан кеш): това е грешка и тестът пада с имената
  на липсващите серии.

На 07.12.2026 42 теста се прескочиха три пъти, докато кешът „беше на диска“: адаптерът
създава празна `data/<страна>/` при всеки ход без кеш, а `cp -r` после сложи кеша в
`data/de/de/`. Прескачането тогава беше вярно; пазачът оставя тишината само за него,
а нечетимият или непълният кеш на мястото си вече е грешка.
"""
from __future__ import annotations

import pytest

from sources import build_adapters


def complete_or_skip(snapshot: dict, catalog: dict) -> None:
    missing = sorted(set(catalog) - set(snapshot))
    if not missing:
        return
    present = [a.cache_path for a in build_adapters().values() if a.cache_path.exists()]
    if not present:
        pytest.skip("кешът на страната го няма в data/ (чист клонинг преди първата събота)")
    pytest.fail(
        f"кешът е в data/ ({', '.join(p.name for p in present)}), но снапшотът е непълен "
        f"или нечетим; липсват {len(missing)}: {missing}"
    )
