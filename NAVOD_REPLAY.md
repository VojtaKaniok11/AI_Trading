# Večerní replay – návod

## Co spustit (po 17:30)
1. Zapni MetaTrader 5 (přihlášený). PC nesmí během běhu usnout a terminál nezavírej.
2. V Claude Code napiš `/usage` a poznamenej si stav limitu.
3. V PowerShellu:

```
cd c:\trading-tym
.venv\Scripts\python -m budik --replay 2026-12-07
```
(místo data dej dnešek)

Víc dní najednou (víkendy se přeskočí):
```
.venv\Scripts\python -m budik --replay 2026-12-07..2026-12-11 --max-buzeni 2
```

- `--max-buzeni N` = nejvýš N buzení **za den** (šetří limit). Bez něj platí limit jako naživo (`max_buzeni_den` v configu).
- Telegram jako naživo, každá zpráva označená „🔁 REPLAY … (zpětně, NEZADÁVAT)“: ranní plán (+ výsledek kontroly plánu),
  každý signál ANO i zamítnutí NE s časem kandidáta a časem, kdy by signál dorazil, chyby, review a nakonec `den.html`.
  `--bez-telegramu` = nic neposílá.
- `--bez-ai` = jen kdy by detektor budil, nestojí nic.

Co vznikne v `journal/replay/<den>/`: `prubeh.log` (deník: skutečný čas | simulovaný čas | krok), `telegram.log` (vše odeslané),
`plan_kontrola.txt`, `detektor.csv`, složky buzení (`analytik.json`, `kritik.json`, `signal.json`, `vysledek.json`), `claude-log.json`,
`souhrn.md` a `den.html`. V `prubeh.log` je i pokrytí dat (pár, který končí dřív než EURUSD, má ⚠️).

Den bez buzení trvá asi 4 minuty (ranní příprava + review), každé buzení přidá několik minut.

## Důležité
- Replay spusť **aspoň jednou v každém týdnu, který chceš přehrávat** (pondělí–sobota). ForexFactory dává jen aktuální týden;
  replay si ho při spuštění uloží. Bez toho se dny označí „ZPRÁVY NEOVĚŘENY“. Uložené týdny drží `vystupy/kalendar_feed/`.
- Před 22:00 nemusí být papírový obchod dohraný (výsledek `NEDOKONCENO`).
- Opakované přehrání téhož dne nic nepřepíše, vznikne složka s `-2`, `-3`.

## Týdenní shrnutí (po posledním replayi týdne)
```
.venv\Scripts\python -m budik.shrnuti --odeslat
```
- Vytvoří `shrnuti/tyden-RRRR-WW/shrnuti.html` a pošle ho do skupiny. Bez `--odeslat` se jen vytvoří.
- Replaye jsou v samostatné části **REPLAY**, do živých čísel se nepočítají. Za každý den se bere poslední doběhnutý běh s AI.
- Jiný týden než aktuální: přidej `--tyden 2026-W50` (týden přehrávaných dnů).
- Nic nestojí (bez AI).

Denní shrnutí jednoho replaye (vzniká samo jako `journal/replay/<běh>/den.html`, na Telegram jen ručně):

```
.venv\Scripts\python -m budik.shrnuti --den 2026-12-04 --replay 2026-12-04 --odeslat
```

## Kde jsou výsledky
| Co | Kde |
|---|---|
| Souhrn dne (buzení, vstupy, Kritik, STRATEGY, výsledek) | `journal/replay/<datum>/souhrn.md` |
| Detail jednoho buzení | `journal/replay/<datum>/<HHMM>-<id>/` |
| Souhrn víc dní se spotřebou | `journal/replay/prehled-<od>-<do>-<čas>.md` |
| Návrhy lekcí ke schválení | `knowledge/navrhy-lekci.md` |

## Spotřeba
- Skutečný zbytek limitu: `/usage` před a po.
- Po spuštěních: `journal/replay/spotreba.csv`; za den na konci `souhrn.md`, za rozsah v `prehled-*.md`.
- USD je jen přepočet na ceník API pro porovnání, na předplatném se neplatí. Přerušený běh se do CSV nezapíše.
