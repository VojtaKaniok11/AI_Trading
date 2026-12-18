"""`python -m agresivni --replay DEN|OD..DO [--bez-ai] [--max-buzeni N] [--trhy XAUUSD,BTCUSD] [--otevrit]`
`python -m agresivni --symboly`  vypíše, které trhy broker v MT5 má a pod jakým názvem.
"""
import argparse
import os
import sys
import webbrowser
from datetime import date, timedelta

from . import nastaveni, replay, trhy, zpravy


def dny_z_argumentu(hodnoty: list[str], vikendy: bool) -> list[date]:
    """`2026-12-17` nebo rozsah `2026-12-15..2026-12-19`. V rozsahu jen pracovní dny (s kryptem i víkendy)."""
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
        dny += [d for i in range(delka + 1) if (d := od + timedelta(days=i)).weekday() < 5 or vikendy]
    return dny


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m agresivni", description="Agresivní verze týmu – replay do HTML")
    p.add_argument("--replay", nargs="+", metavar="DEN|OD..DO", help="přehrát den / dny")
    p.add_argument("--bez-ai", action="store_true", help="jen detektor a mechanické obchody (nic nestojí)")
    p.add_argument("--max-buzeni", type=int, help="nejvýš tolik buzení za den (šetří předplatné)")
    p.add_argument("--trhy", help="jen tyto trhy, např. XAUUSD,BTCUSD,EURUSD")
    p.add_argument("--otevrit", action="store_true", help="po doběhnutí otevřít HTML v prohlížeči")
    p.add_argument("--symboly", action="store_true", help="vypsat, které trhy broker v MT5 má")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    config = nastaveni.nacti()
    if a.trhy:
        vyber = [t.strip().upper() for t in a.trhy.split(",") if t.strip()]
        nezname = [t for t in vyber if t not in config["trhy"]]
        if nezname:
            p.error(f"neznámé trhy {nezname}; v config/agresivni.yaml jsou {list(config['trhy'])}")
        config = config | {"trhy": {t: config["trhy"][t] for t in vyber}}
    if a.symboly:
        trhy.vypis_symboly(config)
        return
    if not a.replay:
        p.error("zadej --replay DEN (např. --replay 2026-12-17) nebo --symboly")

    krypto = any(t["typ"] == "krypto" for t in config["trhy"].values())
    dny = dny_z_argumentu(a.replay, vikendy=krypto)
    print(f"Agresivní replay: {', '.join(map(str, dny))} · trhy: {', '.join(config['trhy'])}"
          + (" · BEZ AI" if a.bez_ai else ""))
    if chyba := zpravy.stahni_aktualni():
        print(f"Kalendář se nepodařilo stáhnout ({chyba}) – dny mimo archiv budou „{zpravy.NEOVERENO}“.")
    print("Stahuji data z MT5…", flush=True)
    data, spec, varovani = trhy.nacti_data(config, dny)
    for v in varovani:
        print(f"  ⚠️ {v}")
    if not data:
        sys.exit("Žádná data – je MT5 zapnuté a přihlášené?")
    vysledky = replay.spust(dny, data, spec, config, a.bez_ai, a.max_buzeni, varovani)
    if vysledky:
        print("\nHTML report:")
        for cesta in vysledky:
            print(f"  {cesta}")
        if a.otevrit:
            cil = vysledky[-1]
            if os.name == "nt":
                os.startfile(cil)           # noqa: S606 – jen otevření vlastního HTML
            else:
                webbrowser.open(cil.as_uri())


if __name__ == "__main__":
    main()
