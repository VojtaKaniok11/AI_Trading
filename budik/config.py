"""Načtení config/config.yaml a společné konstanty."""
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

KOREN = Path(__file__).resolve().parent.parent
VYSTUPY = KOREN / "vystupy"          # těžké soubory, čistí je uklid.py; záznamy jsou v journal/
PRAHA = ZoneInfo("Europe/Prague")
NEW_YORK = ZoneInfo("America/New_York")


def nacti_config(cesta: Path = KOREN / "config" / "config.yaml") -> dict:
    with open(cesta, encoding="utf-8") as f:
        return yaml.safe_load(f)
