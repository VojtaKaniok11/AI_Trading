"""Replay dne pro agresivní verzi: minutu po minutě z 1m svíček z MT5, výsledek do HTML.

Bez pohledu do budoucnosti: tým vidí jen svíčky uzavřené k „teď“ a Claude běží v izolované kopii mimo projekt
(nevidí ceny po „teď“, výsledky ani konzervativní verzi). Průběh obchodu se simuluje až po verdiktu.
Předpoklad simulace: každé ANO by člověk zadal hned, jak signál dorazí (start buzení + délka analýzy).

Záznamy: `journal/agresivni/<datum>/` (den.html, souhrn.json, složky buzení) · těžká data: `vystupy/agresivni/<datum>/`.
"""
import json
import math
import secrets
import shutil
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from budik import spoustec
from budik.config import KOREN, PRAHA

from . import balik, detektor, loty, nastaveni, report, simulace, trhy, zpravy

MAX_STARI_FRONTY_MIN = 10


def izolovana_kopie(den: date, koren: Path = KOREN) -> Path:
    cil = Path(tempfile.gettempdir()) / "trading-agresivni" / f"{den.isoformat()}-{secrets.token_hex(3)}"
    cil.mkdir(parents=True)
    bez = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copy2(koren / "STRATEGY_AGRESIVNI.md", cil / "STRATEGY_AGRESIVNI.md")
    shutil.copy2(koren / "agresivni" / "claude" / "CLAUDE.md", cil / "CLAUDE.md")
    (cil / ".claude").mkdir()
    for nazev in ("agents", "skills"):
        shutil.copytree(koren / "agresivni" / "claude" / nazev, cil / ".claude" / nazev, ignore=bez)
    for nazev in ("agresivni", "budik"):
        shutil.copytree(koren / nazev, cil / nazev, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "claude"))
    (cil / "config").mkdir()
    for nazev in ("agresivni.yaml", "agresivni_symboly.json", "ucet.json", "config.yaml"):
        if (koren / "config" / nazev).exists():
            shutil.copy2(koren / "config" / nazev, cil / "config" / nazev)
    projekt = "//" + koren.resolve().as_posix().replace(":", "").lstrip("/")
    nastaveni.zapis_json(cil / ".claude" / "settings.json", {"permissions": {
        "allow": ["Write(journal/**)", "Edit(journal/**)", "Bash(python agresivni/loty.py:*)",
                  "Bash(python -m agresivni.loty:*)"],
        "deny": [f"Read({projekt}/**)", f"Read({projekt.lower()}/**)", "Read(.env)",
                 "Write(STRATEGY_AGRESIVNI.md)", "Edit(STRATEGY_AGRESIVNI.md)"]}})
    return cil


def dodatek(ted: datetime, slozka: str, data: str, overeno: bool) -> str:
    text = (f"SLOZKA={slozka} DATA={data}. DŮLEŽITÉ: aktuální datum a čas je {ted:%Y-%m-%d %H:%M} Europe/Prague. "
            "Za „dnes“ a „teď“ ber tento čas, ne hodiny počítače, a předej ho i agentům. Pracuj jen se soubory v této složce.")
    if not overeno:
        text += f" Kalendář pro tento den není ověřený: ber den jako bez zpráv a ve výstupech uveď „{zpravy.NEOVERENO}“."
    return text


class ReplayAgresivni:
    def __init__(self, den: date, data: dict, spec: dict, config: dict, bez_ai: bool, max_buzeni: int | None = None,
                 koren: Path = KOREN, vypis=print, beh=spoustec.Beh, varovani: list[str] | None = None):
        self.den, self.config, self.bez_ai, self.Beh, self.koren = den, config, bez_ai, beh, koren
        self.spec, self._vypis = spec, vypis
        if max_buzeni:
            self.config = config | {"limity": config["limity"] | {"max_buzeni_den": max_buzeni}}
        od = nastaveni.cas_dne(den, "00:00") - timedelta(days=35)
        self.konec_sim = nastaveni.cas_dne(den, config["simulace"]["konec"])
        orez = {s: df[(df.index >= pd.Timestamp(od).tz_convert("UTC"))
                      & (df.index < pd.Timestamp(self.konec_sim).tz_convert("UTC"))] for s, df in data.items()}
        self.pokryti = trhy.pokryti(orez, den)
        self.data = trhy.jen_obchodovane(orez, den)
        self.varovani = list(varovani or [])
        for s in set(config["trhy"]) - set(self.data):
            if self.pokryti.get(s, "žádná data") == "žádná data" and not any(v.startswith(s) for v in self.varovani):
                self.varovani.append(f"{s}: v tento den žádná data (víkend / broker trh nemá)")
        self.kal = zpravy.kalendar_dne(den, zpravy.meny_trhu(config, config["trhy"]), koren)
        zaklad = koren / "journal" / "agresivni"
        nazev, n = den.isoformat() + ("-bez-ai" if bez_ai else ""), 1
        while (zaklad / (nazev if n == 1 else f"{nazev}-{n}")).exists():
            n += 1
        self.nazev = nazev if n == 1 else f"{nazev}-{n}"
        self.zaznam = zaklad / self.nazev
        self.zaznam.mkdir(parents=True)
        self.tezke = koren / "vystupy" / "agresivni" / self.nazev
        self.pracovni = self.tezke / "prace" if bez_ai else izolovana_kopie(den, koren)
        self.den_prace = self.pracovni / "journal" / den.isoformat()
        self.data_prace = self.pracovni / "vystupy" / den.isoformat()
        self.den_prace.mkdir(parents=True, exist_ok=True)
        self.sim: datetime | None = None
        self.plan: dict = {}
        self.urovne: list[dict] = []
        self.watchlist: list[str] = []
        self.buzeni: list[dict] = []
        self.obchody: list[dict] = []           # ANO, které by lidé dostali (simulované)
        self.ostatni: list[dict] = []           # NE / zastaralé / mechanické – papírově, do limitů se nepočítají
        self.behy: list[dict] = []
        self.detektor_log: list[dict] = []
        self.kandidati: list[detektor.Kandidat] = []
        self.pocet_buzeni = 0
        self.cekani: dict | None = None
        self.kontroly_hotove: set[str] = set()
        self.chyby: list[str] = []

    # ---------- pomocné ----------

    def vypis(self, text: str) -> None:
        self._vypis(text)
        sim = f"{self.sim:%H:%M}" if self.sim else "--:--"
        with open(self.zaznam / "prubeh.log", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now(PRAHA):%Y-%m-%d %H:%M:%S} | sim {sim} | {text.strip()}\n")

    def _prenes(self) -> None:
        shutil.copytree(self.den_prace, self.zaznam, dirs_exist_ok=True)
        if not self.bez_ai and self.data_prace.is_dir():
            shutil.copytree(self.data_prace, self.tezke / "data", dirs_exist_ok=True)

    def _spust(self, skill: str, slozka: Path, data: Path, ted: datetime) -> dict:
        rel = lambda p: p.relative_to(self.pracovni).as_posix()
        v = self.Beh(skill, slozka, self.config, koren=self.pracovni,
                     dodatek=dodatek(ted, rel(slozka), rel(data), self.kal["overeno"]),
                     spotreba=self.koren / "journal" / "agresivni" / "spotreba.csv").pockej()
        self.behy.append({"skill": skill, "slozka": slozka.name, "cas": f"{ted:%H:%M}", **v})
        self._prenes()
        self.vypis(f"    {skill}: {v['trvani_s']} s, ≈ {v['usd']} USD" + (f" · CHYBA: {v['chyba']}" if v["chyba"] else ""))
        return v

    def _zname(self, ted: datetime) -> list[dict]:
        return [o for o in self.obchody if simulace.stav_v_case(o, ted) != "NEZNAMY"]

    def _aktivni(self, ted: datetime) -> list[dict]:
        return [o for o in self._zname(ted) if simulace.stav_v_case(o, ted) in ("CEKA", "OTEVRENY")]

    def _ztraty(self, ted: datetime) -> int:
        return sum(1 for o in self._zname(ted) if simulace.stav_v_case(o, ted) == "UZAVRENY"
                   and (simulace.vysledek(o, self.config)["R"] or 0) < 0)

    def duvod_nebuzeni(self, ted: datetime, typ: str, symbol: str | None = None) -> str | None:
        lim = self.config["limity"]
        if not nastaveni.okno_vstupu(ted, self.config):
            return "mimo okno vstupu"
        if self.plan.get("verdikt_dne") == "NEOBCHODOVAT":
            return "verdikt dne NEOBCHODOVAT"
        if self.pocet_buzeni >= lim["max_buzeni_den"]:
            return "limit buzení"
        if len(self._zname(ted)) >= lim["max_obchodu_den"]:
            return "denní strop obchodů"
        if self._ztraty(ted) >= lim["ztraty_konec_dne"]:
            return "2 ztráty – konec dne"
        aktivni = self._aktivni(ted)
        if len(aktivni) >= lim["max_soucasne"]:
            return "plný počet otevřených obchodů"
        if typ == "kontrola" and len(self._zname(ted)) >= lim["cil_obchodu_min"]:
            return "cíl obchodů splněn"
        if symbol:
            if symbol not in self.watchlist:
                return "mimo watchlist"
            if any(o["symbol"] == symbol for o in aktivni):
                return "na trhu už je obchod"
            if z := zpravy.zakazano(self.kal, ted, symbol, self.config):
                return f"zpráva: {z}"
        return None

    def _log(self, cas: datetime, symbol: str, co: str, budil: bool, duvod: str = "") -> None:
        self.detektor_log.append({"cas": f"{cas:%H:%M}", "symbol": symbol, "udalost": co, "budil": budil, "duvod": duvod})

    # ---------- ráno ----------

    def _auto_plan(self, ted: datetime, duvod: str) -> None:
        data = balik.do_casu(self.data, ted)
        self.urovne = [u | {"symbol": s, "modely": ["A", "B"]}
                       for s, m1 in data.items() if not m1.empty
                       for u in detektor.auto_urovne(m1, self.den, ted, self.config)]
        self.watchlist = sorted(self.data)
        self.plan = {"verdikt_dne": "OBCHODOVAT", "watchlist": [{"symbol": s, "bias": "?", "proc": duvod}
                                                                for s in self.watchlist],
                     "shrnuti": duvod, "auto": True}

    def rano(self) -> None:
        ted = nastaveni.cas_dne(self.den, self.config["plan"]["data_rano"])
        self.sim = ted
        self.vypis(f"start {self.den} · trhy s daty: {', '.join(self.data) or 'žádné'} · kalendář: {self.kal['zdroj']}")
        for v in self.varovani:
            self.vypis(f"  ⚠️ {v}")
        if not self.data:
            raise RuntimeError("pro tento den nejsou data žádného trhu")
        if self.bez_ai:
            self._auto_plan(ted, "Režim bez AI: všechny trhy, úrovně PDH/PDL a Asia H/L.")
        else:
            rano = self.data_prace / "rano"
            balik.balik_rano(rano, self.data, ted, self.config, self.kal)
            v = self._spust("agresivni-rano", self.den_prace, rano,
                            nastaveni.cas_dne(self.den, self.config["plan"]["ranni_priprava"]))
            plan = nastaveni.nacti_json(self.den_prace / "plan.json", {})
            urovne = nastaveni.nacti_json(self.den_prace / "urovne.json", [])
            platne = [u for u in urovne if isinstance(u, dict) and u.get("symbol") in self.data
                      and isinstance(u.get("cena"), (int, float)) and u.get("strana") in ("buy-side", "sell-side")
                      and u.get("nazev")] if isinstance(urovne, list) else []
            if not v["ok"] or not isinstance(plan, dict) or not plan.get("watchlist"):
                self.chyby.append(f"ranní příprava: {v['chyba'] or 'chybí plan.json / watchlist'} → náhradní mechanický plán")
                self._auto_plan(ted, "Ranní příprava selhala – náhradní mechanický plán (všechny trhy).")
            else:
                self.plan, self.urovne = plan, platne
                self.watchlist = [w["symbol"] for w in plan["watchlist"]
                                  if isinstance(w, dict) and w.get("symbol") in self.data]
                if not self.watchlist:
                    self.watchlist = sorted({u["symbol"] for u in platne})
        self.vypis(f"plán: {self.plan.get('verdikt_dne')} · watchlist {', '.join(self.watchlist)} · úrovní {len(self.urovne)}")
        konec = nastaveni.cas_dne(self.den, self.config["hlidani"][1])
        for s in self.watchlist:
            self.kandidati += detektor.kandidati(s, self.data[s], self.urovne, konec, self.config)
        self.kandidati.sort(key=lambda k: k.cas)
        self._prenes()

    # ---------- buzení ----------

    def vzbud(self, udalost: dict, ted: datetime) -> datetime:
        self.pocet_buzeni += 1
        nazev = f"{ted:%H%M}-{secrets.token_hex(2)}"
        slozka, slozka_dat = self.den_prace / nazev, self.data_prace / nazev
        symbol = udalost.get("symbol")
        detail = [symbol] if symbol else list(self.watchlist)
        vsechny = list(dict.fromkeys(detail + self.watchlist))
        balik.balik_buzeni(slozka_dat, self.data, ted, detail, vsechny, self.config, self.kal, self.urovne,
                           self.obchody, udalost)
        udalost = udalost | {"data": slozka_dat.relative_to(self.pracovni).as_posix(), "cas": f"{ted:%H:%M}"}
        nastaveni.zapis_json(slozka / "udalost.json", udalost)
        zaznam = {"cas": f"{ted:%H:%M}", "slozka": nazev, "udalost": udalost}
        self.buzeni.append(zaznam)
        self.vypis(f"  {ted:%H:%M} buzení: {udalost['popis']}")
        if self.bez_ai:
            if k := udalost.get("kandidat"):
                adr = detektor.adr20(balik.do_casu(self.data, ted)[symbol], ted)
                o = detektor.mechanicky_obchod(detektor.Kandidat(**(k | {"cas": ted})), adr, self.config)
                zaznam["mechanicky"] = self._simuluj(o, ted, "MECHANICKY", nazev)
            self._prenes()
            return ted

        v = self._spust("agresivni-setup", slozka, slozka_dat, ted)
        doruceno = ted + timedelta(minutes=max(1, math.ceil(v["trvani_s"] / 60)))
        signal = nastaveni.nacti_json(slozka / "signal.json", {}) if v["ok"] else {"stav": "CHYBA", "chyba": v["chyba"]}
        if not isinstance(signal, dict) or signal.get("stav") not in ("ANO", "NE", "NIC", "CEKAT", "CHYBA"):
            signal = {"stav": "CHYBA", "chyba": "signal.json chybí nebo má neznámý stav"}
        analytik = nastaveni.nacti_json(slozka / "analytik.json", {}) or {}
        kritik = nastaveni.nacti_json(slozka / "kritik.json", {}) or {}
        zaznam |= {"signal": signal, "analytik": analytik, "kritik": kritik, "doruceno": f"{doruceno:%H:%M}",
                   "trvani_s": v["trvani_s"], "usd": v["usd"]}
        stav = signal["stav"]
        self.sim = doruceno
        self.vypis(f"    verdikt: Analytik {analytik.get('verdikt', '—')} {analytik.get('symbol', '')} · "
                   f"Kritik {kritik.get('rozhodnuti', '—')} · signál {stav}"
                   + (f" · {analytik.get('kratke_proc')}" if analytik.get("kratke_proc") else ""))
        if stav == "CEKAT":
            okno = nastaveni.okno_vstupu(doruceno, self.config)
            podminky = signal.get("dalsi_buzeni") or analytik.get("dalsi_buzeni") or []
            if okno and podminky:
                self.cekani = {"od": doruceno, "do": okno[2], "podminky": podminky[:2], "puvod": nazev,
                               "symbol": analytik.get("symbol")}
        if stav in ("ANO", "NE"):
            obchod = signal.get("obchod") if isinstance(signal.get("obchod"), dict) else analytik
            obchod = analytik | obchod
            if stav == "ANO":
                zastaraly = self.over_signal(obchod, ted, doruceno)
                if zastaraly:
                    zaznam["zastaraly"] = zastaraly
                    zaznam["simulace"] = self._simuluj(obchod, doruceno, "ZASTARALY", nazev)
                else:
                    zaznam["simulace"] = self._simuluj(obchod, doruceno, "PAPIROVY", nazev)
            else:
                zaznam["simulace"] = self._simuluj(obchod, doruceno, "ZAMITNUTY", nazev)
        elif stav == "CHYBA":
            self.chyby.append(f"buzení {ted:%H:%M}: {signal.get('chyba')}")
        return doruceno

    def over_signal(self, o: dict, ted: datetime, doruceno: datetime) -> str | None:
        """Šel by signál při doručení ještě zadat? None = ano (jinak ZASTARALÝ, lidem by se neposlal)."""
        symbol = o.get("symbol")
        if symbol not in self.data:
            return f"neznámý trh {symbol!r}"
        if not nastaveni.okno_vstupu(doruceno, self.config):
            return "signál by dorazil mimo okno vstupu"
        if z := zpravy.zakazano(self.kal, doruceno, symbol, self.config):
            return f"zakázané okno zprávy: {z}"
        try:
            tp1, smer = float(o["tp1"]), o["smer"]
        except (KeyError, TypeError, ValueError):
            return "chybí čísla obchodu"
        m1 = self.data[symbol]
        pul = nastaveni.spread(self.config, symbol) / 2
        mezitim = m1[(m1.index >= pd.Timestamp(ted).tz_convert("UTC"))
                     & (m1.index + pd.Timedelta(minutes=1) <= pd.Timestamp(doruceno).tz_convert("UTC"))]
        if not mezitim.empty and ((mezitim["high"].max() - pul >= tp1) if smer == "BUY"
                                  else (mezitim["low"].min() + pul <= tp1)):
            return "než signál dorazil, cena už došla k TP1"
        return None

    def _simuluj(self, obchod: dict, doruceno: datetime, typ: str, nazev: str) -> dict:
        try:
            o = simulace.novy_obchod(obchod, doruceno, self.config, nazev, typ)
        except (KeyError, TypeError, ValueError) as e:
            return {"chyba": f"obchod nejde simulovat: {e}"}
        symbol = o["symbol"]
        if symbol not in self.data:
            return {"chyba": f"pro {symbol} nejsou data"}
        simulace.simuluj(o, self.data[symbol], self.konec_sim, self.config,
                         zpravy.casy_zavreni(self.kal, symbol, self.config))
        try:
            riziko = float(obchod.get("riziko_pct") or self.config["limity"]["riziko_standard_pct"])
            o["loty_budik"] = loty.spocitej(symbol, o["entry"], o["sl"], riziko, self.spec,
                                            nastaveni.ucet(self.koren, self.config)["zustatek"])["loty"]
        except (ValueError, TypeError):
            o["loty_budik"] = None
        v = simulace.vysledek(o, self.config)
        nastaveni.zapis_json(self.zaznam / nazev / "vysledek.json", v | {"obchod": o})
        (self.obchody if typ == "PAPIROVY" else self.ostatni).append(o)
        self.vypis(f"    simulace ({typ}): {o['symbol']} {o['smer']} → {v['konec']} {v['R']} R")
        return {"obchod": o, "vysledek": v}

    # ---------- smyčka ----------

    def _cekani_splneno(self, ted: datetime) -> dict | None:
        c = self.cekani
        if not c:
            return None
        if ted > c["do"]:
            self.cekani = None
            return None
        for p in c["podminky"]:
            try:
                if p["typ"] == "cas" and c["od"] < nastaveni.cas_dne(self.den, p["kdy"]) <= ted:
                    return p
                if p["typ"] == "cena":
                    s = p.get("symbol") or c["symbol"]
                    m1 = self.data[s]
                    nove = m1[(m1.index >= pd.Timestamp(c["od"]).tz_convert("UTC"))
                              & (m1.index + pd.Timedelta(minutes=1) <= pd.Timestamp(ted).tz_convert("UTC"))]
                    if not nove.empty and ((nove["low"].min() < float(p["cena"])) if p["smer"] == "pod"
                                           else (nove["high"].max() > float(p["cena"]))):
                        return p
            except (KeyError, TypeError, ValueError):
                continue
        return None

    def prubeh(self) -> None:
        self.rano()
        ted = nastaveni.cas_dne(self.den, self.config["hlidani"][0])
        konec = nastaveni.cas_dne(self.den, self.config["hlidani"][1])
        posledni = max(df.index[-1] for df in self.data.values()) + pd.Timedelta(minutes=1)
        konec = min(konec, posledni.to_pydatetime().astimezone(PRAHA))
        self.do = konec
        volno, fronta, kontrola = ted, None, None
        cekajici = list(self.kandidati)
        kontroly = sorted(self.config["plan"]["kontroly"])
        while ted <= konec:
            self.sim = ted
            while cekajici and cekajici[0].cas <= ted:
                k = cekajici.pop(0)
                duvod = self.duvod_nebuzeni(k.cas, "kandidat", k.symbol)
                self._log(k.cas, k.symbol, f"model {k.model} {k.smer}: {k.popis}", duvod is None, duvod or "")
                if duvod is None:
                    fronta = {"typ": "kandidat", "symbol": k.symbol, "kandidat": k.jako_dict(),
                              "popis": f"{k.symbol} model {k.model} ({k.smer}) – {k.popis}", "vznik": k.cas}
            if kontroly and f"{ted:%H:%M}" >= kontroly[0]:
                hm = kontroly.pop(0)
                duvod = self.duvod_nebuzeni(ted, "kontrola")
                self._log(ted, "watchlist", f"kontrolní buzení {hm}", duvod is None, duvod or "")
                if duvod is None:
                    kontrola = {"typ": "kontrola", "popis": f"kontrolní buzení {hm}: dnes zatím žádný obchod – "
                                                            f"najdi nejlepší setup na watchlistu", "vznik": ted}
            if (p := self._cekani_splneno(ted)) is not None:
                c, self.cekani = self.cekani, None
                duvod = self.duvod_nebuzeni(ted, "cekat", c["symbol"] if c["symbol"] in self.watchlist else None)
                self._log(ted, c["symbol"] or "?", f"CEKAT splněno: {json.dumps(p, ensure_ascii=False)}",
                          duvod is None, duvod or "")
                if duvod is None:
                    fronta = fronta or {"typ": "cekat", "symbol": c["symbol"] if c["symbol"] in self.data else None,
                                        "podminka": p, "puvodni": c["puvod"], "popis": f"splněna podmínka {p}",
                                        "vznik": ted}
            if ted >= volno:
                for nazev in ("fronta", "kontrola"):
                    u = fronta if nazev == "fronta" else kontrola
                    if not u:
                        continue
                    if u["typ"] != "kontrola" and ted - u["vznik"] > timedelta(minutes=MAX_STARI_FRONTY_MIN):
                        self._log(ted, u.get("symbol") or "watchlist", f"zahozeno: {u['popis']}", False,
                                  "tým byl zaneprázdněn déle než 10 min")
                    elif (duvod := self.duvod_nebuzeni(ted, u["typ"], u.get("symbol"))) is None:
                        bez_vzniku = {k: v for k, v in u.items() if k != "vznik"}
                        volno = self.vzbud(bez_vzniku, ted)
                    else:
                        self._log(ted, u.get("symbol") or "watchlist", f"nebudím: {u['popis']}", False, duvod)
                    if nazev == "fronta":
                        fronta = None
                    else:
                        kontrola = None
                    if volno > ted:
                        break
            ted += timedelta(minutes=1)
        self._prenes()

    # ---------- výstup ----------

    def souhrn(self) -> dict:
        ano = [simulace.vysledek(o, self.config) for o in self.obchody]
        return {"den": self.den.isoformat(), "nazev": self.nazev, "bez_ai": self.bez_ai, "plan": self.plan,
                "watchlist": self.watchlist, "urovne": self.urovne, "kalendar": self.kal, "pokryti": self.pokryti,
                "varovani": self.varovani, "chyby": self.chyby, "buzeni": self.buzeni,
                "obchody": self.obchody, "ostatni": self.ostatni, "detektor": self.detektor_log,
                "behy": self.behy, "R_celkem": round(sum(v["R"] or 0 for v in ano), 2),
                "spotreba_usd": round(sum(b["usd"] for b in self.behy), 2),
                "minut_ai": round(sum(b["trvani_s"] for b in self.behy) / 60)}

    def zapis(self) -> Path:
        souhrn = self.souhrn()
        nastaveni.zapis_json(self.zaznam / "souhrn.json", souhrn)
        cesta = self.zaznam / "den.html"
        cesta.write_text(report.html_dne(souhrn, self.data, self.config, self.tezke / "report"), encoding="utf-8")
        return cesta


def spust(dny: list[date], data: dict, spec: dict, config: dict, bez_ai: bool, max_buzeni: int | None,
          varovani: list[str], vypis=print) -> list[Path]:
    vysledky, souhrny = [], []
    for den in dny:
        vypis(f"\n=== {den} ===")
        try:
            r = ReplayAgresivni(den, data, spec, config, bez_ai, max_buzeni, vypis=vypis, varovani=varovani)
            r.prubeh()
        except Exception as chyba:
            vypis(f"  ❌ den {den} nedoběhl: {type(chyba).__name__}: {chyba}")
            if "r" in locals() and getattr(r, "den", None) == den:
                r.chyby.append(f"nedoběhlo: {chyba}")
                vysledky.append(r.zapis())
                souhrny.append(r.souhrn())
            continue
        cesta = r.zapis()
        s = r.souhrn()
        souhrny.append(s)
        vysledky.append(cesta)
        vypis(f"  ✅ {den}: buzení {len(r.buzeni)}, signálů ANO {len(r.obchody)}, R {s['R_celkem']:+.2f} → {cesta}")
        del r
    if len(souhrny) > 1:
        cesta = KOREN / "journal" / "agresivni" / f"prehled-{dny[0]}-{dny[-1]}-{datetime.now(PRAHA):%H%M}.html"
        cesta.write_text(report.html_prehled(souhrny, config), encoding="utf-8")
        vypis(f"\nPřehled všech dní: {cesta}")
        vysledky.append(cesta)
    return vysledky
