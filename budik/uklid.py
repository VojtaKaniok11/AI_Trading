"""Úklid těžkých souborů ve `vystupy/` (SPEC 3.7). `python budik/uklid.py [--dry-run] [--bez-telegramu]`

Maže jen soubory uvnitř `<projekt>/vystupy/`. Na journal/, config/, data/ ani mimo projekt nesahá
a odkazy (symlink, junction) neprochází.
"""
if __package__ in (None, ""):
    from _skript import jako_modul
    jako_modul("budik.uklid")

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

from .config import KOREN, PRAHA

# podsložka vystupy/ → po kolika dnech (od poslední změny souboru) se maže
PRAVIDLA = {"buzeni": 30, "rano": 30, "den": 30, "logy": 30, "kalendar_feed": 30, "replay": 7, "test": 7}


def _je_odkaz(cesta: Path) -> bool:
    return cesta.is_symlink() or cesta.is_junction()


def _projdi(slozka: Path):
    """Soubory a podsložky (podsložky až po svém obsahu); do odkazů nevstupuje."""
    for polozka in slozka.iterdir():
        if _je_odkaz(polozka):
            continue
        if polozka.is_dir():
            yield from _projdi(polozka)
        yield polozka


def _vystupy(koren: Path) -> Path | None:
    vystupy = koren / "vystupy"
    if not vystupy.exists():
        return None
    if _je_odkaz(vystupy) or vystupy.resolve() != koren.resolve() / "vystupy":
        raise RuntimeError(f"{vystupy} je odkaz jinam – nic nemažu")
    return vystupy


def najdi(ted: datetime, koren: Path = KOREN) -> dict[str, list[tuple[Path, int]]]:
    """{podsložka: [(soubor, velikost)]} souborů starších než limit."""
    vystupy = _vystupy(koren)
    nalezeno = {}
    for nazev, dni in PRAVIDLA.items():
        slozka = None if vystupy is None else vystupy / nazev
        if slozka is None or not slozka.is_dir() or _je_odkaz(slozka):
            continue
        hranice = (ted - timedelta(days=dni)).timestamp()
        soubory = [(p, p.stat().st_size) for p in _projdi(slozka) if p.is_file() and p.stat().st_mtime < hranice]
        if soubory:
            nalezeno[nazev] = soubory
    return nalezeno


def smaz(nalezeno: dict, koren: Path = KOREN) -> int:
    """Smaže nalezené soubory a po nich prázdné složky. Vrátí počet souborů, které smazat nešly."""
    vystupy = (koren / "vystupy").resolve()
    selhalo = 0
    for soubory in nalezeno.values():
        for cesta, _ in soubory:
            if not cesta.resolve().is_relative_to(vystupy):
                raise RuntimeError(f"{cesta} není uvnitř vystupy/ – končím")
            try:
                cesta.unlink()
            except OSError:
                selhalo += 1
    for nazev in nalezeno:
        for cesta in list(_projdi(vystupy / nazev)):
            if cesta.is_dir() and not any(cesta.iterdir()):
                try:
                    cesta.rmdir()
                except OSError:
                    pass          # např. otevřená v Průzkumníku; zkusí se příště
    return selhalo


def zprava(nalezeno: dict, selhalo: int = 0, zkouska: bool = False) -> str:
    sloveso = "Smazal bych" if zkouska else "Uvolněno"
    if not nalezeno:
        return "🧹 Úklid: nic starého k smazání."
    celkem = sum(v for s in nalezeno.values() for _, v in s)
    casti = [f"{n}: {len(s)} souborů, {sum(v for _, v in s) / 1e6:.1f} MB" for n, s in nalezeno.items()]
    text = f"🧹 Úklid – {sloveso.lower()} {celkem / 1e6:.1f} MB\n" + "\n".join(casti)
    return text + (f"\nNešlo smazat: {selhalo} souborů" if selhalo else "")


def uklid(ted: datetime, koren: Path = KOREN, odeslat=None) -> str:
    nalezeno = najdi(ted, koren)
    text = zprava(nalezeno, smaz(nalezeno, koren))
    if odeslat:
        odeslat(text)
    return text


def pri_startu(ted: datetime, koren: Path = KOREN, odeslat=None) -> str | None:
    """Volá budík při startu: uklidí jen při prvním startu v kalendářním měsíci."""
    znacka = koren / "state" / "uklid.json"
    mesic = f"{ted:%Y-%m}"
    try:
        if json.loads(znacka.read_text(encoding="utf-8")).get("mesic") == mesic:
            return None
    except (OSError, ValueError):
        pass
    text = uklid(ted, koren, odeslat)
    znacka.parent.mkdir(parents=True, exist_ok=True)
    znacka.write_text(json.dumps({"mesic": mesic}), encoding="utf-8")
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description="Úklid starých souborů ve vystupy/")
    parser.add_argument("--dry-run", action="store_true", help="jen vypsat, nic nemazat")
    parser.add_argument("--bez-telegramu", action="store_true")
    args = parser.parse_args()
    ted = datetime.now(PRAHA)
    if args.dry_run:
        nalezeno = najdi(ted)
        for soubory in nalezeno.values():
            for cesta, velikost in soubory:
                print(f"{cesta.relative_to(KOREN)}  ({velikost / 1000:.0f} kB)")
        print(zprava(nalezeno, zkouska=True))
        return
    text = uklid(ted)
    print(text)
    if not args.bez_telegramu:
        from . import telegram_bot
        try:
            telegram_bot.posli(text)
        except RuntimeError as chyba:
            print(chyba, file=sys.stderr)


if __name__ == "__main__":
    main()
