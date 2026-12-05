import csv
import json
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from budik import grafy
from budik.config import PRAHA, nacti_config

CONFIG = nacti_config()
TED = datetime(2026, 12, 3, 9, 40, tzinfo=PRAHA)


def nahodne(konec, minut=3000, cena=1.08, krok=0.0001):
    index = pd.date_range(end=konec, periods=minut, freq="1min").tz_convert("UTC")
    close = cena + np.random.default_rng(1).normal(0, krok, minut).cumsum()
    open_ = np.concatenate([[cena], close[:-1]])
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) + krok,
                         "low": np.minimum(open_, close) - krok, "close": close}, index=index)


def test_balik_buzeni_ma_vse_a_nevidi_budoucnost(tmp_path):
    # data pokračují hodinu za TED – nic z toho se nesmí dostat ven
    m1 = nahodne(TED + timedelta(hours=1))
    data = {p: m1[m1.index + pd.Timedelta(minutes=1) <= TED] if p != "EURUSD" else m1
            for p in ("EURUSD", "GBPUSD", "DXY")}
    sledovane = [{"par": "EURUSD", "cena": 1.08, "strana": "sell-side", "nazev": "Asia Low"}]
    slozka = grafy.balik_buzeni(tmp_path / "x", data, TED, CONFIG, None, {"typ": "rucne"}, sledovane)

    assert sorted(p.name for p in (slozka / "grafy").iterdir()) == ["EURUSD_15m.png", "EURUSD_1H.png", "EURUSD_5m.png",
                                                              "prehled_4H.png"]
    csvs = {p.name for p in (slozka / "ohlc").iterdir()}
    assert len(csvs) == 16 and {"GBPUSD_1H.csv", "DXY_1H.csv", "EURUSD_D1.csv", "EURUSD_1m.csv", "GBPUSD_4H.csv", "DXY_4H.csv", "DXY_1m.csv"} <= csvs
    for jmeno, minut in (("1m", 1), ("5m", 5), ("15m", 15), ("1H", 60)):
        with open(slozka / "ohlc" / f"EURUSD_{jmeno}.csv", encoding="utf-8") as f:
            posledni = list(csv.DictReader(f))[-1]["cas"]
        assert datetime.fromisoformat(posledni).replace(tzinfo=PRAHA) + timedelta(minutes=minut) <= TED
    for jmeno in ("auto.json", "kalendar.json", "udalost.json"):
        json.loads((slozka / jmeno).read_text(encoding="utf-8"))
    text = (slozka / "souhrn.md").read_text(encoding="utf-8")
    assert text.splitlines()[2].startswith("Kalendář:") and "NEPLATNÝ" in text
    assert text.splitlines()[3] == "Do další zprávy / zakázaného okna: neznámo (kalendář neplatný)"
    assert text.splitlines()[4].startswith("Okno vstupu: london do 11:00 (zbývá 80 min)")
    assert text.splitlines()[5].startswith("Asia (02:00–06:00)")
    assert json.loads((slozka / "udalost.json").read_text(encoding="utf-8"))["data"] == slozka.as_posix()


def test_png_rozmer(tmp_path):
    from matplotlib.image import imread

    df = grafy.vyrez(nahodne(TED), "5m", TED, 96)
    grafy.nakresli(df, "EURUSD", "5m", tmp_path / "g.png", TED, CONFIG, urovne={"PDH": 9.0}, auto=True)
    assert imread(tmp_path / "g.png").shape[:2] == (800, 1280)


def test_prehled_4h(tmp_path):
    from matplotlib.image import imread

    m1 = nahodne(TED, minut=8000)
    data = {"EURUSD": m1, "GBPUSD": m1}          # DXY schválně chybí
    grafy.prehled_4h(data, tmp_path / "p.png", TED, CONFIG)
    assert imread(tmp_path / "p.png").shape[:2] == (1500, 1280)


@pytest.mark.parametrize("hm, ocekavano", [
    ("09:40", "260 min (okno 14:00–14:40, USD NFP)"),
    ("14:10", "0 min – PRÁVĚ BĚŽÍ zakázané okno 14:00–14:40 (USD NFP)"),
    ("15:00", "dnes už žádné"),
])
def test_do_zakazaneho_okna(hm, ocekavano):
    ted = datetime.fromisoformat(f"2026-12-03 {hm}").replace(tzinfo=PRAHA)
    radek = grafy.do_zakazaneho_okna(ted, {"zakazana_okna": [["14:00", "14:40", "USD NFP"]]})
    assert radek == "Do další zprávy / zakázaného okna: " + ocekavano


@pytest.mark.parametrize("hm, ocekavano", [
    ("07:30", "Okno vstupu: mimo okno (další london v 08:00, za 30 min)"),
    ("12:00", "Okno vstupu: mimo okno (další ny v 13:00, za 60 min)"),
    ("16:30", "Okno vstupu: mimo okno (dnes už žádné)"),
])
def test_okno_a_seance(hm, ocekavano):
    ted = datetime.fromisoformat(f"2026-12-03 {hm}").replace(tzinfo=PRAHA)
    assert grafy.okno_a_seance(ted, CONFIG).startswith(ocekavano)
