"""Načtení config/agresivni.yaml, cesty a pomocné funkce pro trhy (bod, spread, desetinná místa)."""
import json
import re
from datetime import date, datetime, time
from pathlib import Path

import yaml

from budik.config import KOREN, PRAHA

CONFIG = KOREN / "config" / "agresivni.yaml"
SPECIFIKACE = KOREN / "config" / "agresivni_symboly.json"     # z MT5 (hodnota bodu, krok lotu) – vzniká při replayi
JOURNAL = KOREN / "journal" / "agresivni"
VYSTUPY = KOREN / "vystupy" / "agresivni"


def nacti(cesta: Path = CONFIG) -> dict:
    with open(cesta, encoding="utf-8") as f:
        return yaml.safe_load(f)


def cas_dne(den: date, hm: str) -> datetime:
    return datetime.combine(den, time.fromisoformat(hm), PRAHA)


def trh(config: dict, symbol: str) -> dict:
    return config["trhy"][symbol]


def spread(config: dict, symbol: str) -> float:
    """Odhad spreadu v CENĚ (ne v bodech)."""
    t = trh(config, symbol)
    return t["spread_bod"] * t["bod"]


def zaokrouhli(config: dict, symbol: str, cena: float) -> float:
    return round(float(cena), trh(config, symbol)["mista"])


def okna(den: date, config: dict) -> list[tuple[str, datetime, datetime]]:
    return [(n, cas_dne(den, config["seance"][n][0]), cas_dne(den, config["seance"][n][1]))
            for n in config["okna_vstupu"]]


def okno_vstupu(cas: datetime, config: dict) -> tuple[str, datetime, datetime] | None:
    cas = cas.astimezone(PRAHA)
    return next((o for o in okna(cas.date(), config) if o[1] <= cas < o[2]), None)


def nacti_json(cesta: Path, vychozi=None):
    """JSON od AI: snese BOM a komentáře `// …` na konci řádku (agenti je někdy opíšou z ukázky)."""
    try:
        text = Path(cesta).read_text(encoding="utf-8-sig")
    except OSError:
        return vychozi
    try:
        return json.loads(text)
    except ValueError:
        pass
    bez = re.sub(r'("(?:[^"\\]|\\.)*")|//[^\n]*', lambda m: m.group(1) or "", text)
    try:
        return json.loads(bez)
    except ValueError:
        return vychozi


def zapis_json(cesta: Path, obsah) -> None:
    cesta = Path(cesta)
    cesta.parent.mkdir(parents=True, exist_ok=True)
    cesta.write_text(json.dumps(obsah, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def ucet(koren: Path = KOREN, config: dict | None = None) -> dict:
    """Zůstatek a měna účtu z config/ucet.json (stejný soubor jako konzervativní verze)."""
    data = nacti_json(koren / "config" / "ucet.json") or {}
    vychozi = (config or {}).get("ucet", {}).get("zustatek_vychozi", 10000)
    return {"zustatek": float(data.get("zustatek", vychozi)), "mena": data.get("mena", "USD")}
