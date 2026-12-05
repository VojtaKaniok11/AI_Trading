"""Syntetický DXY z 1m svíček (vzorec ICE). Vyšší TF se agregují z 1m."""
import pandas as pd

KONSTANTA = 50.14348112
VAHY = {"EURUSD": -0.576, "USDJPY": 0.136, "GBPUSD": -0.119,
        "USDCAD": 0.091, "USDSEK": 0.042, "USDCHF": 0.036}


def spocitej(m1: dict[str, pd.DataFrame]) -> pd.DataFrame | None:
    """Vrátí 1m DXY, nebo None, když některý pár chybí (pak se DXY vypíná).

    high/low jsou jen odhad (širší než skutečnost): extrémy párů nenastaly ve stejnou vteřinu.
    """
    if any(par not in m1 or m1[par].empty for par in VAHY):
        return None
    index = None
    for par in VAHY:
        index = m1[par].index if index is None else index.intersection(m1[par].index)

    def vzorec(sloupec_zaporne: str, sloupec_kladne: str) -> pd.Series:
        hodnota = pd.Series(KONSTANTA, index=index)
        for par, vaha in VAHY.items():
            sloupec = sloupec_zaporne if vaha < 0 else sloupec_kladne
            hodnota *= m1[par].loc[index, sloupec] ** vaha
        return hodnota

    vysledek = pd.DataFrame({
        "open": vzorec("open", "open"),
        "high": vzorec("low", "high"),
        "low": vzorec("high", "low"),
        "close": vzorec("close", "close"),
    }, index=index)
    vysledek["high"] = vysledek[["high", "open", "close"]].max(axis=1)
    vysledek["low"] = vysledek[["low", "open", "close"]].min(axis=1)
    return vysledek
