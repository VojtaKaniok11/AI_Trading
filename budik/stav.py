"""Stav dne v `state/<datum>.json` (SPEC 2) – přežije restart."""
import json
from datetime import date
from pathlib import Path

from .config import KOREN

VYCHOZI = {"buzeni": 0, "obchody": 0, "vyhry": 0, "ztraty": 0, "pauza": False, "verdikt_dne": None,
           "urovne": {}, "cekani": None, "hlidane": [], "kroky": {}}


def novy() -> dict:
    return json.loads(json.dumps(VYCHOZI))


def cesta(den: date, koren: Path = KOREN) -> Path:
    return koren / "state" / f"{den.isoformat()}.json"


def nacti(den: date, koren: Path = KOREN) -> dict:
    try:
        return novy() | json.loads(cesta(den, koren).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return novy()


def uloz(den: date, stav: dict, koren: Path = KOREN) -> None:
    soubor = cesta(den, koren)
    soubor.parent.mkdir(parents=True, exist_ok=True)
    docasny = soubor.with_suffix(".tmp")
    docasny.write_text(json.dumps(stav, ensure_ascii=False, indent=2), encoding="utf-8")
    docasny.replace(soubor)


def zapocitej(stav: dict, r: float | None) -> None:
    """Uzavřený obchod do denních limitů (STRATEGY 6.7). BE (R = 0) není výhra ani ztráta."""
    if r is None:
        return
    stav["obchody"] += 1
    if r > 0:
        stav["vyhry"] += 1
    elif r < 0:
        stav["ztraty"] += 1
