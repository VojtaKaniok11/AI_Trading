from datetime import datetime

import pytest

from budik import kalendar
from budik.config import PRAHA

CONFIG = {"kalendar": {"url": "test", "obnova_min": 60, "max_stari_min": 120}}


def udalost(datum, mena, impact, nazev):
    return {"date": datum, "country": mena, "impact": impact, "title": nazev}


FEED = [
    udalost("2026-11-29T18:00:00-05:00", "JPY", "Low", "Něco"),
    udalost("2026-12-03T08:30:00-05:00", "USD", "High", "CPI m/m"),
    udalost("2026-12-03T08:30:00-05:00", "USD", "High", "Core CPI m/m"),
    udalost("2026-12-03T14:00:00-05:00", "USD", "High", "Federal Funds Rate"),
    udalost("2026-12-03T03:00:00-05:00", "EUR", "Holiday", "German Bank Holiday"),
    udalost("2026-12-03T10:00:00-05:00", "USD", "Medium", "Orange"),
    udalost("2026-12-03T10:00:00-05:00", "GBP", "High", "Cizí měna"),
    udalost("2026-12-04T08:30:00-05:00", "USD", "High", "Non-Farm Employment Change"),
]


def cas(text):
    return datetime.fromisoformat(text).replace(tzinfo=PRAHA)


def test_sestaveni_dne():
    kal = kalendar.sestav(FEED, cas("2026-12-03 07:00"), "test")
    assert kal["datum"] == "2026-12-03" and kal["stazeno"] == "2026-12-03T07:00" and kal["chyba"] is None
    assert [u["cas"] for u in kal["udalosti"]] == ["14:30", "14:30", "20:00"]
    assert kal["zakazana_okna"] == [["14:00", "14:40", "USD CPI m/m, USD Core CPI m/m"],
                                    ["19:30", "20:10", "USD Federal Funds Rate"]]
    assert kal["bank_holiday"] == []
    assert [u["fomc"] for u in kal["udalosti"]] == [False, False, True]


@pytest.mark.parametrize("den, mena, plati", [
    ("2026-12-08", "EUR", False),     # italský svátek
    ("2026-05-14", "EUR", False),     # Nanebevstoupení: TARGET otevřený
    ("2026-04-03", "EUR", True),      # Velký pátek
    ("2027-03-29", "EUR", True),      # Velikonoční pondělí
    ("2026-05-01", "EUR", True),
    ("2026-12-25", "EUR", True),
    ("2026-11-26", "USD", True),      # americké svátky platí všechny
])
def test_bank_holiday_jen_cela_eurozona_nebo_usa(den, mena, plati):
    feed = [udalost(f"{den}T03:00:00-05:00", mena, "Holiday", "Bank Holiday")]
    assert bool(kalendar.sestav(feed, cas(f"{den} 07:00"), "t")["bank_holiday"]) is plati


def test_rozdilny_letni_cas():
    feed = [udalost("2026-10-28T08:30:00-04:00", "USD", "High", "CPI")]
    assert kalendar.sestav(feed, cas("2026-10-28 07:00"), "t")["udalosti"][0]["cas"] == "13:30"


@pytest.mark.parametrize("hm, v_okne", [("13:59", False), ("14:00", True), ("14:40", True), ("14:41", False)])
def test_zakazane_okno(hm, v_okne):
    kal = kalendar.sestav(FEED, cas("2026-12-03 07:00"), "t")
    assert bool(kalendar.zakazane_okno(kal, cas(f"2026-12-03 {hm}"))) is v_okne


@pytest.mark.parametrize("zmena, ted, ok", [
    ({}, "2026-12-03 09:00", True),                          # přesně 120 min
    ({}, "2026-12-03 09:01", False),                         # starý
    ({}, "2026-12-04 07:30", False),                         # včerejší
    ({"chyba": "timeout"}, "2026-12-03 07:30", False),
    ({"stazeno": None}, "2026-12-03 07:30", False),
])
def test_platnost(zmena, ted, ok):
    kal = kalendar.sestav(FEED, cas("2026-12-03 07:00"), "t") | zmena
    assert kalendar.platnost(kal, cas(ted), 120)[0] is ok


def test_chybejici_kalendar_neplati():
    assert kalendar.platnost(None, cas("2026-12-03 07:00"), 120)[0] is False


def test_feed_z_jineho_tydne():
    with pytest.raises(RuntimeError):
        kalendar.sestav(FEED, cas("2026-12-07 07:00"), "t")


def test_obnova_nejvys_jednou_za_hodinu_a_chyba(tmp_path):
    volani = []

    def dobry(url):
        volani.append(url)
        return FEED

    def spatny(url):
        volani.append(url)
        raise RuntimeError("429")

    kalendar.obnov(CONFIG, cas("2026-12-03 07:00"), koren=tmp_path, stahovac=dobry)
    kalendar.obnov(CONFIG, cas("2026-12-03 07:59"), koren=tmp_path, stahovac=dobry)
    assert len(volani) == 1
    kal = kalendar.obnov(CONFIG, cas("2026-12-03 08:00"), koren=tmp_path, stahovac=spatny)
    assert kal["chyba"] == "429" and kal["stazeno"] == "2026-12-03T07:00" and kal["zakazana_okna"]
    kalendar.obnov(CONFIG, cas("2026-12-03 08:30"), koren=tmp_path, stahovac=spatny)
    assert len(volani) == 2                                   # ani po chybě častěji
    kal = kalendar.obnov(CONFIG, cas("2026-12-03 09:00"), koren=tmp_path, stahovac=dobry)
    assert kal["chyba"] is None and kal["stazeno"] == "2026-12-03T09:00"


def test_selhani_bez_predchoziho_souboru(tmp_path):
    def spatny(url):
        raise RuntimeError("bez sítě")

    kal = kalendar.obnov(CONFIG, cas("2026-12-03 07:00"), koren=tmp_path, stahovac=spatny)
    assert not kalendar.platnost(kal, cas("2026-12-03 07:00"), 120)[0]
