import json
from datetime import date, datetime

from budik import shrnuti, uklid
from budik.config import PRAHA

PATEK = date(2026, 12, 4)


def zapis(cesta, obsah):
    cesta.parent.mkdir(parents=True, exist_ok=True)
    cesta.write_text(json.dumps(obsah), encoding="utf-8")


def test_jeden_soubor_s_vysledky_a_escapovanim(tmp_path):
    b = tmp_path / "journal" / "2026-12-03" / "0940-abcd"
    zapis(b / "udalost.json", {"typ": "kandidat"})
    zapis(b / "signal.json", {"stav": "ANO"})
    zapis(b / "analytik.json", {"smer": "BUY", "entry": 1.08, "co_se_stalo": ["sweep <b>Asia</b>"]})
    zapis(b / "vysledek.json", {"typ": "PAPIROVY", "konec": "TP2", "R": 2.0, "podminka_splnena": True})
    zapis(tmp_path / "journal" / "2026-12-04" / "tyden.json", {"navrhy_lekci": ["lekce jedna"]})
    cesta = shrnuti.vytvor(PATEK, tmp_path, datetime(2026, 12, 4, 17, 20, tzinfo=PRAHA))
    text = cesta.read_text(encoding="utf-8")
    assert cesta == tmp_path / "shrnuti" / "tyden-2026-W49" / "shrnuti.html"
    assert "+2.00 R" in text and "lekce jedna" in text and "09:40" in text
    assert "sweep &lt;b&gt;Asia" in text and "http" not in text
    assert [p.name for p in cesta.parent.iterdir()] == ["shrnuti.html"]


def test_prazdny_tyden_a_uklid_shrnuti_nemaze(tmp_path):
    cesta = shrnuti.vytvor(PATEK, tmp_path)
    assert "žádný návrh" in cesta.read_text(encoding="utf-8")
    uklid.uklid(datetime(2027, 6, 1, tzinfo=PRAHA), tmp_path)
    assert cesta.exists()


def test_replay_oddelene_od_zivych_cisel(tmp_path):
    r = tmp_path / "journal" / "replay"
    for nazev, vysledek in (("2026-12-03", -1.0), ("2026-12-03-2", 2.0), ("2026-12-03-bez-ai", 5.0)):
        zapis(r / nazev / "0940-abcd" / "udalost.json", {"typ": "kandidat"})
        zapis(r / nazev / "0940-abcd" / "signal.json", {"stav": "ANO"})
        zapis(r / nazev / "0940-abcd" / "vysledek.json", {"R": vysledek, "konec": "TP2", "podminka_splnena": True})
        (r / nazev / "souhrn.md").write_text("x", encoding="utf-8")
    zapis(r / "2026-12-03-3" / "plan.json", {})        # nedoběhnutý běh se nebere
    t = shrnuti.nacti_tyden(PATEK, tmp_path)
    assert [x["slozka"] for x in t["replay"]] == ["2026-12-03-2"] and t["buzeni"] == []
    zive, replay_ = shrnuti.html(t, datetime(2026, 12, 4, 20, 0, tzinfo=PRAHA)).split('<div class="replay">')
    assert "+2.00 R" not in zive and "+2.00 R" in replay_ and "-1.00 R" not in replay_
    assert "REPLAY" in shrnuti.popisek(PATEK, tmp_path)
