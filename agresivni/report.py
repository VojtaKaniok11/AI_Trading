"""HTML report replaye agresivní verze (jeden soubor, grafy vložené jako obrázky)."""
import base64
from datetime import datetime, timedelta
from html import escape
from pathlib import Path

import pandas as pd

from budik.config import PRAHA

from . import balik, nastaveni

CSS = """
:root{--bg:#f6f7f9;--karta:#fff;--text:#1d2330;--sede:#6b7280;--cara:#e5e7eb;--zel:#0f8a5f;--cer:#c0392b;--mod:#2563eb;--ora:#d97706}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 -apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:1180px;margin:0 auto;padding:28px 20px 60px}h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:34px 0 12px}
h3{font-size:16px;margin:0 0 6px}.pod{color:var(--sede);margin:0 0 18px}.stitek{display:inline-block;padding:2px 9px;border-radius:99px;
font-size:12px;font-weight:600;background:#eef2ff;color:var(--mod);margin-left:6px;vertical-align:middle}
.dlazdice{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}
.dl{background:var(--karta);border:1px solid var(--cara);border-radius:12px;padding:14px 16px}.dl b{display:block;font-size:24px}
.dl span{color:var(--sede);font-size:13px}.dl b span{font-size:24px}.karta{background:var(--karta);border:1px solid var(--cara);border-radius:12px;padding:16px 18px;margin-bottom:14px}
table{width:100%;border-collapse:collapse;background:var(--karta);border:1px solid var(--cara);border-radius:12px;overflow:hidden;font-size:14px}
th,td{padding:7px 10px;border-bottom:1px solid var(--cara);text-align:left;vertical-align:top}th{background:#f3f4f6;font-weight:600}
tr:last-child td{border-bottom:none}.plus{color:var(--zel);font-weight:600}.minus{color:var(--cer);font-weight:600}.nula{color:var(--sede)}
.stav{font-weight:700;padding:1px 8px;border-radius:6px;font-size:13px}.ANO{background:#dcfce7;color:#166534}.NE{background:#fee2e2;color:#991b1b}
.NIC{background:#f3f4f6;color:#374151}.CEKAT{background:#fef3c7;color:#92400e}.CHYBA{background:#fde68a;color:#7c2d12}
.MECH{background:#e0e7ff;color:#3730a3}.hlava{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:baseline}
.mala{font-size:13px;color:var(--sede)}img{max-width:100%;border:1px solid var(--cara);border-radius:8px;margin-top:10px}
ul{margin:6px 0 0;padding-left:20px}.varovani{background:#fff7ed;border-color:#fed7aa}pre{white-space:pre-wrap;font:13px/1.45 ui-monospace,Consolas,monospace;
background:#f9fafb;border:1px solid var(--cara);border-radius:8px;padding:10px;margin:8px 0 0}
"""


def _e(x) -> str:
    return escape("" if x is None else str(x))


def _r(x) -> str:
    if x is None:
        return '<span class="nula">–</span>'
    trida = "plus" if x > 0 else "minus" if x < 0 else "nula"
    return f'<span class="{trida}">{x:+.2f} R</span>'


def _tabulka(hlavicka: list[str], radky: list[list], prazdne: str = "nic") -> str:
    if not radky:
        return f'<p class="mala">{_e(prazdne)}</p>'
    h = "".join(f"<th>{_e(x)}</th>" for x in hlavicka)
    telo = "".join("<tr>" + "".join(f"<td>{x}</td>" for x in r) + "</tr>" for r in radky)
    return f"<table><thead><tr>{h}</tr></thead><tbody>{telo}</tbody></table>"


def _obrazek(cesta: Path | None) -> str:
    if not cesta or not cesta.exists():
        return ""
    return f'<img alt="graf" src="data:image/png;base64,{base64.b64encode(cesta.read_bytes()).decode()}">'


def _cas(iso) -> str:
    return f"{datetime.fromisoformat(iso).astimezone(PRAHA):%H:%M}" if iso else "–"


def graf_obchodu(slozka: Path, nazev: str, data: dict, config: dict, symbol: str, od: datetime, do: datetime,
                 obchod: dict | None = None, znacka: tuple | None = None) -> Path | None:
    """5m graf kolem buzení / obchodu – v reportu smí být i to, co přišlo potom (pro kontrolu)."""
    if symbol not in data:
        return None
    m1 = data[symbol]
    usek = m1[(m1.index >= pd.Timestamp(od - timedelta(hours=3)).tz_convert("UTC"))
              & (m1.index < pd.Timestamp(do).tz_convert("UTC"))]
    if usek.empty:
        return None
    cary, znacky = [], []
    if obchod:
        cary = [(obchod["entry"], "Entry", "#2563eb"), (obchod["sl"], "SL", "#c0392b"),
                (obchod["tp1"], "TP1/BE", "#0f8a5f"), (obchod["tp2"], "TP2", "#0f8a5f")]
        if obchod.get("vstup_cas"):
            znacky.append((datetime.fromisoformat(obchod["vstup_cas"]), obchod["vstup_cena"], "vstup", "#2563eb"))
        if obchod.get("cas_konce") and obchod.get("vystup_cena") is not None:
            znacky.append((datetime.fromisoformat(obchod["cas_konce"]) - timedelta(minutes=1), obchod["vystup_cena"],
                           obchod["konec"], "#111827"))
    if znacka:
        znacky.append(znacka)
    n = int((do - od).total_seconds() // 300) + 36
    return balik.graf(usek, symbol, ["5m"], slozka / f"{nazev}.png", do, config, cary, znacky, {"5m": n})


def _karta_buzeni(b: dict, data: dict, config: dict, slozka: Path, den) -> str:
    u, a, k = b["udalost"], b.get("analytik") or {}, b.get("kritik") or {}
    signal = b.get("signal") or {}
    stav = signal.get("stav") or ("MECH" if b.get("mechanicky") else "—")
    sim = b.get("simulace") or b.get("mechanicky") or {}
    o, v = sim.get("obchod"), sim.get("vysledek")
    radky = [f'<div class="hlava"><h3>{_e(b["cas"])} · {_e(u.get("popis"))}</h3>'
             f'<span class="stav {stav if stav in ("ANO", "NE", "NIC", "CEKAT", "CHYBA", "MECH") else "NIC"}">'
             f'{"mechanicky" if stav == "MECH" else _e(stav)}</span></div>']
    if b.get("doruceno"):
        radky.append(f'<p class="mala">Analýza {b.get("trvani_s", 0) // 60} min {b.get("trvani_s", 0) % 60} s · '
                     f'signál by dorazil v {_e(b["doruceno"])} · ≈ {b.get("usd", 0)} USD</p>')
    if a:
        radky.append(f"<p><b>Analytik:</b> {_e(a.get('verdikt'))} {_e(a.get('symbol'))}"
                     + (f" · model {_e(a.get('model'))}, kvalita {_e(a.get('kvalita'))}" if a.get("model") else "")
                     + (f" · jistota {_e(a.get('jistota'))}" if a.get("jistota") is not None else "")
                     + f" – {_e(a.get('kratke_proc'))}</p>")
        if a.get("co_se_stalo"):
            radky.append("<ul>" + "".join(f"<li>{_e(x)}</li>" for x in a["co_se_stalo"]) + "</ul>")
        if a.get("ostatni_trhy"):
            radky.append(f'<p class="mala">Ostatní trhy: {_e(a["ostatni_trhy"])}</p>')
    if k:
        radky.append(f"<p><b>Kritik:</b> {_e(k.get('rozhodnuti'))}"
                     + (f" (porušeno {', '.join(map(str, k.get('porusene') or []))})" if k.get("porusene") else "")
                     + f" – {_e(k.get('duvod'))}</p>")
    if signal.get("stav") == "ANO" and signal.get("text"):
        radky.append(f"<pre>{_e(signal['text'])}</pre>")
    if b.get("zastaraly"):
        radky.append(f'<p class="minus">ZASTARALÝ – lidem by se neposlal: {_e(b["zastaraly"])}</p>')
    if sim.get("chyba"):
        radky.append(f'<p class="minus">{_e(sim["chyba"])}</p>')
    if signal.get("stav") == "CHYBA":
        radky.append(f'<p class="minus">Chyba: {_e(signal.get("chyba"))}</p>')
    obr = None
    cas = nastaveni.cas_dne(den, b["cas"])
    if o and v:
        radky.append(f"<p><b>{_e(o['symbol'])} {_e(o['smer'])} {_e(o['typ_prikazu'])}</b> entry {o['entry']} · SL {o['sl']} · "
                     f"TP1 {o['tp1']} · TP2 {o['tp2']} · loty {_e(o.get('loty'))}"
                     + (f" (budík {o['loty_budik']})" if o.get("loty_budik") not in (None, o.get("loty")) else "")
                     + f"<br>Výsledek ({_e(o['typ'].lower())}): <b>{_e(v['konec'])}</b> {_r(v['R'])}"
                     + (f" · {v['body']:+.1f} bodů" if v["body"] is not None else "")
                     + f" · vstup {_cas(v['vstup_cas'])} · konec {_cas(v['cas_konce'])} · MFE {v['mfe_r']} R / MAE {v['mae_r']} R</p>")
        konec = datetime.fromisoformat(o["cas_konce"]) if o.get("cas_konce") else cas + timedelta(hours=2)
        obr = graf_obchodu(slozka, b["slozka"], data, config, o["symbol"], cas, konec + timedelta(minutes=45), o,
                           (cas - timedelta(minutes=1), o["entry"], "buzení", "#d97706"))
    else:
        symbol = a.get("symbol") if a.get("symbol") in data else u.get("symbol")
        if symbol in data:
            m1 = data[symbol]
            pred = m1[m1.index < pd.Timestamp(cas).tz_convert("UTC")]
            if not pred.empty:
                obr = graf_obchodu(slozka, b["slozka"], data, config, symbol, cas, cas + timedelta(hours=2),
                                   znacka=(cas - timedelta(minutes=1), float(pred["close"].iloc[-1]), "buzení", "#d97706"))
    radky.append(_obrazek(obr))
    return f'<div class="karta">{"".join(radky)}</div>'


def html_dne(s: dict, data: dict, config: dict, slozka: Path) -> str:
    slozka.mkdir(parents=True, exist_ok=True)
    den = datetime.fromisoformat(s["den"]).date()
    ano = [o for o in s["obchody"]]
    vysl = [_vysledek(o, config) for o in ano]
    ne = sum(1 for b in s["buzeni"] if (b.get("signal") or {}).get("stav") == "NE")
    plan = s["plan"] or {}
    casti = [f"<h1>Agresivní verze A1 · replay {den:%d. %m. %Y}"
             f'<span class="stitek">{"bez AI" if s["bez_ai"] else "s AI"}</span></h1>',
             f'<p class="pod">Zpětné přehrání dne z dat MT5 – NEZADÁVAT. Vytvořeno {datetime.now(PRAHA):%d. %m. %Y %H:%M}.</p>',
             '<div class="dlazdice">'
             f'<div class="dl"><b>{len(ano)}</b><span>signálů ANO</span></div>'
             f'<div class="dl"><b>{_r(s["R_celkem"]) if ano else "–"}</b><span>součet R (ANO)</span></div>'
             f'<div class="dl"><b>{sum(1 for v in vysl if (v["R"] or 0) > 0)} / {sum(1 for v in vysl if (v["R"] or 0) < 0)}</b>'
             f'<span>výhry / ztráty</span></div>'
             f'<div class="dl"><b>{len(s["buzeni"])}</b><span>buzení (NE: {ne})</span></div>'
             f'<div class="dl"><b>{s["minut_ai"]} min</b><span>práce AI · ≈ {s["spotreba_usd"]} USD (API ceník)</span></div>'
             "</div>"]
    if s["varovani"] or s["chyby"] or not s["kalendar"]["overeno"]:
        polozky = [*s["chyby"], *s["varovani"]]
        if not s["kalendar"]["overeno"]:
            polozky.append("Kalendář pro tento den není v archivu – zprávy NEOVĚŘENY (den se bral jako bez zpráv).")
        casti.append('<h2>Upozornění</h2><div class="karta varovani"><ul>'
                     + "".join(f"<li>{_e(x)}</li>" for x in polozky) + "</ul></div>")

    casti.append("<h2>Ranní plán</h2>")
    casti.append(f'<div class="karta"><p><b>{_e(plan.get("verdikt_dne"))}</b> · max riziko '
                 f'{_e(plan.get("max_riziko_pct", config["limity"]["riziko_standard_pct"]))} %</p>'
                 f"<p>{_e(plan.get('shrnuti'))}</p></div>")
    casti.append(_tabulka(["Trh", "Bias", "Proč", "Modely", "Cíl", "Zprávy"], [
        [f"<b>{_e(w.get('symbol'))}</b>", _e(w.get("bias")), _e(w.get("proc")), _e(", ".join(w.get("modely") or [])),
         _e(w.get("cil")), _e(w.get("zpravy"))] for w in plan.get("watchlist", []) if isinstance(w, dict)], "bez watchlistu"))
    if plan.get("vyrazeno"):
        casti.append('<p class="mala">Vyřazeno: ' + "; ".join(f"{_e(x.get('symbol'))} – {_e(x.get('proc'))}"
                                                          for x in plan["vyrazeno"] if isinstance(x, dict)) + "</p>")
    casti.append("<h3 style='margin-top:14px'>Úrovně pro detektor</h3>")
    casti.append(_tabulka(["Trh", "Úroveň", "Cena", "Strana", "Modely"], [
        [_e(u["symbol"]), _e(u["nazev"]), _e(u["cena"]), _e(u["strana"]), _e(", ".join(u.get("modely") or ["A", "B"]))]
        for u in s["urovne"]], "žádné úrovně"))
    kal = s["kalendar"]
    casti.append('<p class="mala">Zprávy (Red Folder): ' + (", ".join(f"{u['cas']} {u['mena']} {_e(u['nazev'])}"
                                                                 for u in kal["udalosti"]) or "žádné")
                 + (f" · Bank Holiday: {', '.join(kal['bank_holiday'])}" if kal["bank_holiday"] else "")
                 + f" · zdroj: {_e(kal['zdroj'])}</p>")

    casti.append("<h2>Obchody (signály ANO, které by lidé dostali)</h2>")
    casti.append(_tabulka(["Signál", "Trh", "Směr", "Model / kvalita", "Entry · SL · TP1 · TP2", "Loty", "Vstup", "Konec", "Výsledek"], [
        [_cas(o["kdy"]), f"<b>{_e(o['symbol'])}</b>", _e(o["smer"]) + f" {_e(o['typ_prikazu'])}",
         f"{_e(o.get('model'))} / {_e(o.get('kvalita'))}", f"{o['entry']} · {o['sl']} · {o['tp1']} · {o['tp2']}",
         _e(o.get("loty") if o.get("loty") is not None else o.get("loty_budik")), _cas(v["vstup_cas"]),
         f"{_cas(v['cas_konce'])} {_e(v['konec'])}", _r(v["R"])] for o, v in zip(ano, vysl)],
        "Žádný signál ANO." + ("" if s["bez_ai"] else " Podívej se níž do buzení, proč.")))

    casti.append("<h2>Buzení</h2>")
    casti += [_karta_buzeni(b, data, config, slozka, den) for b in s["buzeni"]] or ['<p class="mala">Tým nebyl buzen.</p>']

    jine = [o for o in s["ostatni"]]
    if jine:
        casti.append("<h2>Ostatní papírově (do výsledku se nepočítá)</h2>")
        casti.append(_tabulka(["Čas", "Typ", "Trh", "Směr", "Entry · SL · TP2", "Konec", "R"], [
            [_cas(o["kdy"]), _e(o["typ"]), _e(o["symbol"]), _e(o["smer"]), f"{o['entry']} · {o['sl']} · {o['tp2']}",
             _e(_vysledek(o, config)["konec"]), _r(_vysledek(o, config)["R"])] for o in jine]))

    casti.append("<h2>Detektor a kontrolní buzení</h2>")
    casti.append(_tabulka(["Čas", "Trh", "Událost", "Budil", "Proč ne"], [
        [_e(d["cas"]), _e(d["symbol"]), _e(d["udalost"]), "✅" if d["budil"] else "–", _e(d["duvod"])]
        for d in s["detektor"]], "Detektor nic nenašel."))

    casti.append("<h2>Data a spotřeba</h2>")
    casti.append(_tabulka(["Trh", "Svíčky v přehrávaném dni (Praha)"],
                          [[_e(k), _e(v)] for k, v in s["pokryti"].items()]))
    if s["behy"]:
        casti.append("<div style='height:10px'></div>" + _tabulka(["Čas", "Skill", "Trvání", "≈ USD", "Chyba"], [
            [_e(b["cas"]), _e(b["skill"]), f"{b['trvani_s']} s", _e(b["usd"]), _e(b.get("chyba") or "")] for b in s["behy"]]))
    casti.append('<p class="mala">USD je jen přepočet na ceník API pro porovnání – na předplatném se neplatí. '
                 "Simulace: svíčka = střed ceny, spread je odhad z config/agresivni.yaml; SL i cíl v jedné svíčce = SL.</p>")
    return (f'<!DOCTYPE html><html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>Agresivní replay {den:%d.%m.%Y}</title><style>{CSS}</style></head><body><main>{''.join(casti)}</main></body></html>")


def _vysledek(o: dict, config: dict) -> dict:
    from .simulace import vysledek
    return vysledek(o, config)


def html_prehled(souhrny: list[dict], config: dict) -> str:
    radky, celkem = [], 0.0
    for s in souhrny:
        vysl = [_vysledek(o, config) for o in s["obchody"]]
        celkem += s["R_celkem"]
        radky.append([_e(s["den"]), _e(", ".join(s["watchlist"])), str(len(s["buzeni"])), str(len(s["obchody"])),
                      f"{sum(1 for v in vysl if (v['R'] or 0) > 0)} / {sum(1 for v in vysl if (v['R'] or 0) < 0)}",
                      _r(s["R_celkem"]), f"{s['minut_ai']} min", _e("; ".join(s["chyby"])),
                      f'<a href="{_e(s["nazev"])}/den.html">detail</a>'])
    return (f'<!DOCTYPE html><html lang="cs"><head><meta charset="utf-8"><title>Agresivní replay – přehled</title>'
            f"<style>{CSS}</style></head><body><main><h1>Agresivní verze A1 · přehled replayů</h1>"
            f'<p class="pod">{len(souhrny)} dní · součet {celkem:+.2f} R</p>'
            + _tabulka(["Den", "Watchlist", "Buzení", "ANO", "Výhry / ztráty", "R", "AI", "Chyby", ""], radky)
            + "</main></body></html>")
