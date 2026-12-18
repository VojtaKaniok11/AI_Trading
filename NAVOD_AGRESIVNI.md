# Agresivní verze – návod (replay do HTML)

Druhá, akčnější verze týmu vedle konzervativní. Nic z konzervativní verze nemění (vlastní config, strategie, agenti, záznamy).

| | Konzervativní | Agresivní (A1) |
|---|---|---|
| Strategie | `STRATEGY.md` | `STRATEGY_AGRESIVNI.md` |
| Trhy | EURUSD | EURUSD, GBPUSD, USDJPY, AUDUSD, XAUUSD, NAS100, BTCUSD, ETHUSD (co broker nemá, přeskočí) |
| Cíl | 0–2 obchody, „dnes nic“ je normál | 1–2 obchody denně, „dnes nic“ jen se zdůvodněním |
| Vstup | sweep + MSS/IFVG tělem, všech 15 bodů | model A sweep & reclaim · B break & retest · C trend pullback |
| Kritik | jeden nesplněný bod = NE | NE jen při porušení tvrdých podmínek T1–T9 |
| Buzení | jen detektor | detektor + **kontrolní buzení** 10:00, 14:30, 16:15, dokud nepadl obchod |
| Riziko | 1 % (0,5 % při zprávách) | 0,5 % (1 % jen kvalita A jako 1. obchod dne) |
| Konfigurace | `config/config.yaml` | `config/agresivni.yaml` |
| Výstup | `journal/replay/…` + Telegram | `journal/agresivni/<datum>/den.html` (Telegram zatím ne) |

## 1. Poprvé: které trhy broker má
Zapni MT5 (přihlášený demo účet) a v PowerShellu:
```
cd c:\trading-tym
.venv\Scripts\python -m agresivni --symboly
```
Vypíše, pod jakým názvem broker každý trh má (např. `XAUUSD.r`), a uloží specifikaci symbolů pro výpočet lotů
(`config/agresivni_symboly.json`). Když trh chybí, doplň jeho název do `kandidati` v `config/agresivni.yaml`.

## 2. Replay dne (po 17:30)
```
.venv\Scripts\python -m agresivni --replay 2026-12-17 --otevrit
```
- `--otevrit` = po doběhnutí otevře HTML v prohlížeči.
- Víc dní: `--replay 2026-12-15..2026-12-19` (s kryptem i víkendy; o víkendu jede jen krypto). Vznikne i `prehled-….html`.
- `--max-buzeni 4` = šetří předplatné (výchozí strop 8 buzení za den + ranní příprava).
- `--trhy XAUUSD,BTCUSD,EURUSD` = jen vybrané trhy.
- `--bez-ai` = jen detektor a mechanické papírové obchody (nic nestojí) – dobré na rychlou kontrolu dat a detektoru.

Den s AI trvá zhruba 5 minut (ranní příprava) + 3–6 minut za každé buzení.

## Co se během dne děje (simulovaně, bez pohledu do budoucnosti)
1. **07:30 ranní příprava** – Analytik (Opus) projde všechny trhy (4H + 1H graf, čísla, zprávy) a vybere **watchlist 2–4 trhů**
   s biasem a úrovněmi.
2. **07:30–17:30 detektor** (Python, zdarma) hlídá úrovně na watchlistu: **A** = knot za úroveň a 5m svíčka zavře zpět,
   **B** = 15m průraz, návrat k úrovni a 5m svíčka zpět ve směru průrazu. Kandidát v okně vstupu (08:00–12:00, 13:30–17:30)
   a mimo zprávy vzbudí tým.
3. **Kontrolní buzení** 10:00 / 14:30 / 16:15 – jen dokud dnes nepadl žádný obchod: Analytik musí projít celý watchlist
   a najít nejlepší setup (smí i kvalitu C s rizikem 0,5 %).
4. **Kritik** (Sonnet) kontroluje jen tvrdé podmínky T1–T9 (okno, zprávy, limity, R:R ≥ 1.5, velikost SL, nehonit vstup, loty).
5. Každé ANO se papírově dohraje na 1m svíčkách do 22:00 (TP1 → BE, zavření 10 min před zprávou své měny).

## Kde jsou výsledky
| Co | Kde |
|---|---|
| HTML report dne | `journal/agresivni/<datum>/den.html` |
| Vše strojově (plán, buzení, obchody) | `journal/agresivni/<datum>/souhrn.json` |
| Deník průběhu | `journal/agresivni/<datum>/prubeh.log` |
| Výstupy agentů | `journal/agresivni/<datum>/<HHMM>-<id>/` (analytik.json/md, kritik.json/md, signal.json, vysledek.json) |
| Spotřeba | `journal/agresivni/spotreba.csv` |

Opakovaný replay téhož dne nic nepřepíše (vznikne `-2`, `-3`).

## Poznámky
- Zprávy: kalendář ForexFactory má jen aktuální týden. Minulé týdny se berou z archivu `vystupy/kalendar_feed/`
  (plní ho i konzervativní budík). Den bez archivu je v reportu označený „ZPRÁVY NEOVĚŘENY“.
- Spread je odhad z `config/agresivni.yaml` (`spread_bod`). U krypta a zlata si ho po prvních dnech porovnej s MT5.
- Strategie je první verze A1 – upravuje se jen v `STRATEGY_AGRESIVNI.md` (s řádkem v historii změn).
