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


def test_denni_html_z_journalu(tmp_path):
    import pandas as pd
    den = tmp_path / "journal" / "2026-12-04"
    zapis(den / "plan.json", {"verdikt_dne": "OBCHODOVAT", "bias": "MEDVEDI", "invalidace": "1H nad <1.08365>",
                              "zakazana_okna": [["14:00", "14:40", "NFP"]], "vcera": {"den": "2026-12-03", "co_trh_udelal": "pokles", "co_plati_dnes": "pozor"},
                              "pravidla": [{"bod": "3.1", "proc": "x"}]})
    zapis(den / "urovne.json", [{"par": "EURUSD", "cena": 1.0830, "strana": "buy-side", "nazev": "PDH"}])
    zapis(den / "review.json", {"telegram": "Review <b>dne</b>", "navrhy_lekci": ["lekce A"], "detektor": "0×"})
    zapis(den / "0940-abcd" / "udalost.json", {"typ": "kandidat", "uroven": "PDH"})
    zapis(den / "0940-abcd" / "signal.json", {"stav": "NIC"})
    (den / "detektor.csv").write_text("cas,uroven,udalost,budil,duvod\n2026-12-04 08:40,Asia Low,mimo plán: kandidát MSS 5m,ne,\n", encoding="utf-8")
    idx = pd.date_range("2026-12-04 05:00", "2026-12-04 15:00", freq="1min", tz=PRAHA).tz_convert("UTC")
    m1 = pd.DataFrame({"close": [1.082 + i * 1e-6 for i in range(len(idx))]}, index=idx)
    cesta = shrnuti.vytvor_den(den, PATEK, m1=m1, koren=tmp_path, ted=datetime(2026, 12, 4, 17, 20, tzinfo=PRAHA))
    text = cesta.read_text(encoding="utf-8")
    assert cesta == tmp_path / "shrnuti" / "den-2026-12-04" / "shrnuti.html"
    assert "<polyline" in text and "Včera (2026-12-03)" in text and "lekce A" in text and "mimo plán" in text
    assert "&lt;b&gt;dne" in text and "&lt;1.08365&gt;" in text and "http" not in text
    assert "Detektor nikoho nevzbudil" not in text and "NIC" in text
    assert shrnuti.popisek_dne(PATEK, True).endswith("(REPLAY)")


def test_denni_html_prazdny_den_bez_cen(tmp_path):
    cesta = shrnuti.vytvor_den(tmp_path / "journal" / "2026-12-04", PATEK, koren=tmp_path)
    text = cesta.read_text(encoding="utf-8")
    assert "Detektor nikoho nevzbudil" in text and "graf chybí" in text and "Review chybí" in text
