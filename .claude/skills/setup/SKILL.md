---
name: setup
description: Posouzení trhu, když budík vzbudí tým (detektor viděl kandidáta = sweep úrovně + MSS/IFVG tělem, vyžádané buzení CEKAT, nebo ruční /analyzuj). Analytik → (Kritik) → signal.json pro budík. Argument je cesta ke složce buzení.
---

# setup <SLOZKA>

`SLOZKA` = `journal/<datum>/<HHMM>-<id>/`, budík do ní uložil `udalost.json`; v něm `data` = složka `DATA` s lehkým balíkem: `grafy/` (`prehled_4H.png` = EURUSD+GBPUSD+DXY, `EURUSD_1H.png`, `EURUSD_15m.png`, `EURUSD_5m.png`), `ohlc/`, `auto.json`, `kalendar.json`, `souhrn.md`.
Agentům předej obě cesty. Výstupy patří do `SLOZKA`.
(`udalost.json` říká, jaký sweep a jaké potvrzení detektor viděl, nebo že jde o CEKAT / ruční buzení).
Pokud běžíš ručně bez argumentu: spusť `python budik/grafy.py --ted`, který složku vytvoří a vypíše cestu.

1. Spusť **analytik** v Režimu 2 (Setup) se `SLOZKA`.
2. Podle `analytik.json` → `verdikt`:
   - `NIC` → `signal.json` `{"stav":"NIC"}` + konec.
   - `CEKAT` → `signal.json` `{"stav":"CEKAT","dalsi_buzeni":[…z analytik.json]}` + konec.
   - `NAVRH` → pokračuj.
3. Spusť **kritik** se `SLOZKA`.
4. Když `kritik.json` → `DOTAZ`: předej dotazy Analytikovi (Režim 2, doplňující dotaz → `analytik-odpoved.md`), pak spusť Kritika znovu
   s pokynem „poslední kolo, jen ANO/NE“. Dotaz smí být jen jeden.
5. Zapiš `signal.json` (KONTRAKT D):
   - `ANO` → `stav: ANO`, `obchod` z analytik.json, `telegram` = text signálu od Kritika.
   - `NE` → `stav: NE`, `telegram` = jedna věta od Kritika.
   Budík před odesláním sám ověří, že signál není zastaralý (SPEC 3.4).
6. Přidej řádek do `journal/analyzy.csv` (`datum,cas,typ=setup,udalost,verdikt_analytika,rozhodnuti_kritika,smer,entry,sl,tp1,tp2,loty,slozka`).
7. Když cokoli selže (agent nevrátí soubor, chybná JSON), zapiš `{"stav":"CHYBA","chyba":"…"}`. Nikdy neposílej signál bez ANO Kritika.
