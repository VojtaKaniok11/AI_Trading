# budik/SPEC.md – specifikace budíku (Python, žádné AI)

Budík je jediný program, který běží pořád. **Nic nerozhoduje o obchodech.** Dělá jen mechanickou práci:
stahuje data, každou minutu kontroluje trh (detektor), kreslí grafy, počítá loty, budí tým (`claude -p`) a mluví s lidmi přes Telegram.
Všechna rozhodnutí o trhu dělá Analytik (a Kritik). Detektor rozhoduje JEN o tom, jestli Analytika vzbudit.
Když si nejsi jistý, jestli něco patří do budíku: pokud to vyžaduje úsudek, nepatří.

**Princip spotřeby:** kontrola trhu každou minutu je zdarma (Python). AI (předplatné) se spouští jen ve chvíli,
kdy detektor vidí kandidáta na setup – ne při každém dotyku úrovně.

## 1. Prostředí
- Python 3.11+, závislosti v `requirements.txt` (`pandas`, `mplfinance`, `matplotlib`, `pyyaml`, `python-dotenv`, `tzdata`, `requests`,
  `MetaTrader5` – jen Windows, jen pro zdroj `mt5`).
- Claude Code CLI (`claude`) přihlášený k předplatnému uživatele. **Žádný `ANTHROPIC_API_KEY` v prostředí** – jinak by se platilo přes API.
- Tajemství jen v `.env` (nikdy v gitu) – viz `.env.example`.
- Vše ostatní v `config/config.yaml`. Časové pásmo všude `Europe/Prague` (`zoneinfo`), uvnitř ukládat UTC.
- Běží na Windows (fáze 1: počítač doma) a později na serveru (cesty přes `pathlib`).

## 2. Moduly

| Soubor | Co dělá |
|---|---|
| `budik/__main__.py` | Hlavní smyčka (tik každou minutu), plánovač dne, stavový automat (oddíl 3). `python -m budik [--replay DATUM] [--bez-ai] [--bez-telegramu]` |
| `budik/data.py` | Zdroj dat podle `config.data.zdroj` za jedním rozhraním (`posledni_svicky`, `aktualni_cena`, `historie`). **`mt5`** (výchozí): balíček `MetaTrader5`, terminál MT5 běží a je přihlášený (demo). 1m svíčky přes `copy_rates_range` / `copy_rates_from_pos`, cena přes `symbol_info_tick` každých `interval_ceny_s`: bere se jen STŘED ticku (demo má umělý spread 2400); bid/ask = střed ∓ `obchod.spread_odhad_pip`/2. Názvy symbolů z `config.data.mt5_symboly`. **Časy z MT5 jsou v čase serveru brokera** → posun zjistit (`auto`: porovnat čas ticku s UTC, zaokrouhlit na hodiny) a vše převést na UTC. **`oanda`** (alternativa, jen účty mimo EU): v20 REST (`api-fxpractice.oanda.com`), mid svíčky, `/pricing`. Vše do SQLite `data/ceny.sqlite`. Agregace na 5m, 15m, 1H, 4H, D1 (D1 = den uzavřený v 17:00 NY; v Praze obvykle 23:00, při rozdílném letním čase 22:00). Doplnění děr po výpadku. |
| `budik/dxy.py` | Syntetický DXY: `50.14348112 × EURUSD^-0.576 × USDJPY^0.136 × GBPUSD^-0.119 × USDCAD^0.091 × USDSEK^0.042 × USDCHF^0.036` po 1m svíčkách: open z openů, close z closů; high = vzorec s EURUSD a GBPUSD low a USD-páry high (horní odhad), low obráceně, pak omezit, aby high ≥ max(open, close) a low ≤ min(open, close). Vyšší TF agregovat z 1m. V grafu napsat „DXY syntetický“. Když broker některý pár nemá → DXY vypnout, Telegram varování, SMT jen s GBPUSD. |
| `budik/kalendar.py` | Stáhne ForexFactory feed (`config.kalendar.url`), vybere `country` EUR/USD a `impact` High + Holiday (EUR Holiday jen v dny zavřeného TARGET, národní svátky vynechá), převede čas na Prague, označí FOMC (název obsahuje „FOMC“ / „Federal Funds Rate“), spočítá zakázaná okna `T−30 … T+10`. Zapíše `journal/<datum>/kalendar.json` (oddíl 3.6). Stahuje v 07:00 a před každým buzením znovu, pokud je starší než `obnova_min` (nikdy častěji než 1× za `obnova_min`). Selže-li 3× → `"chyba"` + Telegram varování. |
| `budik/detektor.py` | **Každou minutu** na uzavřených svíčkách: sweepy úrovní z `urovne.json`, MSS/IFVG tělem, swingy, FVG, SMT. Rozhoduje jen „budit / nebudit“ (oddíl 3.3). Zapisuje `auto.json` do složky buzení. |
| `budik/grafy.py` | Vykreslí PNG (1280×800, 4H přehled 1280×1500) + CSV + `souhrn.md` + `auto.json` + kopii `kalendar.json` do složky buzení (oddíl 4). `--ted` = ruční složka pro aktuální okamžik. |
| `budik/uklid.py` | Měsíční úklid `vystupy/` (oddíl 3.7). `--dry-run`. |
| `budik/loty.py` | CLI i funkce. `--entry --sl --riziko [--zustatek]`. Oddíl 5. |
| `budik/spoustec.py` | Spouští `claude -p` (oddíl 6). |
| `budik/telegram_bot.py` | Zprávy, tlačítka, příkazy (oddíl 7). |
| `budik/hlidani.py` | Vyžádaná buzení (CEKAT), otevřené a papírové obchody, SMT u cíle (oddíl 3.4–3.5). |
| `budik/stav.py` | Stav dne v `state/<datum>.json` (počet buzení, stav úrovní, obchody, výhry/ztráty, pauza) – přežije restart. |

## 3. Den (pracovní dny; časy z configu)

### 3.1 Plán
| Čas | Akce |
|---|---|
| 06:55 | Kontrola: zdroj dat odpovídá (MT5 terminál běží a je přihlášený), data bez děr, `claude --version` funguje. Chyba → Telegram. |
| 07:00 | `kalendar.py`. Telegram „☀️ Budík běží“ (+ případná varování). |
| 07:25 | `grafy.py` → `vystupy/rano/<datum>/` (D1, 4H, 1H, 15m pro EURUSD, GBPUSD, DXY; Asia seance vyznačená) + čerstvý `kalendar.json`. |
| 07:30 | `claude -p` → skill `ranni-priprava` → načti `plan.json`, `urovne.json` → Telegram ranní zpráva. Od teď detektor hlídá úrovně. |
| 07:30–17:30 | Každou minutu: detektor (3.3), vyžádaná buzení, otevřené obchody (3.4). Vstupy jen v oknech vstupu (3.2). |
| 17:10 | `grafy.py` → `vystupy/den/<datum>/` (celý den 05:00–17:00). |
| 17:15 | Je-li skutečný obchod otevřený → Telegram „PC se za chvíli vypne, hlídej obchod sám.“ |
| 17:15 | `claude -p` → skill `denni-review` (hlavní chat, Sonnet) → Telegram `review.json.telegram`. |
| po denním review (17:15) | Budík (`shrnuti.py`) složí `shrnuti/den-RRRR-MM-DD/shrnuti.html` (graf dne SVG, ranní plán, buzení + verdikty, mimo plán, detektor, review, návrhy lekcí) a pošle ho na Telegram jako dokument. V replayi `journal/replay/<běh>/den.html`. Ručně: `python -m budik.shrnuti --den RRRR-MM-DD [--replay <běh>] [--odeslat]`. Ráno čte Analytik včerejší `review.md/json` (`plan.json` → `vcera`). |
| pá po denním review (od 17:20) | `claude -p` → skill `review-tydne` → `journal/<pá>/tyden.json`. Budík (`shrnuti.py`) složí jediný `shrnuti/tyden-RRRR-WW/shrnuti.html` (samostatný, grafy jako SVG) a pošle ho na Telegram jako dokument, i když tým selže. `shrnuti/` je mimo `vystupy/`, úklid na ni nesahá. Ručně: `python -m budik.shrnuti [--tyden RRRR-Wnn] [--odeslat]`. Doběhnuté replaye s AI z daného týdne jsou v samostatné části REPLAY (za den poslední běh), do živých čísel se nepočítají. |
| 17:30 | PC se vypíná (v pátek až po doběhnutí obou review, nejpozději 18:00). Nedohrané papírové obchody budík dopočítá ráno (06:55) z historie 1m svíček. |
Víkend a svátky, kdy trh nejede: nic. 02:00–06:55: nic (jen dotažení dat ráno).

### 3.2 Okna
- **Okna vstupu** (kdy smí vzniknout signál): ze `STRATEGY 1.4` – London 08:00–11:00, NY 13:00–16:00; když USA už/ještě má letní čas a EU ne
  (zjistit přes `zoneinfo` America/New_York vs. Europe/Prague: rozdíl 5 h místo 6 h), NY 12:00–15:00. Hodnoty v configu, ne natvrdo.
- **Hlídání trhu** 07:30–17:30 (`config.hlidani`): detektor sleduje sweepy i před oknem, budí ale jen uvnitř okna vstupu.
- **Zakázaná okna** bere budík vždy z nejnovějšího `kalendar.json` (ne jen z ranního `plan.json`): v nich se kvůli vstupu nebudí.

### 3.3 Detektor a buzení (spouštěče)
**A. Kandidát (hlavní spouštěč, `rezim_buzeni: kandidat`)** – vše mechanicky, jen na UZAVŘENÝCH svíčkách:
1. **Sweep:** úroveň z `urovne.json` (jen EURUSD) je vybrána – sell-side: 1m low < cena; buy-side: 1m high > cena.
   Má-li úroveň v `urovne.json` pole `vybrano` (sweep už proběhl před ranní přípravou), bere se sweep jako hotový od toho času.
   Sweep je „živý“ `sweep_platnost_min` (výchozí 120 min). Zapíše se do journalu, **nebudí**. Sweep stačí knotem.
   Počítá se jen PRVNÍ sweep úrovně za den: vyprší-li bez potvrzení, nebo přijde-li potvrzení mimo okno, úroveň už ten den nebudí.
   „Noha do sweepu“ (IFVG) začíná u nejvyššího high (short: nejnižšího low) za poslední 2 h před extrémem sweepu.
   Čas kandidáta = uzavření potvrzující svíčky; v logu i na Telegramu se uvádí jako „svíčka 09:35–09:40“.
2. **Potvrzení:** během platnosti sweepu na některém TF z `tf_potvrzeni` (jen 5m; 1m CSV je jen kontext pro Analytika) nastane ve směru setupu
   (sell-side sweep → býčí, buy-side sweep → medvědí):
   - **MSS:** close svíčky za posledním swingem (STRATEGY 4.4, 3 svíčky) vzniklým před extrémem sweepu, nebo
   - **IFVG:** close svíčky za protichůdnou FVG (velikost ≥ `fvg_min_pip`) vzniklou v noze do sweepu.
   Průraz knotem se nepočítá (STRATEGY 5.4). Displacement přes úroveň bez návratu potvrzení nevytvoří → nebudí (5.3).
3. **Budí se, když:** potvrzení nastalo uvnitř okna vstupu, mimo zakázaná okna a žádný strážce (níže) nebrání.
   Každá úroveň dá max 1 kandidáta. Více úrovní do 2 minut = jedno buzení.
   Sweep mimo okno + potvrzení uvnitř okna = budí se (typicky sweep Asie v 07:40, MSS v 08:05).

**B. `dalsi_buzeni` z posledního `signal.json`** (stav CEKAT): `cas` / `cena` / `svicka` (uzavření svíčky TF nad/pod cenou). První splněná vyhrává, ostatní se ruší.
   Platnost: do konce aktuálního okna vstupu.

**C. Ruční**: příkaz `/analyzuj` v Telegramu. Analýza se spustí vždy (strážci ji neblokují), kromě případu, kdy už nějaká běží.
Mimo okno vstupu nebo po vyčerpání denního limitu z ní ale nesmí vzniknout signál (budík `ANO` neodešle, zapíše důvod); totéž při verdiktu dne NEOBCHODOVAT.

**D. Mimo plán (bez AI, nikdy nebudí):** detektor dál hlídá automatické úrovně (Asia H/L, PDH/PDL). Kandidát z úrovně, která není v `urovne.json`
(jiná cena nebo strana), se zapíše do `detektor.csv` jako `mimo plán: kandidát …`. Replay u kandidátů v okně vstupu a mimo zakázaná okna simuluje
mechanický obchod: vstup trhem po uzavření potvrzující svíčky, SL za extrémem sweepu + 1 pip, TP1 = 1R (pak BE), TP2 = 2R; verdikt dne a limity se neuplatňují.
Výsledky: `mimo_plan.json`, zvlášť v souhrnu dne, přehledu rozsahu a týdenním shrnutí (naživo jen počet). Tým výsledky nevidí.

`rezim_buzeni: uroven` = starý způsob (budit už při sweepu) – jen pro porovnání v replay, ne pro živý provoz.

- Před buzením vždy: `kalendar.py` (pokud je starší než `obnova_min`), `grafy.py` do `vystupy/buzeni/<datum>/<HHMM>-<id>/` a `udalost.json` (s cestou `data`) do `journal/<datum>/<HHMM>-<id>/` (to je `SLOZKA`)
  (`{"typ":"kandidat|cekat|rucne","uroven":…,"sweep":{"cas","cena"},"potvrzeni":{"typ":"MSS|IFVG","tf","cas","cena"}}`).
- Strážci (žádné buzení; neplatí pro `/analyzuj`, viz C): verdikt dne NEOBCHODOVAT, kalendář neplatný (3.6), denní limit obchodů (STRATEGY 6.7: 1 výhra / 2 ztráty, max 2 obchody),
  otevřený obchod, `/pauza`, limit buzení (`max_buzeni_den`), už běžící `claude -p` (nové buzení do fronty, max 1 ve frontě, starší zahodit).
- Každý vyhodnocený sweep a kandidát (i nebuzený) → řádek do `journal/<datum>/detektor.csv` (`cas,uroven,udalost,budil,duvod`). Slouží dennímu review k ladění.

### 3.4 Signál a obchod
- `signal.json` stav `ANO` → **před odesláním kontrola platnosti kalendáře** (neplatný = signál se neposílá, ani po `/analyzuj`) **a proti aktuální ceně**: entry už proběhl tak, že by limit nešel zadat, nebo platí `zrusit_pokud`,
  nebo je `vstup_cas.kdy` v minulosti / mimo okno vstupu → signál NEPOSLAT, zapsat `ZASTARALY` a krátce upozornit lidi.
  Je-li od vzniku kandidáta víc než `max_stari_signalu_min`, kontrolu udělat vždy a do zprávy přidat „ověřeno HH:MM“.
- Jinak Telegram text + tlačítka `✅ Vstoupil jsem` `❌ Nevstupuji`. Obchod ve stavu ČEKÁ.
- **Připomínka vstupu (②):** budík si při ANO zapamatuje `vstup_cas`. V čase `kdy` (po uzavření svíčky TF) zkontroluje podmínku na uzavřených datech a pošle
  `⏰ TEĎ …` (podmínka splněna) nebo `⛔ Podmínka nesplněna – NEVSTUPOVAT` (obchod se pak papírově sleduje jen, pokud by se limit vyplnil). U `ihned` se nic neposílá, pokyn je už v signálu.
- `✅` → bot: „Za jakou cenu? (pošli číslo, nebo ‚ok‘ = entry ze signálu)“ → stav OTEVŘENÝ, skutečný vstup uložen. Tlačítka v každé další zprávě obchodu: `🔒 Zavřel jsem`.
- `❌`, vypršení `plati_do`, splnění `zrusit_pokud` (např. cena dojde k TP1 bez vyplnění limitu) → obchod NEVSTOUPENO, ale **papírově se dohraje** (pokud by se limit vyplnil).
- `NE` → Telegram krátká věta (config `posilat_ne: true`). Návrh se také papírově dohraje (učení: zamítl Kritik správně?).
- Hlídání otevřeného (i papírového) obchodu – long na bid, short na ask; bid = cena svíčky − spread/2, ask = cena svíčky + spread/2 (`obchod.spread_odhad_pip`). Spread nevstupuje do SL ani lotů. Skutečný obchod se hlídá jen po dobu běhu PC. **Vše bez AI:**
  | Událost | Akce |
  |---|---|
  | TP1 | Telegram „TP1 ✅ – posuň SL na BE (STRATEGY 6.4)“. Papírově se SL posune na entry automaticky. |
  | GBPUSD / DXY dosáhl `smt_cile` (GBPUSD: high/low uzavřené 1m svíčky ≥ / ≤ cíl; DXY: jen close 1m svíčky, protože syntetické high/low je odhad) dřív než EURUSD TP | Telegram „⚠️ SMT u cíle: <pár> došel k <cíl> v HH:MM, EURUSD ještě ne → doporučení: posuň SL na BE / zajisti zisk (STRATEGY 6.6)“. Jen u skutečného obchodu; u papírového jen zápis. Max 1× na obchod a pár. |
  | Red Folder za `obchod.varovani_pred_zpravou_min` (40) | Telegram „⏰ Za 40 min <zpráva> – zavři pozici nejpozději 30 min před ní (STRATEGY 2.2)“. Zakázaná okna zůstávají T−30 … T+10. |
  | SL / BE / TP2 | Telegram výsledek v R a pipech + „Potvrď z MT5“ tlačítka `Sedí` / `Jinak` (pak bot chce výsledek v USD a nový zůstatek). |
- Výsledek → `SLOZKA/vysledek.json`: `{"typ":"SKUTECNY|PAPIROVY|ZAMITNUTY","vstup_skutecny_cas","vstup_cena","konec":"SL|BE|TP1+BE|TP2|RUCNE|NEVYPLNENO","R","pipy","mfe_pipy","mae_pipy","cas_konce","potvrzeno_clovekem"}`.
- Výhra/ztráta do `state/<datum>.json` (jen SKUTECNY) → strážci denních limitů.

### 3.5 Zpráva o chybách
Každá výjimka, prázdný/neplatný `signal.json`, timeout `claude -p`, výpadek dat > 3 min, MT5 terminál odpojený → Telegram „⚠️ …“ (max 1 stejná zpráva za 30 min).
Budík nikdy nepadne celý kvůli jedné chybě (try/except kolem každého kroku, log do `vystupy/logy/budik.log`, rotace).

### 3.6 Kalendář vždy aktuální
`kalendar.json`: `{"datum":"RRRR-MM-DD","stazeno":"RRRR-MM-DDTHH:MM Europe/Prague","zdroj":"…","udalosti":[{"cas","mena","impact","nazev","fomc"}],"zakazana_okna":[["14:00","14:40","USD CPI"]],"bank_holiday":["…"],"chyba":null}`.
- **Platný** jen když `datum` = dnes, `stazeno` není starší než `max_stari_min` a `chyba` = null. Neplatný = strážce (nebudí se kvůli vstupu) + Telegram varování.
- Kopie do dat každého buzení (`vystupy/buzeni/…/kalendar.json`) pro Kritika. Analytik při buzení zprávy nečte; platnost hlídá budík mechanicky (neplatný = žádné buzení, žádný signál).
- Feed má jen aktuální týden. V pondělí ráno ověřit, že obsahuje dnešní datum.

### 3.7 Soubory a úklid
- `journal/` – trvalé záznamy, **nikdy se nemaže**: plan.json, urovne.json, kalendar.json dne, detektor.csv, analyzy.csv, denní a týdenní review, rozhodnutí Analytika a Kritika, signály a výsledky.
- `vystupy/` – těžké a dočasné: `buzeni/`, `rano/`, `den/`, `replay/`, `test/`, `kalendar_feed/`, `logy/`, po dnech `RRRR-MM-DD/`.
- Úklid (`uklid.py`) spustí budík při prvním startu v měsíci (nebo ručně): v `buzeni/`, `rano/`, `den/` (celý balík), `logy/`, `kalendar_feed/` soubory starší 30 dní, v `replay/` a `test/` starší 7 dní (podle času poslední změny). Maže jen uvnitř `vystupy/`, odkazy neprochází. Na Telegram pošle, co a kolik MB uvolnil. `--dry-run` jen vypíše.

## 4. Grafy a data pro agenty (`grafy.py`)
**Ráno (`rano/`) – plný balík:**
| Soubor | Svíček | Pozn. |
|---|---|---|
| EURUSD_D1 | 30 | PDH/PDL |
| EURUSD_4H | 60 | |
| EURUSD_1H | 72 | |
| EURUSD_15m | od předchozího dne 13:00 | boxy seancí Asia / London / NY (barvy, popisky) |
| GBPUSD a DXY: D1, 4H, 1H, 15m | jako EURUSD | SMT |

**Buzení (`<HHMM>-<id>/`) – lehký balík (šetří předplatné):**
- 4 obrázky PNG:
  - `prehled_4H.png` – **4H přehled**: EURUSD, GBPUSD a DXY (syntetický) pod sebou, posledních 60 uzavřených svíček 4H zarovnaných na 17:00 New York, úrovně a ★ jako jinde; „auto“ FVG a swingy u EURUSD.
  - `EURUSD_1H.png` (posledních 72 uzavřených svíček, ★ úrovně a „auto“ FVG jako jinde).
  - `EURUSD_15m.png` (od předchozího dne 13:00), `EURUSD_5m.png` (posledních 96).
  - Obrázek 1m se nekreslí. GBPUSD a DXY jsou jen kontext pro SMT, signál se hledá jen na EURUSD.
- CSV všech TF a párů: `ohlc/<PAR>_<TF>.csv` (EURUSD D1/4H/1H/15m/5m/1m, GBPUSD a DXY 4H/1H/15m/5m/1m): `cas,open,high,low,close` (čas Prague, 5 desetinných míst; DXY 3). Jen uzavřené svíčky.
- `auto.json` z detektoru: swingy (4.4) a FVG ≥ min (5.7) na 1m/5m/15m, sweep a potvrzení, které vedly k buzení, SMT (níže). Vše s časem a cenou.
- `kalendar.json` (čerstvá kopie, 3.6), `souhrn.md`; `udalost.json` jde do `SLOZKA` v journal/.

Do grafů: horizontály PDH/PDL, Asia H/L, London H/L, úrovně z `urovne.json` (s názvem), otevřený obchod (entry/SL/TP1/TP2).
Mechanické pomůcky (tence, s popiskem „auto“): FVG a swingy. Nadpis grafu: pár, TF, „Europe/Prague“, čas vytvoření.

**SMT (mechanicky, do `auto.json`):** budík spočítá stejné úrovně (Asia/London H/L, PDH/PDL) i pro GBPUSD a DXY. Při sweepu úrovně na EURUSD zjistí,
zda GBPUSD vybral svou stejnojmennou úroveň a DXY svou opačnou (Asia Low EURUSD ↔ Asia High DXY). `smt: true`, když jeden trh vybral a druhý ne (DXY se hodnotí podle close). Jen informace – SMT je nepovinná konfluence (STRATEGY 5.6).

**`souhrn.md`** – nahoře vždy:
1. `Kalendář: stažen HH:MM (platný / NEPLATNÝ) · zakázaná okna dnes: …`
2. `Do další zprávy / zakázaného okna: X min`
3. `Okno vstupu: … (zbývá X min) · seance: …`
4. `Asia (hh:mm–hh:mm z configu): High … (čas), Low … (čas) · vybráno: High ano/ne, Low ano/ne · Asia spotřebovala X % ADR20`
5. poslední bid/ask, PDH/PDL, London/NY H/L dne, % dnešního rozsahu z ADR20, stav dne (buzení, obchody, výhry/ztráty), otevřený obchod.

## 5. Loty (`loty.py`)
```
riziko_castka = zustatek × riziko_pct / 100
pip = 0.0001
hodnota_pipu_na_lot (v měně účtu): USD účet → 10.0 ; EUR účet → 10.0 / EURUSD_cena ; jiná měna → přes kurz ze zdroje dat
sl_pipy = |entry − sl| / pip
loty = floor( riziko_castka / (sl_pipy × hodnota_pipu_na_lot) / 0.01 ) × 0.01
```
- Zůstatek a měna z `config/ucet.json` (`{"mena":"USD","zustatek":10000.0,"kontrakt":100000,"min_lot":0.01,"krok":0.01,"aktualizovano":"…"}`).
- `riziko_pct > 1` → chyba (nikdy nepočítat). Loty < min_lot → výsledek 0 + hláška „SL moc daleko pro toto riziko“.
- Výstup JSON: `{"loty":0.43,"riziko_castka":50.0,"sl_pipy":11.5,"hodnota_pipu":10.0,"skutecne_riziko":49.45}`.
- Testy (pytest): USD i EUR účet, zaokrouhlení vždy dolů, riziko > 1 % odmítnuto.

## 6. Spouštění Claude (`spoustec.py`)
- Volání **bez lomítka** (funguje v `-p` režimu vždy):
  `claude -p "Proveď skill .claude/skills/<nazev>/SKILL.md. SLOZKA=<cesta>" --output-format json --model <config.claude.model_hlavni_chat>`
  v kořeni projektu, timeout `config.claude.timeout_min`.
- Modely: hlavní chat a denní review = `sonnet` (z configu). Agenti mají model ve svém souboru: **Analytik = opus, Kritik = sonnet.**
- Bez interaktivních dotazů: oprávnění řeší `.claude/settings.json` (allowlist). **Nepoužívat `--dangerously-skip-permissions`.**
- Po doběhnutí číst výhradně očekávaný JSON (`signal.json`, `plan.json`…). Chybí / nevalidní → CHYBA (oddíl 3.5). Výstup CLI uložit do `SLOZKA/claude-log.json`.
- Jedno spuštění najednou (zámek). `trvani_s` a spotřebu z `claude-log.json` zapsat do `journal/spotreba.csv` – kvůli hlídání předplatného.
- Volá se s `--setting-sources project --strict-mcp-config` (bez osobních pluginů, hooků a konektorů), bez auto-paměti.
- `--bez-ai`: místo `claude -p` jen zapsat „tady by se budilo“ + vytvořit složku s grafy (testy bez spotřeby předplatného).

## 7. Telegram (`telegram_bot.py`)
- Jeden chat (`TELEGRAM_CHAT_ID`), může to být skupina (oba kamarádi + bot). **Zprávy z jiných chatů ignorovat.**
- Příkazy: `/stav` (co budík dělá, dnešní plán, buzení, obchody, stav kalendáře), `/plan` (ranní zpráva znovu), `/zustatek <číslo>`, `/analyzuj`,
  `/pauza`, `/pokracuj`, `/zavreno <cena>` (ručně zavřený obchod), `/pomoc`.
- Tlačítka: inline keyboard s `callback_data` obsahující id signálu. Staré tlačítko (jiný stav) → „už neplatí“.
- Formát čísel: EURUSD 5 desetinných míst, loty 2.

## 8. Režimy a testy
- `--replay RRRR-MM-DD [další dny]`: přehraje den z historických 1m svíček (minutu po minutě). Kalendář z archivovaného týdenního feedu
  (`vystupy/kalendar_feed/`); když žádný den neobsahuje, bere se den bez zpráv a ve výstupu stojí „ZPRÁVY NEOVĚŘENY“.
  Bez pohledu do budoucnosti: tým běží v izolované kopii projektu v dočasné složce (bez cen a výsledků, čtení mimo ni zakázané).
  Záznamy `journal/replay/<datum>[-bez-ai][-N]/` (`souhrn.md`, buzení, `vysledek.json`), těžká data `vystupy/replay/`, spotřeba `journal/replay/spotreba.csv`.
  Simulace po verdiktu: ANO se zadá po doběhnutí analýzy; svíčka se SL i cílem = SL; celá pozice bez částečného výběru na TP1; 30 min před Red Folder se zavírá.
  Na konci dne denní review (Sonnet); návrhy lekcí se zapíšou do `knowledge/navrhy-lekci.md` (jedna sada na přehrávaný den, opakovaný běh ji přepíše). `--max-buzeni N` omezí spotřebu (na den).
  `--replay OD..DO` přehraje pracovní dny rozsahu a zapíše `journal/replay/prehled-*.md` se souhrnnou spotřebou. Před replayem se stáhne a archivuje týdenní feed; platnost kalendáře se posuzuje vůči přehrávanému dni a času.
  Bez AI jsou úrovně Asia H/L + PDH/PDL a vznikne `tabulka-bez-ai-*.md` se srovnáním režimu `uroven`.
- `--bez-ai`, `--bez-telegramu` kombinovatelné. Postup: nejdřív 5–10 dní `--replay --bez-ai` (kontrola detektoru a grafů,
  porovnání `rezim_buzeni: kandidat` vs `uroven`), pak 1–2 dny `--replay` s AI (stojí předplatné), pak živě.
- Unit testy: agregace TF, DXY, loty, posun času MT5 serveru, detektor (swing, FVG ≥ min, MSS tělem vs. knotem, IFVG, sweep vs. displacement),
  okna (včetně DST posunu), platnost kalendáře, stavový automat obchodu.

## 9. Běh 24/7 (autostart)
- **Fáze 1 – Windows (počítač doma):** Plánovač úloh – po přihlášení spustit MT5 terminál a pak `python -m budik`, restart při pádu.
  Vypnout uspávání v pracovní dny 06:45–17:30 (nebo úplně). Odložit restarty Windows Update mimo tyto hodiny.
- **Fáze 2 – server:** Windows VPS (MT5 běží nativně – nejjednodušší) nebo Linux + zdroj `oanda` (jen účet mimo EU). Claude Code přihlásit přes `claude setup-token` → `CLAUDE_CODE_OAUTH_TOKEN` v `.env`.
- Heartbeat: když budík v 07:00 neodešle „Budík běží“, něco je špatně – to si hlídají lidé.
- Aktualizace: `git pull` + restart.

## 10. Pořadí stavby (po každém kroku ukázat výsledek člověku)
1. `data.py` + `dxy.py` → test: posledních 100 1m svíček EURUSD + DXY, posun času serveru, porovnat s MT5 grafem očima.
2. `kalendar.py` → test: tento týden, EUR/USD High + Holiday, časy v Prague, pole `datum`/`stazeno`, test platnosti.
3. `detektor.py` + testy (pytest na připravených svíčkách: sweep + MSS tělem = kandidát; MSS knotem = nic; displacement = nic).
4. `grafy.py` → test: složka buzení pro „teď“ (4 PNG: 4H přehled, EURUSD 1H, 15m, 5m; CSV, `auto.json`, `souhrn.md`, kalendář), ukázat obrázky.
5. `loty.py` + testy.
6. `telegram_bot.py` → test: zpráva, tlačítko, odpověď, `/zustatek`.
7. `spoustec.py` → test: `ranni-priprava` na dnešních datech (spotřebuje předplatné – jednou).
8. `__main__.py` + `hlidani.py` + `stav.py` → `--replay --bez-ai` na 5 dnech (tabulka: kdy by detektor budil a proč).
9. `--replay` s AI na 1 dni → kontrola celého toku včetně Telegramu.
10. Autostart → živý provoz.
