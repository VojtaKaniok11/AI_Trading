"""ForexFactory feed: Red Folder + Bank Holiday pro EUR/USD, zakázaná okna (SPEC 3.6)."""
import argparse
import json
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

from .config import KOREN, PRAHA, nacti_config

MENY = ("EUR", "USD")
DOPADY = ("High", "Holiday")
PRED_MIN, PO_MIN = 30, 10          # STRATEGY 2.2
FORMAT = "%Y-%m-%dT%H:%M"


def stahni_feed(url: str, pokusy: int = 3, pauza_s: float = 5) -> list[dict]:
    chyba = None
    for pokus in range(pokusy):
        try:
            odpoved = requests.get(url, timeout=20, headers={"User-Agent": "calendar-client/1.0"})
            odpoved.raise_for_status()
            data = odpoved.json()
            if not isinstance(data, list) or not data:
                raise ValueError("feed je prázdný nebo má jiný tvar")
            return data
        except (requests.RequestException, ValueError) as e:
            chyba = e
            if pokus < pokusy - 1:
                time.sleep(pauza_s)
    raise RuntimeError(f"stažení selhalo {pokusy}×: {chyba}")


def velikonocni_nedele(rok: int) -> date:
    a, b, c = rok % 19, rok // 100, rok % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    l = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    mesic, den = divmod(h + l - 7 * ((a + 11 * h + 22 * l) // 451) + 114, 31)
    return date(rok, mesic, den + 1)


def svatek_eurozony(den: date) -> bool:
    """Dny, kdy je zavřený systém TARGET (ECB), tedy svátek celé eurozóny."""
    nedele = velikonocni_nedele(den.year)
    return ((den.month, den.day) in ((1, 1), (5, 1), (12, 25), (12, 26))
            or den in (nedele - timedelta(days=2), nedele + timedelta(days=1)))


def vyber(feed: list[dict]) -> list[dict]:
    """EUR/USD High + Holiday, čas v Praze, seřazené. Národní svátky v eurozóně se vynechávají."""
    udalosti = []
    for e in feed:
        if e.get("country") not in MENY or e.get("impact") not in DOPADY:
            continue
        cas = datetime.fromisoformat(e["date"]).astimezone(PRAHA)
        if e["country"] == "EUR" and e["impact"] == "Holiday" and not svatek_eurozony(cas.date()):
            continue
        nazev = e["title"].strip()
        udalosti.append({"cas_dt": cas, "mena": e["country"], "impact": e["impact"], "nazev": nazev,
                         "fomc": "FOMC" in nazev or "Federal Funds Rate" in nazev})
    return sorted(udalosti, key=lambda u: (u["cas_dt"], u["mena"], u["nazev"]))


def pokryva_den(feed: list[dict], den: date) -> bool:
    """Feed má jen jeden týden (neděle–sobota); ověří, že v něm `den` leží."""
    prvni = min(datetime.fromisoformat(e["date"]).astimezone(PRAHA).date() for e in feed)
    nedele = prvni - timedelta(days=(prvni.weekday() + 1) % 7)
    return nedele <= den <= nedele + timedelta(days=6)


def zakazana_okna(udalosti_dne: list[dict]) -> list[list[str]]:
    """T−30 … T+10 pro každý čas Red Folder zprávy (zprávy ve stejný čas dohromady)."""
    podle_casu: dict[datetime, list[str]] = {}
    for u in udalosti_dne:
        if u["impact"] == "High":
            podle_casu.setdefault(u["cas_dt"], []).append(f"{u['mena']} {u['nazev']}")
    return [[f"{t - timedelta(minutes=PRED_MIN):%H:%M}", f"{t + timedelta(minutes=PO_MIN):%H:%M}", ", ".join(nazvy)]
            for t, nazvy in sorted(podle_casu.items())]


def sestav(feed: list[dict], ted: datetime, zdroj: str) -> dict:
    ted = ted.astimezone(PRAHA)
    if not pokryva_den(feed, ted.date()):
        raise RuntimeError("feed neobsahuje dnešní datum (starý týden)")
    dnes = [u for u in vyber(feed) if u["cas_dt"].date() == ted.date()]
    return {
        "datum": ted.date().isoformat(),
        "stazeno": ted.strftime(FORMAT),
        "zdroj": zdroj,
        "udalosti": [{"cas": f"{u['cas_dt']:%H:%M}", "mena": u["mena"], "impact": u["impact"],
                      "nazev": u["nazev"], "fomc": u["fomc"]} for u in dnes],
        "zakazana_okna": zakazana_okna(dnes),
        "bank_holiday": [f"{u['mena']}: {u['nazev']}" for u in dnes if u["impact"] == "Holiday"],
        "chyba": None,
    }


def platnost(kal: dict | None, ted: datetime, max_stari_min: int) -> tuple[bool, str]:
    """(platný, důvod). Platný = z dneška, ne starší než max_stari_min, bez chyby."""
    if not kal:
        return False, "kalendář chybí"
    if kal.get("chyba"):
        return False, f"chyba stažení: {kal['chyba']}"
    ted = ted.astimezone(PRAHA)
    if kal.get("datum") != ted.date().isoformat():
        return False, f"není z dneška ({kal.get('datum')})"
    try:
        stazeno = datetime.strptime(kal["stazeno"], FORMAT).replace(tzinfo=PRAHA)
    except (KeyError, TypeError, ValueError):
        return False, "chybí čas stažení"
    stari = (ted - stazeno).total_seconds() / 60
    if stari > max_stari_min or stari < -5:
        return False, f"stažen {kal['stazeno']}, starší než {max_stari_min} min nebo z budoucnosti"
    return True, "platný"


def zakazane_okno(kal: dict, cas: datetime) -> str | None:
    """Název zprávy, v jejímž zakázaném okně `cas` leží (krajní minuty včetně), jinak None."""
    hm = f"{cas.astimezone(PRAHA):%H:%M}"
    for od, do, nazev in kal.get("zakazana_okna", []):
        if od <= hm <= do:
            return nazev
    return None


def cesta_dne(den: date, koren: Path = KOREN) -> Path:
    return koren / "journal" / den.isoformat() / "kalendar.json"


def _nacti(cesta: Path) -> dict | None:
    try:
        return json.loads(cesta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def obnov(config: dict, ted: datetime | None = None, vynutit: bool = False,
          koren: Path = KOREN, stahovac=stahni_feed) -> dict:
    """Vrátí dnešní kalendář; stáhne ho, jen když je poslední pokus starší než obnova_min.

    Po neúspěchu zůstanou události z posledního dobrého stažení (kvůli varování),
    ale `chyba` je vyplněná, takže kalendář je neplatný.
    """
    ted = (ted or datetime.now(PRAHA)).astimezone(PRAHA)
    nastaveni = config["kalendar"]
    cesta = cesta_dne(ted.date(), koren)
    stary = _nacti(cesta)
    if stary and not vynutit:
        pokus = datetime.strptime(stary.get("posledni_pokus") or stary["stazeno"], FORMAT).replace(tzinfo=PRAHA)
        if ted - pokus < timedelta(minutes=nastaveni["obnova_min"]):
            return stary
    try:
        feed = stahovac(nastaveni["url"])
        kal = sestav(feed, ted, nastaveni["url"])
        archiv = koren / "vystupy" / "kalendar_feed" / f"{ted.date().isoformat()}.json"
        archiv.parent.mkdir(parents=True, exist_ok=True)
        archiv.write_text(json.dumps(feed, ensure_ascii=False), encoding="utf-8")   # pro replay
    except (RuntimeError, KeyError, ValueError, TypeError) as e:
        kal = stary or {"datum": ted.date().isoformat(), "stazeno": None, "zdroj": nastaveni["url"],
                        "udalosti": [], "zakazana_okna": [], "bank_holiday": []}
        kal["chyba"] = str(e)
    kal["posledni_pokus"] = ted.strftime(FORMAT)
    cesta.parent.mkdir(parents=True, exist_ok=True)
    cesta.write_text(json.dumps(kal, ensure_ascii=False, indent=2), encoding="utf-8")
    return kal


def main() -> None:
    parser = argparse.ArgumentParser(description="Stáhne a zobrazí kalendář")
    parser.add_argument("--vynutit", action="store_true", help="stáhnout i když je čerstvý")
    args = parser.parse_args()
    config = nacti_config()
    ted = datetime.now(PRAHA)
    kal = obnov(config, ted, args.vynutit)
    ok, duvod = platnost(kal, ted, config["kalendar"]["max_stari_min"])
    print(f"Dnes ({cesta_dne(ted.date())}):")
    print(json.dumps(kal, ensure_ascii=False, indent=2))
    print(f"\nPlatnost teď {ted:%H:%M}: {'PLATNÝ' if ok else 'NEPLATNÝ'} – {duvod}")
    archiv = KOREN / "vystupy" / "kalendar_feed" / f"{ted.date().isoformat()}.json"
    feed = _nacti(archiv)
    if feed:
        print("\nTýden EUR/USD High + Holiday (Prague):")
        for u in vyber(feed):
            print(f"  {u['cas_dt']:%a %d.%m %H:%M} {u['mena']} {u['impact']:7} {u['nazev']}{'  [FOMC]' if u['fomc'] else ''}")


if __name__ == "__main__":
    main()
