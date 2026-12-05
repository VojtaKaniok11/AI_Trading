import json
from datetime import datetime

import pytest

from budik import telegram_bot as tb
from budik.config import PRAHA

TED = datetime(2026, 12, 3, 9, 40, tzinfo=PRAHA)


@pytest.fixture
def bot(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "ucet.json").write_text('{"mena":"EUR","zustatek":10000.0}', encoding="utf-8")
    volani = []
    b = tb.Bot(lambda metoda, **p: volani.append((metoda, p)), "-100", tmp_path, hodiny=lambda: TED)
    b.volani = volani
    return b


def zprava(text, chat=-100):
    return {"message": {"chat": {"id": chat}, "text": text}}


def klik(data, chat=-100):
    return {"callback_query": {"id": "1", "data": data, "message": {"chat": {"id": chat}}}}


def texty(bot):
    return [p["text"] for m, p in bot.volani if "text" in p]


def ucet(bot):
    return json.loads((bot.koren / "config" / "ucet.json").read_text(encoding="utf-8"))


def test_cizi_chat_se_ignoruje(bot):
    bot.zpracuj(zprava("/zustatek 1", chat=555))
    bot.zpracuj(klik("vstup:a", chat=555))
    assert bot.volani == [] and ucet(bot)["zustatek"] == 10000


@pytest.mark.parametrize("text", ["/zustatek 10250,50", "/zustatek@muj_bot 10 250.50"])
def test_zustatek(bot, text):
    bot.zpracuj(zprava(text))
    assert ucet(bot) == {"mena": "EUR", "zustatek": 10250.5, "aktualizovano": "2026-12-03"}


@pytest.mark.parametrize("text", ["/zustatek abc", "/zustatek -5", "/zustatek 0", "/zustatek nan"])
def test_zustatek_nesmysl(bot, text):
    bot.zpracuj(zprava(text))
    assert ucet(bot)["zustatek"] == 10000 and "kladné" in texty(bot)[-1]


def test_vstup_s_cenou_a_zavreni(bot):
    bot.posli_signal("s1", "signál", 1.0842)
    bot.zpracuj(klik("vstup:s1"))
    assert bot.volani[-1][1]["reply_markup"] == {"force_reply": True}
    bot.zpracuj(zprava("ahoj"))
    assert "nerozumím" in texty(bot)[-1]
    bot.zpracuj(zprava("1,08430"))
    assert "1.08430" in texty(bot)[-1]
    bot.zpracuj(klik("nevstup:s1"))
    assert texty(bot)[-1] == "Už neplatí."
    bot.zpracuj(klik("zavrel:s1"))
    assert "Zavřeno" in texty(bot)[-1]


def test_ok_znamena_entry_a_stav_prezije_restart(bot):
    bot.posli_signal("s2", "signál", 1.0842)
    bot.zpracuj(klik("vstup:s2"))
    novy = tb.Bot(bot.volej, "-100", bot.koren, hodiny=bot.hodiny)
    novy.zpracuj(zprava("ok"))
    assert "1.08420" in texty(bot)[-1]


def test_pauza_a_stav(bot):
    bot.zpracuj(zprava("/pauza"))
    bot.zpracuj(zprava("/stav"))
    assert "PAUZA" in texty(bot)[-1] and "neplatný" in texty(bot)[-1]
    bot.zpracuj(zprava("/pokracuj"))
    bot.zpracuj(zprava("/stav"))
    assert "PAUZA" not in texty(bot)[-1]


def test_bez_cekajiciho_dotazu_text_ignoruje(bot):
    bot.zpracuj(zprava("1.08400"))
    assert bot.volani == []
