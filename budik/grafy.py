"""Grafy, CSV, souhrn.md a auto.json pro agenty (SPEC 4).

Vše vidí jen svíčky uzavřené k času `ted` (platí i pro replay).
"""
import argparse
import json
import secrets

if __package__ in (None, ""):          # spuštěno jako `python budik/grafy.py`
    from _skript import jako_modul
    jako_modul("budik.grafy")

from datetime import date, datetime, time, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from . import detektor, dxy, kalendar  # noqa: E402
from .config import KOREN, NEW_YORK, PRAHA, VYSTUPY, nacti_config  # noqa: E402
from .data import MINUTY, Sklad, agreguj, vytvor_zdroj  # noqa: E402

BARVY_SEANCI = {"asia": ("#7e57c2", "Asia"), "london": ("#1e88e5", "London"), "ny": ("#fb8c00", "NY")}
BARVY_UROVNI = {"PD": "#000000", "Asia": "#7e57c2", "London": "#1e88e5", "NY": "#fb8c00"}


def priprav_data(sklad: Sklad, ted: datetime, config: dict, dni: int = 45) -> dict[str, pd.DataFrame]:
    """1m svíčky uzavřené k `ted` pro EURUSD, GBPUSD a (je-li z čeho) DXY."""
    od = ted - timedelta(days=dni)
    konec = ted - timedelta(seconds=59)          # jen svíčky, které už skončily
    m1 = {par: sklad.nacti(par, od, konec) for par in config["data"]["pary"]}
    data = {par: m1[par] for par in ("EURUSD", "GBPUSD")}
    index = dxy.spocitej(m1)
    if index is not None:
        data["DXY"] = index
    return data


def mista(par: str) -> int:
    return 3 if par == "DXY" else 5


def od_predchoziho_dne(ted: datetime, hodina: int = 13) -> datetime:
    den = ted.astimezone(PRAHA).date() - timedelta(days=1)
    while den.weekday() >= 5:
        den -= timedelta(days=1)
    return datetime.combine(den, time(hodina), PRAHA)


def urovne_pro_graf(m1: pd.DataFrame, ted: datetime, config: dict) -> dict[str, float]:
    """PDH/PDL a dnešní Asia/London H/L (London až po skončení, jinak poslední hotový)."""
    den = ted.astimezone(PRAHA).date()
    vysledek = {n: u["cena"] for n, u in detektor.urovne_seanci(m1, den, config).items() if not n.startswith("NY")}
    od, do = hodiny_seance(den, "london", config)
    dnes = m1[(m1.index >= od) & (m1.index < do)]
    if ted < do or dnes.empty:
        vysledek = {(f"{n} (včera)" if n.startswith("London") else n): c for n, c in vysledek.items()}
    else:
        vysledek["London High"], vysledek["London Low"] = float(dnes["high"].max()), float(dnes["low"].min())
    return vysledek


def hodiny_seance(den: date, nazev: str, config: dict) -> tuple[datetime, datetime]:
    if nazev == "ny":
        okna = {n: (od, do) for n, od, do in detektor.okna_vstupu(den, config)}
        if "ny" in okna:
            return okna["ny"]
    od, do = (datetime.combine(den, time.fromisoformat(h), PRAHA) for h in config["seance"][nazev])
    return od, do


# ---------- kreslení ----------

def _kresli(ax, df: pd.DataFrame, par: str, tf: str, config: dict, urovne: dict[str, float] | None = None,
            sledovane: list[dict] | None = None, obchod: dict | None = None, auto: bool = False) -> str:
    """Nakreslí svíčky a značky do osy; vrátí čas otevření poslední svíčky."""
    m = mista(par)
    mistni = df.index.tz_convert(PRAHA)
    n = len(df)
    sledovane = [u for u in sledovane or [] if u.get("par", "EURUSD") == par]
    nahoru = df["close"] >= df["open"]
    barvy = ["#26a69a" if x else "#ef5350" for x in nahoru]
    ax.vlines(range(n), df["low"], df["high"], colors=barvy, linewidth=0.8, zorder=3)
    telo = (df["close"] - df["open"]).abs().clip(lower=(df["high"].max() - df["low"].min()) * 0.001)
    ax.bar(range(n), telo, bottom=df[["open", "close"]].min(axis=1), color=barvy, width=0.7, zorder=3)

    rozsah = float(df["high"].max() - df["low"].min()) or 10 ** -m
    dole, nahore = float(df["low"].min()) - rozsah * 0.12, float(df["high"].max()) + rozsah * 0.12

    if tf in ("1m", "5m", "15m"):
        for den in sorted(set(mistni.date)):
            for nazev, (barva, popis) in BARVY_SEANCI.items():
                od, do = hodiny_seance(den, nazev, config)
                uvnitr = [i for i, c in enumerate(mistni) if od <= c < do]
                if uvnitr:
                    usek = df.iloc[uvnitr]
                    ax.add_patch(Rectangle((uvnitr[0] - 0.5, usek["low"].min()), len(uvnitr),
                                           usek["high"].max() - usek["low"].min(), facecolor=barva,
                                           alpha=0.07, edgecolor=barva, linewidth=0.8, zorder=1))
                    ax.text(uvnitr[0], usek["high"].max(), popis, color=barva, fontsize=8, va="bottom")

    cary = []       # (cena, popis, barva, styl, tloušťka)
    hvezdy = {(u["nazev"], round(u["cena"], m)) for u in sledovane or []}
    for nazev, cena in (urovne or {}).items():
        if (nazev, round(cena, m)) in hvezdy:
            continue
        cary.append((cena, nazev, BARVY_UROVNI.get(nazev.split()[0][:6], BARVY_UROVNI["PD"]), "-", 0.9))
    for u in sledovane or []:
        cary.append((u["cena"], f"★ {u['nazev']}", "#c2185b", "--", 0.9))
    if obchod:
        for klic, barva in (("entry", "#1565c0"), ("sl", "#c62828"), ("tp1", "#2e7d32"), ("tp2", "#2e7d32")):
            if obchod.get(klic):
                cary.append((obchod[klic], klic.upper(), barva, "-.", 1.4))
    popisky: list[tuple[float, str]] = []
    mimo = []
    # od nejvyšší ceny, aby sloučené popisky šly shora dolů stejně jako čáry
    for cena, popis, barva, styl, sirka in sorted(cary, key=lambda c: c[0], reverse=True):
        if not (dole - rozsah * 0.25 <= cena <= nahore + rozsah * 0.25):
            mimo.append(f"{popis} {cena:.{m}f}")
            continue
        dole, nahore = min(dole, cena - rozsah * 0.04), max(nahore, cena + rozsah * 0.04)
        ax.axhline(cena, color=barva, linestyle=styl, linewidth=sirka, alpha=0.8, zorder=2)
        popisky.append((cena, f"{popis} {cena:.{m}f}"))
    if mimo:
        ax.text(0.01, 0.01, "mimo graf: " + ", ".join(mimo), transform=ax.transAxes, fontsize=8, color="#555")

    if auto:
        mezery = [f for f in detektor.fvg(df, config["detektor"]["fvg_min_pip"].get(tf, 2.0))
                  if not _invertovana(df, f)]
        for f in mezery[-8:]:
            barva = "#26a69a" if f["typ"] == "bycí" else "#ef5350"
            ax.add_patch(Rectangle((f["i"] - 0.5, f["od"]), n - f["i"], f["do"] - f["od"],
                                   facecolor=barva, alpha=0.13, linewidth=0, zorder=1.5))
            ax.text(n - 1, (f["od"] + f["do"]) / 2, "auto FVG", fontsize=6, ha="right", va="center", color=barva)
        for s in detektor.swingy(df):
            horni = s["typ"] == "high"
            ax.plot(s["i"], s["cena"] + (1 if horni else -1) * rozsah * 0.012,
                    marker="v" if horni else "^", color="#777", markersize=3, linestyle="none")

    krok = max(1, n // 12)
    format_casu = {"D1": "%d.%m", "4H": "%d.%m %H:%M", "1H": "%d.%m %H:%M"}.get(tf, "%H:%M")
    popis_osy = mistni + pd.Timedelta(hours=2) if tf == "D1" else mistni     # D1: datum obchodního dne
    ax.set_xticks(range(0, n, krok))
    ax.set_xticklabels([popis_osy[i].strftime(format_casu) for i in range(0, n, krok)], fontsize=8)
    ax.set_xlim(-1, n)
    ax.set_ylim(dole, nahore)
    # popisky shora dolů; když by se překrývaly, posune se nižší pod předchozí
    vyska_px = ax.get_position().height * ax.figure.get_figheight() * ax.figure.dpi
    radek = (nahore - dole) / vyska_px * 12
    predchozi = None
    for cena, text in popisky:
        y = cena if predchozi is None else min(cena, predchozi - radek)
        ax.text(n + 0.8, y, text, fontsize=7.5, va="center", clip_on=False)
        predchozi = y
    ax.yaxis.set_major_formatter(matplotlib.ticker.FormatStrFormatter(f"%.{m}f"))
    ax.tick_params(axis="y", labelsize=8)
    ax.grid(alpha=0.2)
    return f"{mistni[-1]:%d.%m %H:%M}"


def nakresli(df: pd.DataFrame, par: str, tf: str, cesta: Path, ted: datetime, config: dict,
             urovne: dict[str, float] | None = None, sledovane: list[dict] | None = None,
             obchod: dict | None = None, auto: bool = False) -> None:
    if df.empty:
        return
    fig, ax = plt.subplots(figsize=(12.8, 8), dpi=100)
    fig.subplots_adjust(left=0.06, right=0.85, top=0.95, bottom=0.05)
    posledni = _kresli(ax, df, par, tf, config, urovne, sledovane, obchod, auto)
    ax.set_title(f"{_jmeno(par)} {tf} · Europe/Prague · vytvořeno {ted.astimezone(PRAHA):%d.%m.%Y %H:%M} · "
                 f"poslední uzavřená svíčka otevřena {posledni}"
                 + (" · značky „auto“: FVG, swingy" if auto else ""), fontsize=10)
    cesta.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(cesta)
    plt.close(fig)


def _jmeno(par: str) -> str:
    return "DXY syntetický" if par == "DXY" else par


def prehled_4h(data: dict, cesta: Path, ted: datetime, config: dict, sledovane: list[dict] | None = None,
               obchod: dict | None = None, pocet: int = 60) -> None:
    """EURUSD, GBPUSD a DXY 4H pod sebou. FVG a swingy jen u EURUSD (GBPUSD/DXY jsou kontext pro SMT)."""
    fig, osy = plt.subplots(3, 1, figsize=(12.8, 15), dpi=100)
    fig.subplots_adjust(left=0.06, right=0.85, top=0.95, bottom=0.025, hspace=0.18)
    for ax, par in zip(osy, ("EURUSD", "GBPUSD", "DXY")):
        m1 = data.get(par)
        df = None if m1 is None else vyrez(m1, "4H", ted, pocet)
        if df is None or df.empty:
            ax.text(0.5, 0.5, f"{_jmeno(par)}: CHYBÍ DATA", transform=ax.transAxes, ha="center", fontsize=14)
            ax.set_axis_off()
            continue
        eur = par == "EURUSD"
        posledni = _kresli(ax, df, par, "4H", config, urovne_pro_graf(m1, ted, config), sledovane,
                           obchod if eur else None, auto=eur)
        pozn = "signál se hledá jen tady · značky „auto“: FVG, swingy" if eur else "jen kontext pro SMT"
        ax.set_title(f"{_jmeno(par)} 4H · {pozn} · poslední uzavřená svíčka otevřena {posledni}", fontsize=10)
    fig.suptitle(f"4H přehled · Europe/Prague · svíčky od 17:00 New York · vytvořeno "
                 f"{ted.astimezone(PRAHA):%d.%m.%Y %H:%M}", fontsize=11)
    cesta.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(cesta)
    plt.close(fig)


def _invertovana(df: pd.DataFrame, f: dict) -> bool:
    """Zavřelo po vzniku FVG nějaké tělo za ní?"""
    pozdeji = df["close"].iloc[f["i"] + 2:]
    return bool((pozdeji < f["od"]).any() if f["typ"] == "bycí" else (pozdeji > f["do"]).any())


def uloz_csv(df: pd.DataFrame, par: str, cesta: Path) -> None:
    cesta.parent.mkdir(parents=True, exist_ok=True)
    vystup = df.copy()
    vystup.index = vystup.index.tz_convert(PRAHA).strftime("%Y-%m-%d %H:%M")
    vystup.to_csv(cesta, index_label="cas", float_format=f"%.{mista(par)}f")


def vyrez(m1: pd.DataFrame, tf: str, ted: datetime, pocet: int | None = None,
          od: datetime | None = None) -> pd.DataFrame:
    if od is not None:
        m1 = m1[m1.index >= od]
    df = agreguj(m1, tf, ted)
    return df if pocet is None else df.tail(pocet)


# ---------- souhrn.md ----------

def adr20(m1: pd.DataFrame, ted: datetime) -> float | None:
    d1 = agreguj(m1, "D1", ted)
    d1 = d1[(d1.index + pd.Timedelta(days=1)).tz_convert(NEW_YORK).day_of_week < 5].tail(20)
    return None if d1.empty else float((d1["high"] - d1["low"]).mean())


def _minuty_do(ted: datetime, hm: str) -> int:
    cil = datetime.combine(ted.date(), time.fromisoformat(hm), PRAHA)
    return int((cil - ted.replace(second=0, microsecond=0)).total_seconds() // 60)


def do_zakazaneho_okna(ted: datetime, platny_kal: dict | None) -> str:
    uvod = "Do další zprávy / zakázaného okna: "
    if platny_kal is None:
        return uvod + "neznámo (kalendář neplatný)"
    hm = f"{ted:%H:%M}"
    for od, do, nazev in sorted(platny_kal.get("zakazana_okna", [])):
        if od <= hm <= do:
            return uvod + f"0 min – PRÁVĚ BĚŽÍ zakázané okno {od}–{do} ({nazev})"
        if hm < od:
            return uvod + f"{_minuty_do(ted, od)} min (okno {od}–{do}, {nazev})"
    return uvod + "dnes už žádné"


def okno_a_seance(ted: datetime, config: dict) -> str:
    okna = detektor.okna_vstupu(ted.date(), config)
    ted_v = [(n, do) for n, od, do in okna if od <= ted < do]
    dalsi = [(n, od) for n, od, _ in okna if od > ted]
    if ted_v:
        okno = f"{ted_v[0][0]} do {ted_v[0][1]:%H:%M} (zbývá {_minuty_do(ted, f'{ted_v[0][1]:%H:%M}')} min)"
    elif dalsi:
        n, od = min(dalsi, key=lambda x: x[1])
        okno = f"mimo okno (další {n} v {od:%H:%M}, za {_minuty_do(ted, f'{od:%H:%M}')} min)"
    else:
        okno = "mimo okno (dnes už žádné)"
    seance = [n for n in BARVY_SEANCI if (lambda s: s[0] <= ted < s[1])(hodiny_seance(ted.date(), n, config))]
    return f"Okno vstupu: {okno} · seance: {', '.join(BARVY_SEANCI[n][1] for n in seance) or 'žádná'}"


def souhrn(m1: pd.DataFrame, ted: datetime, config: dict, kal: dict | None,
           stav: dict | None = None, obchod: dict | None = None) -> str:
    ted = ted.astimezone(PRAHA)
    den = ted.date()
    stav = stav or {}
    radky = [f"# Souhrn EURUSD – {ted:%d.%m.%Y %H:%M} (Europe/Prague)", ""]

    ok, duvod = kalendar.platnost(kal, ted, config["kalendar"]["max_stari_min"])
    stazeno = (kal or {}).get("stazeno") or "nikdy"
    okna = ", ".join(f"{a}–{b} {n}" for a, b, n in (kal or {}).get("zakazana_okna", [])) or "žádná"
    svatky = ", ".join((kal or {}).get("bank_holiday", []))
    radky.append(f"Kalendář: stažen {stazeno[-5:]} ({'platný' if ok else 'NEPLATNÝ: ' + duvod}) · "
                 f"zakázaná okna dnes: {okna}" + (f" · BANK HOLIDAY: {svatky}" if svatky else ""))
    radky.append(do_zakazaneho_okna(ted, kal if ok else None))
    radky.append(okno_a_seance(ted, config))

    adr = adr20(m1, ted)
    od, do = hodiny_seance(den, "asia", config)
    asia = m1[(m1.index >= od) & (m1.index < do)]
    if asia.empty:
        radky.append(f"Asia ({od:%H:%M}–{do:%H:%M}): CHYBÍ DATA")
    else:
        h, low = asia["high"].max(), asia["low"].min()
        po = m1[m1.index >= do]
        podil = f"{(h - low) / adr:.0%}" if adr else "?"
        radky.append(
            f"Asia ({od:%H:%M}–{do:%H:%M}): High {h:.5f} ({asia['high'].idxmax().tz_convert(PRAHA):%H:%M}), "
            f"Low {low:.5f} ({asia['low'].idxmin().tz_convert(PRAHA):%H:%M}) · vybráno: "
            f"High {'ano' if (po['high'] > h).any() else 'ne'}, Low {'ano' if (po['low'] < low).any() else 'ne'}"
            f" · Asia spotřebovala {podil} ADR20" + ("" if ted >= do else " (Asia ještě běží)"))
    radky.append("")

    if m1.empty:
        return "\n".join(radky + ["CHYBÍ DATA"]) + "\n"
    cena = float(m1["close"].iloc[-1])
    pul = config["obchod"]["spread_odhad_pip"] * detektor.PIP / 2
    stari = (ted - (m1.index[-1] + pd.Timedelta(minutes=1))).total_seconds() / 60
    radky.append(f"Poslední uzavřená cena (střed): {cena:.5f} · bid ≈ {cena - pul:.5f}, ask ≈ {cena + pul:.5f} "
                 f"(odhad spreadu) · svíčka 1m {m1.index[-1].tz_convert(PRAHA):%H:%M}"
                 + (f" · POZOR: data stará {stari:.0f} min" if stari > 3 else ""))
    for nazev, u in detektor.urovne_seanci(m1, den, config).items():
        if nazev == "PDH":
            radky.append(f"PDH {u['cena']:.5f}")
        elif nazev == "PDL":
            radky.append(f"PDL {u['cena']:.5f}")
        elif nazev.startswith(("London", "NY")):
            radky.append(f"{nazev} (předchozí den) {u['cena']:.5f}")
    for klic, popis in (("london", "London"), ("ny", "NY")):
        a, b = hodiny_seance(den, klic, config)
        usek = m1[(m1.index >= a) & (m1.index < b)]
        if not usek.empty:
            radky.append(f"{popis} dnes: High {usek['high'].max():.5f}, Low {usek['low'].min():.5f}"
                         + ("" if ted >= b else " (ještě běží)"))
    zacatek = datetime.combine(den - timedelta(days=1), time(17), NEW_YORK)
    dnes = m1[m1.index >= zacatek]
    if not dnes.empty and adr:
        r = dnes["high"].max() - dnes["low"].min()
        radky.append(f"Dnešní rozsah (od 17:00 NY): {r / detektor.PIP:.1f} pipů = {r / adr:.0%} ADR20 "
                     f"({adr / detektor.PIP:.1f} pipů)")

    rozpracovana = m1[m1.index >= pd.Timestamp(ted).floor("5min")]
    if not rozpracovana.empty:
        radky.append(f"Rozpracovaná 5m svíčka od {pd.Timestamp(ted).floor('5min'):%H:%M} (NEUZAVŘENÁ, jen orientačně): "
                     f"O {rozpracovana['open'].iloc[0]:.5f} H {rozpracovana['high'].max():.5f} "
                     f"L {rozpracovana['low'].min():.5f} C {cena:.5f}")
    radky.append("")
    radky.append(f"Stav dne: buzení {stav.get('buzeni', 0)}, obchody {stav.get('obchody', 0)}, "
                 f"výhry {stav.get('vyhry', 0)}, ztráty {stav.get('ztraty', 0)}")
    radky.append("Otevřený obchod: " + (json.dumps(obchod, ensure_ascii=False) if obchod else "žádný"))
    radky.append("")
    radky.append("Pozn.: v CSV je `cas` = otevření svíčky; D1 svíčka se otevírá v 17:00 NY předchozího dne. "
                 "DXY je syntetický (high/low jen odhad).")
    return "\n".join(radky) + "\n"


# ---------- složky ----------

def balik_rano(slozka: Path, data: dict, ted: datetime, config: dict, kal: dict | None) -> Path:
    """D1, 4H, 1H, 15m pro EURUSD, GBPUSD a DXY (plný balík pro ranní přípravu)."""
    for par, m1 in data.items():
        urovne = urovne_pro_graf(m1, ted, config)
        for tf, pocet in (("D1", 30), ("4H", 60), ("1H", 72), ("15m", None)):
            df = vyrez(m1, tf, ted, pocet, od_predchoziho_dne(ted) if tf == "15m" else None)
            nakresli(df, par, tf, slozka / "grafy" / f"{par}_{tf}.png", ted, config, urovne=urovne,
                     auto=par == "EURUSD")
            uloz_csv(df, par, slozka / "ohlc" / f"{par}_{tf}.csv")
    (slozka / "souhrn.md").write_text(souhrn(data["EURUSD"], ted, config, kal), encoding="utf-8")
    zapis_json(slozka / "htf.json", detektor.htf_json(data["EURUSD"], ted, config))
    return slozka


def balik_den(slozka: Path, data: dict, ted: datetime, config: dict) -> Path:
    """Celý den 05:00–17:00 pro denní review."""
    den = ted.astimezone(PRAHA).date()
    od, do = datetime.combine(den, time(5), PRAHA), datetime.combine(den, time(17), PRAHA)
    konec = min(ted, do)
    for par, m1 in data.items():
        urovne = urovne_pro_graf(m1[m1.index < konec], konec, config)
        for tf in ("15m", "5m"):
            df = vyrez(m1, tf, konec, od=od)
            nakresli(df, par, tf, slozka / "grafy" / f"{par}_{tf}.png", ted, config, urovne=urovne,
                     auto=par == "EURUSD")
            uloz_csv(df, par, slozka / "ohlc" / f"{par}_{tf}.csv")
    return slozka


def nazev_slozky_buzeni(koren_dne: Path, ted: datetime) -> Path:
    return koren_dne / f"{ted.astimezone(PRAHA):%H%M}-{secrets.token_hex(2)}"


def balik_buzeni(slozka: Path, data: dict, ted: datetime, config: dict, kal: dict | None, udalost: dict,
                 sledovane: list[dict] | None = None, stav: dict | None = None,
                 obchod: dict | None = None, zaznam: Path | None = None) -> Path:
    """`slozka` = těžká data (vystupy/), `zaznam` = trvalá složka v journal/ pro udalost.json a verdikty.

    Lehký balík: 4 obrázky (4H přehled, EURUSD 1H, 15m a 5m), CSV, auto.json, kalendar.json, udalost.json, souhrn.md."""
    eur = data["EURUSD"]
    urovne = urovne_pro_graf(eur, ted, config)
    od15 = od_predchoziho_dne(ted)
    prehled_4h(data, slozka / "grafy" / "prehled_4H.png", ted, config, sledovane, obchod)
    for tf, pocet, od in (("1H", 72, None), ("15m", None, od15), ("5m", 96, None)):
        nakresli(vyrez(eur, tf, ted, pocet, od), "EURUSD", tf, slozka / "grafy" / f"EURUSD_{tf}.png", ted, config,
                 urovne=urovne, sledovane=sledovane, obchod=obchod, auto=True)

    # CSV sahají dál než obrázky, aby šla ověřit Asia i odpoledne
    for par, m1 in data.items():
        tfs = [("15m", None, od15), ("5m", None, od15), ("1m", 150, None)]
        if par == "EURUSD":
            tfs = [("D1", 30, None), ("4H", 60, None), ("1H", 72, None)] + tfs
        else:
            tfs = [("4H", 60, None), ("1H", 72, None)] + tfs      # 4H přehled a 1H pro SMT / alignment
        for tf, pocet, od in tfs:
            uloz_csv(vyrez(m1, tf, ted, pocet, od), par, slozka / "ohlc" / f"{par}_{tf}.csv")

    udalosti = []
    if sledovane:
        den = ted.astimezone(PRAHA).date()
        zacatek = datetime.combine(den, time.fromisoformat(config["hlidani"][0]), PRAHA)
        udalosti = detektor.vyhodnot(eur, sledovane, ted, config, zacatek)
    zapis_json(slozka / "auto.json", detektor.auto_json(data, udalosti, ted, config))
    zapis_json(slozka / "htf.json", detektor.htf_json(data["EURUSD"], ted, config))
    zapis_json(slozka / "kalendar.json", kal or {"datum": None, "stazeno": None, "chyba": "kalendář chybí"})
    zaznam = zaznam or slozka
    data_cesta = slozka.relative_to(KOREN) if slozka.is_relative_to(KOREN) else slozka
    zapis_json(zaznam / "udalost.json", udalost | {"data": data_cesta.as_posix()})
    (slozka / "souhrn.md").write_text(souhrn(eur, ted, config, kal, stav, obchod), encoding="utf-8")
    return slozka


def zapis_json(cesta: Path, obsah) -> None:
    cesta.parent.mkdir(parents=True, exist_ok=True)
    cesta.write_text(json.dumps(obsah, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def udalost_kandidata(u: detektor.Udalost) -> dict:
    p = u.potvrzeni
    return {"typ": "kandidat", "uroven": u.uroven, "smer": u.smer,
            "sweep": {"cas": f"{u.sweep_cas.astimezone(PRAHA):%H:%M}", "cena": u.sweep_cena},
            "potvrzeni": {"typ": p.typ, "tf": p.tf, "cas": f"{p.cas.astimezone(PRAHA):%H:%M}",
                          "svicka": p.svicka, "cena": p.cena, "close": p.close}}


# ---------- ruční spuštění ----------

def main() -> None:
    parser = argparse.ArgumentParser(description="Grafy a data pro agenty")
    volba = parser.add_mutually_exclusive_group(required=True)
    volba.add_argument("--ted", action="store_true", help="ruční složka buzení pro aktuální okamžik")
    volba.add_argument("--rano", action="store_true", help="vystupy/rano/<datum>/")
    volba.add_argument("--den", action="store_true", help="vystupy/den/<datum>/")
    volba.add_argument("--cas", help="zkušební složka pro minulý okamžik RRRR-MM-DDTHH:MM (do vystupy/test/)")
    args = parser.parse_args()
    config = nacti_config()

    zdroj = vytvor_zdroj(config)
    try:
        for par in config["data"]["pary"]:
            zdroj.aktualizuj(par)
    finally:
        zdroj.odpoj()

    ted = datetime.fromisoformat(args.cas).replace(tzinfo=PRAHA) if args.cas else datetime.now(PRAHA)
    data = priprav_data(zdroj.sklad, ted, config)
    datum = ted.date().isoformat()
    den = KOREN / "journal" / datum
    # zkouška (--cas): bez historického kalendáře, úrovně automaticky, nic do journal/
    kal = None if args.cas else kalendar.obnov(config, ted)

    if args.rano:
        print(balik_rano(VYSTUPY / "rano" / datum, data, ted, config, kal))
        return
    if args.den:
        print(balik_den(VYSTUPY / "den" / datum, data, ted, config))
        return

    udalost = {"typ": "rucne"}
    soubor = den / "urovne.json"
    sledovane = json.loads(soubor.read_text(encoding="utf-8")) if not args.cas and soubor.exists() else None
    if args.cas:
        zacatek = datetime.combine(ted.date(), time.fromisoformat(config["hlidani"][0]), PRAHA)
        sledovane = detektor.vychozi_urovne(data["EURUSD"], ted.date(), zacatek, config)
        for u in detektor.vyhodnot(data["EURUSD"], sledovane, ted, config, zacatek):
            if u.potvrzeni and u.potvrzeni.cas == ted:
                udalost = udalost_kandidata(u)
    slozka = nazev_slozky_buzeni(VYSTUPY / ("test" if args.cas else "buzeni") / datum, ted)
    zaznam = slozka if args.cas else den / slozka.name
    balik_buzeni(slozka, data, ted, config, kal, udalost, sledovane, zaznam=zaznam)
    print(zaznam)


if __name__ == "__main__":
    main()
