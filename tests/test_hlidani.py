import json
from datetime import date, datetime, timedelta

import pandas as pd

from budik import hlidani, kalendar, replay, spoustec, stav
from budik.__main__ import dny_z_argumentu
from budik.config import KOREN, PRAHA, nacti_config

CONFIG = nacti_config()
START = datetime(2026, 12, 3, 9, 0, tzinfo=PRAHA)
BUY = {"smer": "BUY", "typ_prikazu": "LIMIT", "entry": 1.08000, "sl": 1.07900, "tp1": 1.08100, "tp2": 1.08200,
       "plati_do": "10:00", "vstup_cas": {"kdy": "09:00", "podminka": {"typ": "ihned"}}}
SELL = BUY | {"smer": "SELL", "sl": 1.08100, "tp1": 1.07900, "tp2": 1.07800}


def svicky(radky, start=START):
    casy = pd.DatetimeIndex([start + timedelta(minutes=i) for i in range(len(radky))]).tz_convert("UTC")
    return pd.DataFrame(radky, columns=["open", "high", "low", "close"], index=casy)


def hraj(obchod, radky, zpravy=None, spread=0.0):
    o = hlidani.novy_obchod(obchod, START, START, CONFIG, "x")
    for cas, s in svicky(radky).iterrows():
        hlidani.posun_obchod(o, cas.to_pydatetime(), s, spread, zpravy)
    return o, hlidani.vysledek(o)


VSTUP = (1.08020, 1.08030, 1.07990, 1.08010)


def test_tp2_pres_tp1():
    o, v = hraj(BUY, [VSTUP, (1.08010, 1.08110, 1.08005, 1.08100), (1.08100, 1.08210, 1.08090, 1.08200)])
    assert v["konec"] == "TP2" and v["R"] == 2.0 and v["tp1_zasazen"]


def test_be_po_tp1_a_short_zrcadlove():
    _, v = hraj(BUY, [VSTUP, (1.08010, 1.08110, 1.08005, 1.08100), (1.08100, 1.08105, 1.07995, 1.08000)])
    assert v["konec"] == "TP1+BE" and v["R"] == 0
    _, v = hraj(SELL, [(1.07990, 1.08010, 1.07980, 1.07990), (1.07990, 1.07995, 1.07795, 1.07800)])
    assert v["konec"] == "TP2" and v["R"] == 2.0


def test_sl_i_cil_v_jedne_svicce_je_sl():
    _, v = hraj(BUY, [VSTUP, (1.08010, 1.08250, 1.07890, 1.08000)])
    assert v["konec"] == "SL" and v["R"] == -1


def test_nevyplneno_kdyz_cena_odejde_k_tp1():
    _, v = hraj(BUY, [(1.08050, 1.08110, 1.08040, 1.08100), VSTUP])
    assert v["konec"] == "NEVYPLNENO" and v["R"] is None


def test_spread_limit_se_plni_na_ask():
    _, v = hraj(BUY, [(1.08020, 1.08030, 1.08000, 1.08010)], spread=1.5)
    assert v["vstup_cena"] is None


def test_zavreni_pred_zpravou():
    o, v = hraj(BUY, [VSTUP, VSTUP, (1.08050, 1.08060, 1.08040, 1.08050)], zpravy=[["09:02", "09:42", "NFP"]])
    assert v["konec"] == "PRED_ZPRAVOU" and v["R"] == 0.5


def test_cekat_cena_a_cas():
    c = hlidani.nove_cekani([{"typ": "cena", "smer": "pod", "cena": 1.0795}, {"typ": "cas", "kdy": "09:10"}],
                            START, CONFIG, "x")
    m1 = svicky([VSTUP] * 3)
    assert hlidani.splnena_podminka(c, m1, START + timedelta(minutes=3)) is None
    assert hlidani.splnena_podminka(c, m1, START + timedelta(minutes=10))["typ"] == "cas"
    nizko = svicky([(1.0796, 1.0797, 1.0794, 1.0796)])
    assert hlidani.splnena_podminka(c, nizko, START + timedelta(minutes=1))["typ"] == "cena"


def test_limity():
    s = stav.novy()
    stav.zapocitej(s, 0.0)
    stav.zapocitej(s, -1)
    stav.zapocitej(s, None)
    assert (s["obchody"], s["vyhry"], s["ztraty"]) == (2, 0, 1)


def test_replay_nevidi_budoucnost_a_kopie_nema_ceny():
    m1 = svicky([VSTUP] * 5)
    videt = replay.do_casu({"EURUSD": m1}, START + timedelta(minutes=2))["EURUSD"]
    assert len(videt) == 2
    kopie = replay.izolovana_kopie(date(2026, 12, 3))
    assert not (kopie / "data").exists() and not (kopie / "journal").exists() and not (kopie / ".env").exists()
    nastaveni = (kopie / ".claude" / "settings.json").read_text(encoding="utf-8")
    assert '"Read",' not in nastaveni and "trading" in nastaveni


def test_kontrola_vystupu(tmp_path):
    assert spoustec.zkontroluj("setup", tmp_path) == "chybí signal.json"
    (tmp_path / "signal.json").write_text('{"stav": "MOZNA"}', encoding="utf-8")
    assert "neznámý stav" in spoustec.zkontroluj("setup", tmp_path)
    (tmp_path / "signal.json").write_text('{"stav": "NIC"}', encoding="utf-8")
    assert spoustec.zkontroluj("setup", tmp_path) is None


def test_kalendar_se_posuzuje_vuci_prehravanemu_dni(tmp_path):
    feed = [{"title": "Non-Farm Employment Change", "country": "USD", "impact": "High",
             "date": "2026-12-04T08:30:00-05:00"}]
    archiv = tmp_path / "vystupy" / "kalendar_feed" / "2026-12-09.json"
    archiv.parent.mkdir(parents=True)
    archiv.write_text(json.dumps(feed), encoding="utf-8")
    kal, popis = replay.kalendar_pro_den(date(2026, 12, 3), CONFIG, tmp_path)
    assert kal["datum"] == "2026-12-03" and kal["udalosti"] == [] and "2026-12-09" not in kal["zdroj"]
    ok, proc = kalendar.platnost(replay.cerstvy(kal, START), START, CONFIG["kalendar"]["max_stari_min"])
    assert ok, proc
    # vůči pozdějšímu (dnešnímu) datu by týž kalendář platný nebyl
    assert not kalendar.platnost(replay.cerstvy(kal, START), START + timedelta(days=6), 120)[0]
    patek, _ = replay.kalendar_pro_den(date(2026, 12, 4), CONFIG, tmp_path)
    assert patek["zakazana_okna"][0][:2] == ["14:00", "14:40"]
    assert replay.kalendar_pro_den(date(2026, 12, 15), CONFIG, tmp_path)[1] == replay.NEOVERENO
    assert "2026-12-03 09:00" in replay.dodatek(START, True)


def test_replay_ma_stejne_pokyny_jako_provoz():
    kopie = replay.izolovana_kopie(date(2026, 12, 3))
    soubory = [KOREN / n for n in ("CLAUDE.md", "STRATEGY.md", "TEAM_RULES.md", "KONTRAKT_ANALYTIKA.md",
                                   "config/config.yaml")]
    soubory += [p for slozka in (".claude/agents", ".claude/skills", "knowledge") for p in (KOREN / slozka).rglob("*")
                if p.is_file() and p.name != "navrhy-lekci.md"]
    for p in soubory:
        assert (kopie / p.relative_to(KOREN)).read_bytes() == p.read_bytes(), p


def test_rozsah_dni_jen_pracovni():
    assert dny_z_argumentu(["2026-12-04..2026-12-08"]) == [date(2026, 12, 4), date(2026, 12, 7), date(2026, 12, 8)]


def _den_se_sweepem():
    """Asia 1.0800–1.0820, v 09:00 sweep Asia Low, pak MSS tělem na 5m."""
    asia = svicky([(1.0810, 1.0820, 1.0800, 1.0810)] * 240, datetime(2026, 12, 3, 2, 0, tzinfo=PRAHA))
    rano = []
    for o, h, low, c in [(1.0810, 1.0812, 1.0806, 1.0808), (1.0808, 1.0814, 1.0807, 1.0809),
                         (1.0809, 1.0810, 1.0803, 1.0804), (1.0804, 1.0805, 1.0796, 1.0801),
                         (1.0801, 1.0819, 1.0800, 1.0818)]:
        rano += [(o, h, low, c)] * 1 + [(c, c, c, c)] * 4
    return pd.concat([asia, svicky(rano, datetime(2026, 12, 3, 8, 45, tzinfo=PRAHA))])


def test_mimo_plan_se_jen_zapise_a_nebudi(tmp_path):
    m1, ted = _den_se_sweepem(), datetime(2026, 12, 3, 9, 10, tzinfo=PRAHA)
    kal = {"datum": "2026-12-03", "stazeno": "2026-12-03T09:00", "chyba": None, "udalosti": [], "zakazana_okna": []}
    s, log = stav.novy(), tmp_path / "detektor.csv"
    nalez = hlidani.mimo_plan(m1, [], ted, CONFIG, s, kal, log)
    assert [u.uroven for u in nalez] == ["Asia Low"] and "mimo plán: kandidát" in log.read_text(encoding="utf-8")
    assert s["buzeni"] == 0 and hlidani.mimo_plan(m1, [], ted, CONFIG, s, kal, log) == []
    o = hlidani.obchod_mimo_plan(nalez[0], CONFIG)
    assert o["smer"] == "BUY" and o["sl"] == 1.0795
    assert round(o["tp2"] - o["entry"], 5) == round(2 * (o["entry"] - o["sl"]), 5)
    # úroveň, kterou Analytik vybral (stejná cena a strana), mimo plán není
    plan = [{"nazev": "Asia Low (05:40)", "cena": 1.0800, "strana": "sell-side"}]
    assert hlidani.mimo_plan(m1, plan, ted, CONFIG, stav.novy(), kal, log) == []


def _druha_vlna():
    """Od 09:10 klid nad úrovní, od 09:30 stejná vlna (sweep Asia Low + MSS tělem) podruhé."""
    klid = [(1.0818, 1.0818, 1.0818, 1.0818)] * 20
    vlna = []
    for o, h, low, c in [(1.0810, 1.0812, 1.0806, 1.0808), (1.0808, 1.0814, 1.0807, 1.0809),
                         (1.0809, 1.0810, 1.0803, 1.0804), (1.0804, 1.0805, 1.0796, 1.0801),
                         (1.0801, 1.0819, 1.0800, 1.0818)]:
        vlna += [(o, h, low, c)] + [(c, c, c, c)] * 4
    return pd.concat([_den_se_sweepem(), svicky(klid + vlna, datetime(2026, 12, 3, 9, 25, tzinfo=PRAHA))])


def test_druhy_pokus_je_volitelny(tmp_path):
    kal = {"datum": "2026-12-03", "stazeno": "2026-12-03T09:08", "chyba": None, "udalosti": [], "zakazana_okna": []}
    plan = [{"nazev": "Asia Low", "cena": 1.0800, "strana": "sell-side"}]
    m1 = _druha_vlna()

    def projdi(config):
        s, log = stav.novy(), tmp_path / f"{id(config)}.csv"
        prvni = hlidani.kandidati(m1, plan, datetime(2026, 12, 3, 9, 10, tzinfo=PRAHA), config, s, kal, log)
        druhy = hlidani.kandidati(m1, plan, datetime(2026, 12, 3, 10, 15, tzinfo=PRAHA), config, s, kal, log)
        return len(prvni), len(druhy), log.read_text(encoding="utf-8")

    vypnuto = projdi(CONFIG | {"detektor": CONFIG["detektor"] | {"druhy_pokus": False}})
    assert vypnuto[:2] == (1, 0) and "2. pokus" not in vypnuto[2]
    zapnuto = projdi(CONFIG | {"detektor": CONFIG["detektor"] | {"druhy_pokus": True}})
    assert zapnuto[:2] == (1, 1) and "2. pokus: kandidát" in zapnuto[2]


def test_lekce_opakovaneho_replaye_se_prepisou(tmp_path):
    cesta = tmp_path / "n.md"
    cesta.write_text("# Návrhy\n", encoding="utf-8")
    replay.zapis_lekce(cesta, date(2026, 12, 3), ["## nadpis", "- stará"])
    cesta.write_text(cesta.read_text(encoding="utf-8") + "- z provozu\n", encoding="utf-8")
    replay.zapis_lekce(cesta, date(2026, 12, 3), ["- nová"])
    replay.zapis_lekce(cesta, date(2026, 12, 4), ["- jiný den"])
    text = cesta.read_text(encoding="utf-8")
    assert "stará" not in text and text.count("Z replaye 2026-12-03") == 1
    assert "- nová" in text and "- z provozu" in text and "- jiný den" in text
