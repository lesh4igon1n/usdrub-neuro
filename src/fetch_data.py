"""Сбор исходных данных из открытых источников.

Результат: CSV-файлы в data/raw/.
Запуск: python src/fetch_data.py
"""
import io
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
import requests

START = "2015-01-01"
END = "2026-11-30"
RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (student research project)"}


def get(url, **kw):
    for attempt in range(5):
        try:
            r = requests.get(url, headers=UA, timeout=120, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            print(f"  retry {attempt + 1}: {e}")
            time.sleep(3)
    raise RuntimeError(f"failed: {url}")


def cbr_currency(code, name):
    """Официальный курс ЦБ РФ (R01235 — USD, R01375 — CNY)."""
    d1 = pd.Timestamp(START).strftime("%d/%m/%Y")
    d2 = pd.Timestamp(END).strftime("%d/%m/%Y")
    url = (f"https://www.cbr.ru/scripts/XML_dynamic.asp?"
           f"date_req1={d1}&date_req2={d2}&VAL_NM_RQ={code}")
    root = ET.fromstring(get(url).content)
    rows = []
    for rec in root.findall("Record"):
        nominal = float(rec.find("Nominal").text)
        value = float(rec.find("Value").text.replace(",", "."))
        rows.append((pd.to_datetime(rec.get("Date"), dayfirst=True), value / nominal))
    df = pd.DataFrame(rows, columns=["date", name])
    df.to_csv(RAW / f"{name}.csv", index=False)
    print(f"{name}: {len(df)} записей")


def cbr_key_rate():
    """Ключевая ставка ЦБ РФ (таблица с сайта cbr.ru)."""
    d1 = pd.Timestamp(START).strftime("%d.%m.%Y")
    d2 = pd.Timestamp(END).strftime("%d.%m.%Y")
    url = (f"https://www.cbr.ru/hd_base/KeyRate/?UniDbQuery.Posted=True"
           f"&UniDbQuery.From={d1}&UniDbQuery.To={d2}")
    tables = pd.read_html(io.StringIO(get(url).text), decimal=",", thousands=" ")
    t = tables[0]
    t.columns = ["date", "key_rate"]
    t["date"] = pd.to_datetime(t["date"], dayfirst=True)
    t["key_rate"] = pd.to_numeric(t["key_rate"].astype(str).str.replace(",", "."))
    t = t.sort_values("date")
    t.to_csv(RAW / "key_rate.csv", index=False)
    print(f"key_rate: {len(t)} записей")


def fred(series, name):
    """FRED (Федеральный резервный банк Сент-Луиса): ряд series -> data/raw/<name>.csv."""
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
    df = pd.read_csv(io.StringIO(get(url).text))
    df.columns = ["date", name]
    df["date"] = pd.to_datetime(df["date"])
    df[name] = pd.to_numeric(df[name], errors="coerce")
    df = df[(df["date"] >= pd.Timestamp(START) - pd.Timedelta(days=30))
            & (df["date"] <= END)].dropna()
    df.to_csv(RAW / f"{name}.csv", index=False)
    print(f"{name}: {len(df)} записей")


def moex_index():
    """Индекс МосБиржи IMOEX (ISS API, постранично по 100 строк)."""
    rows, start = [], 0
    while True:
        url = ("http://iss.moex.com/iss/history/engines/stock/markets/index/"
               f"securities/IMOEX.json?from={START}&till={END}"
               f"&start={start}&iss.meta=off&history.columns=TRADEDATE,CLOSE")
        data = get(url).json()["history"]["data"]
        if not data:
            break
        rows += data
        start += len(data)
    df = pd.DataFrame(rows, columns=["date", "imoex"])
    df["date"] = pd.to_datetime(df["date"])
    df = df.dropna().drop_duplicates("date")
    df.to_csv(RAW / "imoex.csv", index=False)
    print(f"imoex: {len(df)} записей")


def gfz_kp_and_sunspots():
    """GFZ Potsdam: суточный геомагнитный индекс Kp и число Вольфа (SN, SILSO)."""
    url = "https://kp.gfz-potsdam.de/app/files/Kp_ap_Ap_SN_F107_since_1932.txt"
    lines = [l for l in get(url).text.splitlines() if l and not l.startswith("#")]
    rows = []
    for l in lines:
        p = l.split()
        # YYYY MM DD days days_m Bsr dB Kp1..Kp8 ap1..ap8 Ap SN F10.7obs F10.7adj D
        kp = [float(x) for x in p[7:15]]
        rows.append((f"{p[0]}-{p[1]}-{p[2]}", max(kp), float(p[24])))
    df = pd.DataFrame(rows, columns=["date", "kp_max", "sunspots"])
    df["date"] = pd.to_datetime(df["date"])
    df = df[(df["date"] >= START) & (df["date"] <= END)]
    # -1 означает «нет данных»
    df.loc[df["kp_max"] < 0, "kp_max"] = None
    df.loc[df["sunspots"] < 0, "sunspots"] = None
    df.to_csv(RAW / "space.csv", index=False)
    print(f"space: {len(df)} записей")


if __name__ == "__main__":
    cbr_currency("R01235", "usd_rub")
    cbr_currency("R01375", "cny_rub")
    cbr_key_rate()
    fred("DCOILBRENTEU", "brent")
    fred("DEXUSEU", "eur_usd")
    fred("DTWEXBGS", "dxy_broad")   # индекс доллара США (Nominal Broad Dollar Index)
    fred("DFF", "fed_rate")         # эффективная ставка ФРС
    moex_index()
    gfz_kp_and_sunspots()
