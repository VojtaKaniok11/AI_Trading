# Trading tým EURUSD

**Budík** (Python, zdarma) běží pořád, bere data z MT5, **každou minutu kontroluje trh** a budí tým, jen když jeho detektor vidí kandidáta
(sweep úrovně + MSS/IFVG tělem). **Analytik** (AI, Opus) ráno připraví den a při buzení posoudí, jestli je to setup.
**Kritik** (AI, Sonnet) každý návrh ověří v datech a řekne ANO/NE. Signály, varování a shrnutí chodí na **Telegram**.
Obchody zadávají lidé ručně do MT5. AI běží na předplatném Claude (žádné API klíče).

| Soubor | K čemu |
|---|---|
| `POSTUP.md` | Krok za krokem: co udělat, aby celý systém běžel |
| `prompt.md` | Vlož do Claude Code – postaví celý systém |
| `CLAUDE.md` | Hlavní chat: kdo je kdo, modely |
| `TEAM_RULES.md` | Jak tým funguje (rytmus dne, tok setupu, Telegram, limity) |
| `STRATEGY.md` | Strategie – mění jen lidé |
| `STRATEGY_AGRESIVNI.md`, `NAVOD_AGRESIVNI.md`, `agresivni/` | **Agresivní verze** (víc trhů vč. krypta, cíl 1–2 obchody denně): strategie, návod, replay do HTML |
| `KONTRAKT_ANALYTIKA.md` | Formáty souborů mezi agenty a budíkem, platnost kalendáře |
| `.claude/agents/` | Analytik, Kritik |
| `.claude/skills/` | `ranni-priprava`, `setup`, `denni-review`, `review-tydne`, `pretrade-check` |
| `budik/SPEC.md` | Specifikace programu budíku (detektor, kalendář, grafy, Telegram) |
| `config/` | Časy, limity, detektor, zdroj dat, účet |
| `knowledge/` | Znalostní báze, lekce, návrhy lekcí |
| `journal/` | Trvalé záznamy: plány, rozhodnutí, signály, výsledky, detektor, review. Nikdy se nemaže. |
| `vystupy/` | Grafy, CSV, replay, testy, logy. Čistí se 1× měsíčně (`python budik/uklid.py --dry-run` ukáže co). |

Telegram příkazy: `/stav`, `/plan`, `/zustatek <číslo>`, `/analyzuj`, `/pauza`, `/pokracuj`, `/zavreno <cena>`, `/pomoc`.
