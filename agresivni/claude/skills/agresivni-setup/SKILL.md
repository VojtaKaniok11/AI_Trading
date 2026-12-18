---
name: agresivni-setup
description: Buzení agresivní verze – Analytik posoudí kandidáta detektoru nebo kontrolní buzení, u návrhu Kritik zkontroluje tvrdé podmínky a vznikne signal.json pro budík.
---

# agresivni-setup

Zadání obsahuje `SLOZKA` (= `journal/<datum>/<HHMM>-<id>/`, je v ní `udalost.json`) a aktuální datum a čas.
`udalost.json` → `data` je složka `DATA` s grafy, CSV a `souhrn.md`. Agentům předej obě cesty a čas.

1. Spusť **analytik-agresivni** v Režimu 2 (Buzení).
2. Podle `SLOZKA/analytik.json` → `verdikt`:
   - `NIC` → zapiš `signal.json` = `{"stav": "NIC", "duvod": <kratke_proc>}` a skonči.
   - `CEKAT` → zapiš `signal.json` = `{"stav": "CEKAT", "dalsi_buzeni": <dalsi_buzeni z analytik.json>}` a skonči.
   - `NAVRH` → pokračuj.
3. Spusť **kritik-agresivni** se stejnými cestami. Kritik nepokládá dotazy, rozhodne rovnou.
4. Zapiš `signal.json`:
   - Kritik `ANO` → `{"stav": "ANO", "obchod": <celý analytik.json>, "text": <text signálu z kritik.json>}`
   - Kritik `NE` → `{"stav": "NE", "obchod": <celý analytik.json>, "text": <jedna věta z kritik.json>}`
5. Když cokoli selže (agent nevrátí soubor, neplatný JSON), zapiš `{"stav": "CHYBA", "chyba": "…"}`.
   Nikdy nezapisuj `ANO` bez rozhodnutí Kritika.
