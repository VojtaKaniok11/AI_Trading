# Prompt pro Claude Code – postav náš tradingový tým

Jsi v kořeni projektu tradingového týmu pro EURUSD. Postav ho tak, aby fungoval od prvního dne a pak se jen dolaďoval.
Mluv se mnou česky, stručně a prakticky.

**Hlavní princip:** budík (Python, zdarma) kontroluje trh každou minutu. AI (moje předplatné Claude) se spouští, jen když detektor
mechanicky uvidí kandidáta na setup (sweep úrovně + MSS/IFVG tělem). Modely: Analytik = Opus, Kritik = Sonnet, hlavní chat a denní review = Sonnet.
Žádné API klíče Anthropicu – všechno běží přes `claude -p` na mém předplatném.

## 1. Nejdřív si přečti (v tomto pořadí, nic zatím neměň)
1. `CLAUDE.md` – kdo je kdo, jak tým funguje
2. `TEAM_RULES.md` – denní rytmus, tok setupu, Telegram, limity
3. `STRATEGY.md` – strategie (od kolegy, **nikdy ji neměň**)
4. `KONTRAKT_ANALYTIKA.md` – formáty souborů mezi agenty a budíkem, platnost kalendáře
5. `.claude/agents/analytik.md`, `.claude/agents/kritik.md`, všechny `.claude/skills/*/SKILL.md`
6. `budik/SPEC.md` – program, který stavíš (hlavně oddíl 3.3 detektor a 3.6 kalendář)
7. `config/config.yaml`, `.claude/settings.json`, `.env.example`
8. `knowledge/analytik/*` jen přelétni (znalostní báze kolegy, **nikdy ji neměň**)

Pak mi v max 10 bodech řekni, jak jsi tým pochopil, a vypiš rozpory nebo nejasnosti, které jsi v souborech našel. Počkej na moji odpověď.

## 2. Zeptej se mě (najednou, jedním seznamem)
1. Fáze 1 běží na mém Windows PC. Je zapnutý v pracovní dny 06:45–17:30? Jak spouštím Python (`python` / `py`)?
2. MT5 demo účet: broker, měna účtu, zůstatek, velikost kontraktu (standardně 100 000), min. lot a krok. → `config/ucet.json`
3. Jsou hodiny Asia seance v `config/config.yaml` správně (02:00–06:00)? (STRATEGY je neuvádí – potvrzuje kolega.)
4. Mám Telegram bota a chat id (skupina s kolegou)? Když ne, proveď mě tím krok za krokem.
5. Chci projekt na GitHubu (soukromé repo)?

**Tajemství (tokeny, hesla) mi do chatu nepiš a nechtěj je.** Vytvoř `.env` z `.env.example` a řekni mi, ať ho vyplním sám v editoru.
Ověř, že v prostředí NENÍ `ANTHROPIC_API_KEY` (jinak by se platilo přes API, ne předplatným) – pokud je, upozorni mě.

## 3. Ověř zdroje dat (než začneš stavět)
- **MT5 (výchozí zdroj):** MT5 terminál je zapnutý a přihlášený k demo účtu. Jedním malým skriptem (`pip install MetaTrader5`):
  `initialize()`, vypiš info o účtu (bez hesel), najdi přesné názvy symbolů EURUSD, GBPUSD, USDJPY, USDCAD, USDSEK, USDCHF (broker může mít příponu)
  → zapiš do `config.data.mt5_symboly`. Stáhni posledních 10 1m svíček EURUSD a **zjisti posun času serveru brokera vůči UTC** (porovnej s mým časem).
  Ověř, kolik 1m historie terminál vydá (kvůli replay; případně mi řekni, ať v MT5 zvýším „Max. počet svíček v grafu“).
  Když broker nemá některý pár pro DXY (typicky USDSEK), řekni mi to – SMT pak pojede jen s GBPUSD.
- **OANDA:** jen pokud mám účet mimo EU (EU účty REST API nemají). Jinak přeskoč.
- **ForexFactory feed:** stáhni `https://nfs.faireconomy.media/ff_calendar_thisweek.json` a ukaž mi tento týden EUR/USD High + Holiday v čase Prague.

## 4. Postav budík podle `budik/SPEC.md`, oddíl 10, krok po kroku
- Python, `requirements.txt`, virtuální prostředí `.venv`.
- Po KAŽDÉM kroku mi ukaž výsledek (u grafů obrázky) a počkej na „ok“. Jen pak pokračuj.
- Piš testy (pytest) tam, kde to SPEC říká – hlavně detektor (sweep + MSS tělem = kandidát, MSS knotem = nic, displacement = nic). Testy musí projít.
- Na nic v SPEC si nedomýšlej obchodní logiku. Detektor smí rozhodovat jen „budit / nebudit“. Když budík potřebuje rozhodnutí o trhu, patří Analytikovi – zeptej se mě.
- Spotřeba předplatného: `claude -p` spouštěj v testech jen tam, kde to SPEC říká (krok 7 a 9). Jinak `--bez-ai`.

## 5. Ověř agenty
1. Headless běh: `claude -p "Proveď skill .claude/skills/setup/SKILL.md. SLOZKA=<testovací složka>" --output-format json --model sonnet`
   musí proběhnout BEZ jediného dotazu na oprávnění a musí spustit agenty Analytik i Kritik.
   Když se na něco ptá, uprav `.claude/settings.json` (nejmenší nutné oprávnění, žádné `--dangerously-skip-permissions`).
   Na Windows uprav příkazy `python` podle toho, jak se Python spouští.
2. Test Kritika (Sonnet): připrav falešný `analytik.json` s NAVRH, kde MSS je jen knotem (C9). Kritik musí říct NE a ukázat na C9.
3. Test kalendáře: složka se starým `kalendar.json` (`stazeno` před 3 h) → Analytik musí dát NIC „kalendář neověřen“.
4. Test loty: Analytik i Kritik volají `budik/loty.py` a dostanou stejný výsledek.

## 6. Replay (než pustíme živý provoz)
- `python -m budik --replay <den> --bez-ai` na 5 posledních pracovních dnech → ukaž mi tabulku: kdy by detektor budil a proč,
  a pro srovnání kolikrát by budil `rezim_buzeni: uroven`. Odhadni počet volání Opusu za den.
- `python -m budik --replay <1 den s pohybem>` s AI a Telegramem → celý tok včetně zpráv. Ukaž mi výsledek a spotřebu (`/usage` nebo `claude-log.json`).

## 7. Spuštění (fáze 1: můj Windows PC)
- Navrhni a po mém „ok“ nastav autostart (SPEC oddíl 9): Plánovač úloh – po přihlášení spustit MT5 terminál, pak budík, restart při pádu.
  Vypnout uspávání v pracovní dny 06:45–17:30 a nastavit aktivní hodiny Windows Update.
- Git: `git init`, první commit (bez `.env`, `config/ucet.json`, dat – viz `.gitignore`). Pokud chci GitHub, soukromé repo.
- Fáze 2 (server) teď NEDĚLEJ – jen mi na konci napiš, co bude potřeba (Windows VPS kvůli MT5, `claude setup-token`).

## 8. Závěrečný report
Krátce: co běží, jak to spustit/zastavit, co mi přijde na Telegram a kdy, co je potřeba udělat ručně (zůstatek, potvrzování),
co se nepodařilo nebo je jen odhad, a 3 věci, které doporučuješ ladit v prvním týdnu (typicky parametry detektoru).

## Pravidla po celou dobu
- `STRATEGY.md`, `knowledge/analytik/*` a `knowledge/lekce.md` neměň. Rozpor ve strategii mi jen napiš.
- Nic neobchoduj, žádné příkazy na účet (z MT5 jen čti data). Budík obchody jen hlídá a lidé je zadávají ručně do MT5.
- Když si nejsi jistý, zeptej se mě, než budeš hádat.
