# KONTRAKT_ANALYTIKA.md – verze 3.0: formát výstupů

Jak Analytik přemýšlí, je jeho věc. Výstupy ale musí mít tento tvar, jinak je Kritik ani budík nepřečtou.
Každé buzení má dvě složky se stejným názvem:
- **`SLOZKA`** = `journal/<datum>/<HHMM>-<id>/` – trvalý záznam (nikdy se nemaže): `udalost.json` od budíku a všechny výstupy agentů, `signal.json`, `vysledek.json`.
- **`DATA`** = `vystupy/buzeni/<datum>/<HHMM>-<id>/` – těžká data, po 30 dnech je smaže úklid. Cestu říká `SLOZKA/udalost.json` → `data`.

Budík do `DATA` před spuštěním uloží (lehký balík, `budik/SPEC.md` oddíl 4):
- `grafy/*.png` – 4 obrázky: **`prehled_4H.png`** (EURUSD, GBPUSD, DXY syntetický 4H pod sebou), **`EURUSD_1H.png`**, **`EURUSD_15m.png`**, **`EURUSD_5m.png`** (PDH/PDL, úrovně, „auto“ FVG a swingy; 15m a 5m i seance). Obrázek 1m není, 1m je jen v CSV. GBPUSD a DXY jsou jen kontext pro SMT, signál se hledá jen na EURUSD.
- `ohlc/<PAR>_<TF>.csv` – čísla pro všechny TF a páry (čas Europe/Prague, open, high, low, close; jen UZAVŘENÉ svíčky). **CSV je zdroj pravdy, obrázek jen pomůcka.**
- `auto.json` – co mechanicky našel detektor: sweep a potvrzení (MSS/IFVG), které vedly k buzení, swingy, FVG, SMT s GBPUSD/DXY
- `kalendar.json` – kopie kalendáře pro Kritika a budík (Analytik ji při buzení neotvírá)
- `souhrn.md` – nahoře stav kalendáře, „Do další zprávy / zakázaného okna: X min“, „Okno vstupu … · seance …“ a Asia seance, pak poslední cena, PDH/PDL, London/NY H/L, ADR20, stav dne, otevřený obchod
A do `SLOZKA`: `udalost.json` – proč budík vzbudil (kandidát / CEKAT / ručně) a cesta `data`.

HTF kontext D1/1H je v ranní složce `vystupy/rano/<datum>/` a v `plan.json`; při buzení se znovu nekreslí. 4H je v přehledu při každém buzení.

## Platnost kalendáře (závazné pro Analytika i Kritika)
`kalendar.json` je platný, jen když `datum` = dnešní datum, `stazeno` není starší než 2 hodiny a `chyba` = null.
Platnost při buzení **hlídá budík mechanicky**: neplatný kalendář = žádné buzení a žádný signál. Analytik zprávy při buzení nečte ani nehodnotí,
jen čas (okno vstupu, seance, vzdálenost zakázaného okna). Kritik platnost kontroluje jako pojistku (neplatný → `NE`).
Ráno neplatný kalendář → `NEOBCHODOVAT`, dokud budík nestáhne platný.

---

## A. Analytik → `SLOZKA/analytik.md`

```
# Setup – EURUSD – <datum HH:MM> – strategie v<verze>
## 0. Kontext: okno vstupu, seance, minut do zakázaného okna + Asia H/L a co z ní bylo vybráno
## 1. Verdikt: NIC | CEKAT | NAVRH
## 1b. 4H přehled (vždy, i u NIC): směr, nejbližší 4H FVG a úrovně (ceny), GBPUSD a DXY s EURUSD / proti němu
## 1c. Povinný postup (vždy, i u NIC): 1 4H+D1 a HTF FVG · 2 premium/discount a DOL · 3 sweep a MSS/IFVG vs. HTF · 4 SMT · 5 čas a okno · 6 zóna, SL, cíl, R:R · alignment 4H↔15m a 1H↔5m
## 2. Proč mě budík vzbudil a co jsem viděl (2–4 věty)
## 3. Checklist (povinný u NAVRH, u CEKAT vyplň co jde)
| # | Bod (STRATEGY) | Splněno ANO/NE | Důkaz: cena, čas svíčky, TF, soubor |
| C1 | Vstup mimo zakázaná okna a den dovolený podle plan.json: Bank Holiday, Red Folder −30/+10, FOMC (2.1–2.3) |
| C2 | Okno vstupu (1.4, 5.5) |
| C3 | Denní limit nedosažen (2.8, 6.7) |
| C4 | Předchozí seance nevyčerpala rozsah > 70 % ADR (2.4) |
| C5 | Daily Bias není neutrální a obchod je s ním (3, 5.1) |
| C6 | Jasný cíl – Draw on Liquidity (2.6, 3.3) |
| C7 | Discount pro long / Premium pro short, HTF PD Array (5.2) |
| C8 | Sweep významné úrovně + odmítnutí, ne displacement (5.3) |
| C9 | MSS nebo IFVG uzavřením TĚLEM (5.4) |
| C10 | FVG pro vstup ≥ 2 pipy (5m/15m) / ≥ 1 pip (1m) (5.7) |
| C11 | Vstup podle 6.1, ne na vrcholu / dně impulsu (6.2) |
| C12 | SL za swingem + 1 pip (6.3) |
| C13 | TP1 od 1:1 na interní likviditě, TP2 na ERL, nic natažené (6.4, 6.5) |
| C14 | Riziko a loty z loty.py (7) |
| C15 | Data: jen uzavřené svíčky, žádná cena odhadnutá |
| bonus | SMT GBPUSD / DXY (5.6) – nepovinné |
## 4. Plán obchodu (jen NAVRH) – tabulka hodnot z JSONu níže
## 5. Invalidace – co by můj názor vyvrátilo
## 6. Jistota 0–100 a proč
## 7. U CEKAT: na co čekám a kdy mě vzbudit
```

## B. Analytik → `SLOZKA/analytik.json`

```json
{
  "verdikt": "NIC | CEKAT | NAVRH",
  "prehled_4h": {"smer": "BYCI | MEDVEDI | NEUTRALNI", "nejblizsi_fvg": "medvědí 1.08620–1.08780", "nejblizsi_urovne": "PDH 1.08735 nad, PDL 1.08316 pod", "gbpusd": "s EURUSD | proti", "dxy": "s EURUSD | proti"},
  "smer": "BUY | SELL | null",
  "typ_prikazu": "LIMIT | MARKET | null",
  "vstup_cas": {
    "kdy": "09:45",
    "podminka": {"typ": "svicka_zavre", "par": "EURUSD", "tf": "5m", "zavre": "nad", "cena": 1.08402},
    "text": "po uzavření 5m svíčky v 09:45, jen když zavře nad 1.08402 → zadej LIMIT BUY 1.08420"
  },
  "zona_vstupu": {"popis": "5m FVG", "od": 1.08415, "do": 1.08428, "vstup_na": "50 %"},
  "co_se_stalo": ["sweep Asia Low 1.08350 v 09:12 (zavřelo zpět nad)", "MSS tělem 5m nad 1.08402 v 09:35", "Discount pod 0.5 impulsu 1.08350–1.08520"],
  "entry": 1.08420, "sl": 1.08305, "tp1": 1.08540, "tp2": 1.08690,
  "be_pravidlo": "po TP1 posunout SL na entry",
  "riziko_pct": 0.5,
  "loty": 0.43, "riziko_castka": 50.0,
  "plati_do": "10:15",
  "zrusit_pokud": "cena dojde k 1.08540 dřív, než se limit vyplní",
  "smt_cile": {"GBPUSD": 1.27150, "DXY": 104.120},
  "dalsi_buzeni": [
    {"typ": "cas", "kdy": "09:45"},
    {"typ": "cena", "par": "EURUSD", "smer": "pod", "cena": 1.08350},
    {"typ": "svicka", "par": "EURUSD", "tf": "5m", "zavre": "nad", "cena": 1.08402}
  ],
  "checklist": {"C1": true, "C2": true, "...": true, "C15": true, "smt_bonus": false},
  "jistota": 72,
  "kratke_proc": "1–2 věty do Telegramu",
  "htf": {"kontext_4h_d1": "D1 roste, 4H býčí FVG 1.08300–1.08380 respektována", "premium_discount_dol": "0.5 nohy 1.08350–1.08700 = 1.08525, cena v discountu, DOL PDH 1.08735", "sweep_potvrzeni": "sweep Asia Low s odmítnutím a MSS tělem jde s HTF"},
  "pravidla": [{"bod": "5.4", "proc": "MSS tělem 5m nad 1.08402 v 09:35"}],
  "alignment": {"4h_15m": "souhlasí: 4H býčí, 15m struktura vyšší low", "1h_5m": "souhlasí: 1H zavřela nad FVG, 5m MSS nahoru"}
}
```
V Telegramu se `tp2` jmenuje „Takeprofit“ a `tp1` „BE“ (cena, kde se SL posouvá na entry) – viz TEAM_RULES oddíl 5.
`vstup_cas` = **přesně kdy a za jaké podmínky** člověk vstoupí. `podminka.typ` je `ihned` (MARKET, žádná podmínka), `cas` (jen čas) nebo `svicka_zavre` (po uzavření svíčky daného TF nad/pod cenou). Budík v tom čase pošle připomínku nebo zrušení (TEAM_RULES oddíl 5 ②). `text` je věta do Telegramu. `co_se_stalo` jsou 2–5 konkrétních faktů s cenou a časem, každý setup má jiné.
`smt_cile` = úroveň na GBPUSD a DXY, která odpovídá TP (cíli) na EURUSD (pro long: GBPUSD buy-side likvidita, DXY sell-side). Hlídá je budík bez AI.
`pravidla` = části STRATEGY.md, podle kterých padlo rozhodnutí; povinné u každého verdiktu (i `NIC`, `CEKAT`) a také v `plan.json`.
`htf` (kroky 1–3 postupu) a `alignment` jsou povinné u každého verdiktu. Alignment (pravidlo týmu): potvrzení na 5m musí souhlasit s 1H, na 15m se 4H; proti vyššímu TF jen s výslovným zdůvodněním, jinak `NIC`. Kritik oboje ověřuje.
`prehled_4h` se vyplňuje při každém buzení. „s EURUSD“ = GBPUSD jde stejným směrem, DXY opačným (jeho běžná inverzní vazba); „proti“ = chová se jinak.
`riziko_pct` = `max_riziko_pct` z `plan.json`; když `souhrn.md` → „Stav dne“ hlásí ztráty ≥ 1, pak 0.5 (`TEAM_RULES` 7). Jinak ho Analytik nevolí.
`dalsi_buzeni` jen u CEKAT (max 3 podmínky; budík vzbudí při první splněné). U NIC a NAVRH prázdné.

## C. Kritik → `SLOZKA/kritik.md` + `SLOZKA/kritik.json`

`kritik.md`: tabulka C1–C15 – Analytik říká / Kritik ověřil v datech (soubor, svíčka) / ANO-NE, pak rozhodnutí a 1–3 věty proč.

```json
{
  "rozhodnuti": "ANO | NE | DOTAZ",
  "nesplnene_body": ["C8"],
  "dotazy": ["U C8: kde je odmítnutí? Ukaž svíčku 5m, která zavřela zpět nad 1.08350."],
  "duvod_pro_lidi": "1–2 věty"
}
```
`DOTAZ` jen jednou na setup. Po odpovědi Analytika (`analytik-odpoved.md`) už jen ANO / NE.

## D. Hlavní chat → `SLOZKA/signal.json` (to jediné čte budík)

```json
{
  "stav": "NIC | CEKAT | ANO | NE | CHYBA",
  "obchod": { ...pole z analytik.json: smer, typ_prikazu, vstup_cas, entry, sl, tp1, tp2, be_pravidlo, riziko_pct, loty, riziko_castka, plati_do, zrusit_pokud, smt_cile... },
  "dalsi_buzeni": [],
  "telegram": "hotový text signálu ① podle TEAM_RULES oddíl 5 (u ANO), krátká info u NE, prázdné u NIC/CEKAT",
  "chyba": null
}
```

## E. Ranní příprava → `journal/<datum>/plan.json` + `urovne.json`

```json
// plan.json
{"verdikt_dne": "OBCHODOVAT | OBCHODOVAT S OMEZENIM | NEOBCHODOVAT",
 "duvod": "…", "bias": "BYCI | MEDVEDI | NEUTRALNI", "if_then": "…",
 "dol": "Draw on Liquidity: …", "max_riziko_pct": 0.5,
 "pravidla": [{"bod": "3.2", "proc": "…"}],
 "invalidace": "bias padá, když 1H zavře tělem nad 1.08365",
 "po_vybrani_cile": "když cena vybere DOL 1.08041 před vstupem: bez obchodu / nový cíl …",
 "bias_mss_1h": "býčí 1H MSS 06:00: close 1.08410 nad swingem 1.08390 po sweepu PDL 03:10",
 "fvg_pouzite": [{"tf": "D1", "od": 1.08441, "do": 1.08524, "stav": "NEDOTČENÁ od vzniku"}],
 "vcera": {"den": "2026-12-03", "co_trh_udelal": "…", "co_plati_dnes": "…"},
 "kalendar_stazeno": "2026-12-03T07:00",
 "asia": {"high": 1.08510, "high_cas": "03:40", "low": 1.08350, "low_cas": "05:15", "vybrano": "nic | high | low | obojí", "pct_adr": 38},
 "zpravy": [["14:30","USD CPI"]], "zakazana_okna": [["14:00","14:40","USD CPI"]], "telegram": "ranní zpráva"}
// urovne.json – co má detektor hlídat (sweep kandidáti) – JEN EURUSD
[{"par": "EURUSD", "cena": 1.08350, "strana": "sell-side", "nazev": "Asia Low"},
 {"par": "EURUSD", "cena": 1.08290, "strana": "sell-side", "nazev": "PDL", "vybrano": null},
 {"par": "EURUSD", "cena": 1.08510, "strana": "buy-side", "nazev": "Asia High", "vybrano": "07:20"}]
```
Detektor hlídá sweep úrovně (sell-side: low < cena, buy-side: high > cena) a pak MSS/IFVG tělem opačným směrem (`budik/SPEC.md` 3.3).
Ranní pole `invalidace` (jedna věta, v ranním `telegram` doslova), `po_vybrani_cile`, `bias_mss_1h`, `vcera` jsou povinná; `fvg_pouzite` se stavem zkopírovaným z `htf.json`.
`htf.json` (budík, ve `vystupy/rano/<datum>/` a v balíku buzení) = FVG D1/4H/1H s jejich stavem po vzniku (NEDOTČENÁ / TESTOVANÁ / INVERTOVANÁ) a poslední 1H MSS. Kontroluje ji `python -m budik.plan_kontrola`.
Pravidlo týmu k biasu (STRATEGY.md se nemění): sweep sám bias nedělá, potřebuje 1H MSS tělem po sweepu; jinak NEUTRÁLNÍ.
`vybrano` = čas, kdy byla úroveň vybrána už před ranní přípravou (sweep proběhl, detektor čeká jen na potvrzení). Jinak `null` nebo chybí.
GBPUSD a DXY se sem nedávají – jejich stejnojmenné úrovně počítá budík sám pro SMT.

## F. (zrušeno) Událost během obchodu
SMT u cíle během obchodu hlásí budík sám bez AI (`budik/SPEC.md` 3.4).

## G. Denní review → `journal/<datum>/review.md` + `review.json`
`review.json`: `{"telegram": "shrnutí dne do 10 řádků", "navrhy_lekci": ["…"], "detektor": "kolikrát budil, zbytečná buzení, propásnuté setupy"}`
