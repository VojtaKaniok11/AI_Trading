"""Detektor (SPEC 3.3). Rozhoduje JEN o tom, jestli Analytika vzbudit.

Pravidla:
- SWEEP: 1m svíčka KNOTEM za úrovní (sell-side: low < cena, buy-side: high > cena). Stačí knot.
- POTVRZENÍ na TF z config.detektor.tf_potvrzeni: svíčka zavře TĚLEM (close)
  MSS  – za posledním swingem vzniklým před extrémem sweepu, nebo
  IFVG – za protichůdnou FVG z nohy do sweepu.
  Knot se nepočítá, displacement bez obratu nic nevytvoří.

Vše se počítá znovu z uzavřených svíček k času `ted` (žádný pohled do budoucnosti).
Buy-side se počítá zrcadlově: ceny se otočí a platí stejná logika jako pro sell-side.
"""
import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pandas as pd

from . import kalendar
from .config import KOREN, NEW_YORK, PRAHA, nacti_config
from .data import MINUTY, Sklad, agreguj

PIP = 0.0001
NOHA_SVICEK = 24        # jak daleko před extrémem sweepu hledat začátek nohy (pro IFVG)


@dataclass
class Potvrzeni:
    typ: str            # MSS | IFVG
    tf: str
    cas: datetime       # uzavření potvrzující svíčky
    cena: float         # překonaná úroveň (swing / hrana FVG)
    close: float

    @property
    def svicka(self) -> str:
        """Popis potvrzující svíčky pro log a Telegram; čas kandidáta = její uzavření."""
        konec = self.cas.astimezone(PRAHA)
        zacatek = konec - timedelta(minutes=MINUTY[self.tf])
        return f"svíčka {zacatek:%H:%M}–{konec:%H:%M}"


@dataclass
class Udalost:
    uroven: str
    cena_urovne: float
    strana: str         # sell-side | buy-side
    sweep_cas: datetime # otevření první 1m svíčky za úrovní
    sweep_cena: float   # extrém sweepu (do potvrzení, jinak dosud)
    potvrzeni: Potvrzeni | None = None
    vyprsel: bool = False

    @property
    def smer(self) -> str:
        return "BUY" if self.strana == "sell-side" else "SELL"


# ---------- struktura ----------

def swingy(df: pd.DataFrame) -> list[dict]:
    """3-svíčkový swing (STRATEGY 4.4), jen potvrzené pravou svíčkou."""
    nalez = []
    h, low, cas = df["high"].to_numpy(), df["low"].to_numpy(), df.index
    for i in range(1, len(df) - 1):
        if h[i] > h[i - 1] and h[i] > h[i + 1]:
            nalez.append({"typ": "high", "i": i, "cas": cas[i], "cena": float(h[i])})
        if low[i] < low[i - 1] and low[i] < low[i + 1]:
            nalez.append({"typ": "low", "i": i, "cas": cas[i], "cena": float(low[i])})
    return nalez


def fvg(df: pd.DataFrame, min_pip: float, pip: float = PIP) -> list[dict]:
    """Mezery mezi knoty 1. a 3. svíčky o velikosti aspoň min_pip (STRATEGY 5.7). `i` = prostřední svíčka."""
    nalez = []
    h, low, cas = df["high"].to_numpy(), df["low"].to_numpy(), df.index
    mez = min_pip * pip - 1e-9
    for i in range(1, len(df) - 1):
        if low[i + 1] - h[i - 1] >= mez:
            nalez.append({"typ": "bycí", "i": i, "cas": cas[i], "od": float(h[i - 1]), "do": float(low[i + 1])})
        elif low[i - 1] - h[i + 1] >= mez:
            nalez.append({"typ": "medvědí", "i": i, "cas": cas[i], "od": float(h[i + 1]), "do": float(low[i - 1])})
    return nalez


def _zrcadli(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"open": -df["open"], "high": -df["low"], "low": -df["high"], "close": -df["close"]},
                        index=df.index)


# ---------- sweep a potvrzení ----------

def _potvrzeni_byci(tf_df: pd.DataFrame, tf: str, m1: pd.DataFrame, sweep: pd.Timestamp,
                    konec: pd.Timestamp, min_fvg: float) -> Potvrzeni | None:
    """První svíčka TF po sweepu, která tělem potvrdí obrat vzhůru."""
    delka = pd.Timedelta(minutes=MINUTY[tf])
    swing_h = [s for s in swingy(tf_df) if s["typ"] == "high"]
    mezery = [m for m in fvg(tf_df, min_fvg) if m["typ"] == "medvědí"]
    close, high = tf_df["close"].to_numpy(), tf_df["high"].to_numpy()
    for c in range(len(tf_df)):
        zavreni = tf_df.index[c] + delka
        if zavreni <= sweep or zavreni > konec:
            continue
        od_sweepu = m1.loc[(m1.index >= sweep) & (m1.index < zavreni), "low"]
        if od_sweepu.empty:
            continue
        extrem = tf_df.index.searchsorted(od_sweepu.idxmin(), side="right") - 1
        # MSS: poslední swing high před extrémem (a potvrzený dřív, než svíčka c zavřela)
        pred = [s for s in swing_h if s["i"] < extrem and s["i"] + 1 < c]
        if pred and close[c] > pred[-1]["cena"]:
            return Potvrzeni("MSS", tf, zavreni.to_pydatetime(), pred[-1]["cena"], float(close[c]))
        # IFVG: medvědí FVG v noze do extrému, kterou před c ještě žádné tělo neprorazilo
        od = max(0, extrem - NOHA_SVICEK)
        zacatek_nohy = od + int(high[od:extrem + 1].argmax())
        for m in mezery:
            if (zacatek_nohy <= m["i"] <= extrem and m["i"] + 1 < c and close[c] > m["do"]
                    and not (close[m["i"] + 2:c] > m["do"]).any()):
                return Potvrzeni("IFVG", tf, zavreni.to_pydatetime(), m["do"], float(close[c]))
    return None


def vyhodnot(m1: pd.DataFrame, urovne: list[dict], ted: datetime, config: dict, od: datetime) -> list[Udalost]:
    """Pro každou úroveň vrátí první sweep (od `od`, nebo od `vybrano`) a případné potvrzení.

    Jedna úroveň = nejvýš jedna událost, tedy nejvýš jeden kandidát za den.
    """
    nastaveni = config["detektor"]
    ted = pd.Timestamp(ted).tz_convert("UTC")
    od = pd.Timestamp(od).tz_convert("UTC")
    m1 = m1[m1.index + pd.Timedelta(minutes=1) <= ted]
    ramce = {tf: agreguj(m1, tf, ted) for tf in nastaveni["tf_potvrzeni"]}
    platnost = pd.Timedelta(minutes=nastaveni["sweep_platnost_min"])
    vysledek = []
    for u in urovne:
        zrcadlo = u["strana"] == "buy-side"
        znak = -1 if zrcadlo else 1
        data = _zrcadli(m1) if zrcadlo else m1
        cena = znak * u["cena"]
        if u.get("vybrano"):
            hodiny = time.fromisoformat(u["vybrano"])
            sweep = pd.Timestamp(datetime.combine(ted.tz_convert(PRAHA).date(), hodiny, PRAHA)).tz_convert("UTC")
            if sweep >= ted:
                continue
        else:
            za = data[(data.index >= od) & (data["low"] < cena)]
            if za.empty:
                continue
            sweep = za.index[0]
        konec = sweep + platnost
        nejlepsi = None
        for tf, df in ramce.items():
            p = _potvrzeni_byci(_zrcadli(df) if zrcadlo else df, tf, data, sweep, konec,
                                nastaveni["fvg_min_pip"][tf])
            if p and (nejlepsi is None or p.cas < nejlepsi.cas):
                nejlepsi = p
        do = pd.Timestamp(nejlepsi.cas).tz_convert("UTC") if nejlepsi else min(konec, ted)
        usek = data.loc[(data.index >= sweep) & (data.index < do), "low"]
        extrem = float(usek.min()) if not usek.empty else cena
        if nejlepsi:
            nejlepsi.cena, nejlepsi.close = round(znak * nejlepsi.cena, 5), round(znak * nejlepsi.close, 5)
        vysledek.append(Udalost(u["nazev"], u["cena"], u["strana"], sweep.to_pydatetime(),
                                round(znak * extrem, 5), nejlepsi, nejlepsi is None and ted >= konec))
    return vysledek


# ---------- budit / nebudit ----------

def okna_vstupu(den: date, config: dict) -> list[tuple[str, datetime, datetime]]:
    """Okna vstupu v Praze (STRATEGY 1.4). Při rozdílném letním čase se NY posouvá."""
    poledne = datetime.combine(den, time(12), PRAHA)
    posun = (poledne.utcoffset() - poledne.astimezone(NEW_YORK).utcoffset()) != timedelta(hours=6)
    okna = []
    for nazev in config["okna_vstupu"]:
        klic = "ny_dst_posun" if nazev == "ny" and posun else nazev
        od, do = (datetime.combine(den, time.fromisoformat(h), PRAHA) for h in config["seance"][klic])
        okna.append((nazev, od, do))
    return okna


def v_okne_vstupu(cas: datetime, config: dict) -> bool:
    cas = cas.astimezone(PRAHA)
    return any(od <= cas < do for _, od, do in okna_vstupu(cas.date(), config))


def duvod_nebuzeni(cas: datetime, kal: dict | None, config: dict, stav: dict | None = None) -> str | None:
    """None = budit. Jinak důvod, proč strážce buzení zakázal. Neplatí pro /analyzuj."""
    stav = stav or {}
    limity = config["limity"]
    if not v_okne_vstupu(cas, config):
        return "mimo okno vstupu"
    ok, proc = kalendar.platnost(kal, cas, config["kalendar"]["max_stari_min"])
    if not ok:
        return f"kalendář neplatný: {proc}"
    zprava = kalendar.zakazane_okno(kal, cas)
    if zprava:
        return f"zakázané okno: {zprava}"
    if stav.get("verdikt_dne") == "NEOBCHODOVAT":
        return "verdikt dne NEOBCHODOVAT"
    if limity["vyhra_konec_dne"] and stav.get("vyhry", 0) >= 1:
        return "denní limit: výhra"
    if stav.get("ztraty", 0) >= limity["ztraty_konec_dne"]:
        return "denní limit: ztráty"
    if stav.get("obchody", 0) >= limity["max_obchodu_den"]:
        return "denní limit: počet obchodů"
    if stav.get("otevreny_obchod"):
        return "otevřený obchod"
    if stav.get("pauza"):
        return "pauza"
    if stav.get("buzeni", 0) >= limity["max_buzeni_den"]:
        return "limit buzení"
    return None


def cas_buzeni(u: Udalost, config: dict) -> datetime | None:
    """Kdy by tato událost budila (podle rezim_buzeni); None = zatím nebudí."""
    if config["detektor"]["rezim_buzeni"] == "uroven":
        return u.sweep_cas + timedelta(minutes=1)
    return u.potvrzeni.cas if u.potvrzeni else None


def seskup(casy: list[datetime], minuty: int = 2) -> list[list[int]]:
    """Indexy událostí seskupené po buzeních (víc úrovní do 2 minut = jedno buzení)."""
    skupiny: list[list[int]] = []
    for i in sorted(range(len(casy)), key=lambda i: casy[i]):
        if skupiny and casy[i] - casy[skupiny[-1][0]] <= timedelta(minutes=minuty):
            skupiny[-1].append(i)
        else:
            skupiny.append([i])
    return skupiny


def zapis_csv(cesta: Path, cas: datetime, uroven: str, udalost: str, budil: bool, duvod: str) -> None:
    novy = not cesta.exists()
    cesta.parent.mkdir(parents=True, exist_ok=True)
    with open(cesta, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if novy:
            w.writerow(["cas", "uroven", "udalost", "budil", "duvod"])
        w.writerow([f"{cas.astimezone(PRAHA):%Y-%m-%d %H:%M}", uroven, udalost, "ano" if budil else "ne", duvod])


# ---------- úrovně seancí a SMT ----------

def urovne_seanci(m1: pd.DataFrame, den: date, config: dict) -> dict[str, dict]:
    """Asia H/L (dnes), London a NY H/L (předchozí obchodní den) a PDH/PDL.

    Vrací {název: {cena, strana, od}}; `od` = od kdy je úroveň hotová.
    """
    vysledek: dict[str, dict] = {}
    if m1.empty:
        return vysledek

    def pridej(nazev_h, nazev_l, usek, od):
        if not usek.empty:
            vysledek[nazev_h] = {"cena": float(usek["high"].max()), "strana": "buy-side", "od": od}
            vysledek[nazev_l] = {"cena": float(usek["low"].min()), "strana": "sell-side", "od": od}

    def usek(d, klic):
        od, do = (datetime.combine(d, time.fromisoformat(h), PRAHA) for h in config["seance"][klic])
        return m1[(m1.index >= od) & (m1.index < do)], do

    zacatek_dne = datetime.combine(den - timedelta(days=1), time(17), NEW_YORK)
    d1 = agreguj(m1[m1.index < zacatek_dne], "D1", zacatek_dne)
    if not d1.empty:
        posledni = d1.iloc[-1]
        vysledek["PDH"] = {"cena": float(posledni["high"]), "strana": "buy-side", "od": zacatek_dne}
        vysledek["PDL"] = {"cena": float(posledni["low"]), "strana": "sell-side", "od": zacatek_dne}
    predchozi = den - timedelta(days=1)
    while predchozi.weekday() >= 5:
        predchozi -= timedelta(days=1)
    for nazev, klic in (("London", "london"), ("NY", "ny")):
        u, do = usek(predchozi, klic)
        pridej(f"{nazev} High", f"{nazev} Low", u, do)
    u, do = usek(den, "asia")
    if m1.index[-1] >= do - timedelta(minutes=1):        # jen dokončená Asia (m1 končí v „teď“)
        pridej("Asia High", "Asia Low", u, do)
    return vysledek


def opacna_uroven(nazev: str) -> str:
    if nazev in ("PDH", "PDL"):
        return "PDL" if nazev == "PDH" else "PDH"
    return nazev.replace("High", "#").replace("Low", "High").replace("#", "Low")


def smt(nazev: str, cas: datetime, data: dict[str, pd.DataFrame], den: date, config: dict) -> dict:
    """GBPUSD vybral stejnojmennou úroveň? DXY opačnou? SMT = nevybral (EURUSD už vybral).

    DXY se hodnotí podle close, protože jeho syntetické high/low je jen odhad.
    """
    vysledek = {}
    for par in ("GBPUSD", "DXY"):
        m1 = data.get(par)
        jmeno = opacna_uroven(nazev) if par == "DXY" else nazev
        uroven = None if m1 is None else urovne_seanci(m1[m1.index <= cas], den, config).get(jmeno)
        if uroven is None:
            continue
        usek = m1[(m1.index >= uroven["od"]) & (m1.index <= cas)]
        nahoru = uroven["strana"] == "buy-side"
        sloupec = "close" if par == "DXY" else ("high" if nahoru else "low")
        vybral = bool((usek[sloupec] > uroven["cena"]).any() if nahoru else (usek[sloupec] < uroven["cena"]).any())
        vysledek[par] = {"uroven": jmeno, "cena": round(uroven["cena"], 3 if par == "DXY" else 5),
                         "vybral": vybral, "smt": not vybral}
    return vysledek


def auto_json(data: dict[str, pd.DataFrame], udalosti: list[Udalost], ted: datetime, config: dict) -> dict:
    """Mechanické pomůcky pro agenty: swingy, FVG, sweep + potvrzení, SMT."""
    def cas_text(c):
        return f"{pd.Timestamp(c).tz_convert(PRAHA):%Y-%m-%d %H:%M}"

    m1 = data["EURUSD"]
    struktura = {}
    for tf, pocet in (("1m", 90), ("5m", 96), ("15m", 96)):
        df = agreguj(m1, tf, ted).tail(pocet)
        struktura[tf] = {
            "swingy": [{"typ": s["typ"], "cas": cas_text(s["cas"]), "cena": round(s["cena"], 5)} for s in swingy(df)],
            "fvg": [{"typ": m["typ"], "cas": cas_text(m["cas"]), "od": round(m["od"], 5), "do": round(m["do"], 5)}
                    for m in fvg(df, config["detektor"]["fvg_min_pip"][tf])],
        }
    den = pd.Timestamp(ted).tz_convert(PRAHA).date()
    zaznamy = []
    for u in udalosti:
        z = asdict(u) | {"smer": u.smer, "sweep_cas": cas_text(u.sweep_cas)}
        if u.potvrzeni:
            z["potvrzeni"]["cas"] = cas_text(u.potvrzeni.cas)
            z["potvrzeni"]["svicka"] = u.potvrzeni.svicka
        z["smt"] = smt(u.uroven, u.sweep_cas + timedelta(minutes=5), data, den, config)
        zaznamy.append(z)
    return {"vytvoreno": cas_text(ted), "pozn": "mechanické značky budíku; časy svíček = jejich otevření, "
            "čas potvrzení = uzavření svíčky", "udalosti": zaznamy, "struktura": struktura}


# ---------- HTF fakta pro Analytika (D1/4H/1H FVG a 1H MSS) ----------

def _text_casu(c) -> str:
    return f"{pd.Timestamp(c).tz_convert(PRAHA):%Y-%m-%d %H:%M}"


def htf_fvg(m1: pd.DataFrame, ted: datetime, config: dict) -> list[dict]:
    """D1/4H/1H FVG s jejich skutečným stavem PO vzniku (STRATEGY 3.2).

    Hrana zóny je high/low 3. svíčky, takže ji ta svíčka sama netestuje. Testují ji až svíčky po ní:
    dotek = knot do zóny, invertovaná = tělo (close) za zónou. Počítají se jen uzavřené svíčky."""
    min_pip = config["detektor"]["fvg_min_pip"]
    vysledek = []
    for tf, pocet in (("D1", 30), ("4H", 60), ("1H", 72)):
        df = agreguj(m1, tf, ted).tail(pocet)
        delka = pd.Timedelta(minutes=MINUTY[tf])
        for f in fvg(df, min_pip.get(tf, 2.0)):
            po = df.iloc[f["i"] + 2:]
            byci = f["typ"] == "bycí"
            dotyk = po[po["low"] <= f["do"]] if byci else po[po["high"] >= f["od"]]
            inv = po[po["close"] < f["od"]] if byci else po[po["close"] > f["do"]]
            if not inv.empty:
                stav = f"INVERTOVANÁ tělem (close) od {_text_casu(inv.index[0] + delka)}"
            elif dotyk.empty:
                stav = "NEDOTČENÁ od vzniku"
            else:
                stav = (f"TESTOVANÁ {len(dotyk)}× knotem po vzniku, tělo za ní nezavřelo (respektovaná); "
                        f"první dotek {_text_casu(dotyk.index[0])}, poslední {_text_casu(dotyk.index[-1])}")
            vysledek.append({
                "tf": tf, "typ": f["typ"], "od": round(f["od"], 5), "do": round(f["do"], 5),
                "treti_svicka": _text_casu(df.index[f["i"] + 1]),
                "vznik_po_zavreni": _text_casu(df.index[f["i"] + 1] + delka),
                "dotyku_po_vzniku": int(len(dotyk)), "stav": stav})
    vysledek.sort(key=lambda x: x["vznik_po_zavreni"], reverse=True)
    return vysledek


def mss_1h(m1: pd.DataFrame, ted: datetime, pocet: int = 6) -> list[dict]:
    """Poslední 1H MSS: první 1H close tělem za posledním potvrzeným swingem (STRATEGY 5.4, pravidlo týmu k biasu)."""
    df = agreguj(m1, "1H", ted).tail(120)
    close, nalez, pouzite = df["close"].to_numpy(), [], set()
    sw = swingy(df)
    for c in range(len(df)):
        for typ in ("high", "low"):
            pred = [s for s in sw if s["typ"] == typ and s["i"] + 1 < c]
            if not pred or id(pred[-1]) in pouzite:
                continue
            s = pred[-1]
            if (typ == "high" and close[c] > s["cena"]) or (typ == "low" and close[c] < s["cena"]):
                pouzite.add(id(s))
                nalez.append({"smer": "BYCI" if typ == "high" else "MEDVEDI", "zavreno": _text_casu(df.index[c] + pd.Timedelta(hours=1)),
                              "prekonan_swing": f"{s['cena']:.5f} ({_text_casu(s['cas'])})", "close": round(float(close[c]), 5)})
    return nalez[::-1][:pocet]


def htf_json(m1: pd.DataFrame, ted: datetime, config: dict) -> dict:
    return {"vytvoreno": _text_casu(ted),
            "pozn": "Mechanicky z uzavřených svíček. FVG je 'respektovaná' jen podle pole stav: testují ji až svíčky PO 3. svíčce "
                    "(její vlastní high/low je hrana zóny, ne test). 1H MSS = první 1H close tělem za posledním swingem.",
            "fvg": htf_fvg(m1, ted, config), "mss_1h": mss_1h(m1, ted)}


def vychozi_urovne(m1: pd.DataFrame, den: date, od: datetime, config: dict) -> list[dict]:
    """Náhradní úrovně pro testy a replay bez ranní přípravy: Asia H/L + PDH/PDL (SPEC 8)."""
    urovne = []
    for nazev, u in urovne_seanci(m1, den, config).items():
        if nazev not in ("Asia High", "Asia Low", "PDH", "PDL"):
            continue
        pred = m1[(m1.index >= u["od"]) & (m1.index < od)]
        za = pred[pred["high"] > u["cena"]] if u["strana"] == "buy-side" else pred[pred["low"] < u["cena"]]
        urovne.append({"par": "EURUSD", "cena": round(u["cena"], 5), "strana": u["strana"], "nazev": nazev,
                       "vybrano": None if za.empty else f"{za.index[0].tz_convert(PRAHA):%H:%M}"})
    return urovne


# ---------- ruční kontrola na uložených datech ----------

def main() -> None:
    parser = argparse.ArgumentParser(description="Co by detektor viděl (úrovně: Asia H/L + PDH/PDL)")
    parser.add_argument("--den", default=None, help="RRRR-MM-DD (výchozí dnes)")
    parser.add_argument("--urovne", default=None, help="vlastní urovne.json")
    args = parser.parse_args()
    config = nacti_config()
    den = date.fromisoformat(args.den) if args.den else datetime.now(PRAHA).date()
    od, do = (datetime.combine(den, time.fromisoformat(h), PRAHA) for h in config["hlidani"])
    ted = min(do, datetime.now(PRAHA))
    m1 = Sklad().nacti("EURUSD", od - timedelta(days=8), ted)
    if args.urovne:
        urovne = json.loads(Path(args.urovne).read_text(encoding="utf-8"))
    else:
        urovne = vychozi_urovne(m1, den, od, config)
    print(f"{den} do {ted:%H:%M}; úrovně:")
    for u in urovne:
        print(f"  {u['nazev']:10} {u['cena']:.5f} {u['strana']:9} vybráno před 07:30: {u.get('vybrano') or '-'}")
    for u in vyhodnot(m1, urovne, ted, config, od):
        text = f"{u.uroven}: sweep {u.sweep_cas.astimezone(PRAHA):%H:%M} (extrém {u.sweep_cena:.5f})"
        p = u.potvrzeni
        if p:
            okno = "v okně vstupu → budil by" if v_okne_vstupu(p.cas, config) else "mimo okno → nebudí"
            text += f" → {p.typ} {p.tf} {p.svicka} close {p.close:.5f} přes {p.cena:.5f}; {okno}"
        else:
            text += " → bez potvrzení" + (" (vypršel)" if u.vyprsel else "")
        print(text)


if __name__ == "__main__":
    main()
