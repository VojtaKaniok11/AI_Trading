"""Agresivní verze: detektor, simulace, loty, replay do HTML (bez MT5 a bez claude)."""
import json
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from agresivni import detektor, loty, nastaveni, replay, simulace, trhy, zpravy
from budik.config import PRAHA

DEN = date(2026, 12, 16)          # středa
CONFIG = nastaveni.nacti()


def _klidna_historie(zaklad: float, krok: float, seed: int = 1, do: str = "2026-12-16 21:59") -> pd.DataFrame:
    idx = pd.date_range("2026-11-10 00:00", do, freq="1min", tz="UTC")
    idx = idx[idx.day_of_week < 5]
    rng = np.random.default_rng(seed)
    c = zaklad + np.cumsum(rng.normal(0, krok, len(idx)))
    c = zaklad + (c - zaklad) * 0.3
    return pd.DataFrame({"open": c, "high": c + krok, "low": c - krok, "close": c}, index=idx)


def _nastav(df: pd.DataFrame, od_praha: str, hodnoty: list[tuple]) -> pd.DataFrame:
    """Přepíše svíčky od času (Praha) n-ticemi (open, high, low, close)."""
    df = df.copy()
    start = pd.Timestamp(f"2026-12-16 {od_praha}", tz=PRAHA).tz_convert("UTC")
    for i, (o, h, l, c) in enumerate(hodnoty):
        df.loc[start + pd.Timedelta(minutes=i), ["open", "high", "low", "close"]] = [o, h, l, c]
    return df


def _plocha(df: pd.DataFrame, od: str, do: str, cena: float, sum: float) -> pd.DataFrame:
    a = pd.Timestamp(f"2026-12-16 {od}", tz=PRAHA).tz_convert("UTC")
    b = pd.Timestamp(f"2026-12-16 {do}", tz=PRAHA).tz_convert("UTC")
    df = df.copy()
    maska = (df.index >= a) & (df.index < b)
    df.loc[maska, ["open", "close"]] = cena
    df.loc[maska, "high"] = cena + sum
    df.loc[maska, "low"] = cena - sum
    return df


def _sweep_den() -> pd.DataFrame:
    """XAUUSD: klid na 2650, v 09:02 knot pod úroveň 2645 na 2643, pak 5m svíčka 09:05–09:10 zavře nad 2645."""
    df = _klidna_historie(2650.0, 0.4)
    df = _plocha(df, "00:00", "22:00", 2650.0, 0.3)
    df = _nastav(df, "09:00", [(2647, 2647.2, 2646.0, 2646.2), (2646.2, 2646.3, 2645.2, 2645.5),
                               (2645.5, 2645.6, 2643.0, 2644.0), (2644.0, 2644.5, 2643.5, 2644.2),
                               (2644.2, 2644.6, 2643.8, 2644.4)])
    df = _nastav(df, "09:05", [(2644.4, 2645.5, 2644.3, 2645.4), (2645.4, 2646.0, 2645.2, 2645.9),
                               (2645.9, 2646.5, 2645.8, 2646.4), (2646.4, 2647.0, 2646.3, 2646.8),
                               (2646.8, 2647.2, 2646.6, 2647.0)])
    # potom růst k 2662 (TP2 mechanického obchodu)
    a = pd.Timestamp("2026-12-16 09:10", tz=PRAHA).tz_convert("UTC")
    b = pd.Timestamp("2026-12-16 11:00", tz=PRAHA).tz_convert("UTC")
    maska = (df.index >= a) & (df.index < b)
    cesta = np.linspace(2647.0, 2664.0, maska.sum())
    df.loc[maska, ["open", "close"]] = np.c_[cesta, cesta]
    df.loc[maska, "high"], df.loc[maska, "low"] = cesta + 0.3, cesta - 0.3
    df.loc[df.index >= b, ["open", "close"]] = 2664.0
    df.loc[df.index >= b, "high"], df.loc[df.index >= b, "low"] = 2664.3, 2663.7
    return df


UROVEN = [{"symbol": "XAUUSD", "nazev": "PDL", "cena": 2645.0, "strana": "sell-side", "modely": ["A", "B"]}]


# ---------- drobnosti ----------

def test_najdi_symbol_presne_i_s_priponou():
    nazvy = ["EURUSD", "XAUUSD.r", "XAUUSDm", "BTCUSD", "US100Cash"]
    assert trhy.najdi_symbol(["EURUSD"], nazvy) == "EURUSD"
    assert trhy.najdi_symbol(["XAUUSD", "GOLD"], nazvy) == "XAUUSDm"
    assert trhy.najdi_symbol(["NAS100", "US100"], nazvy) == "US100Cash"
    assert trhy.najdi_symbol(["ETHUSD"], nazvy) is None


def test_json_od_ai_snese_komentare(tmp_path):
    soubor = tmp_path / "a.json"
    soubor.write_text('{"verdikt": "NAVRH", // komentář\n "url": "http://x//y"}', encoding="utf-8")
    assert nastaveni.nacti_json(soubor) == {"verdikt": "NAVRH", "url": "http://x//y"}


def test_loty_zlato_zaokrouhleni_dolu():
    spec = {"XAUUSD": {"trade_tick_size": 0.01, "trade_tick_value": 1.0, "volume_min": 0.01, "volume_step": 0.01,
                       "volume_max": 50}}
    v = loty.spocitej("XAUUSD", 2643.5, 2639.8, 0.5, spec, 10000)
    # ztráta na lot = 3.7 / 0.01 × 1 = 370 USD → 50 / 370 = 0.135 → 0.13
    assert v["loty"] == 0.13 and v["ztrata_na_lot"] == 370.0
    with pytest.raises(ValueError):
        loty.spocitej("XAUUSD", 2643.5, 2639.8, 1.5, spec, 10000)
    with pytest.raises(ValueError):
        loty.spocitej("BTCUSD", 1, 2, 0.5, spec, 10000)


def test_zakazane_okno_jen_pro_meny_trhu():
    kal = {"datum": DEN.isoformat(), "udalosti": [{"cas": "14:30", "mena": "USD", "nazev": "CPI", "impact": "High"},
                                                  {"cas": "10:00", "mena": "GBP", "nazev": "CPI", "impact": "High"}],
           "bank_holiday": []}
    t = lambda hm: nastaveni.cas_dne(DEN, hm)
    assert zpravy.zakazano(kal, t("14:20"), "XAUUSD", CONFIG)
    assert zpravy.zakazano(kal, t("14:36"), "XAUUSD", CONFIG) is None
    assert zpravy.zakazano(kal, t("09:50"), "GBPUSD", CONFIG)
    assert zpravy.zakazano(kal, t("09:50"), "EURUSD", CONFIG) is None
    assert zpravy.casy_zavreni(kal, "BTCUSD", CONFIG) == [t("14:20")]


# ---------- detektor ----------

def test_model_a_sweep_a_reclaim():
    m1 = _sweep_den()
    k = detektor.kandidati("XAUUSD", m1, UROVEN, nastaveni.cas_dne(DEN, "17:30"), CONFIG)
    a = [x for x in k if x.model == "A"]
    assert len(a) == 1
    assert a[0].smer == "BUY" and a[0].cas == nastaveni.cas_dne(DEN, "09:10")
    assert a[0].extrem == 2643.0 and a[0].close == 2647.0


def test_detektor_je_kauzalni():
    """Kandidát vzniká jen ze svíček do svého času: na datech useknutých v jeho čase vyjde stejně, minutu předtím ne."""
    m1 = _sweep_den()
    cely = detektor.kandidati("XAUUSD", m1, UROVEN, nastaveni.cas_dne(DEN, "17:30"), CONFIG)
    for k in cely:
        usek = m1[m1.index < pd.Timestamp(k.cas).tz_convert("UTC")]
        presne = detektor.kandidati("XAUUSD", usek, UROVEN, k.cas, CONFIG)
        assert any(x.model == k.model and x.cas == k.cas and x.close == k.close for x in presne)
        drive = detektor.kandidati("XAUUSD", usek, UROVEN, k.cas - timedelta(minutes=1), CONFIG)
        assert not any(x.model == k.model for x in drive)


def test_displacement_neni_sweep():
    m1 = _sweep_den()
    m1 = _nastav(m1, "09:02", [(2645.5, 2645.6, 2600.0, 2644.0)])       # knot o víc než 30 % ADR
    k = detektor.kandidati("XAUUSD", m1, UROVEN, nastaveni.cas_dne(DEN, "17:30"), CONFIG)
    assert not [x for x in k if x.model == "A"]


def test_model_b_pruraz_a_retest_zrcadlove():
    """Buy-side úroveň 2655: 15m zavře nad (průraz nahoru), návrat k úrovni, 5m svíčka zavře nahoru → BUY."""
    df = _klidna_historie(2650.0, 0.4)
    df = _plocha(df, "00:00", "22:00", 2650.0, 0.3)
    df = _plocha(df, "09:00", "09:15", 2657.0, 0.3)      # 15m 09:00–09:15 zavře na 2657 (nad 2655 + 3 % ADR)
    df = _plocha(df, "09:15", "09:30", 2658.0, 0.3)
    df = _nastav(df, "09:30", [(2657.0, 2657.2, 2655.1, 2655.4)] + [(2655.4, 2655.8, 2655.2, 2655.6)] * 4)
    df = _nastav(df, "09:35", [(2655.6, 2656.0, 2655.5, 2655.9)] * 4 + [(2655.9, 2656.6, 2655.8, 2656.5)])
    urovne = [{"symbol": "XAUUSD", "nazev": "PDH", "cena": 2655.0, "strana": "buy-side", "modely": ["B"]}]
    k = detektor.kandidati("XAUUSD", df, urovne, nastaveni.cas_dne(DEN, "17:30"), CONFIG)
    assert [x.model for x in k] == ["B"]
    assert k[0].smer == "BUY" and k[0].cas == nastaveni.cas_dne(DEN, "09:40")


# ---------- simulace ----------

def _obchod(**x):
    o = {"symbol": "XAUUSD", "smer": "BUY", "typ_prikazu": "LIMIT", "entry": 2646.0, "sl": 2642.0, "tp1": 2650.0,
         "tp2": 2658.0, "plati_do": "09:50"}
    return o | x


def test_simulace_limit_tp1_be_a_tp2():
    o = simulace.novy_obchod(_obchod(entry=2647.2), nastaveni.cas_dne(DEN, "09:11"), CONFIG, "x")
    simulace.simuluj(o, _sweep_den(), nastaveni.cas_dne(DEN, "22:00"), CONFIG, [])
    v = simulace.vysledek(o, CONFIG)
    assert o["vstup_cena"] == 2647.2
    assert v["konec"] == "TP2" and v["R"] == round((2658 - 2647.2) / 5.2, 2) and o["tp1_zasazen"]


def test_simulace_zavre_pred_zpravou_a_nevyplneny_limit():
    o = simulace.novy_obchod(_obchod(typ_prikazu="MARKET"), nastaveni.cas_dne(DEN, "09:11"), CONFIG, "x")
    simulace.simuluj(o, _sweep_den(), nastaveni.cas_dne(DEN, "22:00"), CONFIG, [nastaveni.cas_dne(DEN, "09:30")])
    assert o["konec"] == "PRED_ZPRAVOU" and o["cas_konce"].startswith("2026-12-16T09:30")
    o = simulace.novy_obchod(_obchod(entry=2640.5, sl=2638.0, tp1=2648.0), nastaveni.cas_dne(DEN, "09:11"), CONFIG, "x")
    simulace.simuluj(o, _sweep_den(), nastaveni.cas_dne(DEN, "22:00"), CONFIG, [])
    assert o["konec"] == "NEVYPLNENO"


def test_simulace_sell_sl():
    o = simulace.novy_obchod(_obchod(smer="SELL", typ_prikazu="MARKET", entry=2647.0, sl=2649.0, tp1=2645.0,
                                     tp2=2641.0), nastaveni.cas_dne(DEN, "09:11"), CONFIG, "x")
    simulace.simuluj(o, _sweep_den(), nastaveni.cas_dne(DEN, "22:00"), CONFIG, [])
    assert o["konec"] == "SL" and simulace.vysledek(o, CONFIG)["R"] < -0.9


# ---------- replay ----------

class FalesnyBeh:
    volani = []

    def __init__(self, skill, slozka, config, koren=None, dodatek="", spotreba=None):
        self.skill, self.slozka, self.dodatek = skill, slozka, dodatek
        FalesnyBeh.volani.append((skill, dodatek))

    def pockej(self):
        z = lambda n, o: (self.slozka / n).write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")
        assert "SLOZKA=journal/2026-12-16" in self.dodatek and "DATA=vystupy/2026-12-16" in self.dodatek
        if self.skill == "agresivni-rano":
            z("plan.json", {"verdikt_dne": "OBCHODOVAT", "shrnuti": "Zlato u PDL.",
                            "watchlist": [{"symbol": "XAUUSD", "bias": "BYCI", "proc": "test", "modely": ["A"]}]})
            (self.slozka / "urovne.json").write_text(json.dumps(UROVEN) + "", encoding="utf-8")
        else:
            udalost = json.loads((self.slozka / "udalost.json").read_text(encoding="utf-8"))
            data = self.slozka.parents[2] / udalost["data"]
            assert (data / "souhrn.md").exists() and (data / "ohlc" / "XAUUSD_5m.csv").exists()
            posledni = pd.read_csv(data / "ohlc" / "XAUUSD_1m.csv")["cas"].iloc[-1]
            assert posledni < f"2026-12-16 {udalost['cas']}"                    # žádná budoucnost
            if udalost["typ"] == "kandidat":
                a = _obchod(typ_prikazu="MARKET", verdikt="NAVRH", model="A", kvalita="B", riziko_pct=0.5, loty=0.13,
                            kratke_proc="sweep PDL", co_se_stalo=["09:02 sweep 2643.0"])
                z("analytik.json", a)
                z("kritik.json", {"rozhodnuti": "ANO", "porusene": [], "duvod": "ok", "text": "🟠 XAUUSD BUY"})
                z("signal.json", {"stav": "ANO", "obchod": a, "text": "🟠 XAUUSD BUY"})
            else:
                z("analytik.json", {"verdikt": "NIC", "symbol": "XAUUSD", "kratke_proc": "nic dalšího"})
                z("signal.json", {"stav": "NIC"})
        return {"ok": True, "trvani_s": 150, "usd": 0.4, "chyba": None, "modely": {}, "zamitnuta_opravneni": []}


def _data_replaye():
    return {"XAUUSD": _sweep_den(), "EURUSD": _klidna_historie(1.05, 0.00005, 2)}


def test_replay_s_ai_do_html(tmp_path, monkeypatch):
    kopie = tmp_path / "kopie"
    monkeypatch.setattr(replay, "izolovana_kopie", lambda den, koren: kopie)
    FalesnyBeh.volani = []
    r = replay.ReplayAgresivni(DEN, _data_replaye(), {}, CONFIG, False, koren=tmp_path, beh=FalesnyBeh,
                               vypis=lambda *_: None)
    r.prubeh()
    cesta = r.zapis()
    skilly = [s for s, _ in FalesnyBeh.volani]
    assert skilly[0] == "agresivni-rano" and "agresivni-setup" in skilly
    assert r.watchlist == ["XAUUSD"]
    assert len(r.obchody) == 1
    o = r.obchody[0]
    assert o["kdy"].startswith("2026-12-16T09:13")              # kandidát 09:10 + 150 s analýzy
    assert simulace.vysledek(o, CONFIG)["konec"] == "TP2"
    # po obchodu je cíl splněn → kontrolní buzení se nespouští
    assert any(d["udalost"].startswith("kontrolní") and d["duvod"] == "cíl obchodů splněn" for d in r.detektor_log)
    html = cesta.read_text(encoding="utf-8")
    for co in ("Agresivní verze A1", "XAUUSD", "TP2", "sweep PDL", "data:image/png;base64", "Zlato u PDL."):
        assert co in html
    assert (r.zaznam / "souhrn.json").exists() and (r.zaznam / "prubeh.log").exists()


def test_replay_bez_trhu_s_daty_a_kontrolni_buzeni(tmp_path, monkeypatch):
    """Bez kandidátů tým nespí: kontrolní buzení v 10:00 (watchlist celý), pak 14:30 a 16:15."""
    kopie = tmp_path / "kopie"
    monkeypatch.setattr(replay, "izolovana_kopie", lambda den, koren: kopie)

    class Nic(FalesnyBeh):
        def pockej(self):
            z = lambda n, o: (self.slozka / n).write_text(json.dumps(o), encoding="utf-8")
            if self.skill == "agresivni-rano":
                z("plan.json", {"verdikt_dne": "OBCHODOVAT", "watchlist": [{"symbol": "EURUSD"}]})
                z("urovne.json", [])
            else:
                z("analytik.json", {"verdikt": "NIC", "symbol": "EURUSD", "kratke_proc": "nic"})
                z("signal.json", {"stav": "NIC"})
            return {"ok": True, "trvani_s": 60, "usd": 0.1, "chyba": None, "modely": {}, "zamitnuta_opravneni": []}

    r = replay.ReplayAgresivni(DEN, {"EURUSD": _klidna_historie(1.05, 0.00005, 2)}, {}, CONFIG, False,
                               koren=tmp_path, beh=Nic, vypis=lambda *_: None)
    r.prubeh()
    assert [b["cas"] for b in r.buzeni] == ["10:00", "14:30", "16:15"]
    assert all(b["udalost"]["typ"] == "kontrola" for b in r.buzeni)
    assert "Žádný signál ANO" in r.zapis().read_text(encoding="utf-8")


def test_replay_bez_ai_mechanicky(tmp_path):
    r = replay.ReplayAgresivni(DEN, _data_replaye(), {}, CONFIG, True, koren=tmp_path, vypis=lambda *_: None)
    r.prubeh()
    mech = [b for b in r.buzeni if b.get("mechanicky")]
    assert mech and all(b["udalost"]["typ"] == "kandidat" for b in mech)
    assert all("vysledek" in b["mechanicky"] for b in mech)
    assert "bez AI" in r.zapis().read_text(encoding="utf-8")


def test_replay_vikend_jen_krypto(tmp_path):
    idx = pd.date_range("2026-11-10", "2026-12-19 21:59", freq="1min", tz="UTC")
    c = 90000 + np.cumsum(np.random.default_rng(3).normal(0, 5, len(idx)))
    btc = pd.DataFrame({"open": c, "high": c + 5, "low": c - 5, "close": c}, index=idx)
    data = {"BTCUSD": btc, "EURUSD": _klidna_historie(1.05, 0.00005, 2)}
    r = replay.ReplayAgresivni(date(2026, 12, 19), data, {}, CONFIG, True, koren=tmp_path, vypis=lambda *_: None)
    assert list(r.data) == ["BTCUSD"]
    r.prubeh()
    assert r.zapis().exists()
