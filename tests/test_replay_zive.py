"""Replay jako naživo: Telegram (označený REPLAY), deník prubeh.log, kontrola plánu, denní HTML. Bez claude."""
import json
from datetime import date, datetime

import numpy as np
import pandas as pd

from budik import replay
from budik.config import PRAHA, nacti_config

DEN = date(2026, 12, 7)


def _data():
    idx = pd.date_range("2026-11-20 00:00", "2026-12-07 16:29", freq="1min", tz="UTC")
    idx = idx[idx.day_of_week < 5]
    rng = np.random.default_rng(1)
    data = {}
    for par, zaklad in (("EURUSD", 1.08), ("GBPUSD", 1.27), ("DXY", 105.0)):
        c = zaklad + np.cumsum(rng.normal(0, 0.00005 * zaklad, len(idx)))
        data[par] = pd.DataFrame({"open": c, "high": c + 0.0001, "low": c - 0.0001, "close": c}, index=idx)
    data["DXY"] = data["DXY"][data["DXY"].index < "2026-12-07 09:00"]      # DXY končí dřív (jako 4. 12.)
    return data


class FalesnyBeh:
    def __init__(self, skill, slozka, config, koren=None, dodatek="", spotreba=None):
        self.skill, self.slozka = skill, slozka

    def pockej(self):
        z = lambda n, o: (self.slozka / n).write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")
        if self.skill == "ranni-priprava":
            z("plan.json", {"verdikt_dne": "OBCHODOVAT", "bias": "BYCI", "telegram": "Ranní plán", "if_then": "x",
                            "dol": "y", "pravidla": [{"bod": "3.1", "proc": "z"}]})
            z("urovne.json", [{"par": "EURUSD", "cena": 1.0, "strana": "sell-side", "nazev": "nikdy"}])
        elif self.skill == "setup":
            z("signal.json", {"stav": "NE", "telegram": "Setup zamítnut: C9", "obchod": {
                "smer": "BUY", "entry": 1.08, "sl": 1.079, "tp1": 1.081, "tp2": 1.082}})
            z("analytik.json", {"verdikt": "NAVRH", "kratke_proc": "test"})
            z("kritik.json", {"rozhodnuti": "NE", "nesplnene_body": ["C9"]})
        elif self.skill == "denni-review":
            z("review.json", {"telegram": "Review dne", "navrhy_lekci": []})
        return {"ok": True, "trvani_s": 90, "usd": 0.5, "chyba": None, "modely": {}, "zamitnuta_opravneni": []}


class FalesnyBot:
    def __init__(self):
        self.zpravy = []

    def posli(self, text):
        self.zpravy.append(text)

    def posli_soubor(self, cesta, popisek):
        self.zpravy.append(f"[{cesta.name}] {popisek}")


def test_replay_jako_nazivo(tmp_path, monkeypatch):
    kopie = tmp_path / "kopie"
    monkeypatch.setattr(replay, "izolovana_kopie", lambda den, koren: kopie)
    (kopie / "knowledge").mkdir(parents=True)
    (kopie / "knowledge" / "navrhy-lekci.md").write_text("# Návrhy\n", encoding="utf-8")
    vcera = tmp_path / "journal" / "replay" / "2026-12-04"
    vcera.mkdir(parents=True)
    (vcera / "review.json").write_text('{"telegram": "páteční review"}', encoding="utf-8")
    bot = FalesnyBot()
    r = replay.Replay(DEN, _data(), nacti_config(), False, koren=tmp_path, beh=FalesnyBeh, bot=bot, vypis=lambda *_: None)
    r.rano()
    assert (kopie / "journal" / "2026-12-04" / "review.json").exists()          # páteční review jde do pondělního rána
    r.vzbud({"typ": "sweep", "uroven": "nikdy", "smer": "BUY", "sweep": {"cas": "09:00", "cena": 1.08}},
            datetime(2026, 12, 7, 9, 5, tzinfo=PRAHA))
    r.do = datetime(2026, 12, 7, 17, 29, tzinfo=PRAHA)
    r.review()
    r.zapis_souhrn()
    assert all(z.startswith("🔁 REPLAY 07.12.") or "REPLAY 07.12." in z for z in bot.zpravy)
    assert "Ranní plán" in bot.zpravy[0] and "Kontrola plánu" in bot.zpravy[0]       # chybí invalidace atd.
    ne = next(z for z in bot.zpravy if "C9" in z)
    assert "Kandidát 09:05" in ne and "dorazil v 09:07" in ne
    assert any("Review dne" in z for z in bot.zpravy) and bot.zpravy[-1].startswith("[den.html]")
    denik = (r.zaznam / "prubeh.log").read_text(encoding="utf-8")
    for co in ("| data:", "DXY 09:59 ⚠️", "kontrola plánu: chybí pole invalidace", "verdikt", "Kritik NE",
               "Telegram odesláno", "plán:"):
        assert co in denik, co
    assert (r.zaznam / "plan_kontrola.txt").read_text(encoding="utf-8") != "OK"
    assert (r.zaznam / "telegram.log").exists() and (r.zaznam / "den.html").exists()


def test_bez_bota_nic_neposila(tmp_path, monkeypatch):
    kopie = tmp_path / "kopie"
    monkeypatch.setattr(replay, "izolovana_kopie", lambda den, koren: kopie)
    r = replay.Replay(DEN, _data(), nacti_config(), False, koren=tmp_path, beh=FalesnyBeh, vypis=lambda *_: None)
    r.sim = datetime(2026, 12, 7, 8, tzinfo=PRAHA)
    r.tg("x")
    assert not (r.zaznam / "telegram.log").exists()
