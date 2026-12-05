"""Zdroj dat (MT5, jen čtení), ukládání 1m svíček do SQLite a agregace na vyšší TF.

Svíčky: index = začátek svíčky v UTC, sloupce open/high/low/close, jen UZAVŘENÉ.
Pozor: demo symboly OANDA TMS mají umělý spread 2400 bodů. Svíčky odpovídají středu,
proto se z ticku nikdy nebere samotný bid/ask, jen jejich střed.
"""
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from .config import KOREN, NEW_YORK, PRAHA, nacti_config

SLOUPCE = ["open", "high", "low", "close"]
MINUTY = {"1m": 1, "5m": 5, "15m": 15, "1H": 60, "4H": 240, "D1": 1440}


class ChybaDat(Exception):
    pass


# ---------- časy ----------

def server_na_utc(sekundy, zona: str = "Europe/Warsaw", posun_h=None) -> pd.DatetimeIndex:
    """MT5 vrací 'epochu' v čase serveru (nástěnné hodiny). Převede na skutečné UTC."""
    naivni = pd.to_datetime(pd.Series(sekundy, dtype="int64"), unit="s")
    if posun_h is not None:
        return pd.DatetimeIndex(naivni - pd.Timedelta(hours=posun_h)).tz_localize("UTC")
    # přechody času jsou o víkendu, kdy trh nejede
    return pd.DatetimeIndex(naivni).tz_localize(
        zona, ambiguous=False, nonexistent="shift_forward").tz_convert("UTC")


def utc_na_server(cas: datetime, zona: str = "Europe/Warsaw", posun_h=None) -> datetime:
    """Opačný převod pro dotazy do MT5 (nástěnný čas serveru označený jako UTC)."""
    if posun_h is not None:
        return cas.astimezone(timezone.utc) + timedelta(hours=posun_h)
    return cas.astimezone(ZoneInfo(zona)).replace(tzinfo=timezone.utc)


def bid_ask(cena: float, spread_pip: float) -> tuple[float, float]:
    """Cena svíčky je střed; spread je odhad z config.obchod.spread_odhad_pip."""
    pul = spread_pip * 0.0001 / 2
    return round(cena - pul, 6), round(cena + pul, 6)


# ---------- agregace ----------

def agreguj(m1: pd.DataFrame, tf: str, ted: datetime | None = None) -> pd.DataFrame:
    """Z 1m svíček udělá vyšší TF. Vrací jen svíčky uzavřené k času `ted`.

    4H a D1 jsou zarovnané na 17:00 New York (stejně jako uzavření denní svíčky).
    Denní svíčka má v indexu čas svého otevření (17:00 NY předchozího dne).
    """
    ted = pd.Timestamp(ted or datetime.now(timezone.utc)).tz_convert("UTC")
    if m1.empty:
        return m1[SLOUPCE]
    m1 = m1[m1.index + pd.Timedelta(minutes=1) <= ted]
    if tf == "1m":
        return m1[SLOUPCE]
    if tf in ("4H", "D1"):
        # posun o 7 h: 17:00 NY se stane půlnocí
        mistni = m1.index.tz_convert(NEW_YORK).tz_localize(None) + pd.Timedelta(hours=7)
        krok = "D" if tf == "D1" else "4h"
        zacatek = mistni.floor(krok)

        def zpet(x):
            return (x - pd.Timedelta(hours=7)).tz_localize(
                NEW_YORK, ambiguous=True, nonexistent="shift_forward").tz_convert("UTC")

        klic = zpet(zacatek)
        konec = zpet(zacatek + pd.Timedelta(minutes=MINUTY[tf]))
    else:
        klic = m1.index.floor(f"{MINUTY[tf]}min")
        konec = klic + pd.Timedelta(minutes=MINUTY[tf])
    uzavrene = konec <= ted
    vysledek = m1[uzavrene].groupby(klic[uzavrene]).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"})
    vysledek.index.name = "cas"
    return vysledek


def diry(m1: pd.DataFrame, min_minut: int = 3) -> list[tuple]:
    """Mezery delší než `min_minut` mimo víkend: (poslední svíčka před, první po)."""
    if len(m1) < 2:
        return []
    rozdily = m1.index.to_series().diff()
    nalez = []
    for konec, delta in rozdily[rozdily > pd.Timedelta(minutes=min_minut)].items():
        zacatek = konec - delta
        z, k = zacatek.tz_convert(NEW_YORK), konec.tz_convert(NEW_YORK)
        vikend = z.weekday() == 4 and k.weekday() in (6, 0)
        if not vikend:
            nalez.append((zacatek, konec))
    return nalez


# ---------- SQLite ----------

class Sklad:
    def __init__(self, cesta: Path = KOREN / "data" / "ceny.sqlite"):
        if str(cesta) != ":memory:":
            Path(cesta).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(cesta)
        self.db.execute("CREATE TABLE IF NOT EXISTS m1 (par TEXT, cas INTEGER, open REAL, "
                        "high REAL, low REAL, close REAL, PRIMARY KEY (par, cas))")

    def uloz(self, par: str, df: pd.DataFrame) -> None:
        radky = [(par, int(cas.timestamp()), *map(float, hodnoty))
                 for cas, hodnoty in zip(df.index, df[SLOUPCE].to_numpy())]
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO m1 VALUES (?,?,?,?,?,?)", radky)

    def posledni_cas(self, par: str) -> datetime | None:
        (t,) = self.db.execute("SELECT MAX(cas) FROM m1 WHERE par=?", (par,)).fetchone()
        return None if t is None else datetime.fromtimestamp(t, timezone.utc)

    def nacti(self, par: str, od: datetime, do: datetime) -> pd.DataFrame:
        df = pd.read_sql_query(
            "SELECT cas, open, high, low, close FROM m1 WHERE par=? AND cas>=? AND cas<? ORDER BY cas",
            self.db, params=(par, int(od.timestamp()), int(do.timestamp())))
        df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("cas"), unit="s", utc=True), name="cas")
        return df


# ---------- MT5 ----------

class ZdrojMT5:
    """Jen čte data z běžícího terminálu. Žádné obchodní příkazy."""

    def __init__(self, config: dict, sklad: Sklad | None = None):
        import MetaTrader5 as mt5

        self.mt5 = mt5
        d = config["data"]
        self.symboly = d["mt5_symboly"]
        self.zona = d.get("mt5_cas_serveru", "Europe/Warsaw")
        posun = d.get("mt5_posun_serveru_h", "auto")
        self.posun_h = None if posun == "auto" else float(posun)
        self.sklad = sklad or Sklad()

    def pripoj(self) -> None:
        if not self.mt5.initialize():
            raise ChybaDat(f"MT5 se nepřipojil: {self.mt5.last_error()}")
        info = self.mt5.terminal_info()
        if info is None or not info.connected:
            raise ChybaDat("MT5 terminál není připojený k serveru")
        for symbol in self.symboly.values():
            self.mt5.symbol_select(symbol, True)

    def odpoj(self) -> None:
        self.mt5.shutdown()

    def posun_serveru_h(self) -> float:
        """Aktuální posun času serveru proti UTC v hodinách (podle nastavení)."""
        ted = datetime.now(timezone.utc)
        return (utc_na_server(ted, self.zona, self.posun_h) - ted).total_seconds() / 3600

    def posun_z_ticku_h(self, par: str = "EURUSD") -> float | None:
        """Posun změřený z ticku; None, když tick není čerstvý (zavřený trh)."""
        tick = self.mt5.symbol_info_tick(self.symboly[par])
        if tick is None:
            return None
        rozdil = (tick.time - datetime.now(timezone.utc).timestamp()) / 3600
        return round(rozdil) if abs(rozdil - round(rozdil)) < 2 / 60 else None

    def _prevod(self, rates) -> pd.DataFrame:
        if rates is None or len(rates) == 0:
            return pd.DataFrame(columns=SLOUPCE, index=pd.DatetimeIndex([], tz="UTC", name="cas"))
        df = pd.DataFrame(rates)
        df.index = server_na_utc(df["time"].to_numpy(), self.zona, self.posun_h).rename("cas")
        df = df[SLOUPCE]
        return df[df.index + pd.Timedelta(minutes=1) <= pd.Timestamp.now(tz="UTC")]

    def stahni(self, par: str, od: datetime, do: datetime) -> pd.DataFrame:
        rates = self.mt5.copy_rates_range(
            self.symboly[par], self.mt5.TIMEFRAME_M1,
            utc_na_server(od, self.zona, self.posun_h), utc_na_server(do, self.zona, self.posun_h))
        if rates is None:
            raise ChybaDat(f"{par}: MT5 nevrátil data {self.mt5.last_error()}")
        return self._prevod(rates)

    def aktualizuj(self, par: str, dni: int = 45) -> None:
        """Doplní SKLAD od poslední uložené svíčky (i po výpadku)."""
        ted = datetime.now(timezone.utc)
        posledni = self.sklad.posledni_cas(par)
        od = ted - timedelta(days=dni) if posledni is None else posledni - timedelta(minutes=30)
        if posledni is not None:
            # díra v posledních dnech (terminál ještě neměl historii) → stáhnout znovu od ní
            mezery = diry(self.sklad.nacti(par, ted - timedelta(days=4), ted), 30)
            if mezery:
                od = min(od, mezery[0][0].to_pydatetime())
        self.sklad.uloz(par, self.stahni(par, od, ted + timedelta(minutes=1)))

    # --- společné rozhraní zdroje ---

    def posledni_svicky(self, par: str, tf: str = "1m", pocet: int = 100) -> pd.DataFrame:
        self.aktualizuj(par)
        ted = datetime.now(timezone.utc)
        # rezerva na víkendy a díry
        dni = pocet * MINUTY[tf] / 1440 * 1.6 + 4
        return agreguj(self.sklad.nacti(par, ted - timedelta(days=dni), ted), tf, ted).tail(pocet)

    def historie(self, par: str, od: datetime, do: datetime, tf: str = "1m") -> pd.DataFrame:
        self.sklad.uloz(par, self.stahni(par, od, do))
        return agreguj(self.sklad.nacti(par, od, do), tf, min(do, datetime.now(timezone.utc)))

    def aktualni_cena(self, par: str) -> tuple[float, datetime]:
        """Střed ticku (odpovídá svíčkám) a jeho čas v UTC."""
        tick = self.mt5.symbol_info_tick(self.symboly[par])
        if tick is None:
            raise ChybaDat(f"{par}: chybí tick")
        cas = server_na_utc([tick.time], self.zona, self.posun_h)[0].to_pydatetime()
        return round((tick.bid + tick.ask) / 2, 5), cas


def vytvor_zdroj(config: dict):
    if config["data"]["zdroj"] != "mt5":
        raise ChybaDat("Postavený je jen zdroj 'mt5' (OANDA REST nemá EU účet).")
    zdroj = ZdrojMT5(config)
    zdroj.pripoj()
    return zdroj


# ---------- test kroku 1 ----------

def main() -> None:
    from . import dxy

    config = nacti_config()
    zdroj = vytvor_zdroj(config)
    try:
        print(f"Posun serveru: nastaveno {zdroj.posun_serveru_h():+.0f} h, "
              f"z ticku {zdroj.posun_z_ticku_h()} h")
        for par in config["data"]["pary"]:
            zdroj.aktualizuj(par)
        ted = datetime.now(timezone.utc)
        od = ted - timedelta(days=45)
        m1 = {par: zdroj.sklad.nacti(par, od, ted) for par in config["data"]["pary"]}
        index = dxy.spocitej(m1)
        for par, df in m1.items():
            posledni_den = df[df.index > ted - timedelta(hours=24)]
            print(f"{par}: {len(df)} svíček, díry za 24 h: {len(diry(posledni_den))}")
        vystup = KOREN / "data" / "test-krok1"
        vystup.mkdir(parents=True, exist_ok=True)
        for nazev, df, mist in (("EURUSD", m1["EURUSD"], 5), ("DXY", index, 3)):
            if df is None:
                print("DXY: chybí některý pár")
                continue
            posledni = df.tail(100).copy()
            posledni.index = posledni.index.tz_convert(PRAHA).strftime("%Y-%m-%d %H:%M")
            posledni.round(mist).to_csv(vystup / f"{nazev}_1m.csv", index_label="cas")
            print(f"\n{nazev} – posledních 10 z {len(posledni)} (čas Prague)")
            print(posledni.tail(10).round(mist).to_string())
        print("\nDenní svíčky EURUSD (otevření v čase Prague):")
        d1 = agreguj(m1["EURUSD"], "D1", ted).tail(4)
        d1.index = d1.index.tz_convert(PRAHA).strftime("%a %d.%m %H:%M")
        print(d1.to_string())
        print(f"\nCSV (100 svíček): {vystup}")
    finally:
        zdroj.odpoj()


if __name__ == "__main__":
    main()
