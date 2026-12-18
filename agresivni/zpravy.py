"""Kalendář pro agresivní verzi: Red Folder (High) + Bank Holiday pro VŠECHNY měny trhů z configu.

Zdroj je stejný ForexFactory týdenní feed jako u konzervativní verze. Feed dává jen aktuální týden,
proto se každé stažení archivuje do `vystupy/kalendar_feed/` (sdílené s konzervativním budíkem) a minulé dny se berou odtud.
"""
from datetime import date, datetime, timedelta
from pathlib import Path

from budik import kalendar as kal_budiku
from budik.config import KOREN, PRAHA
from budik.config import nacti_config as nacti_config_budiku

from . import nastaveni

NEOVERENO = "ZPRÁVY NEOVĚŘENY"


def meny_trhu(config: dict, symboly) -> list[str]:
    return sorted({m for s in symboly for m in config["trhy"][s]["meny"]})


def stahni_aktualni(koren: Path = KOREN, stahovac=kal_budiku.stahni_feed) -> str | None:
    """Stáhne aktuální týden a archivuje ho. Vrátí chybu, nebo None."""
    try:
        feed = stahovac(nacti_config_budiku()["kalendar"]["url"])
    except Exception as chyba:
        return str(chyba)
    archiv = koren / "vystupy" / "kalendar_feed" / f"{datetime.now(PRAHA).date().isoformat()}.json"
    nastaveni.zapis_json(archiv, feed)
    return None


def _feed_pro_den(den: date, koren: Path) -> tuple[list | None, str]:
    archiv = koren / "vystupy" / "kalendar_feed"
    for soubor in sorted(archiv.glob("*.json"), reverse=True) if archiv.is_dir() else []:
        feed = nastaveni.nacti_json(soubor)
        try:
            if feed and kal_budiku.pokryva_den(feed, den):
                return feed, f"ForexFactory feed stažený {soubor.stem}"
        except (KeyError, ValueError, TypeError):
            continue
    return None, NEOVERENO


def kalendar_dne(den: date, meny: list[str], koren: Path = KOREN) -> dict:
    feed, zdroj = _feed_pro_den(den, koren)
    udalosti = []
    for e in feed or []:
        try:
            if e.get("country") not in meny or e.get("impact") not in ("High", "Holiday"):
                continue
            cas = datetime.fromisoformat(e["date"]).astimezone(PRAHA)
        except (KeyError, ValueError, TypeError):
            continue
        if cas.date() != den:
            continue
        if e["country"] == "EUR" and e["impact"] == "Holiday" and not kal_budiku.svatek_eurozony(den):
            continue                # národní svátek jedné země eurozóny se nepočítá (jako konzervativní verze)
        udalosti.append({"cas": f"{cas:%H:%M}", "mena": e["country"], "impact": e["impact"],
                         "nazev": str(e.get("title", "")).strip()})
    udalosti.sort(key=lambda u: (u["cas"], u["mena"]))
    return {"datum": den.isoformat(), "zdroj": zdroj, "overeno": feed is not None, "meny": meny,
            "udalosti": [u for u in udalosti if u["impact"] == "High"],
            "bank_holiday": sorted({u["mena"] for u in udalosti if u["impact"] == "Holiday"})}


def _red(kal: dict, meny: list[str]):
    den = date.fromisoformat(kal["datum"])
    for u in kal.get("udalosti", []):
        if u["mena"] in meny:
            yield nastaveni.cas_dne(den, u["cas"]), u


def zakazano(kal: dict, cas: datetime, symbol: str, config: dict) -> str | None:
    """Název zprávy, kvůli které teď na trhu `symbol` nelze vstoupit (STRATEGY_AGRESIVNI 4.2)."""
    z = config["zpravy"]
    meny = config["trhy"][symbol]["meny"]
    if any(m in kal.get("bank_holiday", []) for m in meny) and config["trhy"][symbol]["typ"] != "krypto":
        return "Bank Holiday"
    for t, u in _red(kal, meny):
        if t - timedelta(minutes=z["nevstupovat_pred_min"]) <= cas <= t + timedelta(minutes=z["nevstupovat_po_min"]):
            return f"{u['mena']} {u['nazev']} {u['cas']}"
    return None


def casy_zavreni(kal: dict, symbol: str, config: dict) -> list[datetime]:
    """Kdy musí otevřený obchod na trhu ven (T − zavrit_pred_min)."""
    pred = timedelta(minutes=config["zpravy"]["zavrit_pred_min"])
    return sorted({t - pred for t, _ in _red(kal, config["trhy"][symbol]["meny"])})


def dalsi_zprava(kal: dict, cas: datetime, symbol: str, config: dict) -> str:
    for t, u in _red(kal, config["trhy"][symbol]["meny"]):
        if t >= cas:
            return f"{u['mena']} {u['nazev']} v {u['cas']} (za {int((t - cas).total_seconds() // 60)} min)"
    return "žádná Red Folder zpráva do konce dne"
