"""Telegram: zprávy, tlačítka a příkazy (SPEC 7). Přímo přes Bot API, bez dalších knihoven.

`python -m budik.telegram_bot --overit`  ověří token a chat (nic neposílá)
`python -m budik.telegram_bot --test`    pošle zkušební signál a poslouchá (ukončení Ctrl+C)

Token se nikdy nevypisuje ani do chybových hlášek.
"""
import argparse
import json
import os
import secrets
import time
from datetime import datetime
from pathlib import Path

import requests
from dotenv import load_dotenv

from . import kalendar
from .config import KOREN, PRAHA, nacti_config

POMOC = """Příkazy:
/stav – dnešní stav, plán a kalendář
/plan – ranní zpráva znovu
/zustatek 10250 – nastaví zůstatek (bez čísla ho ukáže)
/analyzuj – ruční analýza
/pauza – nebudit · /pokracuj – zase budit
/zavreno 1.08500 – ručně zavřený obchod
/pomoc – tato nápověda"""


def api_z_env(koren: Path = KOREN):
    """(volání Bot API, chat_id) z .env."""
    load_dotenv(koren / ".env")
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN", "").strip(), os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        raise RuntimeError("v .env chybí TELEGRAM_BOT_TOKEN nebo TELEGRAM_CHAT_ID")

    def volej(metoda: str, soubor: Path | None = None, **parametry):
        url = f"https://api.telegram.org/bot{token}/{metoda}"
        try:
            if soubor:                              # příloha = multipart místo JSON
                with open(soubor, "rb") as f:
                    odpoved = requests.post(url, data=parametry, files={"document": (soubor.name, f, "text/html")},
                                            timeout=60).json()
            else:
                odpoved = requests.post(url, json=parametry, timeout=parametry.get("timeout", 0) + 20).json()
        except (requests.RequestException, ValueError) as e:
            raise RuntimeError(f"Telegram {metoda}: {str(e).replace(token, '***')}") from None
        if not odpoved.get("ok"):
            raise RuntimeError(f"Telegram {metoda}: {odpoved.get('description')}")
        return odpoved["result"]

    return volej, chat


def _nacti(cesta: Path, vychozi: dict) -> dict:
    try:
        return json.loads(cesta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return vychozi


def _zapis(cesta: Path, obsah: dict) -> None:
    cesta.parent.mkdir(parents=True, exist_ok=True)
    docasny = cesta.with_suffix(".tmp")
    docasny.write_text(json.dumps(obsah, ensure_ascii=False, indent=2), encoding="utf-8")
    docasny.replace(cesta)


def cislo(text: str) -> float | None:
    try:
        return float(text.replace(" ", "").replace(" ", "").replace(",", "."))
    except ValueError:
        return None


def tlacitka(*dvojice: tuple[str, str]) -> dict:
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in dvojice]]}


class Bot:
    """Stav signálů a čekajících dotazů přežije restart (`state/telegram.json`).

    `akce` doplní budík: {"analyzuj": f(), "zavreno": f(cena), "vstup": f(id, cena),
    "nevstup": f(id), "zavrel": f(id)}; funkce smí vrátit text odpovědi.
    """

    def __init__(self, volej, chat_id: str, koren: Path = KOREN, akce: dict | None = None, hodiny=None):
        self.volej, self.chat_id, self.koren = volej, str(chat_id), koren
        self.akce = akce or {}
        self.hodiny = hodiny or (lambda: datetime.now(PRAHA))
        self.soubor = koren / "state" / "telegram.json"
        self.offset = None

    def posli(self, text: str, klavesnice: dict | None = None) -> None:
        parametry = {"chat_id": self.chat_id, "text": text[:4000]}
        if klavesnice:
            parametry["reply_markup"] = klavesnice
        self.volej("sendMessage", **parametry)

    def posli_soubor(self, cesta: Path, popisek: str) -> None:
        self.volej("sendDocument", soubor=Path(cesta), chat_id=self.chat_id, caption=popisek[:1000])

    def zeptej(self, text: str) -> None:
        # ve skupině bot kvůli „privacy mode“ uvidí obyčejný text jen jako odpověď na svou zprávu
        self.posli(text, {"force_reply": True})

    def posli_signal(self, id_signalu: str, text: str, entry: float) -> None:
        data = _nacti(self.soubor, {"signaly": {}})
        data["signaly"][id_signalu] = {"stav": "CEKA", "entry": entry}
        _zapis(self.soubor, data)
        self.posli(text, tlacitka(("✅ Vstoupil jsem", f"vstup:{id_signalu}"),
                                  ("❌ Nevstupuji", f"nevstup:{id_signalu}")))

    def _akce(self, nazev: str, *args, vychozi: str) -> str:
        funkce = self.akce.get(nazev)
        return (funkce(*args) if funkce else None) or vychozi

    # ---------- příjem ----------

    def zpracuj(self, update: dict) -> None:
        dotaz = update.get("callback_query")
        zprava = dotaz.get("message") if dotaz else update.get("message")
        if not zprava or str(zprava.get("chat", {}).get("id")) != self.chat_id:
            return                                  # cizí chat se ignoruje
        if dotaz:
            self._tlacitko(dotaz)
            return
        text = (zprava.get("text") or "").strip()
        if text.startswith("/"):
            prikaz, _, zbytek = text.partition(" ")
            self._prikaz(prikaz.split("@")[0].lower(), zbytek.strip())
        elif text:
            self._cena(text)

    def _tlacitko(self, dotaz: dict) -> None:
        akce, _, id_signalu = dotaz.get("data", "").partition(":")
        data = _nacti(self.soubor, {"signaly": {}})
        signal = data["signaly"].get(id_signalu)
        platne = {"vstup": "CEKA", "nevstup": "CEKA", "zavrel": "OTEVRENY"}
        if not signal or platne.get(akce) != signal["stav"]:
            self.volej("answerCallbackQuery", callback_query_id=dotaz["id"], text="Už neplatí.")
            return
        self.volej("answerCallbackQuery", callback_query_id=dotaz["id"])
        if akce == "vstup":
            signal["stav"], data["ceka_na_cenu"] = "DOTAZ_CENY", id_signalu
            _zapis(self.soubor, data)
            self.zeptej(f"Za jakou cenu? Odpověz číslem, nebo „ok“ = {signal['entry']:.5f}")
        elif akce == "nevstup":
            signal["stav"] = "NEVSTOUPENO"
            _zapis(self.soubor, data)
            self.posli(self._akce("nevstup", id_signalu, vychozi="❌ Nevstupuješ. Zapsáno."))
        else:
            signal["stav"] = "ZAVRENY"
            _zapis(self.soubor, data)
            self.posli(self._akce("zavrel", id_signalu, vychozi="🔒 Zavřeno. Zapsáno."))

    def _cena(self, text: str) -> None:
        data = _nacti(self.soubor, {"signaly": {}})
        id_signalu = data.get("ceka_na_cenu")
        if not id_signalu:
            return                                  # běžný hovor ve skupině
        signal = data["signaly"][id_signalu]
        cena = signal["entry"] if text.lower() == "ok" else cislo(text)
        if cena is None or not 0.5 < cena < 2:
            self.zeptej("Tomu nerozumím. Odpověz cenou (např. 1.08420), nebo „ok“.")
            return
        signal |= {"stav": "OTEVRENY", "vstup_cena": cena}
        del data["ceka_na_cenu"]
        _zapis(self.soubor, data)
        self.posli(self._akce("vstup", id_signalu, cena, vychozi=f"✅ Vstup {cena:.5f} zapsán."),
                   tlacitka(("🔒 Zavřel jsem", f"zavrel:{id_signalu}")))

    # ---------- příkazy ----------

    def _soubor_dne(self) -> Path:
        return self.koren / "state" / f"{self.hodiny():%Y-%m-%d}.json"

    def _prikaz(self, prikaz: str, zbytek: str) -> None:
        if prikaz in ("/pomoc", "/start", "/help"):
            self.posli(POMOC)
        elif prikaz == "/stav":
            self.posli(self._stav())
        elif prikaz == "/plan":
            plan = _nacti(self.koren / "journal" / f"{self.hodiny():%Y-%m-%d}" / "plan.json", {})
            self.posli(plan.get("telegram") or "Dnes zatím není ranní plán.")
        elif prikaz == "/zustatek":
            self._zustatek(zbytek)
        elif prikaz in ("/pauza", "/pokracuj"):
            stav = _nacti(self._soubor_dne(), {})
            stav["pauza"] = prikaz == "/pauza"
            _zapis(self._soubor_dne(), stav)
            self.posli("⏸ Pauza – dnes nebudím. /pokracuj ji zruší." if stav["pauza"] else "▶️ Zase budím.")
        elif prikaz == "/analyzuj":
            self.posli(self._akce("analyzuj", vychozi="Ruční analýza zatím není zapojená."))
        elif prikaz == "/zavreno":
            cena = cislo(zbytek)
            if cena is None or not 0.5 < cena < 2:
                self.posli("Napiš to s cenou, např. /zavreno 1.08500")
            else:
                self.posli(self._akce("zavreno", cena, vychozi="Hlídání obchodu zatím není zapojené."))
        else:
            self.posli("Neznámý příkaz.\n" + POMOC)

    def _zustatek(self, zbytek: str) -> None:
        cesta = self.koren / "config" / "ucet.json"
        ucet = _nacti(cesta, {})
        if not ucet:
            self.posli("⚠️ Nejde přečíst config/ucet.json.")
            return
        if not zbytek:
            self.posli(f"Zůstatek: {ucet['zustatek']:.2f} {ucet['mena']} (aktualizováno {ucet.get('aktualizovano')})")
            return
        novy = cislo(zbytek)
        if novy is None or not 0 < novy < 10_000_000:
            self.posli("Zůstatek musí být kladné číslo, např. /zustatek 10250,50")
            return
        stary = ucet["zustatek"]
        ucet |= {"zustatek": novy, "aktualizovano": f"{self.hodiny():%Y-%m-%d}"}
        _zapis(cesta, ucet)
        self.posli(f"Zůstatek: {stary:.2f} → {novy:.2f} {ucet['mena']}")

    def _stav(self) -> str:
        ted = self.hodiny()
        den = self.koren / "journal" / f"{ted:%Y-%m-%d}"
        stav, plan = _nacti(self._soubor_dne(), {}), _nacti(den / "plan.json", {})
        config = nacti_config()
        ok, duvod = kalendar.platnost(_nacti(den / "kalendar.json", {}) or None, ted,
                                      config["kalendar"]["max_stari_min"])
        return "\n".join([
            f"Stav {ted:%d.%m. %H:%M}" + (" · ⏸ PAUZA" if stav.get("pauza") else ""),
            f"Plán: {plan.get('verdikt_dne', 'zatím není')}",
            f"Kalendář: {'platný' if ok else 'neplatný – ' + duvod}",
            f"Buzení {stav.get('buzeni', 0)} · obchody {stav.get('obchody', 0)} · "
            f"výhry {stav.get('vyhry', 0)} · ztráty {stav.get('ztraty', 0)}"])

    # ---------- smyčka ----------

    def preskoc_stare(self) -> None:
        posledni = self.volej("getUpdates", offset=-1, timeout=0)
        if posledni:
            self.offset = posledni[-1]["update_id"] + 1

    def krok(self, cekat_s: int = 25) -> None:
        parametry = {"timeout": cekat_s, "allowed_updates": ["message", "callback_query"]}
        if self.offset:
            parametry["offset"] = self.offset
        for update in self.volej("getUpdates", **parametry):
            self.offset = update["update_id"] + 1
            try:
                self.zpracuj(update)
            except Exception as e:                  # jedna vadná zpráva nesmí shodit budík
                print(f"Chyba při zpracování zprávy: {type(e).__name__}: {e}")


def posli(text: str) -> None:
    """Jednorázová zpráva (úklid, varování)."""
    Bot(*api_z_env()).posli(text)


def main() -> None:
    parser = argparse.ArgumentParser(description="Zkouška Telegramu")
    volba = parser.add_mutually_exclusive_group(required=True)
    volba.add_argument("--overit", action="store_true", help="jen ověří token a chat, nic neposílá")
    volba.add_argument("--test", action="store_true", help="pošle zkušební signál a poslouchá")
    args = parser.parse_args()
    try:
        volej, chat = api_z_env()
        if args.overit:
            volej("getMe")
            print(f"Token v pořádku, chat dostupný (typ: {volej('getChat', chat_id=chat)['type']}).")
            return
        bot = Bot(volej, chat)
        bot.preskoc_stare()
        bot.posli_signal(f"test-{secrets.token_hex(2)}",
                         "🧪 ZKOUŠKA – NEOBCHODOVAT\nEntry: 1.08420\nZkus tlačítko, odpověď cenou a /zustatek.",
                         1.08420)
        print("Zkušební zpráva odeslána. Poslouchám, ukončíš Ctrl+C.")
        while True:
            try:
                bot.krok()
            except RuntimeError as e:
                print(e)
                time.sleep(5)
    except KeyboardInterrupt:
        print("Konec.")
    except RuntimeError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
