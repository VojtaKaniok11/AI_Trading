# STRATEGY.md – verze 1.1 (upraveno podle znalostní báze EURUSD)

Odvozeno z `knowledge/analytik/trading-analytik.md` (znalostní báze, oddíl 1).
Tento soubor je jeho OČÍSLOVANÁ a ZÁVAZNÁ podoba: Analytik se podle ní rozhoduje, Kritik podle ní hodnotí.

## 1. Trh a čas
- 1.1 Obchodovaný pár: **EURUSD**. Korelace pro SMT: **GBPUSD** (přímá), **DXY** (inverzní).
- 1.2 Graf: TradingView `OANDA:EURUSD`, `OANDA:GBPUSD`, `TVC:DXY`. Časové pásmo grafu: `Europe/Prague`.
  Obchoduje se ručně v MetaTrader 5 (ceny se mohou mírně lišit).
- 1.3 Timeframy: bias `D1` + `4H/1H` → potvrzení `15m` → vstup `5m/1m`.
- 1.4 Obchodní okna (Killzones, zimní čas SEČ): **London `08:00–11:00`**, **New York `13:00–16:00`** (hlavní USD zprávy `14:30`).
  Při rozdílném přechodu na letní čas v USA a EU (cca 2–3 týdny v březnu, 1 týden na přelomu října a listopadu)
  se NY okno posouvá o hodinu dřív (`12:00–15:00`). Mimo okna se nevstupuje.
- 1.5 Nejvýš 1–2 obchody denně, ideálně v jedné hlavní seanci.

## 2. Kontext – kdy strategie NEPLATÍ (stačí jeden bod = NEVSTUPOVAT)
- 2.1 **Bank Holidays:** Pokud má **EUR** nebo **USD** v kalendáři **Bank Holiday**, ten den se **automaticky neobchoduje**.
- 2.2 **Makro zprávy (pouze Red Folder pro EUR nebo USD):** CPI, PPI, NFP, FOMC, ECB, projevy Powella/Lagardeové.
  **Vystoupit z otevřených obchodů nejpozději 30 minut PŘED zprávou**, nevstupovat před ní a počkat **10 minut PO** jejím zveřejnění.
  *Orange Folder zprávy nemají tak velký dopad a není nutné se jimi řídit.*
- 2.3 **Den FOMC:** Nevstupovat před zprávou (likvidita se hromadí až na večerní zprávu ve `20:00` SEČ / `14:00` EST).
- 2.4 **Extrémní pohyb předchozí seance:** Předchozí seance (Asia před Londýnem, London před NY) vyčerpala denní rozsah
  (orientačně `> 70 %` průměrného denního rozsahu za 20 dní, pokud pohyb nebyl vyvolán zásadní zprávou či průlomem HTF úrovně).
- 2.5 **Neutral bias:** Cena pendluje mezi býčí a medvědí HTF FVG a respektuje obě.
- 2.6 **Chybí jasný cíl (Draw on Liquidity).**
- 2.7 **Den po extrémním zpravodajském dni:** Očekávat chop; vstup jen při splnění všech bodů a s nižší jistotou.
- 2.8 **Denní limit dosažen** (oddíl 6).

## 3. Daily Bias (každé ráno a na začátku každé analýzy)
- 3.1 Odkud cena doručuje pohyb? Vybrala sell-side (`PDL` / `London Low`) → bias nahoru; buy-side → bias dolů.
- 3.2 Které PD Arrays (FVG) trh respektuje a které invertuje (zavře tělem za ně → IFVG)?
- 3.3 Kam míří (Draw on Liquidity): hlavní nevybraná likvidita, nevyplněná HTF FVG, nebo Equilibrium předchozího rozsahu.
- 3.4 Podmínka If–Then na klíčové úrovni (`HTF FVG` / `SMT` / `0.5`): „JESTLI udrží → směr A; JESTLI zavře tělem za ní → směr B.“
- 3.5 Výsledek: BÝČÍ / MEDVĚDÍ / NEUTRÁLNÍ. Při NEUTRÁLNÍM se ten den neobchoduje (2.5).

## 4. Mapa likvidity (vyznačit před hledáním setupu)
- 4.1 `PDH` / `PDL`, High/Low seance Asia a London (a NY pro další den).
- 4.2 `EQH` / `EQL` tvořené dvěma oddělenými swingy (stačí „relativně stejné“, rozdíl pár pipů). Sledovat na `EURUSD` a v kontextu `GBPUSD` / `DXY`.
- 4.3 Data High / Low svíček z Red Folder zpráv.
- 4.4 Swing = 3-svíčková definice (prostřední svíčka má vyšší high / nižší low než sousední, bez ohledu na barvu svíček).
- 4.5 `IRL` = nevyplněné FVG, `ERL` = hlavní swingy. Vstup se hledá v IRL, cíl je ERL.

## 5. Setup – podmínky vstupu (VŠECHNY musí platit)
- 5.1 Daily Bias není neutrální a směr obchodu je s ním v souladu.
- 5.2 Cena dorazila do HTF PD Array (FVG) nebo k likviditě v **DISCOUNTU** (long, pod `0.5` impulsní nohy) /
  v **PREMIU** (short, nad `0.5`). Nikdy long v Premiu, nikdy short v Discountu.
- 5.3 Došlo k liquidity sweepu významné úrovně z oddílu 4 (např. London Low v NY) a k odmítnutí.
  Průraz silným displacementem bez reakce NENÍ sweep → neotáčet se proti pohybu.
- 5.4 Potvrzení na LTF ve směru biasu: **MSS** = uzavření TĚLEM za posledním významným swingem,
  nebo **IFVG** = uzavření TĚLEM za protichůdnou FVG. Průraz knotem se nepočítá.
- 5.5 Vstup leží v obchodním okně (1.4) a mimo zakázaná okna (oddíl 2).
- 5.6 **SMT** (`EURUSD` vs. `GBPUSD` / `DXY`) na významné úrovni je **doplňková (nikoliv povinná)** konfluence – zvyšuje jistotu, ale nikdy nevstupovat jen na samotné SMT.
- 5.7 Použité FVG jsou zřetelné: na `5m`/`15m` min. **`≥ 2 pipy`**, na `1m` min. **`≥ 1 pip`** (výrazně větší než spread); mikro-FVG pod `1 pip` se ignorují.

## 6. Vstup, stop, cíl, limity
- 6.1 Postup: (1) cena v HTF FVG / likviditě v Discountu/Premiu → (2) reakce/struktura na `15m` →
  (3) na `5m`/`1m` Fib (`0 / 0.5 / 1`) na novou impulsní nohu, vstup při návratu do `0.5` / Discountu (ideálně `5m`/`1m` FVG)
  nebo po potvrzení IFVG/MSS tělem.
- 6.2 Nikdy nevstupovat na vrcholech u ERL ani hned na dně impulsu po IFVG – čekat na vybalancování k `0.5`.
- 6.3 Stop-loss: pod nedávným swing low / pod SMT swingem (long), nad swing high (short) **+ `1 pip` rezerva na spread**.
- 6.4 **TP1:** lokální swing / interní likvidita (od `1:1`) → posun SL na break-even. **TP2 (runner):** hlavní HTF likvidita (ERL).
- 6.5 Cíl je *Draw on Liquidity*, ne pevný R:R (realistický rozsah `1:1` až `1:3`). TP1 smí být od `1:1`, TP2 cílí na ERL ideálně `≥ 1:2` – nikdy ale uměle nenatahovat TP za jasnou likviditu jen kvůli číslu R:R.
- 6.6 Ochrana zisku: alert na `GBPUSD` a `DXY` na úrovni TP. Když korelovaný trh cíl zasáhne a `EURUSD` ne,
  zajistit zisk nebo posunout SL na BE.
- 6.7 Denní limity: **1 vítězný obchod = konec dne**. **2 ztráty = konec dne**.

## 7. Riziko
- 7.1 Standardně **`0.5 %`** účtu na obchod (max **`1 %`** podle rozhodnutí týmu). Lot podle vzdálenosti SL v pipech, vždy zaokrouhlit dolů.
- 7.2 Ve dnech s vysokou volatilitou (CPI/NFP/ECB) vždy držet riziko max **`0.5 %`**, nikdy vyšší.
- 7.3 Nikdy nezvyšovat riziko (ani v pomalé pondělky bez zpráv). Při `0.5 %` na obchod jsou 2 ztráty = `1 %` denní ztráta (při `1 %` jsou 2 ztráty = `2 %`).

## 8. Otevřené otázky (ze znalostní báze)
- 8.1 Jak odlišit hlavní strukturální swing od interní likvidity (*inducement*)?
- 8.2 Finální vstupní model / checklist (slíbeno v dalším díle videí).

## 9. Historie změn
- `1.0-NÁVRH` (2026-12-01) – převod pracovního modelu ze znalostní báze do očíslovaných pravidel.
- `1.1` (2026-12-02) – doplněny Bank Holidays (2.1), posunuto ochranné okno na 30 min před Red Folder zprávami (2.2), Orange Folder vyřazen jako nevýznamný, SMT potvrzena jako doplňková konfluence (5.6), upraveno FVG min. pro `1m` (5.7), sladěno TP1/TP2 R:R (6.5) a riziko `0.5 %` (7.1–7.3).
