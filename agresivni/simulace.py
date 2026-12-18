"""Papírová simulace obchodu na 1m svíčkách (libovolný trh: bod a spread z configu).

Svíčka = střed ceny: long se plní na ask (cena + spread/2) a hlídá na bid (cena − spread/2), short zrcadlově.
Když jedna svíčka zasáhne SL i cíl, počítá se SL. Po TP1 se SL posouvá na BE (STRATEGY_AGRESIVNI 6.1).
Před Red Folder zprávou své měny se obchod zavře (4.2), ve 22:00 tržně (6.5).
"""
from datetime import datetime, timedelta

import pandas as pd

from budik.config import PRAHA

from . import nastaveni

KONCE = ("SL", "TP1+BE", "TP2", "PRED_ZPRAVOU", "KONEC_DNE", "NEVYPLNENO")


def _cas(den, hm, vychozi: datetime) -> datetime:
    try:
        return nastaveni.cas_dne(den, str(hm)[:5])
    except (TypeError, ValueError):
        return vychozi


def novy_obchod(o: dict, doruceno: datetime, config: dict, slozka: str, typ: str = "PAPIROVY") -> dict:
    """`o` = analytik.json (NAVRH) nebo mechanický obchod. `doruceno` = kdy by ho měl člověk."""
    for klic in ("entry", "sl", "tp1", "tp2"):
        float(o[klic])
    if o.get("smer") not in ("BUY", "SELL"):
        raise ValueError(f"neznámý směr {o.get('smer')!r}")
    if o.get("symbol") not in config["trhy"]:
        raise ValueError(f"neznámý trh {o.get('symbol')!r}")
    den = doruceno.astimezone(PRAHA).date()
    okno = nastaveni.okno_vstupu(doruceno, config)
    konec_okna = okno[2] if okno else doruceno
    plati_do = min(_cas(den, o.get("plati_do"), doruceno + timedelta(minutes=60)),
                   doruceno + timedelta(minutes=60), konec_okna)
    typ_prikazu = "MARKET" if str(o.get("typ_prikazu", "")).upper() == "MARKET" else "LIMIT"
    return {"slozka": slozka, "typ": typ, "symbol": o["symbol"], "smer": o["smer"], "typ_prikazu": typ_prikazu,
            "model": o.get("model"), "kvalita": o.get("kvalita"),
            "entry": float(o["entry"]), "sl": float(o["sl"]), "tp1": float(o["tp1"]), "tp2": float(o["tp2"]),
            "loty": o.get("loty"), "riziko_pct": o.get("riziko_pct"),
            "kdy": doruceno.isoformat(), "plati_do": plati_do.isoformat(), "stav": "CEKA",
            "vstup_cena": None, "vstup_cas": None, "tp1_zasazen": False, "konec": None, "cas_konce": None,
            "vystup_cena": None, "mfe_r": 0.0, "mae_r": 0.0}


def simuluj(o: dict, m1: pd.DataFrame, do: datetime, config: dict, zavrit_v: list[datetime]) -> dict:
    """Dohraje obchod na svíčkách od `kdy` do `do`. `zavrit_v` = časy povinného zavření před zprávou."""
    znak = 1 if o["smer"] == "BUY" else -1
    pul = nastaveni.spread(config, o["symbol"]) / 2
    entry, sl, tp1, tp2 = (znak * o[k] for k in ("entry", "sl", "tp1", "tp2"))
    r = abs(o["entry"] - o["sl"]) or 1e-9
    kdy, plati_do = datetime.fromisoformat(o["kdy"]), datetime.fromisoformat(o["plati_do"])
    svicky = m1[(m1.index >= pd.Timestamp(kdy).tz_convert("UTC")) & (m1.index < pd.Timestamp(do).tz_convert("UTC"))]

    def zavri(duvod, cena, cas):
        o.update(stav="KONEC", konec=duvod, cas_konce=(cas + timedelta(minutes=1)).astimezone(PRAHA).isoformat(),
                 vystup_cena=None if cena is None else round(znak * cena, 8))

    posledni = None
    for cas, s in svicky.iterrows():
        cas = cas.to_pydatetime()
        otevreni = znak * float(s["open"])
        high = znak * float(s["high" if znak == 1 else "low"])
        low = znak * float(s["low" if znak == 1 else "high"])
        posledni = (cas, znak * float(s["close"]))
        if o["stav"] == "CEKA":
            if cas >= plati_do:
                zavri("NEVYPLNENO", None, cas)
                break
            if o["typ_prikazu"] == "MARKET":
                plneni = otevreni + pul
            elif low + pul <= entry + 1e-12:
                plneni = min(entry, otevreni + pul)
            else:
                if high - pul >= tp1:           # cena utekla k TP1 bez vyplnění → zrušit
                    zavri("NEVYPLNENO", None, cas)
                    break
                continue
            o.update(stav="OTEVRENY", vstup_cena=round(znak * plneni, 8),
                     vstup_cas=cas.astimezone(PRAHA).isoformat())
            o["mae_r"] = round(min(o["mae_r"], (low - pul - plneni) / r), 2)
            if low - pul <= sl + 1e-12:
                zavri("SL", sl, cas)
                break
            continue
        plneni = znak * o["vstup_cena"]
        vstup = datetime.fromisoformat(o["vstup_cas"])
        if any(vstup < t <= cas for t in zavrit_v):
            zavri("PRED_ZPRAVOU", otevreni - pul, cas - timedelta(minutes=1))
            break
        stop = plneni if o["tp1_zasazen"] else sl
        o["mfe_r"] = round(max(o["mfe_r"], (high - pul - plneni) / r), 2)
        o["mae_r"] = round(min(o["mae_r"], (low - pul - plneni) / r), 2)
        if low - pul <= stop + 1e-12:
            zavri("TP1+BE" if o["tp1_zasazen"] else "SL", stop, cas)
            break
        if high - pul >= tp2 - 1e-12:
            zavri("TP2", tp2, cas)
            break
        if not o["tp1_zasazen"] and high - pul >= tp1 - 1e-12:
            o["tp1_zasazen"] = True
    if o["stav"] == "OTEVRENY" and posledni:
        zavri("KONEC_DNE", posledni[1] - pul, posledni[0])
    elif o["stav"] == "CEKA":
        o.update(stav="KONEC", konec="NEVYPLNENO", cas_konce=plati_do.isoformat())
    return o


def vysledek(o: dict, config: dict) -> dict:
    r = body = None
    if o["vstup_cena"] is not None and o["vystup_cena"] is not None:
        znak = 1 if o["smer"] == "BUY" else -1
        rozdil = znak * (o["vystup_cena"] - o["vstup_cena"])
        body = round(rozdil / config["trhy"][o["symbol"]]["bod"], 1)
        r = round(rozdil / abs(o["entry"] - o["sl"]), 2) if o["entry"] != o["sl"] else None
    return {"symbol": o["symbol"], "smer": o["smer"], "typ": o["typ"], "konec": o["konec"] or "NEDOKONCENO",
            "R": r, "body": body, "vstup_cas": o["vstup_cas"], "vstup_cena": o["vstup_cena"],
            "cas_konce": o["cas_konce"], "vystup_cena": o["vystup_cena"], "tp1_zasazen": o["tp1_zasazen"],
            "mfe_r": o["mfe_r"], "mae_r": o["mae_r"]}


def stav_v_case(o: dict, ted: datetime) -> str:
    """Co by o obchodu věděli lidé a tým v čase `ted` (bez pohledu do budoucnosti)."""
    if datetime.fromisoformat(o["kdy"]) > ted:
        return "NEZNAMY"
    konec = datetime.fromisoformat(o["cas_konce"]) if o["cas_konce"] else None
    if konec and konec <= ted:
        return "UZAVRENY"
    if o["vstup_cas"] and datetime.fromisoformat(o["vstup_cas"]) <= ted:
        return "OTEVRENY"
    return "CEKA"
