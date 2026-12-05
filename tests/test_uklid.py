import os
from datetime import datetime, timedelta

import pytest

from budik import uklid
from budik.config import PRAHA

TED = datetime(2027, 1, 1, 7, 0, tzinfo=PRAHA)


def soubor(koren, cesta, stari_dni):
    p = koren / cesta
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * 1000)
    cas = (TED - timedelta(days=stari_dni)).timestamp()
    os.utime(p, (cas, cas))
    return p


def odkaz(cil, misto):
    misto.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(cil), str(misto))
    else:
        misto.symlink_to(cil, target_is_directory=True)


@pytest.fixture
def projekt(tmp_path):
    koren = tmp_path / "projekt"
    stare = [soubor(koren, f"vystupy/{c}", d) for c, d in (
        ("buzeni/2026-11-20/0900-aa/grafy/a.png", 31), ("rano/2026-11-20/ohlc/b.csv", 31),
        ("replay/2026-11-20/c.png", 8), ("test/2026-11-20/d.csv", 8),
        ("logy/budik.log.5", 31), ("kalendar_feed/2026-11-20.json", 31))]
    nove = [soubor(koren, f"vystupy/{c}", d) for c, d in (
        ("buzeni/2026-12-20/0900-bb/grafy/a.png", 29), ("replay/2026-12-30/c.png", 6),
        ("logy/budik.log", 0), ("jine/e.txt", 400))]
    chranene = [soubor(koren, c, 400) for c in (
        "journal/2026-11-20/plan.json", "journal/2026-11-20/detektor.csv", "config/config.yaml",
        "state/2026-11-20.json", "data/ceny.sqlite")] + [soubor(tmp_path, "venku/f.png", 400)]
    return koren, stare, nove, chranene


def test_smaze_jen_stare_ve_vystupech(projekt):
    koren, stare, nove, chranene = projekt
    zpravy = []
    uklid.uklid(TED, koren, zpravy.append)
    assert not any(p.exists() for p in stare)
    assert all(p.exists() for p in nove + chranene)
    assert not (koren / "vystupy/buzeni/2026-11-20").exists()      # prázdné složky zmizí
    assert "0.0 MB" in zpravy[0] and "buzeni: 1 souborů" in zpravy[0]


def test_najdi_nic_nemaze(projekt):
    koren, stare, nove, chranene = projekt
    nalezeno = uklid.najdi(TED, koren)
    assert sorted(p for s in nalezeno.values() for p, _ in s) == sorted(stare)
    assert all(p.exists() for p in stare + nove + chranene)


def test_odkazy_ven_neprochazi(projekt, tmp_path):
    koren, _, _, chranene = projekt
    odkaz(koren / "journal", koren / "vystupy/test/do-journalu")
    odkaz(tmp_path / "venku", koren / "vystupy/buzeni/ven")
    uklid.uklid(TED, koren)
    assert all(p.exists() for p in chranene)


def test_vystupy_jako_odkaz_odmitne(tmp_path):
    cil = soubor(tmp_path, "venku/buzeni/a.png", 400)
    koren = tmp_path / "projekt"
    odkaz(tmp_path / "venku", koren / "vystupy")
    with pytest.raises(RuntimeError):
        uklid.uklid(TED, koren)
    assert cil.exists()


def test_jen_jednou_za_mesic(projekt):
    koren = projekt[0]
    assert uklid.pri_startu(TED, koren)
    novy = soubor(koren, "vystupy/test/x.png", 100)
    assert uklid.pri_startu(TED + timedelta(days=10), koren) is None and novy.exists()
    assert uklid.pri_startu(TED + timedelta(days=31), koren) and not novy.exists()
