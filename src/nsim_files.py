"""Файлы для Нейросимулятора 5: выборки без заголовков и сценарии метода замораживания.

Результат: excel/Нейросимулятор/
Запуск (после build_dataset.py): python src/nsim_files.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

from build_dataset import ANCHOR_DATES, NAMES, X_COLS

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "excel" / "Нейросимулятор"
(OUT / "замораживание").mkdir(parents=True, exist_ok=True)

df = pd.read_csv(ROOT / "data/processed/dataset.csv", parse_dates=["date"], index_col="date")
cols = X_COLS + ["D1"]


def save(d, path, header):
    d.round(4).to_excel(path, index=False, header=header)


names = {"train": "1_обучающее", "val": "2_тестирующее_(валидация)", "test": "3_проверка_(тест)"}
for k, n in names.items():
    part = df[df["split"] == k][cols]
    save(part, OUT / f"{n}.xlsx", header=False)
    save(part, OUT / f"{n}_с_заголовками.xlsx", header=True)

# Опорные дни
anc = {}
for label, d in ANCHOR_DATES:
    i = df.sort_index().index.get_indexer([pd.Timestamp(d)], method="nearest")[0]
    row = df.sort_index().iloc[i]
    anc[df.sort_index().index[i].strftime("%d.%m.%Y")] = row[X_COLS].astype(float)

GRIDS = {
    "X1": np.arange(30, 121, 10),          # Brent
    "X2": np.arange(5, 22, 2),             # ключевая ставка
    "X3": np.arange(1600, 4001, 300),      # IMOEX
    "X4": np.arange(105, 131, 3),          # индекс доллара
    "X5": np.round(np.arange(0, 5.51, 0.5), 2),  # ставка ФРС
    "X6": np.array([0, 1]),
    "X7": np.arange(1, 6),
    "X8": np.arange(1, 32, 3),
    "X9": np.arange(0, 251, 25),
    "X10": np.arange(0, 9, 1),
}

rows_all = []
for c, grid in GRIDS.items():
    for day, a in anc.items():
        t = pd.DataFrame([a.values] * len(grid), columns=X_COLS)
        t[c] = grid
        t.insert(0, "Опорный день", day)
        t.insert(1, "Меняется", c)
        rows_all.append(t)
        # для загрузки во вкладку «Прогноз»: только X1..X10, без заголовков
        save(t[X_COLS], OUT / "замораживание" / f"{c}_{day}.xlsx", header=False)

pd.concat(rows_all).round(4).to_excel(OUT / "замораживание" / "все_сценарии_с_пояснениями.xlsx", index=False)
pd.DataFrame(anc).T.round(4).rename_axis("Опорный день").to_excel(OUT / "опорные_дни.xlsx")
pd.DataFrame({"Столбец": cols, "Описание": [NAMES[c] for c in cols]}).to_excel(
    OUT / "описание_столбцов.xlsx", index=False)
print("Готово:", OUT)
