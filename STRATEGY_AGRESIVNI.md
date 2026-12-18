# STRATEGY_AGRESIVNI.md – verze A1 (agresivní intraday, více trhů)

Druhá, akčnější verze týmu. Konzervativní `STRATEGY.md` platí dál a s touto se nemíchá.
Cíl verze A1: **1–2 obchody denně** na tom trhu, kde se ten den děje nejvíc. „Dnes nic“ je výjimka a musí se zdůvodnit.
Agenti tuto strategii nemění, mění ji jen lidé (s historií změn dole).

## 1. Trhy a čas
- 1.1 Univerzum: forex `EURUSD`, `GBPUSD`, `USDJPY`, `AUDUSD`, zlato `XAUUSD`, index `NAS100`, krypto `BTCUSD`, `ETHUSD`
  (přesný seznam a názvy symbolů v `config/agresivni.yaml`; co broker nemá, se přeskočí).
- 1.2 **Watchlist:** každé ráno vybrat 2–4 trhy. Přednost má trh, který: (a) má čistou strukturu na 4H/1H,
  (b) je blízko významné úrovně (PDH/PDL, Asia H/L, týdenní H/L, kulaté číslo), (c) má dnes Red Folder zprávu své měny až
  odpoledne nebo vůbec, (d) včera nespotřeboval extrémní rozsah (> 150 % ADR20). Krypto je vhodné, když forex stojí.
- 1.3 Timeframy: kontext `4H/1H` → struktura `15m` → vstup `5m` (1m jen pro zpřesnění vstupu).
- 1.4 Okna vstupu (zimní čas SEČ): **London `08:00–12:00`**, **New York `13:30–17:30`**. Platí i pro krypto (likvidita).
  Mimo okna se nevstupuje.
- 1.5 Cíl 1–2 obchody denně, strop 3 signály ANO za den, nejvýš 2 otevřené obchody najednou a 1 na jeden trh.

## 2. Bias (rychlý, ne dogmatický)
- 2.1 Směr na 1H: vyšší high a low = býčí, nižší = medvědí, jinak OBOUSMĚRNĚ.
- 2.2 4H a D1 slouží k nalezení cílů a překážek (nejbližší swing, nevyplněná FVG, PDH/PDL), ne k zákazu obchodu.
- 2.3 Obchod **se směrem 1H** smí jakýkoli model (5). **Proti 1H** jen model A na úrovni z D1/4H (PDH/PDL, týdenní H/L, 4H swing).
- 2.4 OBOUSMĚRNĚ = obchodovat obě strany, ale jen modely A a B od hran rozsahu, nikdy ze středu.

## 3. Úrovně (likvidita)
- 3.1 PDH/PDL, Asia High/Low (01:00–07:00), London High/Low (pro NY), týdenní H/L, EQH/EQL (dva swingy ± pár bodů).
- 3.2 Kulatá čísla: forex `x.xx00` / `x.xx50`, USDJPY celé jeny, zlato po 10 USD, NAS100 po 100 bodech, BTC po 1000 USD, ETH po 50 USD.
- 3.3 Swing = 3-svíčková definice (prostřední svíčka má vyšší high / nižší low než sousední).

## 4. Zprávy
- 4.1 Platí jen Red Folder (High impact) a Bank Holiday pro měny daného trhu (`meny` v configu). Zlato, NAS100 a krypto se řídí USD.
- 4.2 Nevstupovat **15 min před** a **5 min po** zprávě. Otevřený obchod zavřít **10 min před** zprávou své měny.
- 4.3 Bank Holiday měny = ten trh dnes vyřadit z watchlistu (krypto ne).
- 4.4 FOMC / NFP / CPI den: dotčené trhy jen v Londýně, nebo po zprávě až od T+30 min.

## 5. Modely vstupu (stačí JEDEN)
- **5.A Sweep & Reclaim:** cena knotem vybere úroveň z oddílu 3 a 5m svíčka zavře TĚLEM zpět na původní stranu úrovně.
  Vstup: MARKET po uzavření potvrzující svíčky, nebo LIMIT na 50 % těla té svíčky. SL za extrém sweepu + rezerva (5.4).
  Průraz dál než 30 % ADR20 za úroveň bez návratu = displacement, ne sweep → model A neplatí (může platit model B).
- **5.B Break & Retest:** 15m svíčka zavře tělem za úrovní (aspoň 3 % ADR20), cena se vrátí k úrovni a na 5m/1m ji odmítne
  (knot, nebo svíčka zavře zpět ve směru průrazu). Vstup MARKET po odmítnutí nebo LIMIT na úrovni. SL za swing retestu + rezerva.
- **5.C Trend Pullback:** 1H trend (2.1), na 5m impulsní noha ve směru trendu a pak návrat do 5m FVG / k 0.5 impulsu.
  Vstup: LIMIT v FVG / na 0.5, nebo MARKET po 5m svíčce, která zavře zpět ve směru trendu. SL za low/high pullbacku + rezerva.
- 5.4 Rezerva SL: aspoň `2× spread_bod` trhu (forex ≥ 1 pip, zlato ≥ 0.5 USD, BTC ≥ 50 USD).
- 5.5 Vstup se nikdy nehoní: když cena v čase signálu ušla už víc než 50 % cesty k TP1, platí jen LIMIT zpět, nebo nic.

## 6. Stop, cíl, správa
- 6.1 TP1 = první protilehlá likvidita, nejméně **1R**. Po TP1 se SL posouvá na BE.
- 6.2 TP2 = další likvidita / swing / FVG, **R:R k TP2 nejméně 1:1.5**, ideálně 1:2–1:3. Nenatahovat TP přes jasnou překážku.
- 6.3 SL nesmí být menší než `3× spread_bod` ani větší než `35 % ADR20` trhu.
- 6.4 Platnost LIMIT příkazu nejvýš 60 min a nikdy za konec okna vstupu.
- 6.5 Obchody se dohrávají v rámci dne; co je otevřené ve 22:00, zavírá se tržně (`KONEC_DNE`).

## 7. Riziko a limity
- 7.1 Standard **0,5 %** účtu na obchod. **1 %** jen kvalita A (8.1) a jen jako první obchod dne. Nikdy víc než 1 %.
- 7.2 Po ztrátě jen 0,5 %. **2 ztráty = konec dne.** Denní ztráta nejvýš −2 %.
- 7.3 Loty počítá jen `python agresivni/loty.py` (hodnota bodu ze specifikace symbolu v MT5). Zaokrouhlení vždy dolů.

## 8. Kvalita setupu (Analytik ji uvádí, Kritik ji ověřuje)
- 8.1 **A:** model se směrem 1H, úroveň z D1/4H nebo Asia/London, čisté potvrzení tělem, TP2 ≥ 1:2, bez zprávy v dalších 60 min.
- 8.2 **B:** splněny tvrdé podmínky (9) a model platí, jedna konfluence chybí (např. proti 1H u modelu A, TP2 jen 1:1.5).
- 8.3 **C:** model platí jen napůl (např. retest bez jasného odmítnutí). Smí se poslat jen při **kontrolním buzení**, když dnes ještě
  žádný obchod nebyl, a jen s rizikem 0,5 %.

## 9. Tvrdé podmínky (Kritik řekne NE jen při porušení některé z nich)
- T1 Vstup v okně vstupu (1.4) a mimo zakázané okno zprávy (4.2), trh dnes není vyřazen Bank Holiday (4.3).
- T2 Denní limity nedosaženy (1.5, 7.2), na trhu není jiný otevřený obchod.
- T3 Platí aspoň jeden model z oddílu 5 a je doložen konkrétní svíčkou (čas, TF, cena) z CSV.
- T4 Čísla dávají smysl: BUY `SL < entry < TP1 < TP2`, SELL obráceně; TP1 ≥ 1R; R:R k TP2 ≥ 1.5 (6.1, 6.2).
- T5 Velikost SL v mezích 6.3.
- T6 Vstup se nehoní (5.5); LIMIT je na straně, kde ještě může vyplnit; `plati_do` podle 6.4.
- T7 Riziko podle 7.1–7.2 a loty z `loty.py`.
- T8 Směr proti 1H jen podle 2.3; kvalita C jen podle 8.3.
- T9 Data: jen uzavřené svíčky, žádná cena odhadnutá z obrázku.

## 10. Historie změn
- `A1` (2026-12-18) – první verze agresivní strategie: 8 trhů, watchlist, modely A/B/C, cíl 1–2 obchody denně, tvrdé podmínky T1–T9.
