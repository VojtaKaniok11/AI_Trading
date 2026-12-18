"""Hlídání trhu bez AI: kdy budit (SPEC 3.3), platnost signálu a průběh obchodu (SPEC 3.4).

Svíčka z MT5 je střed: bid = cena − spread/2, ask = cena + spread/2. Short se počítá zrcadlově
(ceny se otočí), takže platí stejná logika jako pro long.

Když jedna 1m svíčka zasáhne SL i cíl, počítá se SL (pořadí uvnitř svíčky neznáme).
"""
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pandas as pd

from . import detektor, kalendar
from .config import PRAHA
from .data import agreguj

PIP = 0.0001
MAX_STARI_KANDIDATA_MIN = 10        # po restartu se nebudí kvůli starému potvrzení


def cas_dne(den: date, hm: str) -> datetime:
    return datetime.combine(den, time.fromisoformat(hm), PRAHA)


# ---------- buzení ----------

def kandidati(m1: pd.DataFrame, urovne: list[dict], ted: datetime, config: dict, stav: dict,
              kal: dict | None, log: Path) -> list[detektor.Udalost]:
    """Události, kvůli kterým se teď má budit. Zapisuje sweepy a kandidáty do detektor.csv."""
    od = cas_dne(ted.astimezone(PRAHA).date(), config["hlidani"][0])
    rezim = config["detektor"]["rezim_buzeni"]
    budit = []
    for u in detektor.vyhodnot(m1, urovne, ted, config, od):
        zaznam = stav["urovne"].setdefault(u.uroven, {})
        if not zaznam.get("sweep"):
            detektor.zapis_csv(log, u.sweep_cas, u.uroven, "sweep", False, "jen sweep")
            zaznam["sweep"] = f"{u.sweep_cas.astimezone(PRAHA):%H:%M}"
        if zaznam.get("hotovo"):
            continue
        cas = detektor.cas_buzeni(u, config)
        if cas is None or cas > ted:
            if u.vyprsel:
                detektor.zapis_csv(log, ted, u.uroven, "sweep vypršel bez potvrzení", False, "")
                zaznam["hotovo"] = True
            continue
        zaznam["hotovo"] = True
        if ted - cas > timedelta(minutes=MAX_STARI_KANDIDATA_MIN):
            duvod = "staré (budík neběžel)"
        else:
            duvod = detektor.duvod_nebuzeni(cas, kal, config, stav)
        popis = "sweep (režim uroven)" if rezim == "uroven" else f"kandidát {u.potvrzeni.typ} {u.potvrzeni.tf}"
        detektor.zapis_csv(log, cas, u.uroven, popis, duvod is None, duvod or "")
        if duvod is None:
            zaznam["buzeno_cas"] = cas.isoformat()
            budit.append(u)
    if config["detektor"].get("druhy_pokus", False):
        for u in urovne:
            zaznam = stav["urovne"].get(u.get("nazev"), {})
            if zaznam.get("buzeno_cas") and not zaznam.get("druhy"):
                dalsi = druhy_pokus(m1, u, zaznam, ted, config, stav, kal, log)
                if dalsi:
                    budit.append(dalsi)
    return budit


def druhy_pokus(m1: pd.DataFrame, u: dict, zaznam: dict, ted: datetime, config: dict, stav: dict,
                kal: dict | None, log: Path) -> detektor.Udalost | None:
    """Volitelný druhý pokus na úrovni, která už jednou vzbudila tým (config detektor.druhy_pokus).

    Nový sweep se počítá, až když cena po prvním buzení zavřela zpět na správnou stranu úrovně
    (reclaim) a pak ji znovu vybrala. Stejná vlna tedy nebudí podruhé. Nejvýš jeden druhý pokus.
    """
    od = datetime.fromisoformat(zaznam["buzeno_cas"])
    po = m1[(m1.index >= od) & (m1.index + pd.Timedelta(minutes=1) <= ted)]
    zpet = po[po["close"] < u["cena"]] if u["strana"] == "buy-side" else po[po["close"] > u["cena"]]
    if zpet.empty:
        return None
    nova = {k: v for k, v in u.items() if k != "vybrano"}
    for e in detektor.vyhodnot(m1, [nova], ted, config, zpet.index[0] + pd.Timedelta(minutes=1)):
        if e.potvrzeni is None:
            if e.vyprsel:
                zaznam["druhy"] = True
                detektor.zapis_csv(log, ted, e.uroven, "2. pokus: sweep vypršel bez potvrzení", False, "")
            return None
        cas = e.potvrzeni.cas
        if cas > ted:
            return None
        zaznam["druhy"] = True
        if ted - cas > timedelta(minutes=MAX_STARI_KANDIDATA_MIN):
            duvod = "staré (budík neběžel)"
        else:
            duvod = detektor.duvod_nebuzeni(cas, kal, config, stav)
        detektor.zapis_csv(log, cas, e.uroven, f"2. pokus: kandidát {e.potvrzeni.typ} {e.potvrzeni.tf}",
                           duvod is None, duvod or "")
        return e if duvod is None else None
    return None


def mimo_plan(m1: pd.DataFrame, urovne: list[dict], ted: datetime, config: dict, stav: dict,
              kal: dict | None, log: Path) -> list[detektor.Udalost]:
    """Kandidáti z automatických úrovní (Asia H/L, PDH/PDL), které nejsou v urovne.json (SPEC 3.3 D).

    Nikdy nebudí, jen se zapíšou do detektor.csv. Vrací ty, které by šly obchodovat (okno, kalendář);
    verdikt dne a denní limity se neuplatňují. `stav["mimo"]` brání dvojímu zápisu.
    """
    den = ted.astimezone(PRAHA).date()
    od = cas_dne(den, config["hlidani"][0])
    auto = [a for a in detektor.vychozi_urovne(m1, den, od, config)
            if not any(u.get("strana") == a["strana"] and abs(u.get("cena", 0) - a["cena"]) < PIP / 2
                       for u in urovne)]
    hotove, nalez = stav.setdefault("mimo", []), []
    for u in detektor.vyhodnot(m1, auto, ted, config, od):
        if u.uroven in hotove or not u.potvrzeni or u.potvrzeni.cas > ted:
            continue
        hotove.append(u.uroven)
        cas = u.potvrzeni.cas
        if ted - cas > timedelta(minutes=MAX_STARI_KANDIDATA_MIN):
            duvod = "staré (budík neběžel)"
        else:
            duvod = detektor.duvod_nebuzeni(cas, kal, config)
        detektor.zapis_csv(log, cas, u.uroven, f"mimo plán: kandidát {u.potvrzeni.typ} {u.potvrzeni.tf}",
                           False, duvod or "mimo urovne.json, nebudí (v okně, simuluje se; verdikt dne se neuplatňuje)")
        if duvod is None:
            nalez.append(u)
    return nalez


def obchod_mimo_plan(u: detektor.Udalost, config: dict) -> dict | None:
    """Mechanický papírový obchod (rozhodnutí uživatele): vstup trhem po uzavření potvrzující svíčky (6.1),
    SL za extrémem sweepu + 1 pip (6.3), TP1 = 1R → BE, TP2 = 2R (6.4, 6.5)."""
    znak = 1 if u.smer == "BUY" else -1
    entry, sl = u.potvrzeni.close, round(u.sweep_cena - znak * PIP, 5)
    riziko = znak * (entry - sl)
    if riziko <= 0:
        return None
    cas = u.potvrzeni.cas.astimezone(PRAHA)
    return novy_obchod({"smer": u.smer, "typ_prikazu": "MARKET", "entry": entry, "sl": sl,
                        "tp1": round(entry + znak * riziko, 5), "tp2": round(entry + 2 * znak * riziko, 5)},
                       cas, cas, config, f"mimo-{u.uroven}", "MIMO_PLAN")


def konec_okna(ted: datetime, config: dict) -> datetime | None:
    for _, od, do in detektor.okna_vstupu(ted.astimezone(PRAHA).date(), config):
        if od <= ted < do:
            return do
    return None


def nove_cekani(podminky: list[dict], ted: datetime, config: dict, puvod: str) -> dict | None:
    """CEKAT: podmínky platí do konce aktuálního okna vstupu (SPEC 3.3 B)."""
    do = konec_okna(ted, config)
    if not podminky or do is None:
        return None
    return {"od": ted.isoformat(), "do": do.isoformat(), "podminky": podminky[:3], "puvod": puvod}


def splnena_podminka(cekani: dict, m1: pd.DataFrame, ted: datetime) -> dict | None:
    """První splněná podmínka z `dalsi_buzeni` (data jen EURUSD)."""
    od, do = datetime.fromisoformat(cekani["od"]), datetime.fromisoformat(cekani["do"])
    if ted > do:
        return None
    nove = m1[(m1.index >= od) & (m1.index + pd.Timedelta(minutes=1) <= ted)]
    for p in cekani["podminky"]:
        try:
            if p["typ"] == "cas" and od < cas_dne(od.astimezone(PRAHA).date(), p["kdy"]) <= ted:
                return p
            if p["typ"] == "cena" and not nove.empty:
                if (nove["low"].min() < p["cena"]) if p["smer"] == "pod" else (nove["high"].max() > p["cena"]):
                    return p
            if p["typ"] == "svicka":
                df = agreguj(m1, p["tf"], ted)
                df = df[df.index + pd.Timedelta(p["tf"].replace("m", "min").replace("H", "h")) > od]
                if not df.empty and ((df["close"] > p["cena"]) if p["zavre"] == "nad"
                                     else (df["close"] < p["cena"])).any():
                    return p
        except (KeyError, ValueError, TypeError):
            continue                    # vadná podmínka od AI nesmí shodit budík
    return None


# ---------- obchod ----------

def _cas_nebo(den: date, hm, vychozi: datetime) -> datetime:
    try:
        return cas_dne(den, hm)
    except (ValueError, TypeError):
        return vychozi


def novy_obchod(o: dict, ted: datetime, doruceno: datetime, config: dict, slozka: str,
                typ: str = "PAPIROVY") -> dict:
    """Obchod ze `signal.obchod` / analytik.json. `ted` = vznik analýzy, `doruceno` = kdy ho člověk má."""
    den = ted.astimezone(PRAHA).date()
    vstup = o.get("vstup_cas") or {}
    podminka = vstup.get("podminka") or {"typ": "ihned"}
    kdy = doruceno
    if podminka.get("typ") != "ihned":
        kdy = max(doruceno, _cas_nebo(den, vstup.get("kdy"), doruceno))
    plati_do = _cas_nebo(den, o.get("plati_do"), konec_okna(ted, config) or ted + timedelta(hours=1))
    for klic in ("entry", "sl", "tp1", "tp2"):
        float(o[klic])
    if o["smer"] not in ("BUY", "SELL"):
        raise ValueError(f"neznámý směr {o['smer']!r}")
    return {"slozka": slozka, "typ": typ, "smer": o["smer"], "typ_prikazu": o.get("typ_prikazu") or "LIMIT",
            "entry": float(o["entry"]), "sl": float(o["sl"]), "tp1": float(o["tp1"]), "tp2": float(o["tp2"]),
            "loty": o.get("loty"), "riziko_castka": o.get("riziko_castka"), "smt_cile": o.get("smt_cile") or {},
            "podminka": podminka, "podminka_splnena": None, "kdy": kdy.isoformat(),
            "plati_do": plati_do.isoformat(), "stav": "CEKA", "vstup_cena": None, "vstup_cas": None,
            "tp1_zasazen": False, "konec": None, "cas_konce": None, "vystup_cena": None,
            "mfe": 0.0, "mae": 0.0, "posledni": None, "smt_hlaseno": []}


def over_signal(o: dict, m1: pd.DataFrame, ted: datetime, doruceno: datetime, kal: dict | None,
                config: dict) -> str | None:
    """Je signál při doručení ještě proveditelný? None = ano, jinak proč je ZASTARALÝ (SPEC 3.4)."""
    ok, proc = kalendar.platnost(kal, doruceno, config["kalendar"]["max_stari_min"])
    if not ok:
        return f"kalendář neplatný: {proc}"
    if kalendar.zakazane_okno(kal, doruceno):
        return "zakázané okno zprávy"
    den = ted.astimezone(PRAHA).date()
    vstup = o.get("vstup_cas") or {}
    if (vstup.get("podminka") or {}).get("typ") == "ihned":
        kdy = doruceno
    else:
        kdy = _cas_nebo(den, vstup.get("kdy"), doruceno)
        if kdy < doruceno.replace(second=0, microsecond=0):
            return f"čas vstupu {vstup.get('kdy')} je už v minulosti"
    if not detektor.v_okne_vstupu(kdy, config):
        return "vstup mimo okno vstupu"
    if _cas_nebo(den, o.get("plati_do"), doruceno + timedelta(minutes=1)) <= doruceno:
        return "platnost signálu vypršela"
    pul = config["obchod"]["spread_odhad_pip"] * PIP / 2
    mezitim = m1[(m1.index >= ted) & (m1.index + pd.Timedelta(minutes=1) <= doruceno)]
    if not mezitim.empty:
        dosel = (mezitim["high"].max() - pul >= o["tp1"]) if o["smer"] == "BUY" \
            else (mezitim["low"].min() + pul <= o["tp1"])
        if dosel:
            return "cena už došla k TP1"
    pred = m1[m1.index + pd.Timedelta(minutes=1) <= doruceno]
    if (o.get("typ_prikazu") or "LIMIT") == "LIMIT" and not pred.empty:
        cena = float(pred["close"].iloc[-1])
        if (cena + pul <= o["entry"]) if o["smer"] == "BUY" else (cena - pul >= o["entry"]):
            return "cena už je za entry, limit nejde zadat"
    return None


def zkontroluj_podminku(obchod: dict, m1: pd.DataFrame) -> bool:
    """Připomínka ②: je v čase vstupu podmínka splněná (na uzavřených svíčkách)?"""
    p = obchod["podminka"]
    if p.get("typ") != "svicka_zavre":
        return True
    try:
        df = agreguj(m1, p["tf"], datetime.fromisoformat(obchod["kdy"]))
        close = float(df["close"].iloc[-1])
        return close > p["cena"] if p["zavre"] == "nad" else close < p["cena"]
    except (KeyError, IndexError, TypeError, ValueError):
        return False


def posun_obchod(o: dict, cas: datetime, svicka, spread_pip: float, zakazana_okna: list | None = None) -> list[str]:
    """Zpracuje jednu uzavřenou 1m svíčku EURUSD (`cas` = její otevření). Vrací události.

    Události: vstup, tp1, konec. Konec: SL | TP1+BE | TP2 | PRED_ZPRAVOU | NEVYPLNENO.
    """
    if o["stav"] == "KONEC" or cas < datetime.fromisoformat(o["kdy"]):
        return []
    znak = 1 if o["smer"] == "BUY" else -1
    pul = spread_pip * PIP / 2
    otevreni = znak * float(svicka["open"])
    high = znak * float(svicka["high" if znak == 1 else "low"])
    low = znak * float(svicka["low" if znak == 1 else "high"])
    entry, sl, tp1, tp2 = (znak * o[k] for k in ("entry", "sl", "tp1", "tp2"))
    konec_svicky = cas + timedelta(minutes=1)
    udalosti = []
    o["posledni"] = round(float(svicka["close"]), 5)

    def zavri(duvod: str, cena: float | None):
        o.update(stav="KONEC", konec=duvod, cas_konce=konec_svicky.isoformat(),
                 vystup_cena=None if cena is None else round(znak * cena, 5))
        udalosti.append("konec")

    if o["stav"] == "CEKA":
        if cas >= datetime.fromisoformat(o["plati_do"]):
            zavri("NEVYPLNENO", None)
            return udalosti
        if o["typ_prikazu"] == "MARKET":
            plneni = otevreni + pul
        elif low + pul <= entry + 1e-9:
            plneni = entry
        else:
            if high - pul >= tp1:           # cena odešla k TP1 bez vyplnění → zrušit
                zavri("NEVYPLNENO", None)
            return udalosti
        o.update(stav="OTEVRENY", vstup_cena=round(znak * plneni, 5), vstup_cas=cas.isoformat())
        udalosti.append("vstup")
        o["mae"] = round(min(o["mae"], (low - pul - plneni) / PIP), 1)
        if low - pul <= sl + 1e-9:
            zavri("SL", sl)
        return udalosti

    plneni = znak * o["vstup_cena"]
    # Red Folder: venku nejpozději 30 min před zprávou (STRATEGY 2.2); okno začíná právě v T−30
    for od, _, _ in zakazana_okna or []:
        hranice = cas_dne(cas.astimezone(PRAHA).date(), od)
        if datetime.fromisoformat(o["vstup_cas"]) < hranice <= cas:
            zavri("PRED_ZPRAVOU", otevreni - pul)
            return udalosti
    stop = plneni if o["tp1_zasazen"] else sl
    o["mfe"] = round(max(o["mfe"], (high - pul - plneni) / PIP), 1)
    o["mae"] = round(min(o["mae"], (low - pul - plneni) / PIP), 1)
    if low - pul <= stop + 1e-9:
        zavri("TP1+BE" if o["tp1_zasazen"] else "SL", stop)
    elif high - pul >= tp2 - 1e-9:
        zavri("TP2", tp2)
    elif not o["tp1_zasazen"] and high - pul >= tp1 - 1e-9:
        o["tp1_zasazen"] = True
        udalosti.append("tp1")
    return udalosti


def smt_u_cile(o: dict, svicky: dict) -> list[str]:
    """Páry (GBPUSD/DXY), které právě došly ke svému cíli. Každý jen jednou."""
    if o["stav"] != "OTEVRENY":
        return []
    nalez = []
    for par, cil in o["smt_cile"].items():
        s = svicky.get(par)
        if s is None or par in o["smt_hlaseno"] or not isinstance(cil, (int, float)):
            continue
        nahoru = (o["smer"] == "BUY") != (par == "DXY")
        sloupec = "close" if par == "DXY" else ("high" if nahoru else "low")
        if (s[sloupec] >= cil) if nahoru else (s[sloupec] <= cil):
            o["smt_hlaseno"].append(par)
            nalez.append(par)
    return nalez


def vysledek(o: dict) -> dict:
    """Obsah `vysledek.json` (SPEC 3.4). R se počítá z celé pozice, bez částečného výběru na TP1."""
    r = pipy = None
    if o["vstup_cena"] is not None:
        konec = o["vystup_cena"] if o["stav"] == "KONEC" else o["posledni"]
        znak = 1 if o["smer"] == "BUY" else -1
        pipy = round(znak * (konec - o["vstup_cena"]) / PIP, 1)
        riziko = abs(o["entry"] - o["sl"]) / PIP
        r = round(pipy / riziko, 2) if riziko else None
    return {"typ": o["typ"], "vstup_skutecny_cas": o["vstup_cas"], "vstup_cena": o["vstup_cena"],
            "konec": o["konec"] or ("NEDOKONCENO" if o["vstup_cena"] is not None else "NEVYPLNENO"),
            "R": r, "pipy": pipy, "mfe_pipy": o["mfe"], "mae_pipy": o["mae"], "cas_konce": o["cas_konce"],
            "tp1_zasazen": o["tp1_zasazen"], "podminka_splnena": o["podminka_splnena"],
            "smt_u_cile": o["smt_hlaseno"], "potvrzeno_clovekem": False}


def simuluj(o: dict, data: dict, do: datetime, spread_pip: float, zakazana_okna: list) -> dict:
    """Papírově dohraje obchod na svíčkách po `kdy` (volá se až PO verdiktu)."""
    eur = data["EURUSD"]
    kdy = datetime.fromisoformat(o["kdy"])
    o["podminka_splnena"] = zkontroluj_podminku(o, eur[eur.index + pd.Timedelta(minutes=1) <= kdy])
    for cas, svicka in eur[(eur.index >= kdy) & (eur.index < do)].iterrows():
        cas = cas.to_pydatetime()
        posun_obchod(o, cas, svicka, spread_pip, zakazana_okna)
        smt_u_cile(o, {p: data[p].loc[cas] for p in ("GBPUSD", "DXY") if p in data and cas in data[p].index})
        if o["stav"] == "KONEC":
            break
    return o
