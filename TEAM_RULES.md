# TEAM_RULES.md – verze 5.0 (jak tým funguje)

Strategie je `STRATEGY.md`. Tento soubor říká, JAK s ní tým pracuje. Při rozporu má přednost `STRATEGY.md`.

## 1. Filozofie
1. Konzistence, ne počet obchodů. „Dnes nic“ je plnohodnotný výsledek.
2. Výchozí odpověď Analytika i Kritika je NEVSTUPOVAT. Vstup se musí dokázat.
3. Obchod se hodnotí podle dodržení procesu, ne podle zisku.
4. Strategii mění jen lidé.
5. AI se nebudí zbytečně: trh každou minutu kontroluje budík (zdarma), Analytik se budí, jen když budík vidí kandidáta na setup.

## 2. Denní rytmus (pracovní dny, čas Europe/Prague)

| Čas | Kdo | Co |
|---|---|---|
| 02:00–06:55 | nikdo | Nic se neobchoduje ani nehlídá (spíme). |
| 07:00 | budík | Stáhne kalendář (ForexFactory feed), data, ověří, že vše běží → Telegram „Budík běží“. |
| 07:30 | Analytik | Ranní příprava: kalendář (2.1–2.3), Asia high/low, London/PDH/PDL, Daily Bias, verdikt dne, úrovně pro budík. Telegram: ranní plán. |
| 07:30–17:30 | budík | Každou minutu kontroluje trh (detektor). Analytika budí jen při kandidátovi (sweep úrovně + MSS/IFVG tělem) uvnitř okna vstupu `STRATEGY 1.4`. Otevřený obchod se hlídá jen po dobu běhu PC (do 17:30). |
| 17:15 | hlavní chat (Sonnet) | Denní review → Telegram shrnutí dne. |
| po denním review (17:15) | Budík, bez AI | Denní shrnutí `shrnuti/den-RRRR-MM-DD/shrnuti.html` (graf dne, plán, buzení, mimo plán, detektor, review, návrhy lekcí) poslané do Telegramu. Ráno Analytik čte včerejší review a zapíše `plan.json` → `vcera`. |
| pátek po denním review (od 17:20) | Analytik + Kritik | Týdenní review → `shrnuti/tyden-RRRR-WW/shrnuti.html` poslaný do Telegram skupiny, v něm návrhy lekcí. |

Časy jsou v `config/config.yaml`. Okna vstupu bere budík ze `STRATEGY 1.4` (včetně posunu NY při rozdílném přechodu na letní čas).

## 3. Tok jednoho setupu

1. **Budík (detektor)** každou minutu na uzavřených svíčkách:
   a) zaznamená sweep úrovně EURUSD z `urovne.json` (sám o sobě nebudí),
   b) když po sweepu svíčka 5m zavře TĚLEM za posledním swingem nebo protichůdnou FVG (MSS/IFVG) směrem zpět → **kandidát**,
   c) kandidát uvnitř okna vstupu, mimo zakázaná okna, s platným kalendářem → stáhne čerstvý kalendář, vykreslí grafy a vzbudí tým.
   Budí také podmínka, o kterou si Analytik řekl (`CEKAT`), nebo ruční `/analyzuj`.
2. **Analytik** posoudí trh. Při každém probuzení projde celý postup (HTF kontext → premium/discount a Draw on Liquidity → sweep a potvrzení vs. HTF → SMT → čas a okno → zóna, SL, cíl), nejen spouštěcí úroveň.
   **Timeframe alignment:** 4H ↔ 15m a 1H ↔ 5m. Setup na 5m musí souhlasit s 1H, na 15m se 4H; proti vyššímu TF jen s výslovným zdůvodněním, jinak `NIC`. Výsledek je jeden z:
   - `NIC` – nic pro nás (i když detektor něco viděl – mechanické značky smí odmítnout),
   - `CEKAT` – něco se rýsuje, ale ještě to není hotové → řekne budíku, kdy ho vzbudit znovu,
   - `NAVRH` – všechny body `STRATEGY 5` splněny → kompletní plán obchodu (entry, SL, TP1, TP2, BE, cíle GBPUSD/DXY, loty z `loty.py`, platnost, zneplatnění).
3. **Kritik** u `NAVRH` projde stejný checklist (část 3 šablony `analytik.md` v `KONTRAKT_ANALYTIKA.md`) a ověří důkazy v datech (CSV + `auto.json`).
   - Chybí-li důkaz u některého bodu, může **jednou** položit Analytikovi dotaz. Analytik odpoví důkazem, nebo přizná, že bod splněný není.
   - Pak **ANO** nebo **NE**. Stačí jeden nesplněný bod = NE.
4. **NE** → zapíše se, setup se zahodí, nic se neopakuje. Lidem jde jen krátká informace (volitelné v configu).
5. **ANO** → budík ověří proti aktuální ceně, že signál není zastaralý, a pošle zprávu na Telegram (oddíl 5) s tlačítky **✅ Vstoupil jsem** / **❌ Nevstupuji**.
6. Člověk zadá obchod do MT5 a klikne. Budík se zeptá na skutečnou vstupní cenu (prázdná odpověď = cena ze signálu).
7. Budík hlídá obchod (oddíl 6). Signál, na který nikdo nezareagoval, po čase `plati_do` vyprší.

Každý návrh s ANO se sleduje do výsledku **i když jste nevstoupili** (papírový obchod) – kvůli učení.

## 4. Limity (chrání trh i předplatné)
- Max 1–2 obchody denně (`STRATEGY 1.5`), 1 výhra = konec dne, 2 ztráty = konec dne (`STRATEGY 6.7`). Po dosažení limitu budík do konce dne nebudí.
- Max **10 buzení** Analytika za den (config) – pojistka. Po dosažení: Telegram „limit buzení – dnes už jen hlídání otevřeného obchodu“.
- V zakázaných oknech (`STRATEGY 2.2`, z nejnovějšího kalendáře) se Analytik pro vstup nebudí.
- Neplatný kalendář (starší než 2 h, není z dneška, chyba stažení) = nebudí se pro vstup, dokud ho budík neobnoví.
- Bank Holiday (`STRATEGY 2.1`) u EUR platí jen pro svátek celé eurozóny (TARGET zavřený: 1. 1., Velký pátek, Velikonoční pondělí, 1. 5., 25. a 26. 12.).
  Národní svátky (např. italský) budík do kalendáře nezapisuje. U USD platí každý Bank Holiday. (Rozhodnutí 8. 12. 2026.)
- Den s verdiktem NEOBCHODOVAT (Bank Holiday, neutrální bias…) → budík jen hlídá případný otevřený obchod a večer pošle review.
- Modely: Analytik = Opus (úsudek o trhu), Kritik = Sonnet (kontrola checklistu proti datům), hlavní chat a denní review = Sonnet.
  Při buzení se posílají jen 4 obrázky (4H přehled EURUSD + GBPUSD + DXY, EURUSD 1H, EURUSD 15m, EURUSD 5m), zbytek včetně 1m jako čísla v CSV.
  Analytik začíná vždy 4H přehledem. GBPUSD a DXY jsou jen kontext pro SMT, signál se hledá jen na EURUSD.

## 5. Zpráva se signálem (Telegram)

Každý signál musí říct **přesně KDY a ZA JAKÉ PODMÍNKY vstoupit** a **proč právě tento vstup** (každý setup je jiný). Dvě zprávy:

**① Signál (hned po ANO Kritika):**
```
🟢 EURUSD BUY – schváleno Kritikem (ANO)

Entry: 1.08420
Stoploss: 1.08305
Takeprofit: 1.08690
BE: 1.08540 (nebo dříve, když GBPUSD / DXY dojdou ke svému cíli dřív)

⏱ KDY VSTOUPIT: po UZAVŘENÍ 5m svíčky v 09:45 – a jen když zavře nad 1.08402.
   Pak zadej LIMIT BUY 1.08420 (vstupní zóna = 5m FVG 1.08415–1.08428, vstup na 50 %).
   Platí do 10:15. Zrušit, pokud cena dřív dojde k 1.08540, nebo zavře pod 1.08305.
Loty: 0.43 · Riziko 0.5 % = 50.00 USD (zůstatek 10 000 USD) · SL 11.5 pip · R:R k Takeprofitu 1:2.3
Co se stalo: sweep Asia Low 1.08350 v 09:12 (knot, zavřelo zpět nad), MSS tělem 5m nad 1.08402 v 09:35, bias býčí (PDL vybrán), Discount (pod 0.5 impulsu).
Konfluence: SMT s GBPUSD ano/ne · DXY ano/ne
Hlídám: GBPUSD cíl 1.27150, DXY cíl 104.120 – když dojdou dřív, dám vědět.
[✅ Vstoupil jsem] [❌ Nevstupuji]
```
První čtyři řádky (**Entry, Stoploss, Takeprofit, BE**) jsou vždy přesně v tomto tvaru, ceny na 5 desetinných míst.
Mapování na `analytik.json`: Entry = `entry`, Stoploss = `sl`, **Takeprofit = `tp2`** (hlavní cíl, ERL), **BE = `tp1`** (cena, od které se SL posouvá na entry; STRATEGY 6.4).
Pravidlo BE „dle korelace“ = STRATEGY 6.6: když GBPUSD nebo DXY dojde ke svému cíli dřív, přijde varování a SL se posune na BE dřív než na ceně `BE`.
Další povinné řádky: **KDY VSTOUPIT** (přesný čas a podmínka, ne „brzy“), typ příkazu a cena, zóna vstupu, platnost, zrušení, SL/TP1/TP2/BE, loty a riziko, „co se stalo“ (konkrétní ceny a časy), konfluence. Obsah řádků je u každého setupu jiný. Čísla v příkladu jsou jen ilustrace.

**② Připomínka přesně v čase vstupu (budík, bez AI):** v čase z `vstup_cas` (nebo když svíčka uzavře podle podmínky) přijde druhá zpráva:
`⏰ TEĎ (09:45): 5m svíčka zavřela nad 1.08402 ✅ podmínka splněna → zadej LIMIT BUY 1.08420 · Stoploss 1.08305 · Takeprofit 1.08690 · BE 1.08540 · 0.43 lotu.`
Když podmínka splněna není (svíčka zavřela jinak): `⛔ Podmínka nesplněna – NEVSTUPOVAT (setup zrušen).` U `MARKET` vstupu platí pokyn „teď“ rovnou v signálu ①.

## 6. Hlídání otevřeného obchodu (vše budík, bez AI)
Hlídá se jen po dobu běhu PC (do 17:30). Cena svíčky z MT5 je střed: bid = cena − spread/2, ask = cena + spread/2 (`config.obchod.spread_odhad_pip`). Long se hlídá na bid, short na ask.
Papírové obchody, které do vypnutí PC neskončí, budík dopočítá ráno z historie.

| Událost | Zpráva |
|---|---|
| TP1 zasažen | „TP1 ✅ – posuň SL na BE (`STRATEGY 6.4`)“ |
| GBPUSD nebo DXY došel ke svému cíli (DXY podle close 1m svíčky) dřív než EURUSD k TP | „⚠️ SMT u cíle – doporučení: posuň SL na BE / zajisti zisk (`STRATEGY 6.6`)“ – okamžitě, bez čekání na AI |
| Red Folder zpráva za 40 min | „⏰ Za 40 min <zpráva> – zavři pozici nejpozději 30 min před ní (`STRATEGY 2.2`)“ |
| 17:15 a obchod je otevřený | „PC se za chvíli vypne, hlídej obchod sám.“ |
| SL / TP2 / BE zasažen | výsledek + prosba o potvrzení skutečného výsledku z MT5 |

Ceny zdroje dat a brokera v MT5 se mohou o pár desetin pipu lišit (u zdroje `mt5` jde přímo o ceny brokera). Rozhoduje MT5 – proto budík výsledek nechá potvrdit.

## 7. Riziko a loty
- **Riziko na obchod** (rozhodnutí týmu 8. 12. 2026, nahrazuje `STRATEGY 7.1–7.2`, dokud ji lidé neupraví): standard **1 %**, nikdy víc.
  **0,5 %** jen když (a) je ten den Red Folder zpráva EUR/USD, nebo (b) dnes už byl ztrátový obchod („ztráty“ ≥ 1 ve „Stav dne“ v `souhrn.md`).
  Ranní plán dá `max_riziko_pct` = 0,5 v den s Red Folder, jinak 1,0. Po ztrátě platí 0,5 bez ohledu na plán.
- Loty počítá **jen** `budik/loty.py` ze zůstatku v `config/ucet.json`, entry a SL. Vždy zaokrouhleno dolů na 0,01.
- Zůstatek aktualizuje člověk příkazem `/zustatek <číslo>` v Telegramu (ideálně po každém uzavřeném obchodu).

## 8. Zapisování a učení
- Každé buzení = záznam `journal/<datum>/<HHMM>-<id>/` (udalost.json, analytik.md/json, kritik.md/json, signal.json, vysledek.json) + řádek v `journal/analyzy.csv`.
  Grafy, CSV, auto.json a kalendář téhož buzení jsou ve `vystupy/buzeni/<datum>/<HHMM>-<id>/`.
- `journal/` se nikdy nemaže. `vystupy/` se čistí 1× měsíčně (`budik/SPEC.md` 3.7).
- Zprávy hodnotí Analytik jen ráno (do plan.json); při buzení jen čas. Platnost kalendáře hlídá budík.
- Každý sweep a kandidát detektoru (i nebuzený) → `journal/<datum>/detektor.csv`. Kandidáti z Asia H/L a PDH/PDL, které nejsou v `urovne.json`, se zapisují jako „mimo plán“ a nebudí.
- Výsledek každého ANO (i papírového) → `vysledek.json` (budík) a krátké zhodnocení v denním review.
- Denní review: co se dělo, co Analytik viděl a kdy, co bylo správně / špatně v PROCESU, **kde detektor budil zbytečně a kde setup propásl**, návrhy lekcí do `knowledge/navrhy-lekci.md`.
- Lidé návrhy schvalují do `knowledge/lekce.md` (páteční review). Agenti `lekce.md` čtou před každou prací.
