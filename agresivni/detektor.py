"""Detektor agresivní verze (bez AI): úrovně, ADR20 a kandidáti modelů A (sweep & reclaim) a B (break & retest).

Rozhoduje JEN o tom, zda vzbudit Analytika. Kandidát s časem `cas` vzniká výhradně ze svíček uzavřených
nejpozději v čase `cas` – výsledek na zkrácených datech je proto stejný jako na celém dni (test kauzality).
Úroveň pod cenou (sell-side) se počítá přímo, úroveň nad cenou (buy-side) zrcadlově (ceny ×−1).
"""
from dataclasses import asdict, dataclass
from datetime import date, datetime

import pandas as pd

from budik.config import PRAHA
from budik.data import agreguj

from . import nastaveni


@dataclass
class Kandidat:
    symbol: str
    uroven: str
    cena_urovne: float
    model: str              # A | B
    smer: str               # BUY | SELL
    cas: datetime           # konec potvrzující svíčky (Praha) – teprve tehdy se smí budit
    extrem: float           # extrém sweepu (A) / retestu (B) – SL za ním
    close: float            # close potvrzující svíčky
    popis: str

    def jako_dict(self) -> dict:
        d = asdict(self)
        d["cas"] = f"{self.cas.astimezone(PRAHA):%H:%M}"
        return d


# ---------- úrovně a statistiky ----------

def adr20(m1: pd.DataFrame, ted: datetime) -> float | None:
    d1 = agreguj(m1, "D1", ted).tail(20)
    return float((d1["high"] - d1["low"]).mean()) if len(d1) >= 5 else None


def struktura_1h(m1: pd.DataFrame, ted: datetime, pocet: int = 30) -> str:
    """Mechanický odhad 1H struktury z posledních dvou swingových high a low (pomůcka, rozhoduje Analytik)."""
    h1 = agreguj(m1, "1H", ted).tail(pocet)
    if len(h1) < 7:
        return "málo dat"
    hi = [float(h1["high"].iloc[i]) for i in range(1, len(h1) - 1)
          if h1["high"].iloc[i] > h1["high"].iloc[i - 1] and h1["high"].iloc[i] > h1["high"].iloc[i + 1]]
    lo = [float(h1["low"].iloc[i]) for i in range(1, len(h1) - 1)
          if h1["low"].iloc[i] < h1["low"].iloc[i - 1] and h1["low"].iloc[i] < h1["low"].iloc[i + 1]]
    if len(hi) < 2 or len(lo) < 2:
        return "nejasná"
    if hi[-1] > hi[-2] and lo[-1] > lo[-2]:
        return "býčí (HH/HL)"
    if hi[-1] < hi[-2] and lo[-1] < lo[-2]:
        return "medvědí (LH/LL)"
    return "do strany"


def auto_urovne(m1: pd.DataFrame, den: date, ted: datetime, config: dict) -> list[dict]:
    """PDH/PDL (D1 svíčka do 17:00 NY) a Asia High/Low. Pro režim bez AI a jako nápověda Analytikovi."""
    urovne = []
    d1 = agreguj(m1, "D1", ted)
    if not d1.empty:
        urovne += [{"nazev": "PDH", "cena": float(d1["high"].iloc[-1]), "strana": "buy-side"},
                   {"nazev": "PDL", "cena": float(d1["low"].iloc[-1]), "strana": "sell-side"}]
    od, do = (nastaveni.cas_dne(den, h) for h in config["seance"]["asia"])
    asia = m1[(m1.index >= od) & (m1.index < min(do, ted))]
    if not asia.empty:
        urovne += [{"nazev": "Asia High", "cena": float(asia["high"].max()), "strana": "buy-side"},
                   {"nazev": "Asia Low", "cena": float(asia["low"].min()), "strana": "sell-side"}]
    cena = float(m1[m1.index < ted]["close"].iloc[-1]) if not m1[m1.index < ted].empty else None
    # strana podle aktuální ceny (úroveň, kterou cena už překonala, by se jinak hledala obráceně)
    if cena is not None:
        for u in urovne:
            u["strana"] = "buy-side" if u["cena"] > cena else "sell-side"
    return urovne


# ---------- kandidáti ----------

def _zrcadli(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"open": -df["open"], "high": -df["low"], "low": -df["high"], "close": -df["close"]},
                        index=df.index)


def _model_a(m1, m5, cena, adr, od, ted, nast) -> tuple[datetime, float, float] | None:
    """Sell-side úroveň: knot pod úroveň, pak 5m svíčka zavře tělem zpět nad ní. Vrací (čas, extrém, close)."""
    za = m1[(m1.index >= od) & (m1["low"] < cena - nast["sweep_min_presah_adr"] * adr)]
    if za.empty:
        return None
    sweep = za.index[0]
    konec = sweep + pd.Timedelta(minutes=nast["sweep_platnost_min"])
    zacatek_5m = sweep.floor("5min")
    for start, s in m5[(m5.index >= zacatek_5m)].iterrows():
        zavreni = start + pd.Timedelta(minutes=5)
        if zavreni > konec or zavreni > ted:
            return None
        extrem = float(m1[(m1.index >= sweep) & (m1.index < zavreni)]["low"].min())
        if cena - extrem > nast["sweep_max_presah_adr"] * adr:
            return None                 # displacement, ne sweep
        if s["close"] > cena:
            return zavreni.to_pydatetime(), extrem, float(s["close"])
    return None


def _model_b(m1, m15, m5, cena, adr, od, ted, nast) -> tuple[datetime, float, float] | None:
    """Sell-side úroveň: 15m svíčka zavře tělem pod úrovní (průraz dolů), cena se vrátí k úrovni
    a 5m svíčka po retestu zavře zpět pod ní → SELL. Vrací (čas, extrém retestu, close)."""
    pruraz = m15[(m15.index >= od.floor("15min")) & (m15["close"] < cena - nast["pruraz_min_adr"] * adr)]
    if pruraz.empty:
        return None
    t_pruraz = pruraz.index[0] + pd.Timedelta(minutes=15)
    if t_pruraz > ted:
        return None
    tol = nast["retest_tolerance_adr"] * adr
    konec = t_pruraz + pd.Timedelta(minutes=nast["retest_platnost_min"])
    po = m1[(m1.index >= t_pruraz) & (m1.index + pd.Timedelta(minutes=1) <= min(konec, ted))]
    dotyk = po[po["high"] >= cena - tol]
    if dotyk.empty:
        return None
    t_dotyk = dotyk.index[0]
    # selhaný průraz: tělo 15m zpět nad úrovní dřív než retest → model B neplatí
    zpet = m15[(m15.index >= t_pruraz) & (m15.index + pd.Timedelta(minutes=15) <= t_dotyk + pd.Timedelta(minutes=1))]
    if (zpet["close"] > cena + tol).any():
        return None
    for start, s in m5[m5.index >= t_dotyk.floor("5min")].iterrows():
        zavreni = start + pd.Timedelta(minutes=5)
        if zavreni > ted or zavreni > t_dotyk + pd.Timedelta(minutes=30):
            return None
        if s["close"] > cena + tol:
            return None                 # cena se vrátila nad úroveň – průraz selhal
        if s["close"] < cena and s["close"] < s["open"]:
            extrem = float(m1[(m1.index >= t_dotyk) & (m1.index < zavreni)]["high"].max())
            return zavreni.to_pydatetime(), extrem, float(s["close"])
    return None


def kandidati(symbol: str, m1: pd.DataFrame, urovne: list[dict], ted: datetime, config: dict,
              od: datetime | None = None) -> list[Kandidat]:
    """Všichni kandidáti na úrovních trhu `symbol`, kteří jsou k času `ted` potvrzení (nejvýš A a B na úroveň)."""
    nast = config["detektor"]
    ted_ts = pd.Timestamp(ted).tz_convert("UTC")
    m1 = m1[m1.index + pd.Timedelta(minutes=1) <= ted_ts]
    if m1.empty:
        return []
    adr = adr20(m1, ted)
    if not adr:
        return []
    den = ted.astimezone(PRAHA).date()
    od_ts = pd.Timestamp(od or nastaveni.cas_dne(den, nast["start"])).tz_convert("UTC")
    vysledek = []
    for u in urovne:
        if u.get("symbol", symbol) != symbol:
            continue
        modely = u.get("modely") or ["A", "B"]
        nad = u["strana"] == "buy-side"
        znak = -1 if nad else 1
        data = _zrcadli(m1) if nad else m1
        m5, m15 = agreguj(data, "5m", ted_ts), agreguj(data, nast["pruraz_tf"], ted_ts)
        cena = znak * float(u["cena"])
        if "A" in modely and (a := _model_a(data, m5, cena, adr, od_ts, ted_ts, nast)):
            cas, extrem, close = a
            smer = "SELL" if nad else "BUY"
            vysledek.append(Kandidat(symbol, u["nazev"], float(u["cena"]), "A", smer, cas.astimezone(PRAHA),
                                     znak * extrem, znak * close,
                                     f"sweep {u['nazev']} {u['cena']} a 5m close zpět ({znak * close:g})"))
        if "B" in modely and (b := _model_b(data, m15, m5, cena, adr, od_ts, ted_ts, nast)):
            cas, extrem, close = b
            smer = "BUY" if nad else "SELL"
            vysledek.append(Kandidat(symbol, u["nazev"], float(u["cena"]), "B", smer, cas.astimezone(PRAHA),
                                     znak * extrem, znak * close,
                                     f"průraz {u['nazev']} {u['cena']} ({nast['pruraz_tf']}), retest a 5m close "
                                     f"ve směru průrazu ({znak * close:g})"))
    return sorted(vysledek, key=lambda k: k.cas)


def mechanicky_obchod(k: Kandidat, adr: float, config: dict) -> dict:
    """Papírový obchod bez AI (režim --bez-ai a srovnání): MARKET po potvrzení, SL za extrém + rezerva, TP1 1R, TP2 2R."""
    znak = 1 if k.smer == "BUY" else -1
    rezerva = max(2 * nastaveni.spread(config, k.symbol), 0.02 * adr)
    entry = k.close
    sl = k.extrem - znak * rezerva
    r = abs(entry - sl)
    z = lambda c: nastaveni.zaokrouhli(config, k.symbol, c)
    return {"symbol": k.symbol, "smer": k.smer, "typ_prikazu": "MARKET", "entry": z(entry), "sl": z(sl),
            "tp1": z(entry + znak * r), "tp2": z(entry + 2 * znak * r), "model": k.model, "kvalita": "mechanicky"}

