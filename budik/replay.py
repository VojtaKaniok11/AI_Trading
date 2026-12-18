"""Replay dne (SPEC 8): minutu po minutě z uložených 1m svíček.

Bez pohledu do budoucnosti: všechno, co vidí tým, vzniká jen ze svíček uzavřených k „teď“ a Claude běží
v izolované kopii projektu mimo projekt (bez cen, bez výsledků, bez čtení souborů mimo ni).
Průběh obchodu se simuluje až po verdiktu a výsledek se do kopie dostane až pro večerní review.

Záznamy: `journal/replay/<datum>/` · těžká data: `vystupy/replay/<datum>/`.
Předpoklad simulace: každé ANO by člověk zadal (po doběhnutí analýzy).
"""
import json
import math
import secrets
import shutil
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from . import detektor, grafy, hlidani, kalendar, plan_kontrola, shrnuti, spoustec, stav as stav_mod
from .config import KOREN, PRAHA, VYSTUPY

KONEC_SIMULACE = "22:00"        # papírové obchody se dohrávají z historie i po vypnutí PC
NEOVERENO = "ZPRÁVY NEOVĚŘENY"


def kalendar_pro_den(den: date, config: dict, koren: Path = KOREN) -> tuple[dict, str]:
    """Kalendář z archivovaného týdenního feedu; když žádný den neobsahuje, prázdný a neověřený."""
    archiv = koren / "vystupy" / "kalendar_feed"
    for soubor in sorted(archiv.glob("*.json"), reverse=True) if archiv.is_dir() else []:
        try:
            feed = json.loads(soubor.read_text(encoding="utf-8"))
            if not kalendar.pokryva_den(feed, den):
                continue
            # do `zdroj` nepatří datum stažení: tým by viděl datum po přehrávaném dni a kalendáři nevěřil
            kal = kalendar.sestav(feed, hlidani.cas_dne(den, "07:00"), "ForexFactory týdenní feed")
            return kal, f"kalendář z archivu feedu staženého {soubor.stem}"
        except (OSError, ValueError, KeyError, RuntimeError):
            continue
    kal = {"datum": den.isoformat(), "stazeno": None, "zdroj": NEOVERENO, "udalosti": [], "zakazana_okna": [],
           "bank_holiday": [], "chyba": None, "overeno": False}
    return kal, NEOVERENO


def cerstvy(kal: dict, ted: datetime) -> dict:
    return kal | {"stazeno": ted.astimezone(PRAHA).strftime(kalendar.FORMAT)}


def do_casu(data: dict, ted: datetime) -> dict:
    """Jen svíčky, které v čase `ted` už skončily."""
    return {par: df[df.index <= ted - timedelta(minutes=1)] for par, df in data.items()}


def izolovana_kopie(den: date, koren: Path = KOREN) -> Path:
    cil = Path(tempfile.gettempdir()) / "trading-replay" / f"{den.isoformat()}-{secrets.token_hex(3)}"
    cil.mkdir(parents=True)
    bez = shutil.ignore_patterns("__pycache__", "navrhy-lekci.md", "settings.local.json")
    for nazev in ("CLAUDE.md", "STRATEGY.md", "TEAM_RULES.md", "KONTRAKT_ANALYTIKA.md"):
        shutil.copy2(koren / nazev, cil / nazev)
    for nazev in (".claude", "knowledge", "budik"):
        shutil.copytree(koren / nazev, cil / nazev, ignore=bez)
    (cil / "config").mkdir()
    for nazev in ("config.yaml", "ucet.json"):
        shutil.copy2(koren / "config" / nazev, cil / "config" / nazev)
    (cil / "knowledge" / "navrhy-lekci.md").write_text("# Návrhy lekcí\n", encoding="utf-8")
    nastaveni = json.loads((cil / ".claude" / "settings.json").read_text(encoding="utf-8"))
    opravneni = nastaveni["permissions"]
    # číst smí jen uvnitř kopie (pracovní složka je povolená sama); plošné "Read/Glob/Grep" pryč
    opravneni["allow"] = [p for p in opravneni["allow"] if p not in ("Read", "Glob", "Grep")]
    projekt = "//" + koren.resolve().as_posix().replace(":", "").lstrip("/")
    opravneni["deny"] += [f"Read({projekt}/**)", f"Read({projekt.lower()}/**)"]
    (cil / ".claude" / "settings.json").write_text(json.dumps(nastaveni, indent=2), encoding="utf-8")
    return cil


def dodatek(ted: datetime, overeno: bool) -> str:
    text = (f"DŮLEŽITÉ: aktuální datum a čas je {ted:%Y-%m-%d %H:%M} Europe/Prague. Za „dnes“ a „teď“ ber tento čas, "
            "ne hodiny počítače, a předej to i agentům. Pracuj jen se soubory v této složce. "
            "Platnost kalendáře posuzuj vůči tomuto dni a času.")
    if overeno:
        text += (" Kalendář je z týdenního feedu, který tento den pokrývá; den bez Red Folder a Bank Holiday "
                 "je v pořádku a není to chyba.")
    if not overeno:
        text += (f" Zprávy pro tento den nejsou ověřené: kalendar.json ber jako platný den bez zpráv "
                 f"a ve výstupech uveď „{NEOVERENO}“.")
    return text


def _nacti(cesta: Path):
    try:
        return json.loads(cesta.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


class Replay:
    def __init__(self, den: date, data: dict, config: dict, bez_ai: bool, max_buzeni: int | None = None,
                 rezim: str | None = None, koren: Path = KOREN, vypis=print, beh=spoustec.Beh, bot=None):
        self.den, self.config, self.bez_ai, self.Beh, self.bot = den, config, bez_ai, beh, bot
        self._vypis = vypis
        if rezim:
            self.config = config | {"detektor": config["detektor"] | {"rezim_buzeni": rezim}}
        if max_buzeni:
            self.config = self.config | {"limity": self.config["limity"] | {"max_buzeni_den": max_buzeni}}
        od = hlidani.cas_dne(den, "00:00") - timedelta(days=45)
        konec = hlidani.cas_dne(den, KONEC_SIMULACE)
        self.data = {p: df[(df.index >= od) & (df.index < konec)] for p, df in data.items()}
        self.koren = koren
        self.kal, self.kal_popis = kalendar_pro_den(den, config, koren)
        self.overeno = self.kal.get("overeno", True)
        zaklad = koren / "journal" / "replay"
        nazev, n = den.isoformat() + ("-bez-ai" if bez_ai else ""), 1
        while (zaklad / (nazev if n == 1 else f"{nazev}-{n}")).exists():
            n += 1
        nazev = nazev if n == 1 else f"{nazev}-{n}"
        self.zaznam = zaklad / nazev
        self.zaznam.mkdir(parents=True)
        self.sim: datetime | None = None     # simulovaný čas pro deník
        self.tezke = koren / "vystupy" / "replay" / nazev
        self.pracovni = self.tezke / "prace" if bez_ai else izolovana_kopie(den, koren)
        self.den_prace = self.pracovni / "journal" / den.isoformat()
        self.den_prace.mkdir(parents=True, exist_ok=True)
        (self.den_prace / "detektor.csv").unlink(missing_ok=True)    # zbytek po srovnávacím běhu
        self.stav = stav_mod.novy()
        self.urovne: list[dict] = []
        self.buzeni: list[dict] = []
        self.behy: list[dict] = []
        self.obchody: list[dict] = []        # otevřené z pohledu simulovaného času
        self.plan: dict = {}
        self.mimo: list[dict] = []           # kandidáti mimo plán se simulovaným výsledkem
        self.kontrola_planu: list[str] = []

    # ---------- pomocné ----------

    def vypis(self, text: str) -> None:
        """Na obrazovku a do deníku `prubeh.log` (skutečný čas | simulovaný čas | co se stalo)."""
        self._vypis(text)
        self.denik(text.strip())

    def denik(self, text: str) -> None:
        sim = f"{self.sim:%H:%M}" if self.sim else "--:--"
        with open(self.zaznam / "prubeh.log", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now(PRAHA):%Y-%m-%d %H:%M:%S} | sim {sim} | {text}\n")

    def tg(self, text: str, soubor: Path | None = None) -> None:
        """Telegram jako naživo, ale každá zpráva je označená REPLAY. Vše, co odešlo, je v `telegram.log`."""
        if self.bez_ai or self.bot is None:
            return
        hlava = f"🔁 REPLAY {self.den:%d.%m.} (zpětně, NEZADÁVAT)"
        try:
            if soubor:
                self.bot.posli_soubor(soubor, f"{hlava} · {text}")
            else:
                self.bot.posli(f"{hlava}\n{text}")
            stav = "odesláno"
        except Exception as chyba:              # výpadek Telegramu nesmí shodit replay
            stav = f"NEODESLÁNO: {chyba}"
        sim = f"{self.sim:%H:%M}" if self.sim else "--:--"
        with open(self.zaznam / "telegram.log", "a", encoding="utf-8") as f:
            f.write(f"--- {datetime.now(PRAHA):%H:%M:%S} (sim {sim}) {stav}\n"
                    + (f"[soubor {soubor.name}] " if soubor else "") + f"{text}\n")
        self.denik(f"Telegram {stav}: {(soubor.name + ' ') if soubor else ''}{(text.splitlines() or [""])[0][:80]}")

    def _spust(self, skill: str, slozka: Path, ted: datetime) -> dict:
        v = self.Beh(skill, slozka, self.config, koren=self.pracovni, dodatek=dodatek(ted, self.overeno),
                     spotreba=self.koren / "journal" / "replay" / "spotreba.csv").pockej()
        self.behy.append({"skill": skill, "slozka": slozka.name, **v})
        self._prenes()
        self.vypis(f"    {skill}: {v['trvani_s']} s, ≈ {v['usd']} USD" + (f" · CHYBA: {v['chyba']}" if v["chyba"] else ""))
        return v

    def _prenes(self) -> None:
        shutil.copytree(self.den_prace, self.zaznam, dirs_exist_ok=True)
        for podslozka in ("rano", "buzeni", "den"):
            zdroj = self.pracovni / "vystupy" / podslozka
            if zdroj.is_dir() and not self.bez_ai:
                shutil.copytree(zdroj, self.tezke / podslozka, dirs_exist_ok=True)

    # ---------- průběh ----------

    def _vcerejsi_review(self) -> None:
        """Do kopie dá review minulého obchodního dne (živé, jinak nejnovější doběhnutý replay s AI) – ráno se na ně Analytik dívá."""
        for zpet in range(1, 6):
            d = self.den - timedelta(days=zpet)
            if d.weekday() > 4:
                continue
            kandidati = [self.koren / "journal" / d.isoformat()]
            kandidati += sorted((p for p in (self.koren / "journal" / "replay").glob(f"{d.isoformat()}*")
                                 if "bez-ai" not in p.name), reverse=True)
            for zdroj in kandidati:
                if (zdroj / "review.json").exists():
                    cil = self.pracovni / "journal" / d.isoformat()
                    cil.mkdir(parents=True, exist_ok=True)
                    for nazev in ("review.json", "review.md"):
                        if (zdroj / nazev).exists():
                            shutil.copy2(zdroj / nazev, cil / nazev)
                    return

    def rano(self) -> None:
        ted = hlidani.cas_dne(self.den, self.config["plan"]["grafy_rano"])
        self.sim = ted
        self.denik(f"start replaye {self.den} · kalendář: {self.kal_popis}")
        self.denik("data: " + pokryti_dat(self.data, self.den))
        if not self.bez_ai:
            self._vcerejsi_review()
        data = do_casu(self.data, ted)
        kal = cerstvy(self.kal, ted)
        grafy.zapis_json(self.den_prace / "kalendar.json", kal)
        if self.bez_ai:
            start = hlidani.cas_dne(self.den, self.config["hlidani"][0])
            self.urovne = detektor.vychozi_urovne(do_casu(self.data, start)["EURUSD"], self.den, start, self.config)
        else:
            grafy.balik_rano(self.pracovni / "vystupy" / "rano" / self.den.isoformat(), data, ted, self.config, kal)
            start = hlidani.cas_dne(self.den, self.config["plan"]["ranni_priprava"])
            v = self._spust("ranni-priprava", self.den_prace, start)
            if not v["ok"]:
                raise RuntimeError(f"ranní příprava selhala: {v['chyba']}")
            self.plan = _nacti(self.den_prace / "plan.json")
            self.urovne = _nacti(self.den_prace / "urovne.json")
            self.stav["verdikt_dne"] = self.plan.get("verdikt_dne")
            htf = _nacti(self.pracovni / "vystupy" / "rano" / self.den.isoformat() / "htf.json")
            self.kontrola_planu = plan_kontrola.zkontroluj(self.plan, htf if isinstance(htf, dict) else {})
            (self.zaznam / "plan_kontrola.txt").write_text("\n".join(self.kontrola_planu) or "OK", encoding="utf-8")
            self.denik(f"plán: {self.plan.get('verdikt_dne')} · bias {self.plan.get('bias')} · úrovní {len(self.urovne)} · "
                       f"kontrola plánu: {'; '.join(self.kontrola_planu) or 'OK'}")
            self.tg(str(self.plan.get("telegram") or f"Plán: {self.plan.get('verdikt_dne')}")
                    + (f"\n⚠️ Kontrola plánu: {'; '.join(self.kontrola_planu)}" if self.kontrola_planu else ""))
        grafy.zapis_json(self.den_prace / "urovne.json", self.urovne)
        self._prenes()

    def _uzavri_skoncene(self, ted: datetime) -> None:
        for o in list(self.obchody):
            konec = o["cas_konce"]
            if konec and datetime.fromisoformat(konec) <= ted:
                self.obchody.remove(o)
                stav_mod.zapocitej(self.stav, hlidani.vysledek(o)["R"])
        self.stav["otevreny_obchod"] = bool(self.obchody)

    def tik(self, ted: datetime) -> dict | None:
        """Vrátí udalost.json, pokud se má v tuto minutu budit."""
        self._uzavri_skoncene(ted)
        eur = self.data["EURUSD"]
        eur = eur[(eur.index >= ted - timedelta(days=10)) & (eur.index <= ted - timedelta(minutes=1))]
        if eur.empty:
            return None
        kal = cerstvy(self.kal, ted)
        udalosti = hlidani.kandidati(eur, self.urovne, ted, self.config, self.stav, kal,
                                     self.den_prace / "detektor.csv")
        for u in hlidani.mimo_plan(eur, self.urovne, ted, self.config, self.stav, kal,
                                   self.den_prace / "detektor.csv"):
            self._mimo(u, kal)
        if udalosti:
            self.stav["cekani"] = None
            prvni = udalosti[0]
            if prvni.potvrzeni and self.config["detektor"]["rezim_buzeni"] == "kandidat":
                udalost = grafy.udalost_kandidata(prvni)
            else:
                udalost = {"typ": "sweep", "uroven": prvni.uroven, "smer": prvni.smer,
                           "sweep": {"cas": f"{prvni.sweep_cas.astimezone(PRAHA):%H:%M}", "cena": prvni.sweep_cena}}
            if len(udalosti) > 1:
                udalost["dalsi_urovne"] = [u.uroven for u in udalosti[1:]]
            return udalost
        cekani = self.stav["cekani"]
        if cekani and (p := hlidani.splnena_podminka(cekani, eur, ted)):
            self.stav["cekani"] = None
            duvod = detektor.duvod_nebuzeni(ted, kal, self.config, self.stav)
            detektor.zapis_csv(self.den_prace / "detektor.csv", ted, "-", "CEKAT splněno", duvod is None, duvod or "")
            if duvod is None:
                return {"typ": "cekat", "podminka": p, "puvodni": cekani["puvod"]}
        return None

    def _mimo(self, u, kal: dict) -> None:
        """Výsledek jde jen do záznamu, ne do kopie pro tým (byl by to pohled do budoucnosti)."""
        o = hlidani.obchod_mimo_plan(u, self.config)
        if o is None:
            return
        hlidani.simuluj(o, self.data, hlidani.cas_dne(self.den, KONEC_SIMULACE),
                        self.config["obchod"]["spread_odhad_pip"], kal["zakazana_okna"])
        v = hlidani.vysledek(o)
        self.mimo.append({"cas": f"{u.potvrzeni.cas.astimezone(PRAHA):%H:%M}", "uroven": u.uroven, "smer": u.smer,
                          **{k: o[k] for k in ("entry", "sl", "tp1", "tp2")},
                          "konec": v["konec"], "R": v["R"], "be_aktivni": o["tp1_zasazen"]})
        grafy.zapis_json(self.zaznam / "mimo_plan.json", self.mimo)
        m = self.mimo[-1]
        self.denik(f"mimo plán (nebudí): {m['cas']} {m['uroven']} {m['smer']} → {m['konec']} {m['R']} R")

    def vzbud(self, udalost: dict, ted: datetime) -> datetime:
        """Jedno buzení: balík dat, tým, vyhodnocení. Vrací simulovaný čas, kdy analýza skončila."""
        self.stav["buzeni"] += 1
        data = do_casu(self.data, ted)
        nazev = f"{ted:%H%M}-{secrets.token_hex(2)}"
        slozka = self.den_prace / nazev
        tezka = self.pracovni / "vystupy" / "buzeni" / self.den.isoformat() / nazev
        kal = cerstvy(self.kal, ted)
        grafy.balik_buzeni(tezka, data, ted, self.config, kal, udalost, self.urovne, self.stav, zaznam=slozka)
        udalost = _nacti(slozka / "udalost.json")
        udalost["data"] = tezka.relative_to(self.pracovni).as_posix()
        grafy.zapis_json(slozka / "udalost.json", udalost)
        zaznam = {"cas": f"{ted:%H:%M}", "slozka": nazev, "udalost": udalost,
                  "auto": _nacti(tezka / "auto.json")}
        self.buzeni.append(zaznam)
        self.vypis(f"  {ted:%H:%M} buzení: {popis_udalosti(udalost)}")
        if self.bez_ai:
            self._prenes()
            return ted

        v = self._spust("setup", slozka, ted)
        doruceno = ted + timedelta(minutes=math.ceil(v["trvani_s"] / 60))
        signal = _nacti(slozka / "signal.json") if v["ok"] else {"stav": "CHYBA", "chyba": v["chyba"]}
        analytik, kritik = _nacti(slozka / "analytik.json"), _nacti(slozka / "kritik.json")
        zaznam |= {"signal": signal, "analytik": analytik, "kritik": kritik, "doruceno": f"{doruceno:%H:%M}"}
        stav = signal.get("stav")
        self.sim = doruceno
        self.denik(f"verdikt {nazev}: Analytik {analytik.get('verdikt', '—')} · Kritik {kritik.get('rozhodnuti', '—')} · "
                   f"signál {stav} · {v['trvani_s']} s ≈ {v['usd']} USD"
                   + (f" · nesplněno {kritik.get('nesplnene_body')}" if kritik.get("nesplnene_body") else "")
                   + (f" · proč: {analytik.get('kratke_proc')}" if analytik.get("kratke_proc") else ""))
        if stav == "CEKAT":
            self.stav["cekani"] = hlidani.nove_cekani(signal.get("dalsi_buzeni") or analytik.get("dalsi_buzeni"),
                                                      doruceno, self.config, nazev)
            self.denik(f"CEKAT: vzbudit při {signal.get('dalsi_buzeni') or analytik.get('dalsi_buzeni')}")
        if stav in ("ANO", "NE"):
            self._simuluj(zaznam, stav, signal.get("obchod") or analytik, ted, doruceno, kal)
            casy = f"Kandidát {ted:%H:%M}, signál by dorazil v {doruceno:%H:%M}."
            if stav == "NE":
                self.tg(f"{casy}\n{signal.get('telegram') or 'Setup zamítnut Kritikem.'}")
            elif zaznam.get("zastaraly"):
                self.tg(f"{casy}\n⚠️ Naživo by se NEPOSLAL (ZASTARALÝ): {zaznam['zastaraly']}\n{signal.get('telegram', '')}")
            else:
                vys = zaznam.get("vysledek") or {}
                self.tg(f"{casy}\n{signal.get('telegram', '')}\n(Simulace: {vys.get('konec', '?')}, {vys.get('R', '?')} R)")
        elif stav == "CHYBA":
            self.tg(f"⚠️ Buzení {ted:%H:%M} skončilo chybou: {signal.get('chyba')}")
        return doruceno

    def _simuluj(self, zaznam: dict, stav: str, obchod: dict, ted, doruceno, kal) -> None:
        try:
            o = hlidani.novy_obchod(obchod, ted, doruceno, self.config, zaznam["slozka"],
                                    "PAPIROVY" if stav == "ANO" else "ZAMITNUTY")
            if stav == "ANO":
                zaznam["zastaraly"] = hlidani.over_signal(obchod, self.data["EURUSD"], ted, doruceno, kal,
                                                          self.config)
                if zaznam["zastaraly"]:             # jako naživo, aby ho shrnutí nepočítalo do R
                    zaznam["signal"] = zaznam["signal"] | {"stav_budiku": "ZASTARALY", "duvod": zaznam["zastaraly"]}
                    for koren in (self.den_prace, self.zaznam):
                        (koren / zaznam["slozka"]).mkdir(parents=True, exist_ok=True)
                        grafy.zapis_json(koren / zaznam["slozka"] / "signal.json", zaznam["signal"])
        except (KeyError, TypeError, ValueError) as e:
            zaznam["chyba_obchodu"] = f"obchod nejde simulovat: {e}"
            return
        konec = hlidani.cas_dne(self.den, KONEC_SIMULACE)
        hlidani.simuluj(o, self.data, konec, self.config["obchod"]["spread_odhad_pip"], kal["zakazana_okna"])
        zaznam["obchod"], zaznam["vysledek"] = o, hlidani.vysledek(o)
        grafy.zapis_json(self.zaznam / zaznam["slozka"] / "vysledek.json", zaznam["vysledek"])
        # do limitů jen signál, který by lidé dostali a (podle podmínky) zadali
        if stav == "ANO" and not zaznam.get("zastaraly") and o["podminka_splnena"]:
            if o["stav"] != "KONEC":
                o["cas_konce"] = None
            self.obchody.append(o)
            self.stav["otevreny_obchod"] = True

    def prubeh(self) -> None:
        self.rano()
        ted = hlidani.cas_dne(self.den, self.config["hlidani"][0])
        konec = hlidani.cas_dne(self.den, self.config["hlidani"][1])
        posledni_data = self.data["EURUSD"].index[-1] + timedelta(minutes=1)
        konec = min(konec, posledni_data.to_pydatetime().astimezone(PRAHA))      # data jsou v UTC
        volno, fronta = ted, None            # jako naživo: během analýzy se nové buzení řadí (max 1)
        self.denik(f"hlídání {ted:%H:%M}–{konec:%H:%M}, úrovně: "
                   + ", ".join(f"{u.get('nazev')} {u.get('cena')}" for u in self.urovne))
        while ted <= konec:
            self.sim = ted
            udalost = self.tik(ted) or None
            if udalost:
                fronta = udalost
            if fronta and ted >= volno:
                volno, fronta = self.vzbud(fronta, ted), None
            ted += timedelta(minutes=1)
        self.do = konec
        if not self.bez_ai:
            self.review()

    def review(self) -> None:
        """Večerní review (Sonnet) už smí vidět celý den a výsledky."""
        ted = hlidani.cas_dne(self.den, self.config["plan"]["denni_review"])
        self.sim = ted
        for b in self.buzeni:
            if "vysledek" in b:
                grafy.zapis_json(self.den_prace / b["slozka"] / "vysledek.json", b["vysledek"])
        grafy.balik_den(self.pracovni / "vystupy" / "den" / self.den.isoformat(), do_casu(self.data, ted),
                        ted, self.config)
        self._spust("denni-review", self.den_prace, ted)
        navrhy = self.pracovni / "knowledge" / "navrhy-lekci.md"
        radky = [r for r in navrhy.read_text(encoding="utf-8").splitlines()[1:] if r.strip()]
        if radky:
            zapis_lekce(self.koren / "knowledge" / "navrhy-lekci.md", self.den, radky)
        self.navrhy = radky
        self.tg(str(_nacti(self.den_prace / "review.json").get("telegram") or "Denní review hotové."))

    # ---------- souhrn ----------

    def zapis_souhrn(self, uroven_pocet: int | None = None) -> Path:
        cesta = self.zaznam / "souhrn.md"
        cesta.write_text(souhrn_dne(self, uroven_pocet), encoding="utf-8")
        if not self.bez_ai:
            try:
                html = shrnuti.vytvor_den(self.zaznam, self.den, self.zaznam / "den.html", replay=True,
                                          m1=self.data.get("EURUSD"), koren=self.koren)
                self.tg(shrnuti.popisek_dne(self.den, True), html)
            except Exception as chyba:      # denní HTML nesmí shodit už hotový replay
                self.vypis(f"  denní HTML se nepodařilo: {chyba}")
        return cesta


def pokryti_dat(data: dict, den: date) -> str:
    """Do kolika má každý pár svíčky v přehrávaném dni; pár o víc než 10 min za EURUSD je označený (DXY pak chybí)."""
    konce = {}
    for par, df in data.items():
        dnes = df[df.index.tz_convert(PRAHA).date == den]
        konce[par] = dnes.index[-1].tz_convert(PRAHA) if not dnes.empty else None
    eur = konce.get("EURUSD")
    casti = []
    for par, k in konce.items():
        pozde = k is None or (eur is not None and (eur - k) > timedelta(minutes=10))
        casti.append(f"{par} {'CHYBÍ' if k is None else f'{k:%H:%M}'}{' ⚠️' if pozde else ''}")
    return ", ".join(casti)


def zapis_lekce(cesta: Path, den: date, radky: list[str]) -> None:
    """Jedna sada návrhů na přehrávaný den: opakovaný replay ji přepíše, nic jiného v souboru nemění."""
    zacatek, konec = f"### Z replaye {den.isoformat()}", f"<!-- konec replaye {den.isoformat()} -->"
    text = cesta.read_text(encoding="utf-8") if cesta.exists() else "# Návrhy lekcí\n"
    blok = f"{zacatek} (ke schválení)\n" + "\n".join(radky) + f"\n{konec}\n"
    a = text.find(zacatek)
    b = text.find(konec, a)
    if a >= 0 and b >= 0:
        text = text[:a] + blok + text[b + len(konec):].removeprefix("\n")
    else:
        text = text.rstrip("\n") + "\n\n" + blok
    cesta.write_text(text, encoding="utf-8")


# ---------- texty ----------

def popis_udalosti(u: dict) -> str:
    if u["typ"] == "cekat":
        return f"CEKAT splněno: {json.dumps(u['podminka'], ensure_ascii=False)}"
    text = f"{u['uroven']} → {u['smer']}: sweep {u['sweep']['cas']} ({u['sweep']['cena']:.5f})"
    if p := u.get("potvrzeni"):
        text += f", {p['typ']} {p['tf']} {p['svicka']} přes {p['cena']:.5f}"
    if u.get("dalsi_urovne"):
        text += f" (+ {', '.join(u['dalsi_urovne'])})"
    return text


def _smt_text(auto: dict, uroven: str) -> str:
    for u in auto.get("udalosti", []):
        if u["uroven"] == uroven and u.get("smt"):
            return ", ".join(f"{par} {'SMT ano' if s['smt'] else 'SMT ne'}" for par, s in u["smt"].items())
    return "neurčeno"


def _strategie(x: dict) -> str:
    """Body STRATEGY.md, podle kterých se rozhodlo (`pravidla` z analytik.json / plan.json)."""
    body = x.get("pravidla") or x.get("strategie")          # `strategie` = starší záznamy
    if not isinstance(body, list) or not body:
        return "neuvedeno"
    return "; ".join(f"{b.get('bod')} ({b.get('proc')})" if isinstance(b, dict) else str(b) for b in body)


def blok_buzeni(b: dict) -> list[str]:
    a, k, u = b.get("analytik", {}), b.get("kritik", {}), b["udalost"]
    stav = b.get("signal", {}).get("stav", "—")
    radky = [f"### {b['cas']} · {stav}" + (f" (hotovo v {b['doruceno']})" if b.get("doruceno") else ""),
             f"- Proč buzen: {popis_udalosti(u)}"]
    if u.get("uroven"):
        radky.append(f"- SMT (mechanicky): {_smt_text(b.get('auto', {}), u['uroven'])}")
    if p4 := a.get("prehled_4h"):
        radky.append(f"- 4H: {p4.get('smer')} · FVG {p4.get('nejblizsi_fvg')} · {p4.get('nejblizsi_urovne')} · "
                     f"GBPUSD {p4.get('gbpusd')}, DXY {p4.get('dxy')}")
    verdikt = a.get("verdikt", "—")
    radky.append(f"- Analytik: {verdikt}" + (f" (jistota {a['jistota']})" if a.get("jistota") is not None else "")
                 + f" – {a.get('kratke_proc') or 'bez zdůvodnění, viz analytik.md'}")
    radky.append(f"- STRATEGY: {_strategie(a)}")
    for klic, popis in (("htf", "HTF"), ("alignment", "Alignment")):
        x = a.get(klic)
        radky.append(f"- {popis}: " + ("; ".join(f"{k}: {v}" for k, v in x.items())
                                      if isinstance(x, dict) and x else "neuvedeno"))
    if b.get("signal", {}).get("stav") == "CHYBA":
        radky.append(f"- CHYBA: {b['signal'].get('chyba')}")
    if verdikt == "NAVRH":
        radky.append(f"- Vstup: {a.get('smer')} {a.get('typ_prikazu')} entry {a.get('entry')} · SL {a.get('sl')} · "
                     f"TP1/BE {a.get('tp1')} · TP2 {a.get('tp2')} · {a.get('loty')} lotu "
                     f"(riziko {a.get('riziko_pct')} % = {a.get('riziko_castka')})")
        radky.append(f"- Kdy: {(a.get('vstup_cas') or {}).get('text')} · platí do {a.get('plati_do')}")
        radky += [f"- Co se stalo: {x}" for x in a.get("co_se_stalo", [])]
        radky.append(f"- Kritik: {k.get('rozhodnuti', '—')}"
                     + (f" ({', '.join(k.get('nesplnene_body') or [])})" if k.get("nesplnene_body") else "")
                     + f" – {k.get('duvod_pro_lidi', '')}")
    if b.get("zastaraly"):
        radky.append(f"- ZASTARALÝ (lidem by se neposlal): {b['zastaraly']}")
    if b.get("chyba_obchodu"):
        radky.append(f"- {b['chyba_obchodu']}")
    if v := b.get("vysledek"):
        co = "Simulace" if b["signal"]["stav"] == "ANO" else "Zamítnutý návrh papírově"
        text = f"- {co}: **{v['konec']}**"
        if v["R"] is not None:
            text += (f" · {v['R']:+.2f} R ({v['pipy']:+.1f} pip) · MFE {v['mfe_pipy']} / MAE {v['mae_pipy']} pip"
                     f" · TP1 {'zasažen' if v['tp1_zasazen'] else 'nezasažen'}")
        if v["podminka_splnena"] is False:
            text += " · podmínka vstupu NESPLNĚNA (člověk by nevstoupil, jen papírově)"
        radky.append(text)
    return radky + [""]


def soucet_mimo(mimo: list[dict]) -> float:
    return sum(m.get("R") or 0 for m in mimo)


def k_zadani(r: Replay) -> list[dict]:
    """Výsledky signálů ANO, které by člověk dostal a podle podmínky zadal."""
    return [b["vysledek"] for b in r.buzeni if b.get("signal", {}).get("stav") == "ANO" and "vysledek" in b
            and not b.get("zastaraly") and b["vysledek"]["podminka_splnena"]]


def prehled_rozsahu(behy_dni: list[tuple[Replay, str | None]]) -> str:
    """Souhrn víc dní se spotřebou; `chyba` = den, který nedoběhl (jeho spotřeba se počítá)."""
    radky = ["# Replay více dní", "", "| Den | Buzení | ANO | NE | R | Spuštění | Minut | USD | Mimo plán | Poznámka |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    soucet = [0, 0, 0, 0.0, 0, 0.0, 0.0]
    for r, chyba in behy_dni:
        stavy = [b.get("signal", {}).get("stav") for b in r.buzeni]
        h = [len(r.buzeni), stavy.count("ANO"), stavy.count("NE"), sum(v["R"] or 0 for v in k_zadani(r)),
             len(r.behy), sum(b["trvani_s"] for b in r.behy) / 60, sum(b["usd"] for b in r.behy)]
        soucet = [a + b for a, b in zip(soucet, h)]
        radky.append(f"| {r.den:%d.%m.} | {h[0]} | {h[1]} | {h[2]} | {h[3]:+.2f} | {h[4]} | {h[5]:.0f} | {h[6]:.2f} | "
                     f"{len(r.mimo)} / {soucet_mimo(r.mimo):+.2f} R | {chyba or r.zaznam.name} |")
    s = soucet
    mimo = [m for r, _ in behy_dni for m in r.mimo]
    radky.append(f"| **Celkem** | {s[0]} | {s[1]} | {s[2]} | {s[3]:+.2f} | {s[4]} | {s[5]:.0f} | {s[6]:.2f} | "
                 f"{len(mimo)} / {soucet_mimo(mimo):+.2f} R | |")
    radky += ["", "USD je přepočet na ceník API (na předplatném se neplatí). Zbytek limitu ukáže /usage."]
    return "\n".join(radky) + "\n"


def souhrn_dne(r: Replay, uroven_pocet: int | None = None) -> str:
    radky = [f"# Replay {r.den:%d.%m.%Y}" + (" (bez AI)" if r.bez_ai else ""), "",
             f"Kalendář: {r.kal_popis} · zakázaná okna: "
             + (", ".join(f"{a}–{b} {n}" for a, b, n in r.kal["zakazana_okna"]) or "žádná"),
             f"Hlídáno do {r.do:%H:%M}. Úrovně: "
             + ", ".join(f"{u['nazev']} {u['cena']:.5f}" for u in r.urovne)
             + (" (automatické Asia/PDH/PDL)" if r.bez_ai else " (od Analytika)")]
    if r.plan:
        radky.append(f"Plán: {r.plan.get('verdikt_dne')} · bias {r.plan.get('bias')} – {r.plan.get('duvod')}")
        radky.append(f"Plán podle STRATEGY: {_strategie(r.plan)}")
    radky.append("")
    ano = [b for b in r.buzeni if b.get("signal", {}).get("stav") == "ANO"]
    pocty = {s: sum(b.get("signal", {}).get("stav") == s for b in r.buzeni) for s in spoustec.STAVY_SIGNALU}
    radky.append("## Čísla")
    radky.append(f"- Buzení: {len(r.buzeni)}"
                 + (f" (režim „uroven“ by budil {uroven_pocet}×)" if uroven_pocet is not None else ""))
    if not r.bez_ai:
        radky.append("- Verdikty: " + ", ".join(f"{s} {n}" for s, n in pocty.items() if n))
        obchodovane = k_zadani(r)
        soucet = sum(v["R"] or 0 for v in obchodovane)
        radky.append(f"- Signály: {len(ano)}, z toho k zadání {len(obchodovane)}: "
                     + (", ".join(v["konec"] for v in obchodovane) or "—") + f" · součet {soucet:+.2f} R")
        radky.append(f"- Kontrola plánu (budík, bez AI): {'; '.join(r.kontrola_planu) or 'OK'}")
        radky.append(f"- Data v přehrávaném dni: {pokryti_dat(r.data, r.den)}")
        radky.append(f"- Deník kroků: prubeh.log · co odešlo na Telegram: telegram.log")
        radky.append(f"- Spotřeba: {len(r.behy)} spuštění, {sum(b['trvani_s'] for b in r.behy)} s, "
                     f"≈ {sum(b['usd'] for b in r.behy):.2f} USD (přepočet na ceník API, na předplatném se neplatí)")
        modely: dict[str, list] = {}
        for b in r.behy:
            for m, u in b["modely"].items():
                s = modely.setdefault(m, [0, 0, 0, 0.0])
                s[0] += u["vstup"] + u["cache_zapis"]
                s[1] += u["cache_cteni"]
                s[2] += u["vystup"]
                s[3] += u["usd"]
        radky += [f"  - {m}: vstup+zápis do cache {s[0]:,} · čtení z cache {s[1]:,} · výstup {s[2]:,} · "
                  f"≈ {s[3]:.2f} USD" for m, s in modely.items()]
        zamitnuta = sum(len(b["zamitnuta_opravneni"]) for b in r.behy)
        if zamitnuta:
            radky.append(f"- Zamítnutá oprávnění: {zamitnuta} (viz claude-log.json)")
    csv = r.den_prace / "detektor.csv"
    if not r.bez_ai:
        radky += ["", "## Mimo plán (nebudilo, mechanická simulace)", "",
                  f"Kandidáti z Asia H/L a PDH/PDL mimo urovne.json: {len(r.mimo)} · součet {soucet_mimo(r.mimo):+.2f} R"]
        radky += [f"- {m['cas']} {m['uroven']} {m['smer']} · entry {m['entry']:.5f} · SL {m['sl']:.5f} · "
                  f"TP2 {m['tp2']:.5f} → {m['konec']}" + (f" ({m['R']:+.2f} R)" if m["R"] is not None else "")
                  for m in r.mimo]
        if r.mimo:
            radky.append("Vstup trhem po potvrzení, SL za sweepem + 1 pip, TP1 1R, TP2 2R; bez verdiktu týmu.")
    radky += ["", "## Buzení", ""]
    if r.bez_ai:
        radky += [f"- {b['cas']} {popis_udalosti(b['udalost'])}" for b in r.buzeni] or ["- žádné"]
    else:
        for b in r.buzeni:
            radky += blok_buzeni(b)
        if not r.buzeni:
            radky.append("Detektor nikoho nevzbudil.")
    if csv.exists():
        radky += ["", "## Detektor (všechny sweepy a kandidáti)", "", "```", csv.read_text(encoding="utf-8").strip(),
                  "```"]
    if not r.bez_ai:
        review = _nacti(r.den_prace / "review.json")
        radky += ["", "## Co zlepšit (denní review, Sonnet)", "", str(review.get("telegram") or "review chybí"), "",
                  f"Detektor: {review.get('detektor', '—')}", ""]
        if getattr(r, "navrhy", None):
            radky.append("Návrhy lekcí byly přidány do `knowledge/navrhy-lekci.md` ke schválení:")
            radky += r.navrhy
        radky += ["", "Předpoklady simulace: vstup se zadá po doběhnutí analýzy; svíčka se SL i cílem = SL; "
                  "celá pozice bez částečného výběru na TP1; otevřený obchod se zavírá 30 min před Red Folder."]
    return "\n".join(radky) + "\n"


def tabulka(vysledky: list[tuple[Replay, int]]) -> str:
    radky = ["# Replay bez AI – kdy by detektor budil", "",
             "| Den | Kalendář | Buzení (kandidát) | Režim uroven | Časy a důvody |", "|---|---|---|---|---|"]
    for r, uroven in vysledky:
        casy = "<br>".join(f"{b['cas']} {popis_udalosti(b['udalost'])}" for b in r.buzeni) or "—"
        radky.append(f"| {r.den:%a %d.%m} | {r.kal_popis} | {len(r.buzeni)} | {uroven} | {casy} |")
    radky += ["", "Úrovně bez AI: Asia H/L + PDH/PDL. Počty jsou horní odhad: bez verdiktů nefunguje strážce "
              "„otevřený obchod“, denní limit ani verdikt dne."]
    return "\n".join(radky) + "\n"


def spust(dny: list[date], data: dict, config: dict, bez_ai: bool, max_buzeni: int | None = None,
          bot=None, koren: Path = KOREN) -> list[Path]:
    vysledky, soubory, behy_dni = [], [], []
    for den in dny:
        if data["EURUSD"].empty or not (data["EURUSD"].index.tz_convert(PRAHA).date == den).any():
            print(f"{den}: nejsou data, přeskakuji")
            continue
        print(f"{den}: replay {'bez AI' if bez_ai else 's AI'}…", flush=True)
        uroven_pocet = None
        if bez_ai:
            srovnani = Replay(den, data, config, True, max_buzeni, "uroven", koren=koren, vypis=lambda *_: None)
            srovnani.prubeh()
            uroven_pocet = len(srovnani.buzeni)
            shutil.rmtree(srovnani.zaznam)
        r = Replay(den, data, config, bez_ai, max_buzeni, koren=koren, bot=bot)
        try:
            r.prubeh()
        except Exception as e:                      # jeden vadný den nesmí zastavit zbytek rozsahu
            print(f"  CHYBA: {type(e).__name__}: {e}")
            r.denik(f"CHYBA, replay přerušen: {type(e).__name__}: {e}")
            r.tg(f"⚠️ Replay přerušen chybou: {type(e).__name__}: {e}")
            behy_dni.append((r, f"CHYBA: {e}"))
            continue
        behy_dni.append((r, None))
        soubory.append(r.zapis_souhrn(uroven_pocet))
        vysledky.append((r, uroven_pocet))
        print(f"  → {soubory[-1]}")
        r.denik(f"konec replaye · buzení {len(r.buzeni)} · souhrn {soubory[-1].name}")
    if bez_ai and vysledky:
        cesta = koren / "journal" / "replay" / f"tabulka-bez-ai-{datetime.now(PRAHA):%Y%m%d-%H%M}.md"
        cesta.write_text(tabulka(vysledky), encoding="utf-8")
        print(tabulka(vysledky))
        soubory.append(cesta)
    if len(dny) > 1 and behy_dni and not bez_ai:
        od, do = behy_dni[0][0].den, behy_dni[-1][0].den
        cesta = koren / "journal" / "replay" / f"prehled-{od}-{do}-{datetime.now(PRAHA):%H%M}.md"
        cesta.write_text(prehled_rozsahu(behy_dni), encoding="utf-8")
        print(prehled_rozsahu(behy_dni))
        soubory.append(cesta)
    return soubory
