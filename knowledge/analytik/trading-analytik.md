# Znalostní báze: Analýza trhu a ideální vstup do pozice

Tento dokument slouží jako průběžně aktualizovaná znalostní báze z analyzovaných videí. Každý poznatek je rozdělen na **ověřené / logické principy** a **kritické zhodnocení** (co vyžaduje opatrnost, kontext nebo s čím nelze bez výhrad souhlasit).

---

## 1. Aktuální pravidla pro ideální vstup do pozice (pracovní model – EURUSD)

> **Obchodovaný instrument:** **EURUSD** (Forex)  
> **Korelované instrumenty pro SMT:** **GBPUSD** (přímá korelace) a **DXY** (inverzní korelace)

0. **Časový filtr – Killzones a makro zprávy (přizpůsobeno pro EURUSD):**
   - **Hlavní okna pro EURUSD:** **London Session** (`02:00–05:00 EST` / `08:00–11:00 SEČ`) a **NY Session** (`07:00–10:00 EST` / `13:00–16:00 SEČ`, zprávy v `08:30 EST` / `14:30 SEČ`). Ovládnout jednu hlavní seanci, vzít max **1–2 obchody denně**.
   - **Filtr „Stopka pro dnešek“:**
     - Pokud předchozí seance (např. **Asia** před Londýnem nebo **London** před NY) udělala extrémní pohyb a vyčerpala denní rozsah, následující seance bývá nekvalitní -> raději neobchodovat.
     - **Makro zprávy (ForexFactory – EUR a USD Red/Orange Folder: CPI, PPI, NFP, FOMC, ECB, Powell):** Nebýt v pozici **5 min před** a počkat **5–10 min po** zprávě.
     - V den **FOMC** bývá dopolední/před-zprávová price action slabší (likvidita se hromadí až na `14:00 EST`); ve dny s vysokou volatilitou (CPI/NFP/ECB) **zmenšit velikost pozice**. Pondělky bez zpráv bývají pomalé/nepředvídatelné – **nezvyšovat riziko**.
   - *Využití předchozích seancí:* Highs a Lows z **Asia** a **London** slouží jako hlavní **liquidity pools**.
1. **Určení Daily Bias – 3 otázky a „If–Then“ podmínky (Ep. 10):**
   - Každé ráno si položit 3 otázky:
     1. **Odkud cena doručuje pohyb?** (Ze *Sell-side* = vybrala PDL/London Low → bias nahoru; z *Buy-side* → bias dolů).
     2. **Které PD Arrays (FVG) trh respektuje a které nerespektuje (invertuje)?** (Býčí bias = nerespektuje medvědí FVG a respektuje býčí FVG; medvědí = naopak).
     3. **Proč by se trh měl hýbat (kam míří – *Draw on Liquidity*)?** (Hlavní likvidita, nevyplněná HTF FVG, nebo Equilibrium předchozího rozsahu). **Bez jasného cíle obchod nevynucovat.**
   - **Podmínkový přístup („If–Then“):** Nikdy nebýt „ženatý“ s jedním biasem. Nastavit si klíčovou podmínku na HTF FVG, SMT nebo Equilibrium (`0.5`): *„JESTLI udrží → směr A; JESTLI zavře tělem za ní → směr B.“*
   - **Neutral Bias (Kdy sedět na rukou):** Pokud cena pendluje mezi býčí a medvědí HTF FVG (obě respektuje) → **neobchodovat**, dokud jednu z nich tělem nezneplatní.
   - *Po extrémním zpravodajském dni* očekávat následující den spíše *chop* a návrat k Equilibrium včerejšího rozsahu.
2. **Identifikace hlavní likvidity – Externí (ERL) a Interní (IRL) (Ep. 4 + Ep. 7):**
   - **Session Liquidity:** Ráno vyznačit High/Low předchozích seancí (**Asia, London**) a **PDH / PDL** (Previous Day High/Low) pro určení rozsahu dne a denního biasu.
   - **Equal Highs / Lows (EQH/EQL):** Silnější, když jsou tvořeny dvěma oddělenými swingy. Na indexech je sledovat na **NQ** (na ES vznikají často jen kvůli nižší volatilitě).
   - **Low Resistance Liquidity (LRL):** Shluk swingů podél trendovky (*failure swings*) – po obratu jimi cena často projede velmi rychle najednou.
   - **Data High / Data Low:** Extrémy svíčky z **Red Folder zpráv** (CPI, NFP, FOMC). Počkat na vybrání jedné strany a cílovat opačnou.
   - **IRL ↔ ERL cyklus:** Cena se pohybuje mezi **IRL (nevyplněné FVG)** a **ERL (hlavní swingy)**. **Nikdy nevstupovat na vrcholech u ERL** – v trendu vždy čekat na návrat do **IRL (FVG)** a odtud cílovat **ERL**. (Session High/Low a PDH/PDL nejsou první TP, prvním cílem bývá interní likvidita).
   - **Devil's Mark (HTF svíčka bez knotu na 1H/4H):** Pouze doplňkový cíl (*Draw on Liquidity*), nikdy samostatný signál ke vstupu.
3. **Čekání na manipulaci / Liquidity Sweep na nižším timeframu (LTF) + SMT Divergence (Ep. 9):**
   - Nevstupovat před vybráním očividné likvidity. Počkat na *liquidity sweep* (např. vybrání London Low v NY AM) a následné odmítnutí / změnu struktury na LTF zpět do směru HTF.
   - **SMT Divergence pro EURUSD (`EURUSD ↔ GBPUSD` a `EURUSD ↔ DXY`, Ep. 9):**
     - **Přímá korelace (`EURUSD` vs. `GBPUSD`):** Býčí SMT = jedno aktivum vybere Swing Low (SSL) a druhé udělá vyšší Low; Medvědí SMT = jedno vybere Swing High (BSL) a druhé udělá nižší High.
     - **Inverzní korelace (`EURUSD/GBPUSD` vs. `DXY`):** Býčí SMT = EURUSD udělá nižší Low (vybere SSL), zatímco **DXY neudělá vyšší High** (nebo naopak DXY vybere High a EURUSD drží vyšší Low). Medvědí SMT = EURUSD udělá vyšší High (vybere BSL), zatímco **DXY neudělá nižší Low**.
     - Platí také pro **FVG / NDOG** a pro **ochranu TP** (alert na `GBPUSD` a `DXY`). Používat **pouze na významných úrovních** (Session H/L, PDH/PDL, HTF FVG), nikoliv v šumu na 1m.
   - *Kritický filtr (Ep. 7):* Pokud cena přes úroveň (např. London Low) projede silným *displacementem* **bez reakce**, nejde o sweep pro obrat – neotáčet se proti pohybu!
4. **Potvrzení změny struktury (Market Structure Shift – MSS):**
   - Platný MSS vyžaduje **uzavření svíčky tělem (*body closure*)** za posledním významným swingem (pod HL pro medvědí MSS, nad LH pro býčí MSS).
   - Pouhý průraz **knotem (*wick*)** bez uzavření tělem není MSS – jde o falešný průraz nebo vybrání likvidity.
5. **Filtr ceny a Risk-Reward – Premium & Discount (Ep. 8 – Fibonacci `0 / 0.5 / 1`):**
   - Na hlavní impulsní noze (HTF i LTF) natáhnout Fib od začátku do konce swingu:
     - **Long:** Nakupovat až po vybalancování rozsahu do **Equilibrium (0.5) nebo Discountu (< 0.5)**. Nikdy nenakupovat v Premiu (R:R by bylo < 1:1).
     - **Short:** Shortovat až z **Equilibrium (0.5) nebo Premia (> 0.5)**. Nikdy neshortovat v Discountu.
   - **Výběr FVG:** Pokud je v impulsní noze více FVG, brát jen ty, které leží v **Discountu** (pro long) nebo **Premiu** (pro short).
   - **3-stupňový postup vstupu + SL/TP (`1H/4H` → `15m` → `5m/1m`):**
     1. Cena dojde do HTF FVG/likvidity v Discountu/Premiu.
     2. Na 15m se potvrdí reakce/struktura.
     3. Na 5m/1m natáhnout Fib na novou impulsní nohu, vstoupit při návratu do 0.5/Discountu (ideálně do 5m/1m FVG) nebo po potvrzení IFVG/MSS tělem.
     4. **Stop Loss:** Pod nedávné Swing Low / pod SMT swing (u shortu nad Swing High). **TP1:** Lokální swing / interní likvidita (zde posun na **Break Even**); **TP2 (runner):** Hlavní HTF likvidita (ERL).
     5. **Ochrana TP přes SMT (Ep. 9):** Nastavit alert na **`GBPUSD`** a **`DXY`** na úrovni TP – pokud korelované aktivum cíl už zasáhne a `EURUSD` ne, zajistit zisk nebo posunout na BE (hrozí obrat před vaším TP).
6. **Řízení rizika a pozice (Ep. 11 – přeneseno na EURUSD):**
   - **Konstantní % riziko + dynamická lot size:** Na každý obchod riskovat stejné procento účtu (**`0.5 %`** jako standard, max **`1 %`**). Velikost pozice (loty na EURUSD) vždy přepočítat podle vzdálenosti Stop-Lossu v pipech a zaokrouhlit **mírně dolů** (rezerva na spread/poplatky/slippage).
   - **Limity dne:**
     - **1 výhra = konec dne** (po dosažení *Draw on Liquidity* / distribuce trh typicky přechází do akumulace/chopu).
     - **Max 2 ztráty (max 1 % denní ztráta) = konec dne** (pravděpodobně chybný Daily Bias nebo špatné podmínky).
   - **Cílování:** Necílovat fixní R:R, ale **Draw on Liquidity** (realistický průměr modelu je **`1:1` až `1:3`** pro zachování vysokého winratu).
   - **Prop účet / Buffer:** Po projití evaluace nejprve vybudovat buffer ve výši původního max drawdownu (při `0.5 %` riziku) a vybírat až nad něj.
7. **Vstupní potvrzení a zóna (Ep. 3 + Ep. 5 – FVG & IFVG):**
   - **Fair Value Gap (FVG):** 3-svíčková nerovnováha (mezera mezi knotem 1. a 3. svíčky; pokud se knoty dotýkají, FVG neplatí). Funguje jako magnet/vstupní zóna ve směru trendu, ale **nikdy bez Daily Biasu a kontextu**.
   - **Inverse Fair Value Gap (IFVG) jako včasné potvrzení:** Pokud cena protichůdnou FVG pouze propíchne **knotem**, FVG stále platí. Jakmile za ní ale **zavře tělem**, mění se na IFVG – to signalizuje změnu *order flow* často ještě dříve než oficiální MSS/BOS.
   - **NWOG / NDOG (otevírací gapy týdne/dne):** Slouží jako pomocné magnety (*Draw on Liquidity*) pro pochopení krátkodobého směru, nikoliv jako samostatné vstupní signály.
   - **Cíl obchodu:** Protilehlá nevybraná likvidita (*Draw on Liquidity* / *Low Resistance Liquidity*).

---

## 2. Kritické zhodnocení probraných videí

### Epizoda 1: Svíčkové grafy (`RTlRUFNts0Y`)
* **Co dává smysl:**
  * Vysvětlení anatomie svíčky (OHLC/OLHC) a fraktálnosti časových rámců (15m svíčka = 3× 5m = 15× 1m) je technicky přesné a nutné pro pochopení vývoje ceny v čase.
  * Pravidlo neobchodovat izolované svíčkové patterny bez širšího kontextu (narativu).
  * Vnímání *doji* ne jako automatického signálu obratu, ale jen jako známky zpomalení tlaku, která vyžaduje potvrzení další svíčkou.
* **Co brát s rezervou / nedává smysl:**
  * *„Ziskoví tradeři mají tlumenější barvy grafu“* – čistě subjektivní vtip bez vlivu na úspěšnost obchodování.
  * *„Silná svíčka bez knotů znamená pravděpodobné pokračování“* – bez kontextu umístění v grafu je to zrádné. Extrémně silná svíčka bez knotů často vzniká až na konci pohybu (vyčerpání / FOMO) a vstup po ní mívá špatné R:R.

### Epizoda 3: Struktura trhu a MSS (`pBqjCsQ3YS0`)
* **Co dává smysl:**
  * Důraz na **uzavření svíčky tělem** u MSS místo pouhého knotu – v praxi to spolehlivě filtruje většinu falešných průrazů a liquidity sweepů.
  * Kombinace **HTF pro narativ + LTF pro časování vstupu** – klíčový princip pro dosažení dobrého Risk-Reward poměru.
  * Použití čárového grafu (*line chart*) jako pomůcky pro začátečníky k rychlému odlišení hlavních Highs/Lows od šumu.
* **Co brát s rezervou / co ve videu chybí:**
  * *Ignorování bočního trhu (konsolidace / range):* Video prezentuje trh jen jako býčí nebo medvědí trend. V reálu tráví trhy velkou část času v konsolidaci, kde pravidla MSS na každém swingu selhávají a generují ztrátové signály.
  * *Nedefinovaná pravidla pro „platný swing“:* Video neřeší, jak odlišit významné strukturální High/Low od drobného interního pohybu (inducementu). Bez tohoto filtru si začátečník označí MSS téměř všude.
  * *Chybí časový kontext (Sessions / Killzones) a Risk Management:* Samotná struktura + FVG nestačí – úspěšnost vstupu zásadně závisí na tom, v jakou denní dobu (likvidita seance) k pohybu dochází, kde leží Stop Loss a zda neprobíhají makroekonomické zprávy.

### Epizoda 4: Likvidita – Část 1 (`W5VPyhgwWsQ`)
* **Co dává smysl:**
  * **3-svíčková definice swingu bez ohledu na barvu svíček:** Jasné, objektivní pravidlo, jak na grafu najít Swing High a Swing Low.
  * **Filtr proti „analysis paralysis“:** Značit jen nejvýraznější nevybranou (*untaken*) likviditu a ignorovat úrovně, kterými už cena prošla.
  * **Mechanismus Liquidity Sweepu:** Stop-lossy retailu (S/R a breakout traderů) slouží jako protistrana pro velké objednávky. Počkat si na vybrání těchto stopů před vstupem chrání před zbytečným vyhozením z obchodu.
* **Co brát s rezervou / co ve videu chybí:**
  * *Zjednodušený 4-krokový obrat po vybrání likvidity:* Video ukazuje, že po vybrání Buy-side Liquidity se trh otočí k Sell-side Liquidity. V reálu ale **vybrání likvidity samo o sobě neznamená obrat** – v silném trendu trh BSL prorazí a pokračuje dál nahoru. Bez potvrzení přes **MSS (tělem)** a **HTF směr** je vstup hned po sweepu riskantní.
  * *Subjektivita „nejvýraznějších swingů“:* Bez navázání na konkrétní vyšší timeframe nebo seance (např. Daily High/Low, London/NY High/Low) zůstává výběr hlavních úrovní částečně intuitivní.

### TJR: Nerovnováhy – FVG, Inverse FVG, NWOG, NDOG, Candle Gaps (`qswlc-I-DuA`)
* **Co dává smysl:**
  * **Přesná definice FVG (bez dotyku knotů 1. a 3. svíčky)** a důraz na to, že **bez Daily Biasu a kontextu FVG nefungují** (nelze shortovat každou medvědí FVG v rostoucím trhu).
  * **Rozlišení tělo vs. knot u FVG/IFVG:** Knot přes FVG = respektování; uzavření tělem za FVG = zneplatnění a vznik **Inverse FVG (IFVG)**.
  * **IFVG jako včasné potvrzení obratu:** Po *liquidity sweepu* dokáže IFVG potvrdit změnu *order flow* dříve než samotný průraz celého swingu (MSS/BOS), což zlepšuje načasování vstupu.
  * **NDOG/NWOG jako kontext:** Využívat otevírací gapy pro pochopení, proč cena krátkodobě táhne jedním směrem, ale nevstupovat na nich slepě.
* **Co brát s rezervou:**
  * *„Cena téměř okamžitě vyplní každý NWOG/NDOG“:* U silných fundamentálních nebo trendových pohybů (*breakaway gaps*) může gap zůstat nevyplněný dny i týdny. Sázet automaticky na okamžité vyplnění gapu proti silnému trendu je rizikové.
  * *Množství malých FVG na 1m grafu:* Na nízkém timeframu se FVG zneplatňují velmi často. IFVG má váhu pro vstup pouze tehdy, když navazuje na **vybrání významné likvidity** a je v souladu s **HTF biasem**.

### Epizoda 6: Časování (Killzones) a makro zprávy (`9A0YUxFtB8c`)
* **Co dává smysl:**
  * **Fokus na jednu hlavní seanci (NY AM `09:30–11:00 EST`)** a limit **1–2 obchodů denně** – zásadně omezuje *overtrading* a ztráty v mrtvých hodinách (Asia, NY Lunch).
  * **Využití nočních seancí jako likvidity** a pravidlo **neobchodovat NY AM po extrémním nočním pohybu** (200+ bodů v Asii/Londýně).
  * **Pravidla kolem Red Folder zpráv (CPI, PPI, NFP, FOMC):** Neobchodovat 5 min před a 5–10 min po zprávě; v den FOMC vynechat dopolední seanci; při velkých svíčkách zmenšit velikost pozice (*sizing down*).
* **Co brát s rezervou (a opravená pravidla):**
  * *„V pondělí bez zpráv můžete dát více rizika / větší lot size“ (ve videu doslova zaznělo v `[10:23–10:31]`):* **Špatná rada – neaplikovat.** Pondělky bez zpráv bývají pomalé, nevypočitatelné (*choppy*) a bez jasného katalyzátoru, takže zvyšovat na nich lot size nebo procentuální riziko je chyba. Počet kontraktů se může lišit jen podle šířky Stop-Lossu při zachování **stejného (nebo spíše opatrnějšího) % rizika**.
  * *Časové pásmo:* Všechny časy ve videu jsou v **EST** (nutno hlídat posun na náš čas, obvykle +6 hodin, s výjimkou 1–2 týdnů na jaře a na podzim při posunu letního času).

### Epizoda 7: Likvidita – Část 2: Nejpravděpodobnější Liquidity Pools (`t8WxLNp6dEU`)
* **Co dává smysl:**
  * **Cyklus IRL ↔ ERL:** Jasné oddělení místa vstupu (**IRL = návrat do FVG**) od místa výstupu (**ERL = hlavní swingy/likvidita**), což brání naskakování na vrcholech.
  * **Session Liquidity & PDH/PDL + Data Wicks:** Praktická mapa klíčových úrovní dne (Asia/London H/L, včerejší H/L, extrémy z Red Folder zpráv).
  * **Rozdíl NQ vs. ES u EQH/EQL** a důraz na oddělené swingy místo sousedních svíček.
  * **Filtr proti chytání padajících nožů:** Pokud cena projede přes session low silným *displacementem* bez odmítnutí, neobchodovat obrat.
* **Co brát s rezervou:**
  * *Devil's Mark (svíčka bez knotu na HTF):* V silných trendech se cena k Open takové svíčky nemusí vrátit dny ani týdny – brát jen jako volitelný cíl v souladu s trendem, ne jako důvod obchodovat proti směru.
  * *„Přesně stejná cena“ u EQH/EQL:* Na reálném trhu fungují i *relativně* stejná maxima/minima (rozdíl několika ticků), není nutné lpět na identickém čísle na desetinu.

### Epizoda 8: Premium a Discount pomocí Fibonacciho (`HXbvgyRz5bM`)
* **Co dává smysl:**
  * **Matematický filtr R:R pomocí 0.5 (Equilibrium):** Vstup před 0.5 znamená záporné R:R (< 1:1) vůči konci swingu; vstup na 0.5 a hlouběji do Discountu/Premia automaticky zlepšuje R:R.
  * **Filtrování FVG podle zóny:** Ignorovat býčí FVG v Premiu a vybírat ty v Discountu (a obráceně pro short).
  * **3-stupňový MTF postup (`1H/4H` → `15m` → `5m/1m`)** včetně jasného umístění **SL pod swing** a děleného **TP (lokální swing + HTF likvidita)**.
* **Co brát s rezervou:**
  * *„Cena téměř vždy před pokračováním vybalancuje rozsah k 0.5“:* V extrémně silných trendech se trh často otočí už na 0.236–0.382 a k 0.5 se nevrátí. Čekání na 0.5 je rozumný filtr pro R:R, ale je třeba počítat s tím, že některé velmi rychlé trendy vám ujedou.
  * *Samotný dotek 0.5 nestačí:* Jak video samo ukazuje (`[13:04–14:07]`), po reakci na 0.5 může cena trend otočit – vždy je nutné LTF potvrzení struktury.

### Epizoda 9: SMT Divergence – NQ vs. ES (`sHV5Hdl8XIs`)
* **Co dává smysl:**
  * **Korelace NQ a ES na klíčových úrovních (Session H/L, HTF FVG, NDOG):** Vysvětluje, proč jedno aktivum někdy těsně nedosáhne na FVG/likviditu a přesto se rozjede (protože druhé aktivum už úroveň splnilo).
  * **SMT na Take Profitu + alert na druhém aktivu:** Velmi praktický nástroj pro řízení pozice – chrání zisk před obratem těsně před TP.
  * **Filtr proti šumu:** Brát SMT jen na hlavních úrovních a vždy vyžadovat LTF potvrzení (IFVG/MSS), nikdy nevstupovat jen na samotné SMT.
* **Co brát s rezervou:**
  * *„Aktivum, které nevybere High/Low, vždy doručí pohyb rychleji“:* Je to užitečný ukazatel relativní síly, ale není to absolutní pravidlo (NQ má vyšší volatilitu než ES a občas ho i tak předběhne). Vstupujte tam, kde máte čistý LTF setup.
  * *Mikro-SMT na 1m:* Divergence mezi NQ a ES vznikají při běžném obchodování velmi často (např. pohyb technologických akcií vs. zbytek trhu) – bez návaznosti na HTF úroveň jde o šum.

### Epizoda 10: Daily Bias a Draw on Liquidity (`VKiTAiQHZBQ`)
* **Co dává smysl:**
  * **3-otázkový rámec pro Daily Bias** (Odkud doručuje? Co respektuje/nerespektuje? Kam míří?) – pevný, opakovatelný proces aplikovatelný fraktálně na HTF i LTF.
  * **„If–Then“ podmínkový přístup + Neutral Bias:** Řeší dřívější mezeru s konsolidací – při pendlování mezi dvěma HTF FVG se neobchoduje, dokud trh jednu tělem nezneplatní.
  * **Reakce místo predikce:** *Předpoklad → Potvrzení podmínky → Exekuce* + pravidlo nevstupovat hned na dně impulsu po IFVG, ale počkat na vybalancování LTF rozsahu k `0.5`.
  * **IFVG vs. CISD:** Primárně používat IFVG, CISD jen jako zálohu v *choppy* dnech bez čistých FVG.
* **Co brát s rezervou:**
  * *Marketingový hype („16 z 18 výher“):* Neplést si promo na Discord s realistickou statistikou tradingu.
  * *„Velikost FVG mezery nehraje roli“ (`[03:09–03:13]`):* Na Forexu (`EURUSD`) jsou 1-pipové mikro-FVG na nízkých timeframech nespolehlivé kvůli rozdílným spreadům brokerů – preferovat čisté, zřetelné FVG.

### Epizoda 11: Risk Management (`v2A5hljm6z0`)
* **Co dává smysl:**
  * **Dynamický výpočet velikosti pozice podle SL** + zaokrouhlování mírně **pod** cílové % riziko (kvůli spreadu, komisím a skluzu).
  * **Technický důvod pravidla „1 výhra = konec dne“ (AMD):** Po distribuci do cílové likvidity následuje akumulace (*chop*), kde další obchody zbytečně odevzdávají zisk.
  * **Pravidlo „2 ztráty = konec dne“** (chrání účet i psychiku, když je denní bias špatně) a **cíl na Draw on Liquidity** (`1:1` až `1:3` místo honění nereálných `1:10`).
  * **Budování bufferu na prop účtu** před prvním výběrem.
* **Co brát s rezervou:**
  * *„Riskovat 1 % nebo více v eval fázi“ (`[07:35–08:47]`):* Při 4% max drawdownu stačí 4 ztráty v řadě ke spálení účtu, což se statisticky stane i ziskovému systému. Bezpečnější a dlouhodobě udržitelnější je držet se **`0.5 %`** (max `1 %`).
  * *Futures výpočet (minis/micros):* Pro náš obchodovaný **`EURUSD`** se místo minis/micros počítá přesná velikost lotu (na `0.01` lotu) podle šířky SL v pipech.

---

## 3. Otevřené otázky pro další videa
- Jak odlišit hlavní strukturální swing od interní likvidity (*inducement*)?
- Jaké jsou přesné **vstupní modely** (kombinace pravidel do finálního checklistu – slíbeno v příštím díle)?
