"""Обучение персептронов в Keras: сравнение архитектур, значимость признаков,
исключение признаков, метод замораживания, проверка на «будущем».
Повторяет методику, применяемую в Нейросимуляторе 5.

Запуск: python src/train_keras.py
"""
import json
import os
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import keras
from keras import layers
from sklearn.linear_model import LinearRegression

from build_dataset import ANCHOR_DATES, NAMES

ROOT = Path(__file__).resolve().parent.parent
PROC, FIG = ROOT / "data/processed", ROOT / "figures"
RES = ROOT / "results"
RES.mkdir(exist_ok=True)
X_COLS = [f"X{i}" for i in range(1, 11)]
REPEATS = 5
CHRONO_SPLIT = "2025-06-01"

SHORT = {
    "X1": "Нефть Brent, $/барр.",
    "X2": "Ключевая ставка ЦБ, %",
    "X3": "Индекс IMOEX, пункты",
    "X4": "Индекс доллара (Broad)",
    "X5": "Ставка ФРС, %",
    "X6": "Санкционный режим (0/1)",
    "X7": "День недели",
    "X8": "День месяца",
    "X9": "Число Вольфа",
    "X10": "Индекс Kp",
}

# Архитектуры: (название, скрытые слои, активация скрытых нейронов)
ARCHS = [
    ("10-1-1 sigmoid", [1], "sigmoid"),
    ("10-5-1 sigmoid", [5], "sigmoid"),
    ("10-10-1 sigmoid", [10], "sigmoid"),
    ("10-10-1 tanh", [10], "tanh"),
    ("10-10-1 relu", [10], "relu"),
    ("10-10-5-1 sigmoid", [10, 5], "sigmoid"),
    ("10-20-10-1 sigmoid", [20, 10], "sigmoid"),
]


class MinMax:
    """Масштабирование в [0, 1] по обучающей выборке (как в Нейросимуляторе)."""

    def fit(self, a):
        self.lo, self.hi = a.min(0), a.max(0)
        self.hi = np.where(self.hi > self.lo, self.hi, self.lo + 1)
        return self

    def tf(self, a):
        return (a - self.lo) / (self.hi - self.lo)

    def inv(self, a):
        return a * (self.hi - self.lo) + self.lo


def load(name="dataset"):
    df = pd.read_csv(PROC / f"{name}.csv", parse_dates=["date"], index_col="date")
    return {k: df[df["split"] == k] for k in ("train", "val", "test")}


def metrics(y, p):
    e = p - y
    return {"MAE": float(np.mean(np.abs(e))), "RMSE": float(np.sqrt(np.mean(e ** 2))),
            "MAPE": float(np.mean(np.abs(e) / y) * 100), "MaxAE": float(np.max(np.abs(e)))}


class Model:
    """Персептрон + масштабирование. target='level' — прогноз курса,
    target='delta' — прогноз изменения курса относительно X1 (только для датасета lag)."""

    def __init__(self, hidden, act, seed, target="level", cols=None):
        self.hidden, self.act, self.seed, self.target = hidden, act, seed, target
        self.cols = cols or X_COLS

    def _y(self, d):
        y = d["D1"].values
        return (y - d["X1"].values if self.target == "delta" else y)[:, None]

    def fit(self, tr, va, epochs=1000):
        keras.utils.set_random_seed(self.seed)
        self.sx = MinMax().fit(tr[self.cols].values)
        self.sy = MinMax().fit(self._y(tr))
        self.net = keras.Sequential(
            [keras.Input((len(self.cols),))]
            + [layers.Dense(n, activation=self.act) for n in self.hidden]
            + [layers.Dense(1)])
        self.net.compile(optimizer=keras.optimizers.Adam(1e-2), loss="mse")
        cb = [keras.callbacks.EarlyStopping(patience=80, restore_best_weights=True),
              keras.callbacks.ReduceLROnPlateau(factor=0.5, patience=25, min_lr=1e-4)]
        h = self.net.fit(self.sx.tf(tr[self.cols].values), self.sy.tf(self._y(tr)),
                         validation_data=(self.sx.tf(va[self.cols].values), self.sy.tf(self._y(va))),
                         epochs=epochs, batch_size=32, verbose=0, callbacks=cb)
        self.history = h.history
        return self

    def predict_arr(self, X):
        p = self.sy.inv(self.net.predict(self.sx.tf(X), verbose=0, batch_size=4096)).ravel()
        return p + X[:, 0] if self.target == "delta" else p

    def predict(self, d):
        return self.predict_arr(d[self.cols].values.astype(float))


def chrono_parts(df):
    """Хронологическое разбиение: обучение+валидация до CHRONO_SPLIT, тест — после."""
    df = df.sort_index()
    past, future = df[df.index < CHRONO_SPLIT], df[df.index >= CHRONO_SPLIT]
    n_va = int(len(past) * 0.2)
    return past.iloc[:-n_va], past.iloc[-n_va:], future


# ---------------------------------------------------------------- эксперименты

def compare_architectures(parts, df):
    rows, runs = [], {}
    ctr, cva, cte = chrono_parts(df)
    for name, hidden, act in ARCHS:
        ms = []
        for r in range(REPEATS):
            m = Model(hidden, act, seed=100 + r).fit(parts["train"], parts["val"])
            ms.append(m)
        val = np.array([metrics(parts["val"]["D1"].values, m.predict(parts["val"]))["MAPE"] for m in ms])
        tst = [metrics(parts["test"]["D1"].values, m.predict(parts["test"])) for m in ms]
        mc = Model(hidden, act, seed=100).fit(ctr, cva)
        ch = metrics(cte["D1"].values, mc.predict(cte))
        row = {"Архитектура": name,
               "MAPE обуч., %": np.mean([metrics(parts["train"]["D1"].values,
                                                 m.predict(parts["train"]))["MAPE"] for m in ms]),
               "MAPE вал., %": val.mean(),
               "MAPE тест, %": np.mean([t["MAPE"] for t in tst]),
               "MAPE тест std": np.std([t["MAPE"] for t in tst]),
               "MAE тест, руб.": np.mean([t["MAE"] for t in tst]),
               "RMSE тест, руб.": np.mean([t["RMSE"] for t in tst]),
               "MAPE «будущее», %": ch["MAPE"],
               "Эпох": np.mean([len(m.history["loss"]) for m in ms])}
        rows.append(row)
        runs[name] = ms
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items()})
    table = pd.DataFrame(rows)
    # лучшая архитектура — по средней ошибке на ВАЛИДАЦИИ (тест в выборе не участвует)
    best_name = table.loc[table["MAPE вал., %"].idxmin(), "Архитектура"]
    best_runs = runs[best_name]
    best = min(best_runs, key=lambda m: metrics(parts["val"]["D1"].values,
                                                m.predict(parts["val"]))["MAPE"])
    return table, best_name, best, best_runs


def baselines(parts, df):
    tr, te = parts["train"], parts["test"]
    lr = LinearRegression().fit(tr[X_COLS], tr["D1"])
    ctr, cva, cte = chrono_parts(df)
    lrc = LinearRegression().fit(pd.concat([ctr, cva])[X_COLS], pd.concat([ctr, cva])["D1"])
    return {
        "Линейная регрессия": {"тест": metrics(te["D1"].values, lr.predict(te[X_COLS])),
                               "будущее": metrics(cte["D1"].values, lrc.predict(cte[X_COLS]))},
        "Среднее по обучающему множеству": {
            "тест": metrics(te["D1"].values, np.full(len(te), tr["D1"].mean()))},
    }


def lag_experiment():
    """Вспомогательный эксперимент: прогноз на следующую дату по сегодняшнему курсу."""
    parts = load("dataset_lag")
    df = pd.concat(parts.values())
    te = parts["test"]
    rows = []
    for name, hidden, act in [a for a in ARCHS if a[0] in
                              ("10-1-1 sigmoid", "10-10-1 sigmoid", "10-10-5-1 sigmoid")]:
        for target in ("level", "delta"):
            ms = [Model(hidden, act, 100 + r, target).fit(parts["train"], parts["val"])
                  for r in range(3)]
            t = [metrics(te["D1"].values, m.predict(te)) for m in ms]
            rows.append({"Архитектура": name,
                         "Выход сети": "курс" if target == "level" else "изменение курса",
                         "MAE тест, руб.": np.mean([x["MAE"] for x in t]),
                         "MAPE тест, %": np.mean([x["MAPE"] for x in t])})
    naive = metrics(te["D1"].values, te["X1"].values)
    rows.append({"Архитектура": "наивный прогноз «завтра = сегодня»", "Выход сети": "—",
                 "MAE тест, руб.": naive["MAE"], "MAPE тест, %": naive["MAPE"]})
    ctr, cva, cte = chrono_parts(df)
    m = Model([10], "sigmoid", 100, "delta").fit(ctr, cva)
    chrono = {"нейросеть": metrics(cte["D1"].values, m.predict(cte)),
              "наивный": metrics(cte["D1"].values, cte["X1"].values)}
    t = pd.DataFrame(rows)
    t.round(4).to_csv(RES / "lag_experiment.csv", index=False)
    print(t.round(4).to_string())
    return t, chrono


def permutation_importance(models, te, reps=20):
    """Значимость = рост MAE при случайной перестановке значений признака,
    усреднено по нескольким обученным сетям."""
    rng = np.random.default_rng(0)
    X = te[X_COLS].values.astype(float)
    y = te["D1"].values
    inc = {c: [] for c in X_COLS}
    for m in models:
        base = metrics(y, m.predict_arr(X))["MAE"]
        for j, c in enumerate(X_COLS):
            for _ in range(reps):
                Xp = X.copy()
                Xp[:, j] = rng.permutation(Xp[:, j])
                inc[c].append(metrics(y, m.predict_arr(Xp))["MAE"] - base)
    s = pd.Series({c: np.mean(v) for c, v in inc.items()})
    pct = (s.clip(lower=0) / s.clip(lower=0).sum() * 100)
    return pct.sort_values(ascending=False), s


def ablation(parts, df, hidden, act, seeds=3):
    """Как в книге: исключаем признак и смотрим, растёт ли ошибка прогноза."""
    ctr, cva, cte = chrono_parts(df)
    rows = []
    for drop in [None] + X_COLS + ["X9+X10"]:
        dropped = [] if drop is None else (["X9", "X10"] if drop == "X9+X10" else [drop])
        cols = [c for c in X_COLS if c not in dropped]
        r_t, r_c = [], []
        for s in range(seeds):
            m = Model(hidden, act, 200 + s, cols=cols).fit(parts["train"], parts["val"])
            r_t.append(metrics(parts["test"]["D1"].values, m.predict(parts["test"]))["MAPE"])
            mc = Model(hidden, act, 200 + s, cols=cols).fit(ctr, cva)
            r_c.append(metrics(cte["D1"].values, mc.predict(cte))["MAPE"])
        rows.append({"Исключён": drop or "— (все 10 входов)",
                     "MAPE тест, %": np.mean(r_t), "std тест": np.std(r_t),
                     "MAPE «будущее», %": np.mean(r_c), "std будущее": np.std(r_c)})
        print(rows[-1])
    t = pd.DataFrame(rows)
    t.round(3).to_csv(RES / "keras_ablation.csv", index=False)
    return t


# ---------------------------------------------------------------- графики

def plot_history(model, title, fname):
    h = model.history
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.plot(h["loss"], label="обучающее множество")
    ax.plot(h["val_loss"], label="валидирующее множество")
    ax.set_yscale("log")
    ax.set_xlabel("Эпоха")
    ax.set_ylabel("MSE (нормированная)")
    ax.set_title(title)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / fname, dpi=200)
    plt.close(fig)


def plot_test(model, te, fname, n=50):
    d = te.sort_index().iloc[:: max(1, len(te) // n)][:n]
    p = model.predict(d)
    x = np.arange(len(d))
    fig, ax = plt.subplots(figsize=(9, 3.5))
    ax.bar(x - 0.2, d["D1"], 0.4, label="фактический курс")
    ax.bar(x + 0.2, p, 0.4, label="прогноз нейросети")
    ax.set_ylim(min(d["D1"].min(), p.min()) * 0.9, max(d["D1"].max(), p.max()) * 1.03)
    ax.set_xlabel("Номер тестового примера")
    ax.set_ylabel("USD/RUB, руб.")
    ax.set_title("Тестирование: фактические и прогнозные значения")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / fname, dpi=200)
    plt.close(fig)

    e = model.predict(te) - te["D1"].values
    fig, ax = plt.subplots(figsize=(5, 3.5))
    ax.hist(e, bins=40, color="#1f5aa6")
    ax.set_xlabel("Ошибка прогноза, руб.")
    ax.set_ylabel("Число примеров")
    ax.set_title("Распределение ошибок на тестовом множестве")
    fig.tight_layout()
    fig.savefig(FIG / fname.replace(".png", "_errors.png"), dpi=200)
    plt.close(fig)


def plot_chrono(model_factory, df, fname):
    ctr, cva, cte = chrono_parts(df)
    m = model_factory().fit(ctr, cva)
    d = df.sort_index()
    fig, ax = plt.subplots(figsize=(9, 3.5))
    ax.plot(d.index, d["D1"], lw=0.8, color="#888", label="фактический курс")
    ax.plot(d.index, m.predict(d), lw=0.8, color="#1f5aa6", label="прогноз нейросети")
    ax.axvline(pd.Timestamp(CHRONO_SPLIT), color="#c0392b", ls="--", lw=1)
    ax.text(pd.Timestamp(CHRONO_SPLIT), ax.get_ylim()[1] * 0.97, "  «будущее»", color="#c0392b")
    ax.set_ylabel("USD/RUB, руб.")
    ax.set_title("Проверка на данных после 01.06.2025 (сеть их не видела)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / fname, dpi=200)
    plt.close(fig)
    return metrics(cte["D1"].values, m.predict(cte))


def plot_importance(imp, fname):
    fig, ax = plt.subplots(figsize=(7, 4))
    s = imp.sort_values()
    ax.barh([f"{c}: {SHORT[c]}" for c in s.index], s.values, color="#1f5aa6")
    for i, v in enumerate(s.values):
        ax.text(v + 0.5, i, f"{v:.1f}%", va="center", fontsize=8)
    ax.set_xlabel("Значимость, %")
    ax.set_title("Значимость входных параметров")
    fig.tight_layout()
    fig.savefig(FIG / fname, dpi=200)
    plt.close(fig)


def anchors(df):
    out = {}
    for label, date in ANCHOR_DATES:
        i = df.index.get_indexer([pd.Timestamp(date)], method="nearest")[0]
        out[f"{df.index[i]:%d.%m.%Y}"] = df.iloc[i][X_COLS].values.astype(float)
    return out


def freezing(models, df, prefix):
    """Метод замораживания: меняем один вход, остальные фиксируем на значениях
    реальных опорных дней. Прогноз усредняется по нескольким обученным сетям."""
    curves = {}
    anc = anchors(df)
    for c in X_COLS:
        j = X_COLS.index(c)
        if c == "X6":
            grid = np.array([0.0, 1.0])
        elif c == "X7":
            grid = np.arange(1, 6, dtype=float)
        elif c == "X8":
            grid = np.arange(1, 32, dtype=float)
        else:
            grid = np.linspace(df[c].quantile(0.01), df[c].quantile(0.99), 50)
        fig, ax = plt.subplots(figsize=(5, 3.5))
        curves[c] = {"grid": grid.round(4).tolist()}
        for name, a in anc.items():
            X = np.tile(a, (len(grid), 1))
            X[:, j] = grid
            p = np.mean([m.predict_arr(X) for m in models], axis=0)
            style = dict(marker="o") if c in ("X6", "X7") else {}
            ax.plot(grid, p, label=f"опорный день {name}", **style)
            curves[c][name] = p.round(3).tolist()
        if c == "X6":
            ax.set_xticks([0, 1], ["до 24.02.2022", "после"])
        ax.set_xlabel(f"{c}: {SHORT[c]}")
        ax.set_ylabel("Прогноз курса USD/RUB, руб.")
        ax.legend(fontsize=7)
        fig.tight_layout()
        fig.savefig(FIG / f"{prefix}_{c}.png", dpi=200)
        plt.close(fig)
    return curves


if __name__ == "__main__":
    lag_table, lag_chrono = lag_experiment()

    parts = load("dataset")
    df = pd.concat(parts.values()).sort_index()
    table, best_name, best, best_runs = compare_architectures(parts, df)
    table.round(3).to_csv(RES / "keras_architectures.csv", index=False)
    print(table.round(3).to_string())
    best_cfg = next(a for a in ARCHS if a[0] == best_name)
    best_test = metrics(parts["test"]["D1"].values, best.predict(parts["test"]))
    base = baselines(parts, df)
    print("Лучшая:", best_name, best_test)
    print("Базовые:", base)

    plot_history(best, f"Обучение сети {best_name}", "keras_training.png")
    plot_test(best, parts["test"], "keras_test.png")
    chrono = plot_chrono(lambda: Model(best_cfg[1], best_cfg[2], 100), df, "keras_chrono.png")
    print("Будущее:", chrono)

    imp, raw_imp = permutation_importance(best_runs, parts["test"])
    plot_importance(imp, "keras_importance.png")
    print(imp.round(2).to_string())
    curves = freezing(best_runs, df, "keras_freeze")
    abl = ablation(parts, df, best_cfg[1], best_cfg[2])
    print(abl.round(3).to_string())

    best.net.save(RES / "best_model.keras")
    json.dump({"best": {"arch": best_name, "test": best_test, "chrono": chrono},
               "baselines": base,
               "lag_experiment_chrono": lag_chrono,
               "importance_pct": imp.round(3).to_dict(),
               "importance_mae_increase_rub": raw_imp.round(4).to_dict(),
               "freezing": curves},
              open(RES / "keras_results.json", "w"), ensure_ascii=False, indent=2)
