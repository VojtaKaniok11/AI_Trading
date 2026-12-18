"""Balíky dat pro agenty (grafy, CSV, souhrn.md / prehled.md). Vše jen ze svíček uzavřených k času `ted`."""
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from budik.config import PRAHA  # noqa: E402
from budik.data import agreguj  # noqa: E402

from . import detektor, nastaveni, simulace, zpravy  # noqa: E402

POCTY_CSV = {"1m": 240, "5m": 288, "15m": 192, "1H": 168, "4H": 120, "D1": 60}
POCTY_GRAF = {"5m": 120, "15m": 96, "1H": 96, "4H": 90, "D1": 60}


def do_casu(data: dict, ted: datetime) -> dict:
    t = pd.Timestamp(ted).tz_convert("UTC")
    return {s: df[df.index + pd.Timedelta(minutes=1) <= t] for s, df in data.items()}


def uloz_csv(df: pd.DataFrame, cesta: Path, mista: int) -> None:
    cesta.parent.mkdir(parents=True, exist_ok=True)
    x = df.copy()
    x.index = x.index.tz_convert(PRAHA).strftime("%Y-%m-%d %H:%M")
    x.round(mista).to_csv(cesta, index_label="cas")


def _kresli(ax, df: pd.DataFrame, nazev: str, mista: int, cary=(), znacky=()) -> None:
    n = len(df)
    if n == 0:
        ax.set_title(f"{nazev} – bez dat")
        return
    nahoru = df["close"] >= df["open"]
    barvy = ["#26a69a" if x else "#ef5350" for x in nahoru]
    ax.vlines(range(n), df["low"], df["high"], colors=barvy, linewidth=0.8, zorder=3)
    rozsah = float(df["high"].max() - df["low"].min()) or 10 ** -mista
    telo = (df["close"] - df["open"]).abs().clip(lower=rozsah * 0.002)
    ax.bar(range(n), telo, bottom=df[["open", "close"]].min(axis=1), color=barvy, width=0.7, zorder=3)
    dole, nahore = float(df["low"].min()) - rozsah * 0.08, float(df["high"].max()) + rozsah * 0.08
    for cena, popis, barva in cary:
        if cena is None or not (dole - rozsah * 0.5 <= cena <= nahore + rozsah * 0.5):
            continue
        dole, nahore = min(dole, cena - rozsah * 0.03), max(nahore, cena + rozsah * 0.03)
        ax.axhline(cena, color=barva, linestyle="--", linewidth=1, alpha=0.85, zorder=2)
        ax.text(n + 0.5, cena, f"{popis} {cena:.{mista}f}", fontsize=7, va="center", color=barva, clip_on=False)
    mistni = df.index.tz_convert(PRAHA)
    for cas, cena, popis, barva in znacky:
        if cas is None:
            continue
        i = int(mistni.searchsorted(pd.Timestamp(cas).tz_convert(PRAHA), side="right")) - 1
        if 0 <= i < n:
            ax.plot(i, cena, marker="o", color=barva, markersize=6, zorder=5)
            ax.annotate(popis, (i, cena), xytext=(4, 6), textcoords="offset points", fontsize=7, color=barva)
    krok = max(1, n // 10)
    ax.set_xticks(range(0, n, krok))
    ax.set_xticklabels([mistni[i].strftime("%d.%m %H:%M") for i in range(0, n, krok)], fontsize=7)
    ax.set_xlim(-1, n + 1)
    ax.set_ylim(dole, nahore)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FormatStrFormatter(f"%.{mista}f"))
    ax.tick_params(axis="y", labelsize=7)
    ax.grid(alpha=0.2)
    ax.set_title(f"{nazev} (posl. {mistni[-1]:%d.%m %H:%M} Praha)", fontsize=9, loc="left")


def graf(m1: pd.DataFrame, symbol: str, tfs: list[str], cesta: Path, ted: datetime, config: dict,
         cary=(), znacky=(), pocty: dict | None = None) -> Path:
    """Jeden obrázek s jedním nebo více timeframy pod sebou."""
    mista = config["trhy"][symbol]["mista"]
    pocty = POCTY_GRAF | (pocty or {})
    fig, osy = plt.subplots(len(tfs), 1, figsize=(11, 3.6 * len(tfs)), squeeze=False)
    for ax, tf in zip(osy[:, 0], tfs):
        df = agreguj(m1, tf, ted).tail(pocty.get(tf, 100))
        _kresli(ax, df, f"{symbol} {tf}", mista, cary, znacky)
    fig.tight_layout()
    cesta.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(cesta, dpi=90)
    plt.close(fig)
    return cesta


def cary_urovni(urovne: list[dict], symbol: str) -> list:
    return [(u["cena"], u["nazev"], "#c2185b") for u in urovne if u.get("symbol") == symbol]


# ---------- čísla ----------

def statistiky(m1: pd.DataFrame, symbol: str, ted: datetime, config: dict) -> dict:
    den = ted.astimezone(PRAHA).date()
    mista = config["trhy"][symbol]["mista"]
    adr = detektor.adr20(m1, ted)
    d1 = agreguj(m1, "D1", ted)
    dnes = m1[m1.index.tz_convert(PRAHA).date == den]
    cena = float(m1["close"].iloc[-1]) if not m1.empty else None
    bod = config["trhy"][symbol]["bod"]
    s = {"symbol": symbol, "cena": None if cena is None else round(cena, mista),
         "adr20": None if adr is None else round(adr, mista), "adr20_bodu": None if adr is None else round(adr / bod, 1),
         "spread_bod": config["trhy"][symbol]["spread_bod"], "bod": bod,
         "struktura_1h": detektor.struktura_1h(m1, ted),
         "pdh": round(float(d1["high"].iloc[-1]), mista) if not d1.empty else None,
         "pdl": round(float(d1["low"].iloc[-1]), mista) if not d1.empty else None,
         "vcera_rozsah_adr": round(float(d1["high"].iloc[-1] - d1["low"].iloc[-1]) / adr * 100)
         if adr and not d1.empty else None,
         "dnes_high": round(float(dnes["high"].max()), mista) if not dnes.empty else None,
         "dnes_low": round(float(dnes["low"].min()), mista) if not dnes.empty else None}
    if adr and not dnes.empty:
        s["dnes_rozsah_adr"] = round(float(dnes["high"].max() - dnes["low"].min()) / adr * 100)
    od, do = (nastaveni.cas_dne(den, h) for h in config["seance"]["asia"])
    asia = m1[(m1.index >= od) & (m1.index < do)]
    if not asia.empty:
        s["asia_high"], s["asia_low"] = round(float(asia["high"].max()), mista), round(float(asia["low"].min()), mista)
    if adr:
        s["sl_min"] = round(3 * nastaveni.spread(config, symbol), mista)
        s["sl_max"] = round(0.35 * adr, mista)
    return s


def _radek_stat(s: dict) -> str:
    return (f"| {s['symbol']} | {s['cena']} | {s['adr20']} ({s['adr20_bodu']} b.) | {s.get('vcera_rozsah_adr', '–')} % | "
            f"{s.get('dnes_rozsah_adr', '–')} % | {s['pdh']} / {s['pdl']} | {s.get('asia_high', '–')} / {s.get('asia_low', '–')} | "
            f"{s['struktura_1h']} | {s['spread_bod']} b. | {s.get('sl_min', '–')} – {s.get('sl_max', '–')} |")


HLAVICKA = ["| Trh | Cena | ADR20 | Včera % ADR | Dnes % ADR | PDH / PDL | Asia H / L | 1H struktura (mech.) | Spread | SL min – max |",
            "|---|---|---|---|---|---|---|---|---|---|"]


def balik_rano(slozka: Path, data: dict, ted: datetime, config: dict, kal: dict) -> Path:
    data = do_casu(data, ted)
    radky = [f"# Ranní přehled trhů – {ted:%Y-%m-%d %H:%M} (Europe/Prague)", "",
             "Čísla počítá budík z uzavřených svíček. 1H struktura je mechanický odhad ze swingů, rozhoduješ ty.", "",
             *HLAVICKA]
    for symbol, m1 in data.items():
        if m1.empty:
            continue
        mista = config["trhy"][symbol]["mista"]
        for tf in ("D1", "4H", "1H"):
            uloz_csv(agreguj(m1, tf, ted).tail(POCTY_CSV[tf]), slozka / "ohlc" / f"{symbol}_{tf}.csv", mista)
        s = statistiky(m1, symbol, ted, config)
        radky.append(_radek_stat(s))
        graf(m1, symbol, ["4H", "1H"], slozka / "grafy" / f"{symbol}.png", ted, config,
             cary=[(s["pdh"], "PDH", "#000"), (s["pdl"], "PDL", "#000"),
                   (s.get("asia_high"), "Asia H", "#7e57c2"), (s.get("asia_low"), "Asia L", "#7e57c2")])
    radky += ["", "## Zprávy dnes (Red Folder + Bank Holiday)", f"Zdroj: {kal['zdroj']}"]
    radky += [f"- {u['cas']} {u['mena']} {u['nazev']}" for u in kal["udalosti"]] or ["- žádné Red Folder zprávy"]
    if kal["bank_holiday"]:
        radky.append(f"- Bank Holiday: {', '.join(kal['bank_holiday'])}")
    if not kal["overeno"]:
        radky.append(f"- ⚠️ {zpravy.NEOVERENO}: kalendář pro tento den není k dispozici, ber den jako bez zpráv a uveď to v plánu.")
    nastaveni.zapis_json(slozka / "kalendar.json", kal)
    (slozka / "prehled.md").write_text("\n".join(radky) + "\n", encoding="utf-8")
    return slozka


def stav_dne_text(obchody: list[dict], ted: datetime, config: dict) -> list[str]:
    zname = [o for o in obchody if simulace.stav_v_case(o, ted) != "NEZNAMY"]
    uzavrene = [o for o in zname if simulace.stav_v_case(o, ted) == "UZAVRENY"]
    vysledky = [simulace.vysledek(o, config) for o in uzavrene]
    ztraty = sum(1 for v in vysledky if (v["R"] or 0) < 0)
    radky = [f"- Signály ANO dnes: {len(zname)} (strop {config['limity']['max_obchodu_den']}), uzavřené: {len(uzavrene)}, "
             f"ztráty: {ztraty} (2 = konec dne), součet R uzavřených: {sum(v['R'] or 0 for v in vysledky):+.2f}"]
    for o in zname:
        stav = simulace.stav_v_case(o, ted)
        text = f"- {o['symbol']} {o['smer']} entry {o['entry']} SL {o['sl']} TP2 {o['tp2']} → {stav}"
        if stav == "UZAVRENY":
            text += f" ({simulace.vysledek(o, config)['konec']}, {simulace.vysledek(o, config)['R']} R)"
        radky.append(text)
    return radky


def souhrn(ted: datetime, data: dict, symboly: list[str], config: dict, kal: dict, urovne: list[dict],
           obchody: list[dict], udalost: dict) -> str:
    okno = nastaveni.okno_vstupu(ted, config)
    radky = [f"# Souhrn – {ted:%Y-%m-%d %H:%M} (Europe/Prague)", "",
             f"- Okno vstupu: {okno[0]} do {okno[2]:%H:%M} (zbývá {int((okno[2] - ted).total_seconds() // 60)} min)"
             if okno else "- Okno vstupu: MIMO okno – nevstupovat (T1)",
             f"- Proč buzení: {udalost.get('popis', udalost.get('typ'))}",
             f"- Kalendář: {kal['zdroj']}" + ("" if kal["overeno"] else f" – {zpravy.NEOVERENO}"), "",
             "## Stav dne", *stav_dne_text(obchody, ted, config), "", "## Trhy", *HLAVICKA]
    for s in symboly:
        if s in data and not data[s].empty:
            radky.append(_radek_stat(statistiky(data[s], s, ted, config)))
    radky += ["", "## Zprávy a úrovně podle trhu"]
    for s in symboly:
        if s not in data or data[s].empty:
            continue
        cena = float(data[s]["close"].iloc[-1])
        bod = config["trhy"][s]["bod"]
        zakaz = zpravy.zakazano(kal, ted, s, config)
        radky.append(f"### {s}")
        radky.append(f"- Další zpráva: {zpravy.dalsi_zprava(kal, ted, s, config)}" + (f" · TEĎ ZAKÁZÁNO: {zakaz}" if zakaz else ""))
        for u in (x for x in urovne if x.get("symbol") == s):
            radky.append(f"- úroveň {u['nazev']} {u['cena']} ({u['strana']}): {abs(cena - u['cena']) / bod:.1f} b. od ceny")
    radky += ["", "Poslední (neuzavřená) svíčka v datech není. Ceny ber z CSV."]
    return "\n".join(radky) + "\n"


def balik_buzeni(slozka_dat: Path, data: dict, ted: datetime, symboly_detail: list[str], symboly_vsechny: list[str],
                 config: dict, kal: dict, urovne: list[dict], obchody: list[dict], udalost: dict) -> None:
    data = do_casu(data, ted)
    for s in symboly_vsechny:
        if s not in data or data[s].empty:
            continue
        mista = config["trhy"][s]["mista"]
        tfs = ("1m", "5m", "15m", "1H", "4H", "D1") if s in symboly_detail else ("5m", "1H")
        for tf in tfs:
            uloz_csv(agreguj(data[s], tf, ted).tail(POCTY_CSV[tf]), slozka_dat / "ohlc" / f"{s}_{tf}.csv", mista)
    znacky = []
    if udalost.get("kandidat"):
        k = udalost["kandidat"]
        znacky.append((nastaveni.cas_dne(ted.date(), k["cas"]) - timedelta(minutes=1), k["close"],
                       f"detektor {k['model']}", "#1565c0"))
    for s in symboly_detail:
        if s not in data or data[s].empty:
            continue
        cary = cary_urovni(urovne, s)
        if len(symboly_detail) == 1:
            for tf in ("4H", "1H", "15m", "5m"):
                graf(data[s], s, [tf], slozka_dat / "grafy" / f"{s}_{tf}.png", ted, config, cary, znacky)
        else:
            graf(data[s], s, ["1H", "5m"], slozka_dat / "grafy" / f"{s}_1H_5m.png", ted, config, cary, znacky)
    nastaveni.zapis_json(slozka_dat / "kalendar.json", kal)
    (slozka_dat / "souhrn.md").write_text(
        souhrn(ted, data, symboly_vsechny, config, kal, urovne, obchody, udalost), encoding="utf-8")
