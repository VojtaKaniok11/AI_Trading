# Návrhy lekcí (od Analytika a Kritika)

Sem píšou agenti. Lidé v pátek vyberou, co přejde do `knowledge/lekce.md`.
Formát: `- <datum> | <kdo> | <bod STRATEGY> | situace | návrh`

### Z replaye 2026-12-03 (ke schválení; sjednoceno ze dvou běhů)
- 2026-12-03 | review (Sonnet) | 5.3, 5.4; detektor | Asia High 1.08339 vybrána v 10:59, událost vypršela ve 12:59. V NY ji cena vybrala znovu (13:40–13:45, high 1.08363) a 5m svíčka 14:15 zavřela pod swing low 1.08222. Detektor sleduje jen první sweep úrovně za den, takže nebudil; vstup na 0.5 by tentokrát nejspíš nevznikl. | Zvážit, aby nový sweep v další seanci (po vypršení předchozí události) založil novou událost. Úprava `budik/detektor.py`, ne jen configu; limit buzení zůstává. Z jednoho dne zatím neměnit.
- 2026-12-03 | review (Sonnet) | 5.3, 8.1; config `sweep_platnost_min` | 5m close 1.08286 pod 1.08297 ve 13:10, 11 minut po vypršení 120min platnosti; MSS i odmítnutí byly sporné. | Config zatím neměnit, sbírat další případy a rozhodnout v týdenním review.
- 2026-12-03 | review (Sonnet) | 5.2 | Ranní If–Then označil 15m FVG 1.08222–1.08260 za premium, ale 0.5 Asia nohy bylo 1.08281. | Každou vstupní zónu v plánu ověřit číslem proti 0.5 relevantní nohy.
- 2026-12-03 | review (Sonnet) | 2.6 | DOL Asia Low 1.08121 byl vybrán v 09:20, dřív než se cena vrátila do premia; odpolední pokles už neměl jasný cíl. | Při buzení výslovně zkontrolovat, jestli ranní DOL ještě není vybraný; bez nového jasného cíle NIC.
<!-- konec replaye 2026-12-03 -->

### Z replaye 2026-12-04 (ke schválení)
## 2026-12-04 – detektor po zprávové svíčce
- Situace: NFP svíčka 14:30 vybrala 1.08343–1.08441 (high 1.08601 v 14:35). MSS/IFVG ležely u báze svíčky (FVG 1.08077–1.08470), sweep vypršel bez potvrzení, přestože 15m 15:15 zavřela pod swing low 1.08304 vzniklým po high.
- Návrh: zvážit, aby detektor po zprávové svíčce hledal MSS i za swingem vzniklým po extrému sweepu. Dnešek sám jasný propásnutý setup neukázal.
## 2026-12-04 – ranní If–Then
- Situace: DOL 1.08041 vybrán už v 07:55, cena do premia před zprávou nedošla. `if_then` v plan.json a ranní Telegram popisují invalidaci biasu různě.
- Návrh: doplnit scénář „DOL vybrán před vstupem“ a invalidaci psát na obou místech stejně.
## 2026-12-04 – data DXY (technické)
- Situace: `vystupy/den/2026-12-04/ohlc/DXY_5m.csv` a `DXY_15m.csv` končí svíčkou 10:00.
- Návrh: prověřit zdroj dat pro syntetický DXY.
<!-- konec replaye 2026-12-04 -->
