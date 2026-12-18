from datetime import date, datetime, timedelta

import pandas as pd
import pytest

from budik import detektor, kalendar
from budik.config import PRAHA, nacti_config

CONFIG = nacti_config()
START = datetime(2026, 12, 3, 8, 0, tzinfo=PRAHA)
UROVEN = [{"par": "EURUSD", "cena": 1.08000, "strana": "sell-side", "nazev": "Asia Low"}]

# 5m svíčky (open, high, low, close). Swing high 1.08120 (svíčka 1), sweep 1.08000 knotem ve svíčce 4.
ZAKLAD = [
    (1.08080, 1.08100, 1.08060, 1.08090),
    (1.08090, 1.08120, 1.08070, 1.08080),   # swing high 1.08120
    (1.08080, 1.08090, 1.08040, 1.08050),
    (1.08050, 1.08060, 1.08010, 1.08020),
    (1.08020, 1.08040, 1.07980, 1.08030),   # sweep knotem, zavřel zpět nad úrovní
    (1.08030, 1.08090, 1.08025, 1.08080),
]
MSS_TELEM = ZAKLAD + [(1.08080, 1.08150, 1.08070, 1.08140)]
MSS_KNOTEM = ZAKLAD + [(1.08080, 1.08160, 1.08070, 1.08110)] + [(1.08110, 1.08119, 1.08080, 1.08100)] * 3
DISPLACEMENT = ZAKLAD[:4] + [
    (1.08020, 1.08025, 1.07900, 1.07905),
    (1.07905, 1.07910, 1.07820, 1.07825),
    (1.07825, 1.07830, 1.07760, 1.07765),
    (1.07765, 1.07800, 1.07750, 1.07790),
]


def minuty(petiminutovky, start=START):
    """Každou 5m svíčku rozloží na pět 1m se stejným OHLC (open → low → high → close)."""
    radky, casy = [], []
    for i, (o, h, low, c) in enumerate(petiminutovky):
        for j, (a, b) in enumerate([(o, low), (low, h), (h, c), (c, c), (c, c)]):
            radky.append((a, max(a, b), min(a, b), b))
            casy.append(start + timedelta(minutes=5 * i + j))
    return pd.DataFrame(radky, columns=["open", "high", "low", "close"],
                        index=pd.DatetimeIndex(casy).tz_convert("UTC"))


def zrcadlo(svicky):
    return [(2.16 - o, 2.16 - low, 2.16 - h, 2.16 - c) for o, h, low, c in svicky]


def spust(svicky, urovne=UROVEN, ted=None, od=START, config=CONFIG):
    m1 = minuty(svicky)
    return detektor.vyhodnot(m1, urovne, ted or START + timedelta(minutes=5 * len(svicky)), config, od)


def test_config_potvrzuje_jen_5m():
    assert CONFIG["detektor"]["tf_potvrzeni"] == ["5m"]


def test_sweep_knotem_a_mss_telem_je_kandidat():
    (u,) = spust(MSS_TELEM)
    assert u.sweep_cas == START + timedelta(minutes=20)
    assert u.sweep_cena == 1.07980 and u.smer == "BUY"
    p = u.potvrzeni
    assert (p.typ, p.tf, p.cena, p.close) == ("MSS", "5m", 1.08120, 1.08140)
    assert p.cas == START + timedelta(minutes=35)
    assert p.svicka == "svíčka 08:30–08:35"


def test_mss_knotem_nic():
    (u,) = spust(MSS_KNOTEM)
    assert u.potvrzeni is None


def test_displacement_nic():
    (u,) = spust(DISPLACEMENT)
    assert u.potvrzeni is None


def test_sweep_bez_potvrzeni_neni_kandidat():
    (u,) = spust(ZAKLAD)
    assert u.potvrzeni is None and not u.vyprsel


def test_zadny_sweep_zadna_udalost():
    assert spust(MSS_TELEM, [UROVEN[0] | {"cena": 1.07900}]) == []


def test_neuzavrena_svicka_nepotvrzuje():
    (u,) = spust(MSS_TELEM, ted=START + timedelta(minutes=34))
    assert u.potvrzeni is None


def test_buy_side_zrcadlove():
    (u,) = spust(zrcadlo(MSS_TELEM), [{"par": "EURUSD", "cena": 1.08000, "strana": "buy-side", "nazev": "Asia High"}])
    assert u.smer == "SELL" and u.sweep_cena == pytest.approx(1.08020)
    assert u.potvrzeni.typ == "MSS" and u.potvrzeni.cena == pytest.approx(1.07880)
    assert u.potvrzeni.close == pytest.approx(1.07860)


IFVG = [
    (1.08180, 1.08200, 1.08160, 1.08190),
    (1.08190, 1.08220, 1.08150, 1.08160),   # swing high 1.08220
    (1.08160, 1.08170, 1.08100, 1.08105),   # spodek = horní hrana FVG 1.08100
    (1.08105, 1.08110, 1.08040, 1.08045),
    (1.08045, 1.08070, 1.08010, 1.08020),   # horní knot 1.08070 → medvědí FVG 1.08070–1.08100
    (1.08020, 1.08040, 1.07980, 1.08030),   # sweep
    (1.08030, 1.08130, 1.08025, 1.08120),   # tělo nad FVG, ale pod swing high
]


def test_ifvg_telem():
    (u,) = spust(IFVG)
    assert (u.potvrzeni.typ, u.potvrzeni.cena) == ("IFVG", 1.08100)


def test_ifvg_knotem_nic():
    (u,) = spust(IFVG[:-1] + [(1.08030, 1.08130, 1.08025, 1.08090)])
    assert u.potvrzeni is None


def test_mala_fvg_se_ignoruje():
    config = CONFIG | {"detektor": CONFIG["detektor"] | {"fvg_min_pip": {"5m": 3.5}}}
    (u,) = spust(IFVG, config=config)
    assert u.potvrzeni is None


def test_sweep_vyprsi():
    pozde = ZAKLAD + [(1.08080, 1.08090, 1.08060, 1.08070)] * 24 + [(1.08070, 1.08150, 1.08060, 1.08140)]
    (u,) = spust(pozde)
    assert u.potvrzeni is None and u.vyprsel


def test_vybrano_pred_pripravou():
    urovne = [UROVEN[0] | {"vybrano": "08:20"}]
    (u,) = spust(MSS_TELEM, urovne, od=START + timedelta(minutes=30))
    assert u.sweep_cas == START + timedelta(minutes=20) and u.potvrzeni


def test_jedna_uroven_jeden_kandidat():
    dvakrat = MSS_TELEM + [(1.08140, 1.08150, 1.07970, 1.07990), (1.07990, 1.08200, 1.07980, 1.08190)]
    (u,) = spust(dvakrat)
    assert u.potvrzeni.cas == START + timedelta(minutes=35)


def test_swing_a_fvg():
    m5 = detektor.agreguj(minuty(IFVG), "5m", START + timedelta(hours=1))
    assert [s["cena"] for s in detektor.swingy(m5) if s["typ"] == "high"] == [1.08220]
    assert any(m["typ"] == "medvědí" and (m["od"], m["do"]) == (1.08070, 1.08100) for m in detektor.fvg(m5, 2.0))


@pytest.mark.parametrize("den, ny", [
    (date(2026, 12, 3), "13:00"), (date(2026, 7, 1), "13:00"),
    (date(2026, 10, 28), "12:00"), (date(2026, 3, 12), "12:00"),
])
def test_okna_a_letni_cas(den, ny):
    okna = {n: f"{od:%H:%M}" for n, od, _ in detektor.okna_vstupu(den, CONFIG)}
    assert okna == {"london": "08:00", "ny": ny}


def kal(**zmeny):
    return {"datum": "2026-12-03", "stazeno": "2026-12-03T08:00", "chyba": None,
            "zakazana_okna": [["09:00", "09:40", "EUR CPI"]]} | zmeny


@pytest.mark.parametrize("hm, kalendar_, stav, duvod", [
    ("08:35", kal(), {}, None),
    ("07:55", kal(), {}, "mimo okno"),
    ("11:00", kal(), {}, "mimo okno"),
    ("09:15", kal(), {}, "zakázané okno"),
    ("08:35", None, {}, "kalendář neplatný"),
    ("08:35", kal(), {"verdikt_dne": "NEOBCHODOVAT"}, "NEOBCHODOVAT"),
    ("08:35", kal(), {"vyhry": 1}, "výhra"),
    ("08:35", kal(), {"ztraty": 2}, "ztráty"),
    ("08:35", kal(), {"obchody": 2}, "počet"),
    ("08:35", kal(), {"otevreny_obchod": True}, "otevřený"),
    ("08:35", kal(), {"pauza": True}, "pauza"),
    ("08:35", kal(), {"buzeni": 10}, "limit buzení"),
])
def test_strazci(hm, kalendar_, stav, duvod):
    cas = datetime.fromisoformat(f"2026-12-03 {hm}").replace(tzinfo=PRAHA)
    vysledek = detektor.duvod_nebuzeni(cas, kalendar_, CONFIG, stav)
    assert vysledek is None if duvod is None else duvod in vysledek


def test_seskupeni_do_dvou_minut():
    t = START
    assert detektor.seskup([t, t + timedelta(minutes=10), t + timedelta(minutes=2)]) == [[0, 2], [1]]


def test_rezim_uroven_budi_uz_pri_sweepu():
    config = CONFIG | {"detektor": CONFIG["detektor"] | {"rezim_buzeni": "uroven"}}
    (u,) = spust(ZAKLAD)
    assert detektor.cas_buzeni(u, CONFIG) is None
    assert detektor.cas_buzeni(u, config) == START + timedelta(minutes=21)


def test_opacna_uroven():
    assert [detektor.opacna_uroven(n) for n in ("Asia Low", "London High", "PDH")] == ["Asia High", "London Low", "PDL"]



def _hodiny(svicky):
    """1H svíčky (high, low, close) od 2026-11-02 10:00 UTC; 1m řádky jsou konstantní, extrémy v 1. a 2. minutě."""
    import pandas as pd
    radky, idx = [], []
    for n, (h, low, c) in enumerate(svicky):
        for m in range(60):
            cena = c if m > 1 else (h if m == 0 else low)
            radky.append((cena, h if m == 0 else cena, low if m == 1 else cena, c if m == 59 else cena))
            idx.append(pd.Timestamp("2026-11-02 10:00", tz="UTC") + pd.Timedelta(hours=n, minutes=m))
    return pd.DataFrame(radky, columns=["open", "high", "low", "close"], index=pd.DatetimeIndex(idx))


def _stav(ctvrta):
    from datetime import datetime
    from budik import detektor
    from budik.config import PRAHA, nacti_config
    m1 = _hodiny([(1.1050, 1.1030, 1.1040), (1.1035, 1.1010, 1.1020), (1.1000, 1.0980, 1.0990), ctvrta, (1.0990, 1.0980, 1.0985)])
    vys = [f for f in detektor.htf_fvg(m1, datetime(2026, 11, 2, 16, tzinfo=PRAHA), nacti_config())
           if f["tf"] == "1H" and f["typ"] == "medvědí" and f["do"] == 1.1030]
    assert len(vys) == 1 and vys[0]["od"] == 1.1000
    return vys[0]["stav"]


def test_htf_fvg_vlastni_extrem_3_svicky_neni_test():
    assert _stav((1.0995, 1.0985, 1.0990)).startswith("NEDOTČENÁ")


def test_htf_fvg_dotek_knotem_je_testovana_a_telo_za_ni_invertovana():
    assert _stav((1.1010, 1.0985, 1.0990)).startswith("TESTOVANÁ 1×")
    assert _stav((1.1040, 1.0985, 1.1035)).startswith("INVERTOVANÁ")
