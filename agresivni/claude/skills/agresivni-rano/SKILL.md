---
name: agresivni-rano
description: Ranní příprava agresivní verze (07:30). Analytik projde všechny trhy, vybere watchlist 2–4 trhů s biasem a připraví úrovně pro detektor budíku.
---

# agresivni-rano

Zadání obsahuje `SLOZKA` (= `journal/<datum>/`) a `DATA` (= `vystupy/<datum>/rano/`).

1. Spusť agenta **analytik-agresivni** v Režimu 1 (Ráno) a předej mu obě cesty a aktuální datum a čas ze zadání.
2. Zkontroluj, že v `SLOZKA` vznikly `plan.json` a `urovne.json` a jsou to platné JSONy ve tvaru z agenta
   (`plan.json` má `verdikt_dne` a `watchlist`; `urovne.json` je seznam objektů se `symbol`, `nazev`, `cena`, `strana`).
   Když ne, pošli Analytikovi jednou zpět, co chybí.
3. Hotovo. Nic dalšího nespouštěj.
