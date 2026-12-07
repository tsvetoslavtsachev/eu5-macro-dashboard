# AGENT.md: eu5-macro-dashboard

- Страната се избира с `EU5_COUNTRY` или `run.py --country XX` ПРЕДИ импортите;
  модулите четат `config.COUNTRY` при импорта. Не превключвай страна в един процес.
- Нов ред в каталога влиза в `_TEMPLATE` с `XX_` и `geo=XX`, никога с код на
  страна. Корекция по страна е в `S_ADJ_OVERRIDE`, отпадане в `DROP_FOR`.
- Контекстните редове нямат посока (`catalog/polarity.py`).
- Генерираните файлове (`data/`, `output/`) ги комитва CI; в клон се комитва по пътища.
- Решенията са в `C:\Projects\_orchestration\prolet\PROLETR4S2-OTCHET.md`.
