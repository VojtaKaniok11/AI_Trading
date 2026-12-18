---
name: forexfactory-pretrade-check
description: >-
  Use this skill before entering the market (EURUSD) or when the user asks to
  check ForexFactory for today's or this week's EUR and USD Red Folder (High
  Impact) news and Bank Holidays, and produce a personal pre-trade checklist on
  whether to trade that day.
---

# ForexFactory Pre-Trade Checklist (EUR & USD)

This skill checks the ForexFactory economic calendar filtered strictly to **Red Folder (High Impact)** news and **Bank Holidays (Grey / Non-Economic)** for **EUR** and **USD**, then builds a concise personal pre-trade checklist based on the rules in `STRATEGY.md` (sections 2.1–2.3).

## Step 1: Get the Filtered Calendar

**Default (automatic run):** The budík (`budik/kalendar.py`) downloads the ForexFactory weekly feed every weekday at 07:00 and again
before every wake-up (if older than 60 min), and saves `journal/<RRRR-MM-DD>/kalendar.json` (plus a copy into each wake-up folder),
already filtered to **EUR + USD**, **High Impact (Red Folder)** and **Holiday / Non-Economic**, with times converted to `Europe/Prague`.
Read only that file. It is valid only if `datum` = today, `stazeno` is not older than 2 hours and `chyba` is null
(`KONTRAKT_ANALYTIKA.md`, Platnost kalendáře). If it is missing or not valid, say so and treat the day as NOT VERIFIED (no trading) – never use an older file and never guess events.

**Manual run with a browser (optional):** If the user runs this skill interactively and a browser is available, you may verify on the page:

1. Open the permalink URL that pre-applies the exact filter (`EUR` + `USD`, `High Impact` + `Non-Economic`):
   `https://www.forexfactory.com/calendar?day=today&permalink=true&impacts=3,0&event_types=1,2,3,4,5,7,8,9,10,11&currencies=5,9`
   *(For a weekly overview instead of just today, use `?week=this` with the same `permalink=true&impacts=3,0&event_types=1,2,3,4,5,7,8,9,10,11&currencies=5,9` parameters.)*
2. Verify in the page UI that only **High Impact** and **Non-Economic** are active and only **EUR** and **USD** are selected.
   If the permalink did not apply the filter, click **Filter**, uncheck Medium and Low, click `none` under Currencies, check `EUR` and `USD`, and click **Apply Filter**.
3. Record the **timezone** shown in the top-right calendar clock (e.g., `GMT+01:00 Prague` / SEČ).
4. Extract all events for **Today**: Date & Time (or `All Day`), Currency, Impact, Event title (Forecast / Previous if available).
5. **Anti-bot / CAPTCHA rule**: If ForexFactory presents a CAPTCHA or Cloudflare challenge, stop immediately and report it to the user—never attempt to solve or bypass it.

## Step 2: Evaluate Trading Rules (`STRATEGY.md` 2.1–2.3, 7.2)

Apply these rules to the extracted events:

1. **Bank Holidays (`EUR` or `USD`)**:
   - Look for any `Bank Holiday` entry (categorized under Grey / Non-Economic) on `EUR` or `USD`.
   - **Rule**: A USD Bank Holiday, or a eurozone-wide EUR one (TARGET closed: 1 Jan, Good Friday, Easter Monday, 1 May, 25-26 Dec) -> **DO NOT TRADE TODAY (STOPKA)**.
   - Ignore national holidays of single eurozone countries (e.g. Italian Bank Holiday).
2. **Red Folder News (`EUR` or `USD`)**:
   - **Risk (`TEAM_RULES.md` 7):** 1 % standard; 0.5 % on any day with a Red Folder event, or after a losing trade that day.
   - Ignore Orange (Medium) and Yellow (Low) folder news.
   - **30 / 10 Minute Window**: Exit any open position at least **30 minutes BEFORE** a Red Folder event, do not open new trades before it, and wait **10 minutes AFTER** the release (`STRATEGY.md` 2.2).
   - **FOMC Day**: Morning / pre-news price action is usually weak as liquidity builds for `14:00 EST` (`20:00 SEČ`) -> skip the pre-news session.
   - **Major Volatility Events (CPI, NFP, ECB)**: Expect high volatility -> **reduce position size** (*sizing down*). On the day *after* an extreme news day, expect *chop* / return to Equilibrium.
   - **Clean Calendar (0 Red Folder, 0 Bank Holidays)**: Normal trading conditions, except **Mondays without news**, which tend to be slow/choppy -> **never increase risk**.

## Step 3: Output the Personal Pre-Trade Checklist

Present the result to the user in Czech as a concise, actionable checklist:

```markdown
### Pre-Trade Checklist – [Datum] ([Časové pásmo])
- **Bank Holidays (EUR / USD):** [Žádné ✅ / Seznam ⛔]
- **Red Folder News (EUR / USD):** [Žádné ✅ / Seznam s časy a zakázaným oknem (-30 min až +10 min) ⚠️]
- **Speciální režim dne:** [FOMC / CPI-NFP-ECB (menší velikost pozice) / Pondělí bez zpráv (opatrně, nezvyšovat risk) / Standardní den]
- **Zakázaná obchodní okna:** [např. 14:00–14:40 SEČ (USD NFP) nebo Žádná]
- **Předběžný verdikt:** **[OBCHODOVAT / OBCHODOVAT S OMEZENÍM / NEOBCHODOVAT]**
  *(Před vstupem ještě ověřit v grafu: nevyčerpaný rozsah z Asie/Londýna, Daily Bias a Liquidity Sweep.)*
```

## Step 4: Save for the team (added for our repo)

When run as part of the `ranni-priprava` skill, the Analytik puts the checklist into `journal/<RRRR-MM-DD>/plan.md`
and the machine-readable result (verdict, forbidden windows, max risk) into `plan.json` (format in `KONTRAKT_ANALYTIKA.md`, section E).
