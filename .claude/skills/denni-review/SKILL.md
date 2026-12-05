---
name: denni-review
description: Denní review (17:15, spouští budík). Hlavní chat (Sonnet) sám zhodnotí den podle Režimu 4 Analytika – plán vs. realita, všechna buzení, detektor, výsledky obchodů – a pošle shrnutí na Telegram. Návrhy lekcí zapíše pro lidi.
---

# denni-review

Budík předem uložil `vystupy/den/<dnes>/` (grafy celého dne 05:00–17:00 pro EURUSD, GBPUSD, DXY + `ohlc/`), `journal/<dnes>/detektor.csv` a `vysledek.json` u každého ANO.

1. **Review děláš sám** (hlavní chat, Sonnet) přesně podle „Režim 4“ v `.claude/agents/analytik.md`. Agenta **analytik** nespouštěj (běžel by na Opusu).
   Výstup: `journal/<dnes>/review.md` + `review.json`.
2. Pokud den měl nějaké ANO nebo NE, spusť **kritik**: ať v review doplní 2–3 věty, jestli jeho rozhodnutí dnes obstála (proces, ne zisk).
3. Zhodnoť detektor: kolikrát budil, kolik buzení skončilo NIC, a jestli nějaký sweep bez buzení vedl k situaci, kde STRATEGY vstup dávala (= propásnutý setup).
   Zapiš do `review.json` → `detektor` a případný návrh úpravy configu do `knowledge/navrhy-lekci.md`.
4. `review.json` → `telegram`: shrnutí do 10 řádků – co dělal trh, bias ráno vs. realita, buzení (počet), signály (ANO/NE), výsledky, 1 hlavní poučení.
5. Přidej řádek do `journal/analyzy.csv` (`typ=review`).
