# POSTUP – jak rozjet celý tradingový tým (fáze 1: tvůj Windows PC)

Výsledek: od 07:00 do 17:30 běží na tvém PC budík. Každou minutu kontroluje trh přes MT5. Když uvidí kandidáta, vzbudí
Analytika (Opus) a Kritika (Sonnet) přes tvé předplatné Claude a signál pošle do Telegramu. Obchod zadáváš ručně v MT5.
Navíc to stojí jen předplatné Claude, které už máš.

---

## Krok 1 – Připrav počítač (jednou, ~30 min)
1. **Python 3.11+** z python.org (64bit). Při instalaci zaškrtni **„Add python.exe to PATH“**.
   Ověř v PowerShellu: `python --version` (nebo `py --version`).
2. **Git for Windows** (git-scm.com). Ověř: `git --version`.
3. **VS Code** + rozšíření **Claude Code**.
4. **Claude Code CLI** podle oficiálního návodu (code.claude.com/docs → Setup). Ověř: `claude --version`.
5. Přihlas Claude Code ke **svému předplatnému**: v terminálu spusť `claude` a zvol přihlášení účtem Claude (ne API klíčem).
6. Zkontroluj, že nemáš API klíč v prostředí. V PowerShellu: `echo $env:ANTHROPIC_API_KEY`. Musí být prázdné.
   Když něco vypíše, smaž proměnnou v „Upravit proměnné prostředí systému“, jinak by se platilo přes API.

## Krok 2 – MT5 demo účet = zdroj dat (jednou, ~15 min)
OANDA REST API není dostupné pro klienty z EU, proto data bereme přímo z tvého MT5 (stejné ceny, za které obchoduješ).
1. Měj **MT5 demo účet** u brokera a terminál MT5 nainstalovaný na tomto PC.
2. V MT5 otevři **Market Watch** (Ctrl+M) → pravým → **Zobrazit vše**. Ověř, že broker má **EURUSD, GBPUSD, USDJPY, USDCAD, USDSEK, USDCHF**
   (pro syntetický DXY; když USDSEK chybí, nevadí – SMT pojede jen s GBPUSD).
3. **Nástroje → Možnosti → Grafy → Max. počet svíček v grafu:** nastav nejvyšší možnou hodnotu (kvůli historii pro replay).
4. Nech terminál **zapnutý a přihlášený**. Budík z něj jen čte data, nikdy neobchoduje.

## Krok 3 – Telegram bot (jednou, ~10 min)
1. V Telegramu napiš **@BotFather** → `/newbot` → zvol jméno → dostaneš **token**. Nikomu ho neposílej.
2. Založ **skupinu** s kamarádem a přidej do ní svého bota.
3. Do skupiny napiš `/start@jmeno_tveho_bota`.
4. V prohlížeči otevři `https://api.telegram.org/bot<TOKEN>/getUpdates` a najdi `"chat":{"id": -100…}`. To záporné číslo je **chat id**.
   (Pokud je odpověď prázdná, pošli do skupiny ještě jednu zprávu a obnov stránku.)

## Krok 4 – Projekt (jednou, ~5 min)
1. Rozbal `trading-tym.zip` do **`C:\trading-tym`** (ne do Stažených, ne do OneDrive).
2. Otevři složku ve VS Code (`Soubor → Otevřít složku`).
3. Zkopíruj `.env.example` jako `.env` a **sám** vyplň `TELEGRAM_BOT_TOKEN` a `TELEGRAM_CHAT_ID`.
   MT5 údaje nech prázdné, pokud je terminál zapnutý a přihlášený. `.env` nikdy neposílej do chatu ani do gitu.
4. Potvrď s kamarádem **hodiny Asia seance** v `config/config.yaml` (teď 02:00–06:00).

## Krok 5 – Nech Claude Code postavit systém (1–3 večery)
1. Ve VS Code otevři panel Claude Code (v kořeni `C:\trading-tym`).
2. Vlož celý obsah `prompt.md` a odešli.
3. Claude si přečte soubory, shrne pochopení a vypíše nejasnosti → odpověz.
4. Odpověz na jeho otázky (PC, účet MT5, Asia, Telegram, GitHub).
5. Postupně staví budík podle `budik/SPEC.md` oddíl 10. **Po každém kroku ti ukáže výsledek → zkontroluj → napiš „ok“.**
   - Krok 1 (data): porovnej 1m svíčky s grafem v MT5 – musí sedět čas i ceny.
   - Krok 3 (detektor): testy musí projít.
   - Krok 4 (grafy): podívej se na obrázky, jestli dávají smysl.
   - Krok 6 (Telegram): musí ti přijít zpráva s tlačítky.
6. Testy agentů (prompt §5): headless běh bez dotazů na oprávnění, Kritik zamítne MSS knotem, starý kalendář = NIC.
7. **Replay** (prompt §6): nejdřív 5 dní bez AI → tabulka, kdy by budík budil. Pak 1 den s AI → celý tok do Telegramu.
   Až tady uvidíš, kolik to bere z předplatného.
8. **Autostart** (prompt §7): Plánovač úloh spustí po přihlášení MT5 a budík. Vypne se uspávání v pracovní dny.

Tip: při stavbě spotřebuje Claude Code dost předplatného. Stav čti příkazem `/usage` a stavbu si klidně rozlož na víc dní.

## Krok 6 – První ostrý týden (na demo účtu)
- **06:55–07:00** musí přijít „☀️ Budík běží“. Když nepřijde, PC spí, MT5 je odhlášený nebo budík spadl.
- **07:30** ranní plán: verdikt dne, bias, zakázaná okna (s časem stažení kalendáře), Asia H/L, sledované úrovně.
- **Signál:** zadej LIMIT příkaz v MT5 přesně podle zprávy → klikni **✅ Vstoupil jsem** → pošli skutečnou cenu (nebo „ok“).
- **Varování** (TP1, SMT u cíle, zpráva za 40 min) přicházejí okamžitě od budíku. Udělej, co říkají, a v MT5 to potvrď.
- **Po uzavření obchodu:** potvrď výsledek tlačítkem a pošli `/zustatek <číslo>`.
- **17:15** denní review. Sleduj hlavně řádek o detektoru (zbytečná buzení / propásnuté setupy).
- **Pátek:** týdenní review → napiš, které lekce schvalujete („schvaluji 1, 3“).
- Kdykoli: `/stav`, `/plan`, `/analyzuj` (ruční buzení), `/pauza` / `/pokracuj`.

Ladění v prvním týdnu: parametry detektoru v `config/config.yaml` (`sweep_platnost_min`, `tf_potvrzeni`, `fvg_min_pip`).
`STRATEGY.md` měníte jen vy dva.

## Krok 7 – Později: přesun na server (fáze 2)
- **Windows VPS** (nejjednodušší, protože MT5 tam běží normálně): nainstalovat stejné věci jako v kroku 1–2, `git clone` projektu, `.env`.
- Claude Code na serveru přihlásit bez prohlížeče: na svém PC `claude setup-token` → token vložit do `.env` jako `CLAUDE_CODE_OAUTH_TOKEN`
  (postup ověř v aktuální dokumentaci Claude Code).
- Linux server jde jen se zdrojem `oanda` (účet mimo EU), nebo s MT5 přes Wine – zbytečně složité, nedoporučuji.
- VPS je jediný další náklad (řádově stovky Kč měsíčně).
