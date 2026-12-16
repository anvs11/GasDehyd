# GasDehyd — вариант 3
Учебно-инженерный симулятор абсорбционной осушки природного газа ДЭГ.

**Состояние P2:** расчётное ядро одного абсорбера, профиль тарелок, общий материальный баланс регенерации и приближённая тепловая оценка. Проектный решатель, параллельная топология, графический интерфейс и модуль графиков ещё не реализованы. Это не промышленный симулятор.

## Проверка на Windows (PowerShell из каталога проекта)
Python 3.10+ (рекомендуется 3.12 или 3.13).

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe demo.py
```

Проверка другого режима:

```powershell
.\.venv\Scripts\python.exe demo.py --gas 7 --circulation 12 --deg 97 --contact 35 --csv profile_7.csv
```

`demo.py --help` — параметры. CSV содержит профиль сверху вниз, единицы см. `docs/FORMULAS.md`. `examples/` — воспроизводимый контрольный расчёт. `stress_check.py` — сетка 432 режимов. Для демонстрации в браузере нужно дождаться этапа P4; текущая версия только расчётная. Исходные данные учебные, не официальные данные варианта.

Документы: `docs/PLANS.md`, `docs/FORMULAS.md`, `docs/SOURCES.md`, `docs/VALIDATION.md`.
