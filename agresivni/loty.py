"""Loty pro libovolný trh: `python agresivni/loty.py --symbol XAUUSD --entry 2643.5 --sl 2639.8 --riziko 0.5`

Hodnota bodu je ze specifikace symbolu v MT5 (`config/agresivni_symboly.json`, vzniká při replayi nebo
`python -m agresivni --symboly`): ztráta na 1 lot = |entry − sl| / tick_size × tick_value (tick_value je v měně účtu).
Zůstatek z `config/ucet.json`. Vždy zaokrouhleno DOLŮ na krok lotu. Riziko nikdy nad 1 %.
"""
if __package__ in (None, ""):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "budik"))
    from _skript import jako_modul
    jako_modul("agresivni.loty")

import argparse
import json
import math
import sys

from . import nastaveni

STROP_PCT = 1.0


def spocitej(symbol: str, entry: float, sl: float, riziko_pct: float, spec: dict, zustatek: float) -> dict:
    if not 0 < riziko_pct <= STROP_PCT:
        raise ValueError(f"riziko {riziko_pct} % není povoleno (nad 0 a nejvýš {STROP_PCT} %)")
    s = spec.get(symbol)
    if not s or not s.get("trade_tick_size") or not s.get("trade_tick_value"):
        raise ValueError(f"chybí specifikace symbolu {symbol} (spusť python -m agresivni --symboly s MT5)")
    if entry <= 0 or sl <= 0 or entry == sl:
        raise ValueError("entry a SL musí být kladné a různé")
    ztrata_lot = abs(entry - sl) / s["trade_tick_size"] * s["trade_tick_value"]
    riziko = zustatek * riziko_pct / 100
    krok = s.get("volume_step") or 0.01
    loty = math.floor(round(riziko / ztrata_lot / krok, 9)) * krok
    loty = round(min(loty, s.get("volume_max") or loty), 8)
    vysledek = {"symbol": symbol, "loty": loty, "riziko_castka": round(riziko, 2),
                "ztrata_na_lot": round(ztrata_lot, 2), "skutecne_riziko": round(loty * ztrata_lot, 2)}
    if loty < (s.get("volume_min") or krok):
        vysledek |= {"loty": 0, "skutecne_riziko": 0, "hlaska": "SL moc daleko pro toto riziko (pod minimálním lotem)"}
    return vysledek


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Výpočet lotů (agresivní verze, libovolný trh)")
    p.add_argument("--symbol", required=True)
    p.add_argument("--entry", type=float, required=True)
    p.add_argument("--sl", type=float, required=True)
    p.add_argument("--riziko", type=float, required=True, help="v procentech zůstatku")
    p.add_argument("--zustatek", type=float)
    a = p.parse_args(argv)
    try:
        spec = nastaveni.nacti_json(nastaveni.SPECIFIKACE, {}) or {}
        zustatek = a.zustatek if a.zustatek is not None else nastaveni.ucet(nastaveni.KOREN)["zustatek"]
        print(json.dumps(spocitej(a.symbol.upper(), a.entry, a.sl, a.riziko, spec, zustatek), ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError) as chyba:
        print(json.dumps({"chyba": str(chyba)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
