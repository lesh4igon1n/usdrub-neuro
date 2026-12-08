"""Компактные рисунки для статьи (по результатам results/keras_results.json и обученным сетям).

Запуск (после train_keras.py): python src/article_figures.py
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "article" / "fig"
FIG.mkdir(parents=True, exist_ok=True)
R = json.load(open(ROOT / "results" / "keras_results.json"))
plt.rcParams.update({"font.family": "Times New Roman", "font.size": 11})

SHORT = {"X1": "X1 – нефть Brent", "X2": "X2 – ключевая ставка ЦБ",
         "X3": "X3 – индекс IMOEX", "X4": "X4 – индекс доллара",
         "X5": "X5 – ставка ФРС", "X6": "X6 – санкционный режим",
         "X7": "X7 – день недели", "X8": "X8 – день месяца",
         "X9": "X9 – число Вольфа", "X10": "X10 – индекс Kp"}
AXIS = {"X1": "Нефть Brent, $/барр.", "X2": "Ключевая ставка ЦБ РФ, %",
        "X5": "Ставка ФРС, %", "X9": "Число Вольфа"}
COLORS = ["#1f5aa6", "#d0702a", "#2e8b57"]


def importance():
    imp = R["importance_pct"]
    keys = sorted(imp, key=imp.get)
    fig, ax = plt.subplots(figsize=(6.3, 2.9))
    ax.barh([SHORT[k] for k in keys], [imp[k] for k in keys], color="#1f5aa6")
    for i, k in enumerate(keys):
        ax.text(imp[k] + 0.4, i, f"{imp[k]:.1f}%", va="center", fontsize=9)
    ax.set_xlabel("Значимость, %")
    ax.set_xlim(0, max(imp.values()) * 1.15)
    fig.tight_layout()
    fig.savefig(FIG / "fig2_importance.png", dpi=300)
    plt.close(fig)


def freezing():
    fr = R["freezing"]
    fig, axes = plt.subplots(2, 2, figsize=(6.5, 4.6))
    for ax, c in zip(axes.flat, ["X5", "X2", "X1", "X9"]):
        g = fr[c]["grid"]
        for col, (name, p) in zip(COLORS, [(k, v) for k, v in fr[c].items() if k != "grid"]):
            ax.plot(g, p, color=col, lw=1.6, label=name)
        ax.set_xlabel(AXIS[c], fontsize=10)
        ax.set_ylabel("Прогноз, руб.", fontsize=10)
        ax.set_ylim(50, 100)
        ax.grid(alpha=0.3)
    for ax, letter in zip(axes.flat, "абвг"):
        ax.set_title(f"{letter})", loc="left", fontsize=10)
    h, l = axes.flat[0].get_legend_handles_labels()
    fig.legend(h, [f"опорный день {x}" for x in l], loc="lower center", ncol=3, fontsize=9,
               frameon=False)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(FIG / "fig3_freezing.png", dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    importance()
    freezing()
    # Рисунки 1 и 4 берутся из figures/ (keras_test.png, keras_chrono.png),
    # их перерисовываем с крупным шрифтом через train_keras при необходимости.
