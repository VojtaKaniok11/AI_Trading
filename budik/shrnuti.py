"""Shrnutí: týdenní `shrnuti/tyden-RRRR-WW/shrnuti.html` (SPEC 3.8) a denní `shrnuti/den-RRRR-MM-DD/shrnuti.html`
(po denním review, jde na Telegram; `--den RRRR-MM-DD`).

`python -m budik.shrnuti [--tyden 2026-W49] [--odeslat]`

Replaye (`journal/replay/<den>`) jsou ve stejném souboru v samostatné části REPLAY; do živých čísel se nepočítají.
Po posledním replayi týdne stačí příkaz spustit znovu. Čísla se berou z journal/, slovní hodnocení z `journal/<den>/tyden.json` (skill `review-tydne`).
Složka `shrnuti/` je mimo `vystupy/`, takže na ni úklid nesahá. Žádné externí závislosti.
"""
import argparse
import csv
import json
import re
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

from . import loty
from .config import KOREN, PRAHA

DNY = ("Po", "Út", "St", "Čt", "Pá")
RIZIKO_PCT = 1.0          # standardní riziko na obchod (TEAM_RULES 7)
STYL = """
:root{color-scheme:light dark;--text:#1c2024;--slaby:#667;--pozadi:#fff;--cara:#d9dce1;--sloupec:#3b6fd4;
--plus:#1f8a5b;--minus:#c2463b}
@media(prefers-color-scheme:dark){:root{--text:#e6e8eb;--slaby:#9aa;--pozadi:#16181c;--cara:#333840;
--sloupec:#6d9bf1;--plus:#4cc38a;--minus:#ef7a6f}}
body{font:15px/1.45 system-ui,sans-serif;color:var(--text);background:var(--pozadi);max-width:860px;margin:0 auto;
padding:16px}
h1{font-size:21px;margin:0 0 4px}h2{font-size:16px;margin:24px 0 8px}.slaby{color:var(--slaby);font-size:13px}
.tab{overflow-x:auto}table{border-collapse:collapse;width:100%}
th,td{border-bottom:1px solid var(--cara);padding:5px 8px;text-align:left;vertical-align:top}
th{font-size:13px;color:var(--slaby)}svg{max-width:100%;height:auto}svg text{fill:var(--text);font-size:12px}
.karta{border:1px solid var(--cara);border-radius:8px;padding:10px 12px;margin:8px 0}
.replay{border:2px dashed var(--sloupec);border-radius:8px;padding:0 12px 8px;margin:28px 0}
.plus{color:var(--plus)}.minus{color:var(--minus)}
"""


def _json(cesta: Path) -> dict:
    try:
        obsah = json.loads(cesta.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return obsah if isinstance(obsah, dict) else {}


def dny_tydne(den: date) -> list[date]:
    pondeli = den - timedelta(days=den.weekday())
    return [pondeli + timedelta(days=i) for i in range(5)]


def nazev_tydne(den: date) -> str:
    rok, tyden, _ = den.isocalendar()
    return f"tyden-{rok}-W{tyden:02d}"


def _mimo_zive(koren: Path, d: date) -> int:
    try:
        return (koren / "journal" / d.isoformat() / "detektor.csv").read_text(encoding="utf-8").count("mimo plán:")
    except OSError:
        return 0


def _mimo_replay(slozka: Path) -> list[dict]:
    try:
        return json.loads((slozka / "mimo_plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def nacti_tyden(den: date, koren: Path = KOREN) -> dict:
    dny, buzeni, plany, hodnoceni, navrhy_dni = dny_tydne(den), [], {}, {}, []
    for d in dny:
        slozka = koren / "journal" / d.isoformat()
        plany[d] = _json(slozka / "plan.json")
        hodnoceni = _json(slozka / "tyden.json") or hodnoceni
        navrhy_dni += _seznam(_json(slozka / "review.json").get("navrhy_lekci"))
        buzeni += _buzeni(slozka, d)
    od, do = dny[0].isoformat(), (dny[0] + timedelta(days=6)).isoformat()
    return {"dny": dny, "buzeni": buzeni, "plany": plany, "hodnoceni": hodnoceni, "navrhy_dni": navrhy_dni,
            "spotreba": _spotreba(koren / "journal" / "spotreba.csv", od, do),
            "spotreba_replay": _spotreba(koren / "journal" / "replay" / "spotreba.csv", od, do),
            "replay": _replaye(dny, koren), "mimo_zive": sum(_mimo_zive(koren, d) for d in dny)}


def _buzeni(slozka: Path, den: date) -> list[dict]:
    vysledek = []
    for b in sorted(p.parent for p in slozka.glob("*/udalost.json")):
        signal = _json(b / "signal.json")
        vysledek.append({"den": den, "cas": f"{b.name[:2]}:{b.name[2:4]}", "udalost": _json(b / "udalost.json"),
                         "signal": signal, "stav": signal.get("stav") or "bez verdiktu",
                         "analytik": _json(b / "analytik.json"), "kritik": _json(b / "kritik.json"),
                         "vysledek": _json(b / "vysledek.json")})
    return vysledek


def _replaye(dny: list[date], koren: Path) -> list[dict]:
    """Za každý den poslední doběhnutý replay s AI (`<den>` nebo `<den>-N`; `-bez-ai` se nepočítá)."""
    behy = []
    for d in dny:
        hotove = {}
        for p in (koren / "journal" / "replay").glob(f"{d.isoformat()}*"):
            m = re.fullmatch(d.isoformat() + r"(?:-(\d+))?", p.name)
            if m and (p / "souhrn.md").exists():
                hotove[int(m[1] or 1)] = p
        if hotove:
            slozka = hotove[max(hotove)]
            behy.append({"den": d, "slozka": slozka.name, "plan": _json(slozka / "plan.json"),
                         "review": _json(slozka / "review.json"), "buzeni": _buzeni(slozka, d),
                         "mimo": _mimo_replay(slozka)})
    return behy


def _spotreba(cesta: Path, od: str, do: str) -> list[dict]:
    try:
        with open(cesta, encoding="utf-8", newline="") as f:
            return [r for r in csv.DictReader(f) if od <= r["datum"] <= do]
    except OSError:
        return []


def _seznam(x) -> list[str]:
    if not x:
        return []
    return [str(v) for v in x] if isinstance(x, list) else [str(x)]


def _skupina(b: dict) -> str | None:
    """Do kterého součtu R obchod patří; None = nepočítá se."""
    v = b["vysledek"]
    if v.get("R") is None:
        return None
    if v.get("typ") == "SKUTECNY":
        return "Skutečné vstupy"
    if v.get("podminka_splnena") is False or b["signal"].get("stav_budiku") == "ZASTARALY":
        return None
    return "Signály ANO (papírově)" if b["stav"] == "ANO" else "Zamítnuté Kritikem (papírově)"


def _r(x: float | None) -> str:
    if x is None:
        return "—"
    trida = "plus" if x > 0 else "minus" if x < 0 else ""
    return f'<span class="{trida}">{x:+.2f} R</span>'


def _tabulka(hlavicka: list[str], radky: list[list], prazdne: str = "nic") -> str:
    """Buňky jsou hotové HTML (texty musí projít `escape` už u volajícího)."""
    if not radky:
        return f'<p class="slaby">{escape(prazdne)}</p>'
    th = "".join(f"<th>{escape(h)}</th>" for h in hlavicka)
    tr = "".join("<tr>" + "".join(f"<td>{b}</td>" for b in r) + "</tr>" for r in radky)
    return f'<div class="tab"><table><tr>{th}</tr>{tr}</table></div>'


def _graf(popisky: list[str], hodnoty: list[float], format_: str, nazev: str) -> str:
    """Sloupcový graf jako inline SVG; záporné hodnoty jdou pod nulovou linku."""
    sirka, vyska, krok = 460, 90, 92
    rozsah = max(hodnoty + [0]) - min(hodnoty + [0]) or 1
    nula = 18 + vyska * max(hodnoty + [0]) / rozsah
    casti = [f'<line x1="0" x2="{sirka}" y1="{nula:.0f}" y2="{nula:.0f}" stroke="var(--cara)"/>']
    for i, (popisek, h) in enumerate(zip(popisky, hodnoty)):
        v, x = abs(h) / rozsah * vyska, i * krok + 22
        y = nula - v if h >= 0 else nula
        barva = "var(--minus)" if h < 0 else "var(--sloupec)"
        casti.append(f'<rect x="{x}" y="{y:.0f}" width="48" height="{v:.0f}" rx="3" fill="{barva}"/>'
                     f'<text x="{x + 24}" y="{(y - 4) if h >= 0 else (y + v + 13):.0f}" text-anchor="middle">'
                     f'{format_.format(h)}</text>'
                     f'<text x="{x + 24}" y="{vyska + 48}" text-anchor="middle">{popisek}</text>')
    return (f'<svg viewBox="0 0 {sirka} {vyska + 54}" width="{sirka}" role="img" aria-label="{escape(nazev)}">'
            + "".join(casti) + "</svg>")


def _navrh(b: dict) -> str:
    a, k, v = b["signal"].get("obchod") or b["analytik"], b["kritik"], b["vysledek"]
    a = b["analytik"] | a
    e = lambda x: escape(str(x if x is not None else "—"))
    proc = "; ".join(_seznam(a.get("co_se_stalo"))) or a.get("kratke_proc") or "bez zdůvodnění"
    konec = f"{e(v.get('konec'))} · {_r(v.get('R'))}" if v else "bez výsledku"
    if v and v.get("typ") == "SKUTECNY":
        konec += " · skutečný vstup"
    if v.get("podminka_splnena") is False:
        konec += " · podmínka vstupu nesplněna (nepočítá se)"
    if b["signal"].get("stav_budiku") == "ZASTARALY":
        konec += f" · ZASTARALÝ, neposlán: {e(b['signal'].get('duvod'))}"
    return (f'<div class="karta"><b>{DNY[b["den"].weekday()]} {b["cas"]} · {e(a.get("smer"))} · '
            f'Kritik {e(b["stav"])}</b><br>Entry {e(a.get("entry"))} · SL {e(a.get("sl"))} · TP1 {e(a.get("tp1"))}'
            f' · TP2 {e(a.get("tp2"))} · {e(a.get("loty"))} lotu<br>Breakeven: po zasažení TP1 posunout SL na entry {e(a.get("entry"))}<br>Proč: {e(proc)}<br>'
            f'Kritik: {e(k.get("duvod_pro_lidi"))}<br>Výsledek: {konec}</div>')


SKUPINY = ("Skutečné vstupy", "Signály ANO (papírově)", "Zamítnuté Kritikem (papírově)")
HLAVICKA_DNE = ["Den", "Plán", "Bias", "Buzení", "ANO", "NE", "CEKAT", "NIC", "Chyby"]


def _radek_dne(popisek_: str, plan: dict, buzeni: list[dict]) -> list:
    pocet = lambda stav: sum(b["stav"] == stav for b in buzeni)
    return [popisek_, escape(str(plan.get("verdikt_dne", "—"))), escape(str(plan.get("bias", "—"))), len(buzeni),
            *(pocet(s) for s in ("ANO", "NE", "CEKAT", "NIC")), pocet("CHYBA") + pocet("bez verdiktu")]


def _tabulka_r(buzeni: list[dict], skupiny: tuple[str, ...]) -> str:
    radky = []
    for s in skupiny:
        rka = [b["vysledek"]["R"] for b in buzeni if _skupina(b) == s]
        radky.append([s, len(rka), sum(r > 0 for r in rka), sum(r < 0 for r in rka),
                      _r(sum(rka)) if rka else "—"])
    return _tabulka(["Skupina", "Obchodů", "Zisk", "Ztráta", "Součet"], radky)


def _seznam_html(polozky: list[str], tag: str = "ul") -> str:
    if not polozky:
        return '<p class="slaby">nic zapsaného</p>'
    return f"<{tag}>" + "".join(f"<li>{escape(p)}</li>" for p in polozky) + f"</{tag}>"


def _tabulka_mimo(behy: list[dict]) -> str:
    soucet = lambda m: _r(sum(x.get("R") or 0 for x in m)) if m else "—"
    vse = [x for r in behy for x in r["mimo"]]
    radky = [[f"{DNY[r['den'].weekday()]} {r['den'].day}.{r['den'].month}.", len(r["mimo"]), soucet(r["mimo"])]
             for r in behy]
    return (_tabulka(["Den", "Kandidátů", "Součet"], radky + [["<b>Celkem</b>", len(vse), soucet(vse)]])
            + '<p class="slaby">Úrovně Asia H/L a PDH/PDL, které Analytik nevybral. Vstup po potvrzení, '
              'SL za sweepem + 1 pip, TP 1R/2R, bez verdiktu týmu.</p>')


def _cast_replay(behy: list[dict]) -> str:
    if not behy:
        return ""
    popis = lambda d: f"{DNY[d.weekday()]} {d.day}.{d.month}."
    buzeni = [b for r in behy for b in r["buzeni"]]
    navrhy = [_navrh(b) for b in buzeni if b["stav"] in ("ANO", "NE")]
    poznamky = [f"{popis(r['den'])} {r['review']['detektor']}" for r in behy if r["review"].get("detektor")]
    lekce = [f"{popis(r['den'])} {x}" for r in behy for x in _seznam(r["review"].get("navrhy_lekci"))]
    return f"""<div class="replay">
<h1>REPLAY – přehrané dny (neobchodováno)</h1>
<p class="slaby">Simulace z historie, do živých čísel výše se nepočítá. Za každý den poslední doběhnutý replay s AI.</p>
{_tabulka(HLAVICKA_DNE + ["Běh"], [_radek_dne(popis(r["den"]), r["plan"], r["buzeni"]) + [escape(r["slozka"])]
                                  for r in behy])}
<h2>REPLAY: výsledky v R</h2>
{_tabulka_r(buzeni, SKUPINY[1:])}
<h2>REPLAY: mimo plán (nebudilo, mechanická simulace)</h2>
{_tabulka_mimo(behy)}
<h2>REPLAY: kde by vstoupil a proč</h2>
{"".join(navrhy) or '<p class="slaby">V přehraných dnech žádný návrh obchodu.</p>'}
<h2>REPLAY: detektor a co zlepšit</h2>
{_seznam_html(poznamky)}
<h2>REPLAY: návrhy lekcí</h2>
{_seznam_html(lekce)}
<p class="slaby">Schvaluje se z knowledge/navrhy-lekci.md.</p>
</div>"""


def html(t: dict, vytvoreno: datetime) -> str:
    dny, buzeni = t["dny"], t["buzeni"]
    popisky = [f"{DNY[i]} {d.day}.{d.month}." for i, d in enumerate(dny)]
    po_dnech = [[b for b in buzeni if b["den"] == d] for d in dny]

    tab_dny = _tabulka(HLAVICKA_DNE, [_radek_dne(popisky[i], t["plany"][d], po_dnech[i]) for i, d in enumerate(dny)])
    r_po_dnech = [sum(b["vysledek"]["R"] for b in seznam
                      if _skupina(b) in SKUPINY[:2]) for seznam in po_dnech]

    navrhy = [_navrh(b) for b in buzeni if b["stav"] in ("ANO", "NE")]

    h = t["hodnoceni"]
    problemy = _seznam(h.get("co_se_nepovedlo"))
    problemy += [f"{r['datum']} {r['cas']} {r['skill']}: {r['chyba']}" for r in t["spotreba"] if r.get("chyba")]
    lekce = _seznam(h.get("navrhy_lekci")) or t["navrhy_dni"]

    spotreba = []
    for popis, radky in (("Provoz", t["spotreba"]), ("Replay", t["spotreba_replay"])):
        for skill in sorted({r["skill"] for r in radky}):
            s = [r for r in radky if r["skill"] == skill]
            spotreba.append([popis, escape(skill), len(s), f"{sum(float(r['trvani_s']) for r in s) / 60:.0f} min",
                             f"{sum(float(r['usd']) for r in s):.2f}"])
    usd_dny = [sum(float(r["usd"]) for r in t["spotreba"] + t["spotreba_replay"] if r["datum"] == d.isoformat())
               for d in dny]

    chybi = "" if h else '<p class="slaby">Týdenní hodnocení od týmu chybí, níže jsou jen data z journalu.</p>'
    kritik = f"<p><b>Kritik:</b> {escape(str(h['kritik']))}</p>" if h.get("kritik") else ""
    return f"""<!DOCTYPE html>
<html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>EURUSD – {nazev_tydne(dny[0])}</title><style>{STYL}</style></head><body>
<h1>EURUSD – týden {dny[0].isocalendar()[1]} ({dny[0].day}.{dny[0].month}.–{dny[-1].day}.{dny[-1].month}.{dny[-1].year})</h1>
<p class="slaby">Vytvořeno {vytvoreno:%d.%m.%Y %H:%M}</p>{chybi}
<h2>Probuzení a signály po dnech</h2>
{_graf(popisky, [len(s) for s in po_dnech], "{:.0f}", "Počet probuzení po dnech")}
{tab_dny}
<h2>Výsledky v R</h2>
{_tabulka_r(buzeni, SKUPINY)}
<p class="slaby">R po dnech (skutečné vstupy + signály ANO)</p>
{_graf(popisky, r_po_dnech, "{:+.2f}", "Výsledek v R po dnech")}
<p class="slaby">Kandidáti mimo plán (nebudilo, R se naživo nepočítá): {t["mimo_zive"]}</p>
<h2>Kde by vstoupil a proč</h2>
{"".join(navrhy) or '<p class="slaby">Tento týden žádný návrh obchodu.</p>'}
<h2>Co se nepovedlo</h2>
{_seznam_html(problemy)}{kritik}
<h2>Návrhy lekcí ke schválení</h2>
{_seznam_html(lekce, "ol")}
<p class="slaby">Schvalujete čísly (např. „schvaluji 1, 3“). Bez schválení se nic nezapisuje.</p>
{_cast_replay(t["replay"])}
<h2>Spotřeba limitu</h2>
{_graf(popisky, usd_dny, "{:.2f}", "Spotřeba po dnech v přepočtu na USD")}
{_tabulka(["Druh", "Skill", "Spuštění", "Čas", "USD"], spotreba, "Tento týden žádné spuštění.")}
<p class="slaby">USD je přepočet na ceník API (na předplatném se neplatí). Skutečný zbytek limitu ukáže /usage.</p>
</body></html>
"""


def vytvor(den: date, koren: Path = KOREN, ted: datetime | None = None) -> Path:
    cesta = koren / "shrnuti" / nazev_tydne(den) / "shrnuti.html"
    cesta.parent.mkdir(parents=True, exist_ok=True)
    cesta.write_text(html(nacti_tyden(den, koren), ted or datetime.now(PRAHA)), encoding="utf-8")
    return cesta


def popisek(den: date, koren: Path = KOREN) -> str:
    dny = dny_tydne(den)
    replay_ = " (vč. REPLAY)" if _replaye(dny, koren) else ""
    return f"📊 Týdenní shrnutí EURUSD {dny[0].day}.{dny[0].month}.–{dny[-1].day}.{dny[-1].month}.{replay_}"


# ---------- denní shrnutí (po 17:15, na Telegram) ----------

BARVY_STAVU = {"ANO": "var(--plus)", "NE": "var(--minus)", "CEKAT": "#d99a2b", "NIC": "var(--slaby)"}


def _min(hm: str) -> int:
    return int(hm[:2]) * 60 + int(hm[3:5])


def _graf_dne(m1, den: date, plan: dict, urovne: list, buzeni: list[dict], mimo: list[str]) -> str:
    """Cena EURUSD (5m close) 02:00–17:30 s úrovněmi, zakázanými okny, buzením a kandidáty mimo plán."""
    if m1 is None or m1.empty:
        return '<p class="slaby">Data cen nejsou k dispozici, graf chybí.</p>'
    c = m1["close"].tz_convert(PRAHA)
    c = c[(c.index.date == den) & (c.index.hour * 60 + c.index.minute >= 120)
          & (c.index.hour * 60 + c.index.minute < 1050)].resample("5min").last().dropna()
    if c.empty:
        return '<p class="slaby">Pro tento den nejsou ceny, graf chybí.</p>'
    ceny = [u["cena"] for u in urovne if c.min() - 0.0015 < u["cena"] < c.max() + 0.0015]
    lo, hi = min([c.min(), *ceny]), max([c.max(), *ceny])
    sirka, vyska, ml, mp = 860, 300, 56, 10
    x = lambda hm: ml + (_min(hm) - 120) / (1050 - 120) * (sirka - ml - mp)
    y = lambda p: 12 + (hi - p) / ((hi - lo) or 1e-4) * (vyska - 36)
    casti = []
    for od, do, *_ in plan.get("zakazana_okna") or []:
        casti.append(f'<rect x="{x(od):.0f}" y="12" width="{x(do) - x(od):.0f}" height="{vyska - 36}" fill="var(--minus)" opacity=".13"/>')
    for h in range(2, 18, 2):
        casti.append(f'<text x="{x(f"{h:02d}:00"):.0f}" y="{vyska - 8}" text-anchor="middle">{h:02d}:00</text>')
    for u in urovne:
        if lo <= u["cena"] <= hi:
            casti.append(f'<line x1="{ml}" x2="{sirka - mp}" y1="{y(u["cena"]):.0f}" y2="{y(u["cena"]):.0f}" stroke="var(--slaby)" stroke-dasharray="4 3"/>'
                         f'<text x="{ml + 4}" y="{y(u["cena"]) - 3:.0f}" style="font-size:10px">{escape(str(u.get("nazev", ""))[:22])} {u["cena"]:.5f}</text>')
    body = " ".join(f"{x(f'{t.hour:02d}:{t.minute:02d}'):.1f},{y(v):.1f}" for t, v in c.items())
    casti.append(f'<polyline points="{body}" fill="none" stroke="var(--sloupec)" stroke-width="1.5"/>')
    for p in (lo, hi):
        casti.append(f'<text x="{ml - 4}" y="{y(p) + 4:.0f}" text-anchor="end" style="font-size:10px">{p:.5f}</text>')
    for b in buzeni:
        casti.append(f'<line x1="{x(b["cas"]):.0f}" x2="{x(b["cas"]):.0f}" y1="12" y2="{vyska - 24}" stroke="{BARVY_STAVU.get(b["stav"], "var(--slaby)")}" stroke-width="2"/>'
                     f'<text x="{x(b["cas"]) + 3:.0f}" y="24" style="font-size:10px">{escape(b["stav"])} {b["cas"]}</text>')
    for hm in mimo:
        casti.append(f'<path d="M{x(hm):.0f} {vyska - 30} l-5 -9 h10z" fill="#d99a2b"/>')
    return (f'<svg viewBox="0 0 {sirka} {vyska}" width="{sirka}" role="img" aria-label="Cena EURUSD za den">' + "".join(casti)
            + '</svg><p class="slaby">Čas Praha. Červeně zakázaná okna, čárkovaně úrovně z plánu, svislá čára = buzení (barva podle verdiktu), '
              'trojúhelník = kandidát mimo plán.</p>')


def _detektor_radky(slozka: Path) -> list[dict]:
    try:
        with open(slozka / "detektor.csv", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def _loty_mimo(m: dict, ucet: dict) -> str:
    """Lot, který by vyšel při standardním riziku (TEAM_RULES 7). Jen pro zobrazení."""
    try:
        v = loty.spocitej(float(m["entry"]), float(m["sl"]), RIZIKO_PCT, ucet)
    except (KeyError, ValueError, TypeError):
        return "—"
    return f"{v['loty']:.2f}"


def _be_mimo(m: dict) -> str:
    stav = {True: " (aktivoval se)", False: " (neaktivoval se)"}.get(m.get("be_aktivni"), "")
    return f"po TP1 SL na {m.get('entry')}{stav}"


def html_dne(slozka: Path, den: date, vytvoreno: datetime, replay: bool = False, m1=None, spotreba: list[dict] | None = None,
             ucet: dict | None = None) -> str:
    plan, review = _json(slozka / "plan.json"), _json(slozka / "review.json")
    urovne = json.loads(((slozka / "urovne.json").read_text(encoding="utf-8")) or "[]") if (slozka / "urovne.json").exists() else []
    buzeni, detektor_ = _buzeni(slozka, den), _detektor_radky(slozka)
    mimo_rad = [r for r in detektor_ if "mimo plán" in (r.get("udalost") or "")]
    mimo_sim = _mimo_replay(slozka) if replay else []
    vcera = plan.get("vcera") or {}
    e = lambda x: escape(str(x if x not in (None, "") else "—"))
    hlavicka = (f"{DNY[den.weekday()] if den.weekday() < 5 else 'Víkend'} {den.day}.{den.month}.{den.year}"
                + (" – REPLAY (přehráno zpětně, neobchodováno)" if replay else ""))
    ranni = _tabulka(["", ""], [[f"<b>{k}</b>", e(plan.get(f))] for k, f in (
        ("Verdikt", "verdikt_dne"), ("Bias", "bias"), ("If–Then", "if_then"), ("Invalidace", "invalidace"),
        ("Cíl (DOL)", "dol"), ("Když je cíl vybraný dřív", "po_vybrani_cile"), ("1H MSS k biasu", "bias_mss_1h"))])
    ranni += _seznam_html([f"{p.get('bod')}: {p.get('proc')}" for p in plan.get("pravidla") or []])
    vcera_html = (f"<p><b>Včera ({e(vcera.get('den'))}):</b> {e(vcera.get('co_trh_udelal'))}<br>"
                  f"<b>Platí dnes:</b> {e(vcera.get('co_plati_dnes'))}</p>") if vcera else '<p class="slaby">Ranní plán nezmiňuje včerejšek.</p>'
    radky_buzeni = [[b["cas"], e((b["udalost"].get("uroven") or (b["udalost"].get("udalost") or {}).get("uroven"))), e(b["stav"]),
                     e(b["analytik"].get("kratke_proc") or "; ".join(_seznam(b["analytik"].get("co_se_stalo")))),
                     e(b["kritik"].get("duvod_pro_lidi")), _r(b["vysledek"].get("R"))] for b in buzeni]
    mimo_tab = (_tabulka(["Čas", "Úroveň", "Směr", "Entry", "SL", "TP1", "TP2", "Breakeven", "Lot", "Konec", "R"],
                         [[e(m["cas"]), e(m["uroven"]), e(m["smer"]), e(m["entry"]), e(m["sl"]), e(m.get("tp1")),
                           e(m.get("tp2")), e(_be_mimo(m)), e(_loty_mimo(m, ucet or {})), e(m.get("konec")), _r(m.get("R"))]
                          for m in mimo_sim])
                + f'<p class="slaby">Neobchodovalo se. TP1 = 1R, TP2 = 2R, lot při riziku {RIZIKO_PCT} % z config/ucet.json.</p>'
                ) if replay else _seznam_html([f"{r['cas'][-5:]} {r.get('uroven', '')}: {r.get('udalost', '')}" for r in mimo_rad])
    navrhy = "".join(_navrh(b) for b in buzeni if b["stav"] in ("ANO", "NE"))
    spotr = ""
    if spotreba:
        spotr = (f'<p class="slaby">Spotřeba dne: {len(spotreba)} spuštění, '
                 f'≈ {sum(float(r["usd"]) for r in spotreba):.2f} USD (přepočet na ceník API; skutečný limit ukáže /usage).</p>')
    return f"""<!DOCTYPE html>
<html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>EURUSD – {den.isoformat()}</title><style>{STYL}</style></head><body>
<h1>EURUSD – {e(hlavicka)}</h1>
<p class="slaby">Vytvořeno {vytvoreno:%d.%m.%Y %H:%M}. Zdroj: {escape(slozka.name if replay else 'journal')}.</p>
<h2>Den v obraze</h2>
{_graf_dne(m1, den, plan, urovne, buzeni, [r["cas"][-5:] for r in mimo_rad] or [m["cas"] for m in mimo_sim])}
<h2>Ranní plán</h2>
{vcera_html}
{ranni}
<h2>Buzení a verdikty ({len(buzeni)})</h2>
{_tabulka(["Čas", "Úroveň", "Verdikt", "Proč (Analytik)", "Kritik", "R"], radky_buzeni, "Detektor nikoho nevzbudil.")}
{navrhy}
<h2>Mimo plán (nebudilo)</h2>
{mimo_tab}
<h2>Detektor</h2>
{_tabulka(["Čas", "Úroveň", "Událost", "Budil", "Důvod"], [[e(r.get("cas")), e(r.get("uroven")), e(r.get("udalost")), e(r.get("budil")), e(r.get("duvod"))] for r in detektor_], "Detektor nic nezaznamenal.")}
<h2>Review dne</h2>
<pre style="white-space:pre-wrap;font:inherit">{e(review.get("telegram") or "Review chybí.")}</pre>
<p><b>Detektor:</b> {e(review.get("detektor"))}</p>
<h2>Návrhy lekcí ke schválení</h2>
{_seznam_html(_seznam(review.get("navrhy_lekci")), "ol")}
<p class="slaby">Schvalujete čísly. Bez schválení se nic nezapisuje a Analytik se z nich neučí (čte jen knowledge/lekce.md).</p>
{spotr}
</body></html>
"""


def vytvor_den(slozka: Path, den: date, vystup: Path | None = None, replay: bool = False, m1=None,
               koren: Path = KOREN, ted: datetime | None = None) -> Path:
    """`slozka` = journal/<den> (živě) nebo journal/replay/<běh>; výchozí výstup shrnuti/den-<den>/shrnuti.html."""
    cesta = vystup or koren / "shrnuti" / f"den-{den.isoformat()}" / "shrnuti.html"
    cesta.parent.mkdir(parents=True, exist_ok=True)
    spotreba = _spotreba(koren / "journal" / ("replay" if replay else "") / "spotreba.csv", den.isoformat(), den.isoformat())
    cesta.write_text(html_dne(slozka, den, ted or datetime.now(PRAHA), replay, m1, spotreba,
                              _json(koren / "config" / "ucet.json")), encoding="utf-8")
    return cesta


def popisek_dne(den: date, replay: bool = False) -> str:
    return f"📋 Denní shrnutí EURUSD {den.day}.{den.month}.{den.year}" + (" (REPLAY)" if replay else "")


def main() -> None:
    parser = argparse.ArgumentParser(description="Týdenní shrnutí z journalu")
    parser.add_argument("--tyden", help="RRRR-Wčíslo, výchozí je tento týden")
    parser.add_argument("--den", help="RRRR-MM-DD: denní shrnutí místo týdenního (ze živého journalu)")
    parser.add_argument("--replay", help="složka journal/replay/<běh> (jen s --den)")
    parser.add_argument("--odeslat", action="store_true", help="poslat soubor do Telegram skupiny")
    args = parser.parse_args()
    if args.den:
        d = date.fromisoformat(args.den)
        slozka = KOREN / "journal" / "replay" / args.replay if args.replay else KOREN / "journal" / d.isoformat()
        try:
            from .data import Sklad
            m1 = Sklad().nacti("EURUSD", datetime.combine(d, datetime.min.time(), PRAHA), datetime.combine(d, datetime.max.time(), PRAHA))
        except Exception as chyba:
            print(f"Ceny nejsou k dispozici ({chyba}), graf bude chybět.")
            m1 = None
        cesta = vytvor_den(slozka, d, replay=bool(args.replay), m1=m1)
        print(cesta)
        if args.odeslat:
            from . import telegram_bot
            telegram_bot.Bot(*telegram_bot.api_z_env()).posli_soubor(cesta, popisek_dne(d, bool(args.replay)))
            print("Odesláno.")
        return
    if args.tyden:
        rok, tyden = args.tyden.split("-W")
        den = date.fromisocalendar(int(rok), int(tyden), 1)
    else:
        den = datetime.now(PRAHA).date()
    cesta = vytvor(den)
    print(cesta)
    if args.odeslat:
        from . import telegram_bot
        telegram_bot.Bot(*telegram_bot.api_z_env()).posli_soubor(cesta, popisek(den))
        print("Odesláno.")


if __name__ == "__main__":
    main()
