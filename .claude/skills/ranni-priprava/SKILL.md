---
name: ranni-priprava
description: Ranní příprava dne (07:30, spouští budík). Analytik vyhodnotí aktuální kalendář, Asia seanci, mapu likvidity a Daily Bias a připraví plan.json + urovne.json pro budík.
---

# ranni-priprava

Předpoklad: budík už uložil `journal/<dnes>/kalendar.json` a `vystupy/rano/<dnes>/` (grafy D1, 4H, 1H, 15m pro EURUSD, GBPUSD, DXY + `ohlc/*.csv` + `souhrn.md`).

1. Ověř, že soubory existují a jsou z dneška, a že kalendář je **platný**: `datum` = dnes, `stazeno` není starší než 2 h, `chyba` = null (KONTRAKT, Platnost kalendáře).
   Když ne → `plan.json` s `"verdikt_dne": "NEOBCHODOVAT"`, `"duvod": "chybí data / kalendář neověřen: …"` a konec.
2. Spusť agenta **analytik** v Režimu 1 (Ranní příprava). Předej mu cesty: `journal/<dnes>/kalendar.json`, `vystupy/rano/<dnes>/`, `config/config.yaml`.
3. Zkontroluj, že vznikly `plan.md`, `plan.json`, `urovne.json` ve správném tvaru (KONTRAKT oddíl E – včetně `kalendar_stazeno`, `zpravy`, `zakazana_okna`, `max_riziko_pct` a `asia`, v `urovne.json` jen EURUSD).
   Chybí-li pole, vrať Analytikovi jednou k doplnění.
4. Do `plan.json` → `telegram` dej krátkou ranní zprávu (max 8 řádků): verdikt dne, bias + If–Then, zprávy a zakázaná okna (+ čas stažení kalendáře), Asia H/L a co vybrala, sledované úrovně, max riziko.
5. Přidej řádek do `journal/analyzy.csv` (`datum,cas,typ=rano,verdikt,slozka`).
