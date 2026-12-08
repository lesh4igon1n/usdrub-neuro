"""Обработка результатов Нейросимулятора 5 и сравнение с Keras.

Вход: nsim_results/ (выгрузки «Проверки» proverka_*.xlsx, prognoz_all.xlsx, скриншоты)
Выход: results/nsim_architectures.csv, results/nsim_results.json,
       article/fig/fig1_test.png, fig2_importance.png, fig3_freezing.png
Запуск (после train_keras.py): python src/nsim_results.py
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
NS = ROOT / "nsim_results"
RES = ROOT / "results"
FIG = ROOT / "article" / "fig"
FIG.mkdir(parents=True, exist_ok=True)
R = json.load(open(RES / "keras_results.json"))
X_COLS = [f"X{i}" for i in range(1, 11)]
plt.rcParams.update({"font.family": "Times New Roman", "font.size": 11})

# Архитектуры: (файл, подпись, алгоритм обучения в Нейросимуляторе, итераций,
#  средн. отн. погрешность обучения / тестирования (валидации) из таблицы под графиком, %)
ARCHS = [
    ("10-1-1", "10-1-1 sigmoid", "Упругого распространения", 1000, 10.36, 10.96),
    ("10-5-1", "10-5-1 sigmoid", "Упругого распространения", 3000, 4.30, 4.40),
    ("10-10-1", "10-10-1 sigmoid", "Упругого распространения", 3000, 2.78, 3.10),
    ("10-10-1_tanh", "10-10-1 tanh", "Упругого распространения", 3000, 2.66, 3.06),
    ("10-10-5-1", "10-10-5-1 sigmoid", "Левенберга–Марквардта", 200, 1.68, 1.97),
    ("10-20-10-1", "10-20-10-1 sigmoid", "Левенберга–Марквардта", 200, 1.12, 1.76),
]
BEST = "10-10-5-1"

# Значимость: окно «Значимость параметров» (выгрузка в Excel в программе падает),
# высоты столбцов измерены по скриншоту nsim_results/znachimost.jpg и нормированы к 100 %.
NSIM_IMP_RAW = {"X1": 0.088, "X2": 0.276, "X3": 0.095, "X4": 0.056, "X5": 0.142, "X6": 0.377,
                "X7": 0.0, "X8": 0.0, "X9": 0.0, "X10": 0.0}

SHORT = {"X1": "X1 – нефть Brent", "X2": "X2 – ключевая ставка ЦБ",
         "X3": "X3 – индекс IMOEX", "X4": "X4 – индекс доллара",
         "X5": "X5 – ставка ФРС", "X6": "X6 – санкционный режим",
         "X7": "X7 – день недели", "X8": "X8 – день месяца",
         "X9": "X9 – число Вольфа", "X10": "X10 – индекс Kp"}
AXIS = {"X1": "Нефть Brent, $/барр.", "X2": "Ключевая ставка ЦБ РФ, %",
        "X5": "Ставка ФРС, %", "X9": "Число Вольфа"}
COLORS = ["#1f5aa6", "#d0702a", "#2e8b57"]


def metrics(y, p):
    e = np.abs(p - y)
    return {"MAPE": float(np.mean(e / y) * 100), "MAE": float(e.mean()),
            "RMSE": float(np.sqrt(np.mean((p - y) ** 2)))}


def architectures():
    ker = pd.read_csv(RES / "keras_architectures.csv").set_index("Архитектура")
    rows = []
    for f, name, alg, it, tr, va in ARCHS:
        x = pd.read_excel(NS / f"proverka_{f}.xlsx")
        m = metrics(x["D1"].values, x["Y1"].values)
        rows.append({"Архитектура": name, "Алгоритм": alg, "Итераций": it,
                     "Нсим: средн. отн. ош. обучения, %": tr,
                     "Нсим: средн. отн. ош. валидации, %": va,
                     "Нсим: MAPE тест, %": round(m["MAPE"], 2), "Нсим: MAE тест, руб.": round(m["MAE"], 2),
                     "Нсим: RMSE тест, руб.": round(m["RMSE"], 2),
                     "Keras: MAPE тест, %": ker.loc[name, "MAPE тест, %"],
                     "Keras: MAE тест, руб.": ker.loc[name, "MAE тест, руб."]})
    df = pd.DataFrame(rows)
    df.to_csv(RES / "nsim_architectures.csv", index=False)
    print(df.to_string(index=False))
    return df


def freezing():
    x = pd.read_excel(NS / "prognoz_all.xlsx")
    k = pd.read_csv(NS / "zamorozhivanie_key.csv")
    assert np.allclose(x[X_COLS].values, k[X_COLS].values, atol=1e-3), "строки не совпадают со сценариями"
    k["Y"] = x["Y1"].values
    out = {}
    for c in X_COLS:
        g = k[k["Меняется"] == c]
        out[c] = {"grid": g[g["Опорный день"] == g["Опорный день"].iloc[0]][c].tolist()}
        for d, gg in g.groupby("Опорный день", sort=False):
            out[c][d] = gg["Y"].round(3).tolist()
    return out


def keras_test_predictions(test):
    """Прогноз лучшей Keras-сети на тесте (масштабирование MinMax по обучающему множеству)."""
    import keras
    ds = pd.read_csv(ROOT / "data/processed/dataset.csv", parse_dates=["date"], index_col="date")
    tr = ds[ds["split"] == "train"]
    lo, hi = tr[X_COLS].values.min(0), tr[X_COLS].values.max(0)
    hi = np.where(hi > lo, hi, lo + 1)
    ylo, yhi = tr["D1"].min(), tr["D1"].max()
    net = keras.models.load_model(RES / "best_model.keras")
    p = net.predict((test[X_COLS].values - lo) / (hi - lo), verbose=0).ravel()
    return p * (yhi - ylo) + ylo


def fig_test():
    x = pd.read_excel(NS / f"proverka_{BEST}.xlsx")
    ds = pd.read_csv(ROOT / "data/processed/dataset.csv", parse_dates=["date"], index_col="date")
    te = ds[ds["split"] == "test"]
    assert np.allclose(te["D1"].values, x["D1"].values, atol=1e-3), "порядок теста не совпал"
    pk = keras_test_predictions(te)
    mk = metrics(te["D1"].values, pk)
    print("Keras best на тесте:", mk)
    order = np.argsort(te.index.values)
    sel = order[:: len(order) // 40][:40]
    d, pn, pk = x["D1"].values[sel], x["Y1"].values[sel], pk[sel]

    shot = Image.open(NS / f"{BEST}.jpg")
    shot = shot.crop((62, 95, 665, 1130))  # область «График обучения» с таблицей ошибок

    fig = plt.figure(figsize=(6.6, 3.1))
    ax0 = fig.add_axes([0.0, 0.02, 0.30, 0.93])
    ax0.imshow(shot)
    ax0.axis("off")
    ax0.set_title("а)", loc="left", fontsize=10)
    ax = fig.add_axes([0.38, 0.17, 0.61, 0.76])
    i = np.arange(len(d))
    ax.bar(i - 0.27, d, 0.27, color="#9aa5b1", label="фактический курс")
    ax.bar(i, pn, 0.27, color="#1f5aa6", label="Нейросимулятор 5")
    ax.bar(i + 0.27, pk, 0.27, color="#d0702a", label="Keras")
    ax.set_ylim(min(d.min(), pn.min(), pk.min()) * 0.92, max(d.max(), pn.max(), pk.max()) * 1.04)
    ax.set_xlabel("Номер тестового примера", fontsize=10)
    ax.set_ylabel("USD/RUB, руб.", fontsize=10)
    ax.legend(fontsize=8, frameon=False, loc="upper left")
    ax.set_title("б)", loc="left", fontsize=10)
    fig.savefig(FIG / "fig1_test.png", dpi=300)
    plt.close(fig)
    return mk


def fig_importance(nsim_imp):
    ki = R["importance_pct"]
    keys = sorted(X_COLS, key=lambda c: ki[c] + nsim_imp[c])
    y = np.arange(len(keys))
    fig, ax = plt.subplots(figsize=(6.3, 3.0))
    ax.barh(y + 0.2, [nsim_imp[k] for k in keys], 0.4, color="#1f5aa6", label="Нейросимулятор 5")
    ax.barh(y - 0.2, [ki[k] for k in keys], 0.4, color="#d0702a", label="Keras")
    ax.set_yticks(y, [SHORT[k] for k in keys])
    ax.set_xlabel("Значимость, %")
    ax.legend(fontsize=9, frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(FIG / "fig2_importance.png", dpi=300)
    plt.close(fig)


def fig_freezing(nf):
    fr = R["freezing"]
    fig, axes = plt.subplots(2, 2, figsize=(6.5, 4.8))
    for ax, c in zip(axes.flat, ["X5", "X2", "X1", "X9"]):
        days = [k for k in fr[c] if k != "grid"]
        for col, day in zip(COLORS, days):
            ax.plot(fr[c]["grid"], fr[c][day], color=col, lw=1.6)
            ax.plot(nf[c]["grid"], nf[c][day], color=col, lw=1.2, ls="--", marker="o", ms=2.5)
        ax.set_xlabel(AXIS[c], fontsize=10)
        ax.set_ylabel("Прогноз, руб.", fontsize=10)
        ax.set_ylim(40, 140 if c == "X2" else 115)
        ax.grid(alpha=0.3)
    for ax, letter in zip(axes.flat, "абвг"):
        ax.set_title(f"{letter})", loc="left", fontsize=10)
    from matplotlib.lines import Line2D
    days = [k for k in fr["X1"] if k != "grid"]
    h = [Line2D([], [], color=c, lw=2) for c in COLORS] + [
        Line2D([], [], color="k", lw=1.6), Line2D([], [], color="k", lw=1.2, ls="--", marker="o", ms=2.5)]
    fig.legend(h, [f"опорный день {d}" for d in days] + ["Keras", "Нейросимулятор 5"],
               loc="lower center", ncol=3, fontsize=8.5, frameon=False)
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    fig.savefig(FIG / "fig3_freezing.png", dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    arch = architectures()
    s = sum(NSIM_IMP_RAW.values())
    nsim_imp = {k: round(v / s * 100, 1) for k, v in NSIM_IMP_RAW.items()}
    nf = freezing()
    mk = fig_test()
    fig_importance(nsim_imp)
    fig_freezing(nf)
    json.dump({"best": BEST, "importance_pct": nsim_imp, "freezing": nf, "keras_best_test_check": mk},
              open(RES / "nsim_results.json", "w"), ensure_ascii=False, indent=1)
    print("Значимость Нсим:", nsim_imp)
    print("Готово")
