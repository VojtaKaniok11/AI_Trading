"""Umožní spustit modul budíku i jako `python budik/<jmeno>.py` (tak ho volají agenti).

Spustí ho znovu jako modul v prostředí projektu `.venv` – systémový Python nemá potřebné balíčky.
"""
import os
import subprocess
import sys
from pathlib import Path


def jako_modul(modul: str) -> None:
    koren = Path(__file__).resolve().parent.parent
    venv = koren / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python = str(venv) if venv.exists() else sys.executable
    prostredi = os.environ | {"PYTHONIOENCODING": "utf-8"}
    sys.exit(subprocess.call([python, "-m", modul, *sys.argv[1:]], cwd=koren, env=prostredi))
