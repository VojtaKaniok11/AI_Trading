"""Budík: `python -m budik [--replay DATUM…] [--bez-ai] [--bez-telegramu]` (SPEC 3).

Nic nerozhoduje o obchodech. Každá chyba se zaloguje a pošle na Telegram, smyčka běží dál.
"""
import argparse
import json
import logging
import math
import secrets
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from logging.handlers import RotatingFileHandler

import pandas as pd

from . import detektor, grafy, hlidani, kalendar, replay, shrnuti, spoustec, stav as stav_mod, telegram_bot, uklid
from .config import KOREN, PRAHA, VYSTUPY, nacti_config
from .data import bid_ask, vytvor_zdroj

log = logging.getLogger("budik")


def nacti_data(config: dict, dni: int = 45):
    """Stáhne novinky z MT5 a vrátí sklad."""
    zdroj = vytvor_zdroj(config)
    try:
        for par in config["data"]["pary"]:
            zdroj.aktualizuj(par)
        # MT5 u symbolu, na který se dlouho nikdo neptal, napoprvé vrátí stará data (4. 12.: USDCAD/USDSEK do 10:01)
        for pokus in range(3):
            konce = {p: zdroj.sklad.posledni_cas(p) for p in config["data"]["pary"]}
            eur = konce.get("EURUSD")
            pozde = [p for p, k in konce.items() if eur and (k is None or eur - k > timedelta(minutes=10))]
            if not pozde:
                break
            log.warning("data pozadu za EURUSD: %s – stahuji znovu (pokus %d)", ", ".join(pozde), pokus + 1)
            time.sleep(3)
            for par in pozde:
                zdroj.aktualizuj(par)
        else:
            print(f"POZOR: páry stále pozadu za EURUSD: {', '.join(pozde)} – DXY/SMT bude neúplné.")
    finally:
        zdroj.odpoj()
    return zdroj.sklad


def _json(cesta, vychozi=None):
    try:
        return json.loads(cesta.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return vychozi


class Budik:
    def __init__(self, config: dict, bez_ai: bool, bot: telegram_bot.Bot | None):
        self.config, self.bez_ai, self.bot = config, bez_ai, bot
        self.zdroj = None
        self.beh = None              # (Beh, popis) – běží nejvýš jeden `claude -p`
        self.fronta = None           # nejvýš jedno čekající buzení
        self.rucne = False
        self.hlasene: dict[str, float] = {}
        self.posledni_tik = None
        self.den, self.stav = None, None
        if bot:
            bot.akce = {"analyzuj": self._analyzuj, "zavreno": self._zavreno, "vstup": self._vstup,
                        "nevstup": self._nevstup, "zavrel": self._zavrel}

    # ---------- komunikace ----------

    def posli(self, text: str) -> None:
        log.info(text)
        if self.bot:
            try:
                self.bot.posli(text)
            except RuntimeError as e:
                log.error("%s", e)

    def varuj(self, text: str) -> None:
        if time.monotonic() - self.hlasene.get(text, -1e9) >= 1800:
            self.hlasene[text] = time.monotonic()
            self.posli(f"⚠️ {text}")

    def _bezpecne(self, nazev: str, funkce, *args):
        try:
            return funkce(*args)
        except Exception as e:                      # budík nesmí spadnout kvůli jedné chybě
            log.exception(nazev)
            self.varuj(f"{nazev}: {type(e).__name__}: {e}")

    # ---------- akce z Telegramu ----------

    def _obchod(self, id_signalu: str) -> dict | None:
        return next((o for o in self.stav["hlidane"] if o["slozka"] == id_signalu), None)

    def _analyzuj(self) -> str:
        if self.beh:
            return "Analýza už běží."
        self.rucne = True
        return "Spouštím ruční analýzu…"

    def _vstup(self, id_signalu: str, cena: float) -> str | None:
        if o := self._obchod(id_signalu):
            o.update(typ="SKUTECNY", stav="OTEVRENY", vstup_cena=cena, konec=None, cas_konce=None,
                     vstup_cas=datetime.now(PRAHA).isoformat())
        return None

    def _nevstup(self, id_signalu: str) -> str:
        return "❌ Nevstupuješ. Dohraju ho papírově."

    def _zavrel(self, id_signalu: str) -> str:
        o = self._obchod(id_signalu)
        if not o or o["posledni"] is None:
            return "Takový otevřený obchod nehlídám."
        return self._ukonci(o, "RUCNE", o["posledni"])

    def _zavreno(self, cena: float) -> str:
        o = next((o for o in self.stav["hlidane"] if o["typ"] == "SKUTECNY" and o["stav"] == "OTEVRENY"), None)
        return self._ukonci(o, "RUCNE", cena) if o else "Žádný otevřený obchod."

    def _ukonci(self, o: dict, konec: str, cena: float) -> str:
        o.update(stav="KONEC", konec=konec, vystup_cena=cena, cas_konce=datetime.now(PRAHA).isoformat())
        v = self._uloz_vysledek(o)
        return f"🔒 Zavřeno za {cena:.5f}: {v['R']:+.2f} R ({v['pipy']:+.1f} pip)."

    def _uloz_vysledek(self, o: dict) -> dict:
        v = hlidani.vysledek(o)
        grafy.zapis_json(KOREN / "journal" / self.den.isoformat() / o["slozka"] / "vysledek.json", v)
        if o["typ"] == "SKUTECNY":
            stav_mod.zapocitej(self.stav, v["R"])
        self.stav["hlidane"] = [x for x in self.stav["hlidane"] if x is not o]
        return v

    # ---------- plán dne ----------

    def novy_den(self, den: date) -> None:
        self.den = den
        self.stav = stav_mod.nacti(den)
        if self.bot:
            uklid.pri_startu(datetime.now(PRAHA), odeslat=self.posli)

    @property
    def slozka_dne(self):
        return KOREN / "journal" / self.den.isoformat()

    def _kalendar(self, ted):
        kal = kalendar.obnov(self.config, ted)
        ok, duvod = kalendar.platnost(kal, ted, self.config["kalendar"]["max_stari_min"])
        if not ok:
            self.varuj(f"Kalendář neplatný: {duvod}. Nebudím.")
        return kal

    def _data(self, ted):
        return grafy.priprav_data(self.zdroj.sklad, ted, self.config)

    def _aktualizuj(self):
        if self.zdroj is None:
            self.zdroj = vytvor_zdroj(self.config)
        try:
            for par in self.config["data"]["pary"]:
                self.zdroj.aktualizuj(par)
        except Exception:
            self.zdroj = None           # příště se připojit znovu
            raise

    def krok_planu(self, ted: datetime) -> None:
        plan, hm = self.config["plan"], f"{ted:%H:%M}"
        hotove = self.stav["kroky"]

        def ma(nazev, klic, do="17:30"):
            if hotove.get(nazev) or not plan[klic] <= hm <= do:
                return False
            hotove[nazev] = hm
            return True

        if ma("kontrola", "kontrola"):
            self._aktualizuj()
            if not self.bez_ai:
                subprocess.run(["claude", "--version"], capture_output=True, check=True, timeout=60)
            self._dopocitej_stare()
        if ma("kalendar", "kalendar"):
            self._kalendar(ted)
            self.posli("☀️ Budík běží")
        if ma("grafy_rano", "grafy_rano", "12:00"):
            grafy.balik_rano(VYSTUPY / "rano" / self.den.isoformat(), self._data(ted), ted, self.config,
                             self._kalendar(ted))
        if not self.beh and hm >= plan["ranni_priprava"] and ma("ranni", "ranni_priprava", "12:00"):
            self._spust("ranni-priprava", self.slozka_dne, {"co": "rano"})
        if ma("grafy_den", "grafy_den"):
            grafy.balik_den(VYSTUPY / "den" / self.den.isoformat(), self._data(ted), ted, self.config)
        if hm >= self.config["obchod"]["varovani_konec_pc"] and not hotove.get("konec_pc"):
            hotove["konec_pc"] = hm
            if any(o["typ"] == "SKUTECNY" and o["stav"] == "OTEVRENY" for o in self.stav["hlidane"]):
                self.posli("⚠️ PC se za chvíli vypne, hlídej obchod sám.")
        if not self.beh and ma("review", "denni_review", "18:00"):
            self._spust("denni-review", self.slozka_dne, {"co": "review"})
            if self.bez_ai:
                self._posli_denni(ted)
        if ted.weekday() == 4 and not self.beh and hotove.get("review") and ma("tyden", "review_tydne", "18:00"):
            if self.bez_ai:
                self._posli_shrnuti()
            else:
                self._spust("review-tydne", self.slozka_dne, {"co": "tyden"})

    def _posli_denni(self, ted: datetime) -> None:
        """Denní shrnutí jako HTML po review: do shrnuti/den-<datum>/ a na Telegram (SPEC 3.8)."""
        try:
            m1 = self._data(ted)["EURUSD"]
        except Exception as chyba:
            log.warning("denní shrnutí bez grafu: %s", chyba)
            m1 = None
        cesta = shrnuti.vytvor_den(self.slozka_dne, self.den, m1=m1)
        log.info("denní shrnutí: %s", cesta)
        if self.bot:
            self.bot.posli_soubor(cesta, shrnuti.popisek_dne(self.den))

    def _posli_shrnuti(self) -> None:
        cesta = shrnuti.vytvor(self.den)
        log.info("týdenní shrnutí: %s", cesta)
        if self.bot:
            self.bot.posli_soubor(cesta, shrnuti.popisek(self.den))

    def _dopocitej_stare(self) -> None:
        """Papírové obchody z minulých dnů, které do vypnutí PC neskončily."""
        for soubor in sorted((KOREN / "state").glob("????-??-??.json"))[-5:]:
            den = date.fromisoformat(soubor.stem)
            if den >= self.den:
                continue
            stary = stav_mod.nacti(den)
            if not stary["hlidane"]:
                continue
            data = self._data(datetime.now(PRAHA))
            for o in stary["hlidane"]:
                if o["typ"] != "SKUTECNY":
                    hlidani.simuluj(o, data, hlidani.cas_dne(den, replay.KONEC_SIMULACE),
                                    self.config["obchod"]["spread_odhad_pip"], [])
                    grafy.zapis_json(KOREN / "journal" / den.isoformat() / o["slozka"] / "vysledek.json",
                                     hlidani.vysledek(o))
            stary["hlidane"] = [o for o in stary["hlidane"] if o["typ"] == "SKUTECNY"]
            stav_mod.uloz(den, stary)

    # ---------- claude ----------

    def _spust(self, skill: str, slozka, popis: dict) -> None:
        if self.bez_ai:
            log.info("bez AI: tady by se spustil %s (%s)", skill, slozka)
            return
        self.beh = (spoustec.Beh(skill, slozka, self.config), popis | {"slozka": slozka})

    def zkontroluj_beh(self, ted: datetime) -> None:
        if not self.beh or (v := self.beh[0].hotovo()) is None:
            return
        popis, self.beh = self.beh[1], None
        if not v["ok"]:
            self.varuj(f"{popis['co']}: {v['chyba']}")
            if popis["co"] != "tyden":
                return
        if popis["co"] == "tyden":              # i po chybě týmu: shrnutí vznikne aspoň z dat
            self._posli_shrnuti()
        elif popis["co"] == "rano":
            plan = _json(self.slozka_dne / "plan.json", {})
            self.stav["verdikt_dne"] = plan.get("verdikt_dne")
            self.posli(plan.get("telegram") or f"Plán: {plan.get('verdikt_dne')}")
        elif popis["co"] == "review":
            self.posli(_json(self.slozka_dne / "review.json", {}).get("telegram") or "Denní review hotové.")
            self._posli_denni(ted)
        elif popis["co"] == "setup":
            self._vyhodnot_signal(popis, ted)

    def _vyhodnot_signal(self, popis: dict, ted: datetime) -> None:
        slozka = popis["slozka"]
        signal = _json(slozka / "signal.json", {})
        analytik = _json(slozka / "analytik.json", {})
        stav, vznik = signal.get("stav"), popis["vznik"]
        kal = self._kalendar(ted)
        if stav == "CEKAT":
            self.stav["cekani"] = hlidani.nove_cekani(signal.get("dalsi_buzeni") or analytik.get("dalsi_buzeni"),
                                                      ted, self.config, slozka.name)
        if stav not in ("ANO", "NE"):
            return
        obchod = signal.get("obchod") or analytik
        if stav == "NE":
            if self.config["telegram"]["posilat_ne"]:
                self.posli(signal.get("telegram") or "Setup zamítnut Kritikem.")
        else:
            data = self._data(ted)
            proc = hlidani.over_signal(obchod, data["EURUSD"], vznik, ted, kal, self.config)
            limit = detektor.duvod_nebuzeni(ted, kal, self.config, self.stav)
            if proc or limit:
                grafy.zapis_json(slozka / "signal.json", signal | {"stav_budiku": "ZASTARALY", "duvod": proc or limit})
                self.posli(f"⚠️ Signál neposílám (ZASTARALÝ): {proc or limit}")
                return
        o = hlidani.novy_obchod(obchod, vznik, ted, self.config, slozka.name,
                                "PAPIROVY" if stav == "ANO" else "ZAMITNUTY")
        self.stav["hlidane"].append(o)
        if stav == "ANO" and self.bot:
            text = signal.get("telegram") or "Signál bez textu, viz journal."
            if (ted - vznik).total_seconds() / 60 > self.config["claude"]["max_stari_signalu_min"]:
                text += f"\n(ověřeno {ted:%H:%M})"
            self.bot.posli_signal(slozka.name, text, o["entry"])

    # ---------- trh ----------

    def vzbud(self, udalost: dict, ted: datetime) -> None:
        kal = self._kalendar(ted)
        nazev = f"{ted:%H%M}-{secrets.token_hex(2)}"
        slozka = self.slozka_dne / nazev
        tezka = VYSTUPY / "buzeni" / self.den.isoformat() / nazev
        self.stav["buzeni"] += 1
        grafy.balik_buzeni(tezka, self._data(ted), ted, self.config, kal, udalost,
                           _json(self.slozka_dne / "urovne.json", []), self.stav, zaznam=slozka)
        log.info("buzení: %s", replay.popis_udalosti(udalost) if udalost["typ"] != "rucne" else "ručně")
        self._spust("setup", slozka, {"co": "setup", "vznik": ted})

    def tik(self, ted: datetime) -> None:
        """Jednou za minutu: obchody, detektor, CEKAT."""
        self._aktualizuj()
        data = self._data(ted)
        eur = data["EURUSD"]
        if eur.empty or ted - eur.index[-1] > timedelta(minutes=4):
            self.varuj("Výpadek dat: poslední 1m svíčka je starší než 3 minuty.")
        od = self.posledni_tik or ted - timedelta(minutes=2)
        self.posledni_tik = ted
        kal = self._kalendar(ted)
        self._hlidej_obchody(data, od, ted, kal)
        self.stav["otevreny_obchod"] = any(o["typ"] == "SKUTECNY" and o["stav"] == "OTEVRENY"
                                           for o in self.stav["hlidane"])
        urovne = _json(self.slozka_dne / "urovne.json", [])
        udalosti = hlidani.kandidati(eur[eur.index >= ted - timedelta(days=10)], urovne, ted, self.config,
                                     self.stav, kal, self.slozka_dne / "detektor.csv")
        if (self.slozka_dne / "urovne.json").exists():          # před ranním plánem není co porovnávat
            hlidani.mimo_plan(eur[eur.index >= ted - timedelta(days=10)], urovne, ted, self.config, self.stav, kal,
                              self.slozka_dne / "detektor.csv")
        if udalosti:
            self.stav["cekani"] = None
            self.fronta = grafy.udalost_kandidata(udalosti[0]) if udalosti[0].potvrzeni else \
                {"typ": "sweep", "uroven": udalosti[0].uroven, "smer": udalosti[0].smer,
                 "sweep": {"cas": f"{udalosti[0].sweep_cas.astimezone(PRAHA):%H:%M}",
                           "cena": udalosti[0].sweep_cena}}
        elif self.stav["cekani"] and (p := hlidani.splnena_podminka(self.stav["cekani"], eur, ted)):
            puvod, self.stav["cekani"] = self.stav["cekani"]["puvod"], None
            if detektor.duvod_nebuzeni(ted, kal, self.config, self.stav) is None:
                self.fronta = {"typ": "cekat", "podminka": p, "puvodni": puvod}

    def _hlidej_obchody(self, data: dict, od: datetime, ted: datetime, kal: dict) -> None:
        eur, spread = data["EURUSD"], self.config["obchod"]["spread_odhad_pip"]
        nove = eur[(eur.index + pd.Timedelta(minutes=1) > od) & (eur.index + pd.Timedelta(minutes=1) <= ted)]
        for o in list(self.stav["hlidane"]):
            skutecny = o["typ"] == "SKUTECNY"
            kdy = datetime.fromisoformat(o["kdy"])
            if o["podminka_splnena"] is None and ted >= kdy:
                o["podminka_splnena"] = hlidani.zkontroluj_podminku(o, eur[eur.index < kdy])
                if o["typ"] == "PAPIROVY" and o["podminka"].get("typ") != "ihned":
                    bid, ask = bid_ask(float(eur["close"].iloc[-1]), spread)
                    self.posli(f"⏰ TEĎ ({ted:%H:%M}): podmínka splněna ✅ → {o['typ_prikazu']} {o['smer']} "
                               f"{o['entry']:.5f} · SL {o['sl']:.5f} · TP {o['tp2']:.5f} · BE {o['tp1']:.5f} · "
                               f"{o['loty']} lotu (bid {bid:.5f} / ask {ask:.5f})"
                               if o["podminka_splnena"] else
                               f"⛔ ({ted:%H:%M}) Podmínka nesplněna – NEVSTUPOVAT.")
            for cas, svicka in nove.iterrows():
                cas = cas.to_pydatetime()
                udalosti = hlidani.posun_obchod(o, cas, svicka, spread, kal.get("zakazana_okna"))
                ostatni = {p: data[p].loc[cas] for p in ("GBPUSD", "DXY") if p in data and cas in data[p].index}
                for par in hlidani.smt_u_cile(o, ostatni):
                    if skutecny:
                        self.posli(f"⚠️ SMT u cíle: {par} došel k {o['smt_cile'][par]} v {cas:%H:%M}, EURUSD ještě "
                                   "ne → doporučení: posuň SL na BE / zajisti zisk (STRATEGY 6.6)")
                if skutecny and "tp1" in udalosti:
                    self.posli("TP1 ✅ – posuň SL na BE (STRATEGY 6.4)")
                if "konec" in udalosti:
                    v = self._uloz_vysledek(o)
                    if skutecny:
                        self.posli(f"{v['konec']}: {v['R']:+.2f} R ({v['pipy']:+.1f} pip). Zkontroluj v MT5 a "
                                   "pošli /zustatek.")
                    break
            if skutecny and o["stav"] == "OTEVRENY":
                self._varuj_zpravu(o, ted, kal)

    def _varuj_zpravu(self, o: dict, ted: datetime, kal: dict) -> None:
        pred = self.config["obchod"]["varovani_pred_zpravou_min"]
        for u in kal.get("udalosti", []):
            if u["impact"] != "High":
                continue
            zbyva = (hlidani.cas_dne(self.den, u["cas"]) - ted).total_seconds() / 60
            if 0 < zbyva <= pred and u["nazev"] not in o.setdefault("zpravy_hlasene", []):
                o["zpravy_hlasene"].append(u["nazev"])
                self.posli(f"⏰ Za {math.ceil(zbyva)} min {u['mena']} {u['nazev']} – zavři pozici nejpozději "
                           "30 min před ní (STRATEGY 2.2)")

    # ---------- smyčka ----------

    def jeden_pruchod(self, ted: datetime) -> None:
        if self.den != ted.date():
            self._bezpecne("start dne", self.novy_den, ted.date())
        if ted.weekday() >= 5:
            return
        self._bezpecne("plán dne", self.krok_planu, ted)
        self._bezpecne("claude", self.zkontroluj_beh, ted)
        od, do = self.config["hlidani"]
        minuta = ted.replace(second=0, microsecond=0)
        if od <= f"{ted:%H:%M}" <= do and (self.posledni_tik is None or minuta > self.posledni_tik) and ted.second >= 3:
            self._bezpecne("hlídání trhu", self.tik, minuta)
        if self.rucne and not self.beh:
            self.rucne = False
            self._bezpecne("ruční analýza", self.vzbud, {"typ": "rucne"}, ted)
        elif self.fronta and not self.beh:
            udalost, self.fronta = self.fronta, None
            self._bezpecne("buzení", self.vzbud, udalost, ted)
        stav_mod.uloz(self.den, self.stav)

    def bez_prace(self, ted: datetime) -> None:
        if self.bot:
            self._bezpecne("Telegram", self.bot.krok, 5)
        else:
            time.sleep(5)


def dny_z_argumentu(hodnoty: list[str]) -> list[date]:
    """`2026-12-07` nebo rozsah `2026-12-07..2026-12-11` (v rozsahu jen pracovní dny)."""
    dny = []
    for hodnota in hodnoty:
        od, _, do = hodnota.partition("..")
        od = date.fromisoformat(od)
        if not do:
            dny.append(od)
            continue
        delka = (date.fromisoformat(do) - od).days
        if delka < 0:
            raise ValueError(f"rozsah {hodnota} končí dřív, než začíná")
        dny += [d for i in range(delka + 1) if (d := od + timedelta(days=i)).weekday() < 5]
    return dny


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m budik", description="Budík tradingového týmu")
    parser.add_argument("--replay", nargs="+", metavar="DEN|OD..DO", help="přehrát minulé dny")
    parser.add_argument("--bez-ai", action="store_true", help="nespouštět claude")
    parser.add_argument("--bez-telegramu", action="store_true")
    parser.add_argument("--max-buzeni", type=int, help="replay: nejvýš tolik buzení za den (šetří předplatné)")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    config = nacti_config()
    (VYSTUPY / "logy").mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", handlers=[
        logging.StreamHandler(sys.stdout),
        RotatingFileHandler(VYSTUPY / "logy" / "budik.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")])

    if args.replay:
        dny = dny_z_argumentu(args.replay)
        # bez živého budíku nikdo jiný týdenní feed nearchivuje a ForexFactory vydává jen aktuální týden
        if chyba := kalendar.obnov(config).get("chyba"):
            print(f"Kalendář se nepodařilo stáhnout ({chyba}) – dny mimo archiv budou neověřené.")
        try:
            sklad = nacti_data(config)
        except Exception as e:
            from .data import Sklad
            print(f"MT5 nedostupné ({e}) – beru jen uložená data.")
            sklad = Sklad()
        data = grafy.priprav_data(sklad, datetime.now(PRAHA), config,
                                  dni=(datetime.now(PRAHA).date() - min(dny)).days + 45)
        bot = None if args.bez_telegramu or args.bez_ai else telegram_bot.Bot(*telegram_bot.api_z_env())
        replay.spust(dny, data, config, args.bez_ai, args.max_buzeni, bot)
        return

    bot = None
    if not args.bez_telegramu:
        bot = telegram_bot.Bot(*telegram_bot.api_z_env())
        bot.preskoc_stare()
    budik = Budik(config, args.bez_ai, bot)
    log.info("Budík spuštěn (ukončení Ctrl+C).")
    try:
        while True:
            ted = datetime.now(PRAHA)
            budik.jeden_pruchod(ted)
            budik.bez_prace(ted)
    except KeyboardInterrupt:
        log.info("Konec.")


if __name__ == "__main__":
    main()
