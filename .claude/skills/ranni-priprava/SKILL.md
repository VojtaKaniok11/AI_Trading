---
name: ranni-priprava
description: Ranní příprava dne (07:30, spouští budík). Analytik vyhodnotí aktuální kalendář, Asia seanci, mapu likvidity a Daily Bias a připraví plan.json + urovne.json pro budík.
---

# ranni-priprava

Předpoklad: budík už uložil `journal/<dnes>/kalendar.json` a `vystupy/rano/<dnes>/` (grafy D1, 4H, 1H, 15m pro EURUSD, GBPUSD, DXY + `ohlc/*.csv` + `souhrn.md`).

1. Ověř, že soubory existují a jsou z dneška, a že kalendář je **platný**: `datum` = dnes, `stazeno` není starší než 2 h, `chyba` = null (KONTRAKT, Platnost kalendáře).
   Když ne → `plan.json` s `"verdikt_dne": "NEOBCHODOVAT"`, `"duvod": "chybí data / kalendář neověřen: …"` a konec.
2. Spusť agenta **analytik** v Režimu 1 (Ranní příprava). Předej mu cesty: `journal/<dnes>/kalendar.json`, `vystupy/rano/<dnes>/` (včetně `htf.json`), `config/config.yaml`
   a **včerejší review**: `journal/<minulý obchodní den>/review.md` + `review.json` (v pondělí pátek; nejnovější složka před dneškem, která review má; žádná → řekni mu „bez review“).
3. Zkontroluj, že vznikly `plan.md`, `plan.json`, `urovne.json` ve správném tvaru (KONTRAKT oddíl E – včetně `kalendar_stazeno`, `zpravy`, `zakazana_okna`, `max_riziko_pct` a `asia`, v `urovne.json` jen EURUSD).
   Chybí-li pole, vrať Analytikovi jednou k doplnění.
   Spusť mechanickou kontrolu: `python -m budik.plan_kontrola journal/<dnes>/plan.json vystupy/rano/<dnes>/htf.json`. Vypíše-li problémy (chybí `invalidace`, `po_vybrani_cile`, `vcera`, `bias_mss_1h`,
   telegram bez invalidace doslova, stav FVG nesedí s `htf.json`), vrať je Analytikovi **jednou** k opravě. Po druhém neúspěchu zapiš problémy do `plan.json` → `varovani` a pokračuj.
4. Do `plan.json` → `telegram` dej krátkou ranní zprávu (max 9 řádků): řádek „Včera: …“ (z `vcera`), verdikt dne, invalidaci **doslova** z `plan.json` → `invalidace`, bias + If–Then, zprávy a zakázaná okna (+ čas stažení kalendáře), Asia H/L a co vybrala, sledované úrovně, max riziko.
5. Přidej řádek do `journal/analyzy.csv` (`datum,cas,typ=rano,verdikt,slozka`).
