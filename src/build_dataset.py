"""Формирование датасетов, разведочный анализ, чистка, разбиение 70/20/10.

Строка датасета = официальный курс ЦБ на дату t. Все входы берутся по
состоянию строго ДО даты t, поэтому «подсматривания в будущее» нет.

Два датасета:
  * factor (ОСНОВНОЙ)  — D1 = курс USD/RUB через 5 дат (≈ неделя) по 10
    фундаментальным и «космическим» факторам, БЕЗ прошлых значений курса;
  * lag (ВСПОМОГАТЕЛЬНЫЙ) — D1 = курс на следующую дату, среди входов
    сегодняшний курс. Нужен, чтобы показать, что такой прогноз не лучше
    наивного «завтра = сегодня».

Запуск: python src/build_dataset.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pandas.tseries.offsets import BDay

ROOT = Path(__file__).resolve().parent.parent
RAW, PROC, FIG, XLS = ROOT / "data/raw", ROOT / "data/processed", ROOT / "figures", ROOT / "excel"
for p in (PROC, FIG, XLS):
    p.mkdir(parents=True, exist_ok=True)
SEED = 42
HORIZON = 5  # прогноз на 5 дат (≈ 1 торговая неделя) вперёд

NAMES = {
    "X1": "Нефть Brent, $/барр.",
    "X2": "Ключевая ставка ЦБ РФ, %",
    "X3": "Индекс МосБиржи IMOEX, пункты",
    "X4": "Индекс доллара США (Broad Dollar Index, ФРС)",
    "X5": "Ставка ФРС (effective federal funds rate), %",
    "X6": "Санкционный режим (0 — до 24.02.2022, 1 — после)",
    "X7": "День недели торгов (1 — пн ... 5 — пт)",
    "X8": "День месяца торгов (1...31)",
    "X9": "Солнечная активность (число Вольфа)",
    "X10": "Геомагнитный индекс Kp (максимум за сутки)",
    "D1": "Курс USD/RUB через 5 дат (≈ неделя), руб.",
}
LAG_NAMES = {
    "X1": "Курс USD/RUB на дату t, руб.",
    "X2": "Изменение курса USD/RUB за 5 дат, руб.",
    "X3": "Курс CNY/RUB, руб.",
    "X4": "Ключевая ставка ЦБ, %",
    "X5": "Нефть Brent, $/барр.",
    "X6": "Индекс МосБиржи IMOEX, пункты",
    "X7": "Курс EUR/USD",
    "X8": "День недели торгов",
    "X9": "Число Вольфа",
    "X10": "Индекс Kp",
    "D1": "Курс USD/RUB на следующую дату, руб.",
}
X_COLS = [f"X{i}" for i in range(1, 11)]


def load(name):
    return pd.read_csv(RAW / f"{name}.csv", parse_dates=["date"]).sort_values("date")


def asof_before(base, df, col, max_stale_days=10):
    """Последнее известное значение строго до даты base.date (не старше max_stale_days)."""
    left = base[["date"]].copy()
    left["lookup"] = left["date"] - pd.Timedelta(days=1)
    right = df[["date", col]].rename(columns={"date": "src_date"})
    m = pd.merge_asof(left.sort_values("lookup"), right, left_on="lookup",
                      right_on="src_date", direction="backward")
    stale = (m["lookup"] - m["src_date"]).dt.days > max_stale_days
    m.loc[stale, col] = np.nan
    return m.set_index("date")[col]


def build_factor():
    base = load("usd_rub").reset_index(drop=True)
    base["D1"] = base["usd_rub"].shift(-HORIZON)
    base["rate_t"] = base["usd_rub"]  # только для отбора выбросов, во входы не идёт
    # торговый день, в который ЦБ устанавливает ближайший курс (дата t+1 минус 1 раб. день)
    trade_day = base["date"].shift(-1) - BDay(1)
    base["X7"] = trade_day.dt.day_of_week + 1
    base["X8"] = trade_day.dt.day
    base["X6"] = (base["date"] >= "2022-02-24").astype(int)
    dates = base[["date"]]
    base = base.set_index("date")
    space = load("space")
    base["X1"] = asof_before(dates, load("brent"), "brent")
    base["X2"] = asof_before(dates, load("key_rate"), "key_rate", 400)
    base["X3"] = asof_before(dates, load("imoex"), "imoex")
    base["X4"] = asof_before(dates, load("dxy_broad"), "dxy_broad")
    base["X5"] = asof_before(dates, load("fed_rate"), "fed_rate")
    base["X9"] = asof_before(dates, space, "sunspots", 3)
    base["X10"] = asof_before(dates, space, "kp_max", 3)
    df = base[X_COLS + ["D1", "rate_t"]].copy()
    df.index.name = "date"
    return df


def build_lag():
    base = load("usd_rub").reset_index(drop=True)
    base["X1"] = base["usd_rub"]
    base["X2"] = base["usd_rub"] - base["usd_rub"].shift(5)
    base["D1"] = base["usd_rub"].shift(-1)
    base["rate_t"] = base["usd_rub"]
    base["X8"] = (base["date"].shift(-1) - BDay(1)).dt.day_of_week + 1
    base["X3"] = pd.merge_asof(base[["date"]], load("cny_rub"), on="date")["cny_rub"].values
    dates = base[["date"]]
    base = base.set_index("date")
    space = load("space")
    base["X4"] = asof_before(dates, load("key_rate"), "key_rate", 400)
    base["X5"] = asof_before(dates, load("brent"), "brent")
    base["X6"] = asof_before(dates, load("imoex"), "imoex")
    base["X7"] = asof_before(dates, load("eur_usd"), "eur_usd")
    base["X9"] = asof_before(dates, space, "sunspots", 3)
    base["X10"] = asof_before(dates, space, "kp_max", 3)
    df = base[X_COLS + ["D1", "rate_t"]].copy()
    df.index.name = "date"
    return df


def clean(df):
    log = []
    n0 = len(df)
    df = df.dropna()
    log.append(f"Исходно строк: {n0}; после удаления строк с пропусками "
               f"(в т.ч. последних дат без известного D1): {len(df)} (-{n0 - len(df)})")

    # Шок февраля–апреля 2022 г.: начало санкционного периода, валютный контроль,
    # аномальные скачки курса. Нехарактерный режим рынка -> исключаем.
    shock = (df.index >= "2022-02-24") & (df.index <= "2022-04-30")
    log.append(f"Исключён период шока 24.02.2022–30.04.2022: {shock.sum()} строк")
    df = df[~shock]

    # Выбросы: изменение курса от t до D1 больше 4 стандартных отклонений
    ret = (df["D1"] - df["rate_t"]) / df["rate_t"]
    z = (ret - ret.mean()) / ret.std()
    out = z.abs() > 4
    log.append(f"Выбросы (|z| изменения курса до D1 > 4): {out.sum()} строк: "
               + ", ".join(d.strftime("%d.%m.%Y") for d in df.index[out]))
    df = df[~out]

    dup = df.duplicated()
    log.append(f"Дубликаты: {dup.sum()}")
    df = df[~dup]
    log.append(f"Итого примеров: {len(df)}")
    return df.drop(columns="rate_t"), log


def eda(df):
    cols = X_COLS + ["D1"]
    usd = load("usd_rub").set_index("date")["usd_rub"]
    fig, ax = plt.subplots(figsize=(9, 3.5))
    ax.plot(usd.index, usd.values, lw=0.8, color="#bbb", label="все данные")
    ax.plot(df.index, df["D1"], ".", ms=1.5, color="#1f5aa6", label="значения D1 после очистки")
    ax.set_ylabel("USD/RUB, руб.")
    ax.set_title("Официальный курс USD/RUB, 2015–2026")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / "eda_usd_series.png", dpi=200)
    plt.close(fig)

    fig, axes = plt.subplots(3, 4, figsize=(12, 8))
    for ax, c in zip(axes.flat, cols):
        ax.hist(df[c], bins=40, color="#1f5aa6")
        ax.set_title(f"{c}", fontsize=9)
    axes.flat[-1].axis("off")
    fig.suptitle("Распределения признаков")
    fig.tight_layout()
    fig.savefig(FIG / "eda_histograms.png", dpi=200)
    plt.close(fig)

    # Ряды факторов во времени — видно, какие из них «медленные» (почти маркеры времени)
    fig, axes = plt.subplots(5, 2, figsize=(11, 10), sharex=True)
    for ax, c in zip(axes.flat, X_COLS):
        ax.plot(df.index, df[c], lw=0.6, color="#1f5aa6")
        ax.set_title(f"{c}: {NAMES[c]}", fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / "eda_factor_series.png", dpi=200)
    plt.close(fig)

    corr = df[cols].corr()
    fig, ax = plt.subplots(figsize=(7, 6))
    im = ax.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(cols)), cols, rotation=90)
    ax.set_yticks(range(len(cols)), cols)
    for i in range(len(cols)):
        for j in range(len(cols)):
            ax.text(j, i, f"{corr.iloc[i, j]:.2f}", ha="center", va="center", fontsize=6)
    fig.colorbar(im)
    ax.set_title("Корреляции Пирсона")
    fig.tight_layout()
    fig.savefig(FIG / "eda_correlation.png", dpi=200)
    plt.close(fig)
    return corr


def split(df):
    idx = np.random.default_rng(SEED).permutation(len(df))
    n_tr, n_va = int(0.7 * len(df)), int(0.2 * len(df))
    parts = {"train": idx[:n_tr], "val": idx[n_tr:n_tr + n_va], "test": idx[n_tr + n_va:]}
    out = {}
    for k, ids in parts.items():
        out[k] = df.iloc[ids].copy()
        out[k]["split"] = k
    return out


def to_excel(parts):
    """Файлы для Нейросимулятора: столбцы X1..X10, D1; первая строка — имена."""
    cols = X_COLS + ["D1"]
    names = {"train": "1_obuchayushchee", "val": "2_validiruyushchee", "test": "3_testovoe"}
    for k, d in parts.items():
        d[cols].round(4).to_excel(XLS / f"{names[k]}.xlsx", index=False)
    allp = pd.concat([parts["train"], parts["val"], parts["test"]])
    allp[cols].round(4).to_excel(XLS / "0_vse_primery.xlsx", index=False)
    pd.DataFrame({"Обозначение": list(NAMES), "Описание": list(NAMES.values())}).to_excel(
        XLS / "opisanie_priznakov.xlsx", index=False)


ANCHOR_DATES = [("май 2019", "2019-05-15"), ("июль 2023", "2023-07-12"),
                ("ноябрь 2026", "2026-11-18")]


def anchors_excel(df):
    rows = []
    for label, d in ANCHOR_DATES:
        i = df.index.get_indexer([pd.Timestamp(d)], method="nearest")[0]
        r = df.iloc[i]
        rows.append({"Дата": df.index[i].strftime("%d.%m.%Y"),
                     **{c: round(float(r[c]), 4) for c in X_COLS + ["D1"]}})
    t = pd.DataFrame(rows)
    t.to_excel(XLS / "opornye_dni.xlsx", index=False)
    return t


if __name__ == "__main__":
    # вспомогательный датасет (прогноз по прошлому курсу)
    lag, lag_log = clean(build_lag())
    lag = pd.concat(split(lag).values()).sort_index()
    lag.to_csv(PROC / "dataset_lag.csv")

    # основной датасет
    df, log = clean(build_factor())
    corr = eda(df)
    parts = split(df)
    full = pd.concat(parts.values()).sort_index()
    full.to_csv(PROC / "dataset.csv")
    to_excel(parts)
    print(anchors_excel(df).to_string())

    desc = df.describe().T.round(3)
    desc.to_csv(PROC / "describe.csv")
    with open(PROC / "cleaning_log.txt", "w") as f:
        f.write("ОСНОВНОЙ ДАТАСЕТ (факторная модель)\n" + "\n".join(log)
                + "\nРазмеры выборок: " + ", ".join(f"{k}={len(v)}" for k, v in parts.items())
                + "\n\nВСПОМОГАТЕЛЬНЫЙ ДАТАСЕТ (прогноз по прошлому курсу)\n"
                + "\n".join(lag_log) + "\n")
    print("\n".join(log))
    print({k: len(v) for k, v in parts.items()})
    print(desc.to_string())
    print(corr["D1"].round(3).to_string())
