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

### Z replaye 2026-12-07 (ke schválení)
## 2026-12-07 (denní review, neschváleno)
- **Situace:** ranní medvědí bias padl v 10:00 (1H close 1.08520 nad 1.08444), detektor přesto 2× vzbudil na SELL (10:55, 13:00). **Návrh (detektor/config):** po splnění ranní invalidace nebudit ve směru zrušeného biasu.
- **Situace:** Asia High, 1.08444 a PDH 1.08601 byly proraženy s 1H těly za úrovní, detektor je vedl jako sweep. **Návrh (detektor):** sweep zrušit, když 1H zavře tělem za úrovní (5.3).
- **Situace:** buzení ve 13:00 hodnotilo 2.4 z rozsahu celého dne (95 % ADR20), London měl 55 %. **Návrh:** před NY počítat z London seance; upřesnit, zda i pohyb 11:00–13:00.
- **Situace:** ranní plán uvedl respektované býčí i medvědí 1H FVG (2.5), a přesto dal bias MEDVĚDÍ (jistota 50). **Návrh:** v takovém případě výslovně zdůvodnit, proč bias není NEUTRÁLNÍ.
<!-- konec replaye 2026-12-07 -->

### Z replaye 2026-12-08 (ke schválení)
## 2026-12-08
- **Situace:** neutrální ranní plán měl invalidaci nahoru až na 4H close nad 1.08940. V 08:00 vznikl býčí 1H MSS (close 1.08717 nad 1.08692), se kterým If–Then nepočítal; v 10:00 1H zavřela pod 1.08600.
  **Návrh:** v neutrální den uvést v If–Then, co znamená 1H MSS oběma směry (s cenou swingu).
- **Situace:** den zakázán kvůli „Italian Bank Holiday“, tedy svátku jednoho státu eurozóny.
  **Návrh (k rozhodnutí lidí):** upřesnit, zda STRATEGY 2.1 platí i pro národní svátky, nebo jen pro svátek celé eurozóny. Do rozhodnutí platí doslovný výklad (neobchodovat).
<!-- konec replaye 2026-12-08 -->

### Z replaye 2026-12-09 (ke schválení)
- 2026-12-09 | Situace: detektor zapsal kandidáta 15:15 PDH (MSS 5m, mimo plán, nebudil) s prázdným sloupcem `duvod`; 12:15 měl „mimo okno vstupu“. | Návrh: u každého nebudícího kandidáta vždy zapsat důvod do `detektor.csv`, aby šlo v review rozlišit záměr od chyby.
<!-- konec replaye 2026-12-09 -->

### Z replaye 2026-12-10 (ke schválení)
## 2026-12-10
- **Situace:** 1H close 08:00 = 1.08654 pod invalidací plánu 1.08748; detektor v 10:10 přesto vzbudil long kandidáty (Asia Low, NY Low „platí jen bez 1H close pod 1.08748“). **Návrh:** budík po splnění podmínky úrovně přestane hlídat a nebudí (týká se budíku, ne STRATEGY).
- **Situace:** po pádu biasu zůstaly v `urovne.json` jen long úrovně; po 14:30 CPI (sweep high 1.08787, pád k 1.07812, PDL 1.08138 vybrán 15:35) nebyl nikdo vzbuzen. **Návrh:** při padlé invalidaci přegenerovat úrovně pro opačný směr, nebo nechat detektor hlídat obě strany s důvodem nebuzení v logu.
- **Situace:** `udalost.json` slučuje čas sweepu (08:13) s cenou extrému (1.08452 z 09:40). **Návrh:** zapisovat čas/cenu sweepu úrovně zvlášť od extrému.
<!-- konec replaye 2026-12-10 -->

### Z replaye 2026-12-11 (ke schválení)
## 2026-12-11
- Situace: ranní NEUTRÁLNÍ bias, urovne.json prázdný. 08:00–09:00 1H close nad 1.07844 (invalidace), rally k 1.08499, detektor celý den nehlídal nic.
- Návrh: při pádu neutrálního biasu zvážit přegenerování urovne.json; rozhodnutí o vstupu (STRATEGY 3.5) nechat na lidech.
<!-- konec replaye 2026-12-11 -->

### Z replaye 2026-12-14 (ke schválení)
## 2026-12-14
- **Situace:** ranní NEUTRÁLNÍ bias padl v 09:00 (1H close 1.07668 pod 1.07709), trh pak vybral PDL 1.07601 (11:00) a low čtvrtka 1.07545 (12:45), low dne 1.07382. urovne.json byl celý den prázdný (stejně jako 11.12.).
- **Návrh:** po potvrzeném pádu neutrálního biasu (1H close mimo FVG/invalidaci) zvážit přegenerování urovne.json, aby detektor hlídal. Rozhodnutí o povolení vstupu je na lidech (STRATEGY 3.5).
<!-- konec replaye 2026-12-14 -->

### Z replaye 2026-12-15 (ke schválení)
## 2026-12-15
- **Situace:** CEKAT z 10:20 (`1020-c299`) měl podmínku zrušení (cena dojde k TP1 1.07311 bez návratu do zóny) jen v `analytik.md`, v `signal.json` jen `dalsi_buzeni` cena nad 1.07384. Cena nejdřív klesla k 1.07285, pak se vrátila → budík vzbudil v 10:53, setup už byl spotřebovaný a do konce okna zbývalo 7 min.
  **Návrh:** CEKAT musí obsahovat i podmínku zrušení (TP1 / invalidace dřív než návrat), aby budík nebudil zbytečně.
- **Situace:** Invalidace biasu z plánu (1H close nad 1.07460) nastala v 16:00 (15m close 15:45 1.07521), nikdo se to nedozvěděl.
  **Návrh:** budík hlásí na Telegram (bez AI) naplnění invalidace z `plan.json`.
<!-- konec replaye 2026-12-15 -->

### Z replaye 2026-12-16 (ke schválení)
- **2026-12-16** | Situace: jediný cíl PDL 1.07220 byl v 07:30 jen 15 pipů od ceny, vybrán 09:30 a trh klesl dalších 39 pipů; D1 data v balíku (od 4.11.) nižší likviditu neobsahují. Návrh: budík ráno dodá delší D1 / W1 historii a Analytik zapíše i druhý cíl za DOL, pokud existuje (vstupní podmínky 5.x se nemění).
- **2026-12-16** | Situace (provoz): shell v relaci zamítnut – ranní `budik.plan_kontrola` neproběhla, při review zamítnut i výpis souborů. Návrh: povolit `python budik/loty.py` a `python -m budik.plan_kontrola` a ověřit je před dalším dnem.
<!-- konec replaye 2026-12-16 -->

### Z replaye 2026-12-17 (ke schválení)
- **2026-12-17 (STRATEGY 3.4, 3.5)** – Situace: ráno NEUTRÁLNÍ, urovne.json prázdné; v 10:00 1H zavřela tělem nad 1.06935 (býčí větev If–Then) a cíl 1.07220 byl ve 14:15 dosažen. Návrh k rozhodnutí: smí splněná If–Then během dne zapnout hlídání úrovní ve směru větve (se všemi body oddílu 5)? Dnes by platný setup nevznikl.
<!-- konec replaye 2026-12-17 -->
