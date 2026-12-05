from datetime import datetime, timezone

import pandas as pd
import pytest

from budik import dxy
from budik.data import Sklad, agreguj, bid_ask, diry, server_na_utc, utc_na_server

UTC = timezone.utc


def svicky(zacatek: str, pocet: int, cena: float = 1.08) -> pd.DataFrame:
    index = pd.date_range(zacatek, periods=pocet, freq="1min", tz="UTC", name="cas")
    close = [cena + i * 0.0001 for i in range(pocet)]
    return pd.DataFrame({"open": close, "high": [c + 0.0002 for c in close],
                         "low": [c - 0.0002 for c in close], "close": close}, index=index)


def epocha(text: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=UTC).timestamp())


@pytest.mark.parametrize("server, utc", [
    ("2026-12-03 16:09", "2026-12-03 15:09"),   # zima +1
    ("2026-07-01 16:09", "2026-07-01 14:09"),   # léto +2
])
def test_posun_serveru(server, utc):
    assert server_na_utc([epocha(server)])[0] == pd.Timestamp(utc, tz="UTC")
    assert utc_na_server(datetime.fromisoformat(utc).replace(tzinfo=UTC)).timestamp() == epocha(server)


def test_pevny_posun():
    assert server_na_utc([epocha("2026-07-01 16:00")], posun_h=3)[0] == pd.Timestamp("2026-07-01 13:00", tz="UTC")


def test_agregace_5m_jen_uzavrene():
    m1 = svicky("2026-12-03 10:00", 12)
    m5 = agreguj(m1, "5m", datetime(2026, 12, 3, 10, 12, tzinfo=UTC))
    assert len(m5) == 2                       # 10:10 ještě běží
    prvni = m5.iloc[0]
    assert prvni.open == m1.open.iloc[0] and prvni.close == m1.close.iloc[4]
    assert prvni.high == m1.high.iloc[:5].max() and prvni.low == m1.low.iloc[:5].min()


def test_neuzavrena_1m_se_nevraci():
    m1 = svicky("2026-12-03 10:00", 3)
    assert len(agreguj(m1, "1m", datetime(2026, 12, 3, 10, 2, 30, tzinfo=UTC))) == 2


@pytest.mark.parametrize("pred_koncem, otevreni_praha", [
    ("2026-12-02 21:58", "2026-12-01 23:00"),   # 17:00 NY = 23:00 Prague
    ("2026-10-27 20:58", "2026-10-26 22:00"),   # rozdílný letní čas = 22:00 Prague
])
def test_denni_svicka_konci_17_ny(pred_koncem, otevreni_praha):
    m1 = svicky(pred_koncem, 4)                 # 2 minuty před koncem dne a 2 po
    d1 = agreguj(m1, "D1", m1.index[-1].to_pydatetime() + pd.Timedelta(days=2))
    assert len(d1) == 2
    assert d1.index[0].tz_convert("Europe/Prague").strftime("%Y-%m-%d %H:%M") == otevreni_praha


def test_4h_zarovnane_na_17_ny():
    m1 = svicky("2026-12-03 06:00", 5)
    h4 = agreguj(m1, "4H", datetime(2026, 12, 3, 12, 0, tzinfo=UTC))
    assert h4.index[0] == pd.Timestamp("2026-12-03 06:00", tz="UTC")   # 01:00 NY


def test_diry():
    m1 = pd.concat([svicky("2026-12-03 10:00", 5), svicky("2026-12-03 10:30", 5)])
    assert len(diry(m1)) == 1
    vikend = pd.concat([svicky("2026-11-27 21:55", 5), svicky("2026-11-29 22:00", 5)])
    assert diry(vikend) == []


def test_sklad_ulozi_a_prepise():
    sklad = Sklad(":memory:")
    m1 = svicky("2026-12-03 10:00", 5)
    sklad.uloz("EURUSD", m1)
    sklad.uloz("EURUSD", m1)
    nacteno = sklad.nacti("EURUSD", m1.index[0].to_pydatetime(), m1.index[-1].to_pydatetime() + pd.Timedelta(minutes=1))
    pd.testing.assert_frame_equal(nacteno, m1, check_freq=False, check_index_type=False)


def pary(**ceny):
    index = pd.date_range("2026-12-03 10:00", periods=1, freq="1min", tz="UTC")
    return {p: pd.DataFrame([dict(zip(("open", "high", "low", "close"), v))], index=index) for p, v in ceny.items()}


def test_dxy_vzorec_a_meze():
    ceny = {"EURUSD": 1.08, "USDJPY": 150.0, "GBPUSD": 1.27, "USDCAD": 1.38, "USDSEK": 10.5, "USDCHF": 0.88}
    m1 = pary(**{p: (c, c * 1.001, c * 0.999, c) for p, c in ceny.items()})
    d = dxy.spocitej(m1).iloc[0]
    ocekavano = 50.14348112
    for par, vaha in dxy.VAHY.items():
        ocekavano *= ceny[par] ** vaha
    assert d.close == pytest.approx(ocekavano)
    assert d.low < d.close < d.high


def test_dxy_bez_paru_se_vypne():
    assert dxy.spocitej(pary(EURUSD=(1, 1, 1, 1))) is None


def test_bid_ask_kolem_stredu():
    assert bid_ask(1.08000, 1.5) == (1.079925, 1.080075)
