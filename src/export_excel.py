"""Сводный Excel-файл с данными и результатами: excel/Игонин_А_Е_Excel_USDRUB.xlsx

Запуск (после train_keras.py): python src/export_excel.py
"""
import json
from pathlib import Path

import pandas as pd
from openpyxl.chart import LineChart, BarChart, Reference
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from build_dataset import NAMES

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
OUT = ROOT / "excel" / "Игонин_А_Е_Excel_USDRUB.xlsx"
R = json.load(open(RES / "keras_results.json"))


def autosize(ws):
    for col in ws.columns:
        width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(10, width + 2), 60)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDE6F2")


with pd.ExcelWriter(OUT, engine="openpyxl") as xw:
    pd.DataFrame({"Обозначение": list(NAMES), "Описание": list(NAMES.values())}).to_excel(
        xw, sheet_name="Признаки", index=False)

    ds = pd.read_csv(ROOT / "data/processed/dataset.csv")
    ds.rename(columns={"date": "Дата", "split": "Множество"}).to_excel(xw, sheet_name="Данные", index=False)
    pd.read_csv(ROOT / "data/processed/describe.csv").rename(
        columns={"Unnamed: 0": "Признак"}).to_excel(xw, sheet_name="Статистика", index=False)

    arch = pd.read_csv(RES / "keras_architectures.csv")
    arch.to_excel(xw, sheet_name="Архитектуры Keras", index=False)
    NR = json.load(open(RES / "nsim_results.json"))
    pd.read_csv(RES / "nsim_architectures.csv").to_excel(xw, sheet_name="Нейросимулятор vs Keras", index=False)
    pd.read_csv(RES / "lag_experiment.csv").to_excel(xw, sheet_name="Прогноз по прошлому курсу", index=False)

    imp = pd.DataFrame({"Признак": list(R["importance_pct"]),
                        "Keras, %": list(R["importance_pct"].values())})
    imp["Нейросимулятор 5, %"] = imp["Признак"].map(NR["importance_pct"])
    imp["Описание"] = imp["Признак"].map(NAMES)
    imp.to_excel(xw, sheet_name="Значимость", index=False)
    pd.read_csv(RES / "keras_ablation.csv").to_excel(xw, sheet_name="Исключение признаков", index=False)

    for c, v in R["freezing"].items():
        df = pd.DataFrame(v).rename(columns={"grid": f"{c}: {NAMES[c]}"})
        df.to_excel(xw, sheet_name=f"Замораживание {c}", index=False)
    for c, v in NR["freezing"].items():
        df = pd.DataFrame(v).rename(columns={"grid": f"{c}: {NAMES[c]}"})
        df.to_excel(xw, sheet_name=f"Замор. Нсим {c}", index=False)

    wb = xw.book
    for ws in wb.worksheets:
        autosize(ws)

    # Графики Excel: значимость и замораживание
    ws = wb["Значимость"]
    ch = BarChart(type="bar", title="Значимость входных параметров, %")
    ch.add_data(Reference(ws, min_col=2, max_col=3, min_row=1, max_row=ws.max_row), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=1, min_row=2, max_row=ws.max_row))
    ch.height, ch.width = 8, 16
    ws.add_chart(ch, "E2")
    for c in list(R["freezing"]) + [f"Нсим {c}" for c in NR["freezing"]]:
        ws = wb[f"Замораживание {c}"] if not c.startswith("Нсим") else wb[f"Замор. {c}"]
        c = c.replace("Нсим ", "")
        ch = LineChart(title=f"Метод замораживания: {NAMES[c]}")
        ch.add_data(Reference(ws, min_col=2, max_col=ws.max_column, min_row=1, max_row=ws.max_row),
                    titles_from_data=True)
        ch.set_categories(Reference(ws, min_col=1, min_row=2, max_row=ws.max_row))
        ch.y_axis.title = "Прогноз курса, руб."
        ch.x_axis.title = c
        ch.height, ch.width = 8, 16
        ws.add_chart(ch, "F2")

print("Готово:", OUT)
