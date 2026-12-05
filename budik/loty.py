"""Výpočet lotů (SPEC 5). `python budik/loty.py --entry 1.08420 --sl 1.08305 --riziko 0.5 [--zustatek 10000]`

Spread do výpočtu nevstupuje. U účtu v EUR se hodnota pipu přepočítává cenou `entry`,
takže stejné vstupy dají Analytikovi i Kritikovi vždy stejný výsledek.
"""
if __package__ in (None, ""):
    from _skript import jako_modul
    jako_modul("budik.loty")

import argparse
import json
import math
import sys
from pathlib import Path

from .config import KOREN, nacti_config

PIP = 0.0001
UCET = KOREN / "config" / "ucet.json"


def spocitej(entry: float, sl: float, riziko_pct: float, ucet: dict, max_riziko_pct: float = 1.0) -> dict:
    strop = min(max_riziko_pct, 1.0)
    if not 0 < riziko_pct <= strop:
        raise ValueError(f"riziko {riziko_pct} % není povoleno (musí být nad 0 a nejvýš {strop} %)")
    zustatek = float(ucet["zustatek"])
    if zustatek <= 0 or entry <= 0 or sl <= 0:
        raise ValueError("zůstatek, entry i SL musí být kladné")
    sl_pipy = round(abs(entry - sl) / PIP, 1)
    if sl_pipy == 0:
        raise ValueError("SL je stejný jako entry")

    hodnota_usd = ucet.get("kontrakt", 100000) * PIP
    if ucet["mena"] == "USD":
        hodnota = hodnota_usd
    elif ucet["mena"] == "EUR":
        hodnota = hodnota_usd / entry
    else:
        raise ValueError(f"měna účtu {ucet['mena']} není podporovaná (jen EUR a USD)")

    riziko = zustatek * riziko_pct / 100
    krok = ucet.get("krok", 0.01)
    # round před floor: aby se z přesných 0,43 nestalo 0,42 kvůli desetinné aritmetice
    loty = round(math.floor(round(riziko / (sl_pipy * hodnota) / krok, 9)) * krok, 2)
    vysledek = {"loty": loty, "riziko_castka": round(riziko, 2), "sl_pipy": sl_pipy,
                "hodnota_pipu": round(hodnota, 4), "skutecne_riziko": round(loty * sl_pipy * hodnota, 2),
                "mena": ucet["mena"]}
    if loty < ucet.get("min_lot", 0.01):
        vysledek |= {"loty": 0, "skutecne_riziko": 0, "hlaska": "SL moc daleko pro toto riziko"}
    return vysledek


def main(argv: list[str] | None = None, cesta_uctu: Path = UCET) -> int:
    parser = argparse.ArgumentParser(description="Výpočet lotů EURUSD")
    parser.add_argument("--entry", type=float, required=True)
    parser.add_argument("--sl", type=float, required=True)
    parser.add_argument("--riziko", type=float, required=True, help="v procentech zůstatku")
    parser.add_argument("--zustatek", type=float, help="jinak z config/ucet.json")
    args = parser.parse_args(argv)
    try:
        ucet = json.loads(cesta_uctu.read_text(encoding="utf-8"))
        if args.zustatek is not None:
            ucet["zustatek"] = args.zustatek
        strop = nacti_config()["limity"]["max_riziko_pct"]
        vysledek = spocitej(args.entry, args.sl, args.riziko, ucet, strop)
    except (OSError, KeyError, ValueError) as chyba:
        print(json.dumps({"chyba": str(chyba)}, ensure_ascii=False))
        return 1
    print(json.dumps(vysledek, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
