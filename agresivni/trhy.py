"""Trhy v MT5: najde názvy symbolů u brokera, uloží jejich specifikaci (pro loty) a stáhne 1m svíčky.

`python -m agresivni --symboly` vypíše, co broker má a pod jakým názvem.
Jen čte data z terminálu, žádné obchodní příkazy.
"""
from datetime import date, datetime, timedelta, timezone

from budik.config import nacti_config as nacti_config_budiku
from budik.data import Sklad

from . import nastaveni

POLE_SPECIFIKACE = ("trade_tick_value", "trade_tick_size", "trade_contract_size", "volume_min", "volume_step",
                    "volume_max", "digits", "currency_profit", "spread", "point")


def najdi_symbol(kandidati: list[str], nazvy: list[str]) -> str | None:
    """Přesná shoda, jinak nejkratší název, který kandidátem začíná (XAUUSD → XAUUSD.r)."""
    velke = {n.upper(): n for n in nazvy}
    for k in kandidati:
        if k.upper() in velke:
            return velke[k.upper()]
    for k in kandidati:
        shody = sorted((n for n in nazvy if n.upper().startswith(k.upper())), key=len)
        if shody:
            return shody[0]
    return None


class Mt5Trhy:
    """Připojení k MT5 přes zdroj konzervativního budíku (stejné převody času serveru)."""

    def __init__(self, config: dict, sklad: Sklad | None = None):
        from budik.data import ZdrojMT5

        self.config = config
        budik_cfg = nacti_config_budiku()
        zaklad = {"data": budik_cfg["data"] | {"mt5_symboly": {}}}
        self.zdroj = ZdrojMT5(zaklad, sklad)
        self.zdroj.pripoj()
        self.mt5 = self.zdroj.mt5
        nazvy = [s.name for s in (self.mt5.symbols_get() or [])]
        self.mapa, self.chybi = {}, []
        for symbol, t in config["trhy"].items():
            nalez = najdi_symbol(t["kandidati"], nazvy)
            if nalez:
                self.mapa[symbol] = nalez
                self.mt5.symbol_select(nalez, True)
            else:
                self.chybi.append(symbol)
        self.zdroj.symboly = self.mapa

    @property
    def sklad(self) -> Sklad:
        return self.zdroj.sklad

    def specifikace(self) -> dict:
        spec = {}
        for symbol, nazev in self.mapa.items():
            info = self.mt5.symbol_info(nazev)
            if info is None:
                continue
            spec[symbol] = {"mt5_nazev": nazev} | {p: getattr(info, p, None) for p in POLE_SPECIFIKACE}
        return spec

    def stahni(self, od: datetime, do: datetime, vypis=print) -> list[str]:
        """Doplní sklad o svíčky od `od` do `do` pro všechny nalezené trhy. Vrátí trhy, které selhaly."""
        selhalo = []
        for symbol in self.mapa:
            try:
                prvni = self.sklad.db.execute("SELECT MIN(cas), MAX(cas) FROM m1 WHERE par=?", (symbol,)).fetchone()
                if prvni[0] is None or prvni[0] > od.timestamp() + 3600:
                    self.sklad.uloz(symbol, self.zdroj.stahni(symbol, od, do))
                else:
                    self.zdroj.aktualizuj(symbol, dni=(datetime.now(timezone.utc) - od).days + 1)
            except Exception as chyba:              # jeden trh nesmí shodit ostatní
                vypis(f"  {symbol}: data se nepodařilo stáhnout ({chyba}) – trh vynechávám")
                selhalo.append(symbol)
        return selhalo

    def odpoj(self) -> None:
        self.zdroj.odpoj()


def nacti_data(config: dict, dny: list[date], vypis=print, sklad: Sklad | None = None) -> tuple[dict, dict, list[str]]:
    """Stáhne data z MT5 (když jde) a vrátí ({symbol: 1m DataFrame}, specifikace, varování)."""
    od = datetime.combine(min(dny), datetime.min.time(), timezone.utc) - timedelta(days=35)
    do = min(datetime.combine(max(dny) + timedelta(days=1), datetime.min.time(), timezone.utc),
             datetime.now(timezone.utc))
    varovani, spec = [], nastaveni.nacti_json(nastaveni.SPECIFIKACE, {}) or {}
    try:
        mt5 = Mt5Trhy(config, sklad)
        try:
            for s in mt5.chybi:
                varovani.append(f"{s}: broker nemá žádný z názvů {config['trhy'][s]['kandidati']} – vynechávám")
            spec |= mt5.specifikace()
            nastaveni.zapis_json(nastaveni.SPECIFIKACE, spec)
            for s in mt5.stahni(od, do, vypis):
                varovani.append(f"{s}: stažení dat selhalo")
            sklad = mt5.sklad
        finally:
            mt5.odpoj()
    except Exception as chyba:
        varovani.append(f"MT5 nedostupné ({chyba}) – beru jen uložená data")
        sklad = sklad or Sklad()
    data = {}
    for symbol in config["trhy"]:
        df = sklad.nacti(symbol, od, do)
        if not df.empty:
            data[symbol] = df
    return data, spec, varovani


def vypis_symboly(config: dict) -> None:
    mt5 = Mt5Trhy(config)
    try:
        print("Trh      → symbol u brokera")
        for symbol in config["trhy"]:
            print(f"  {symbol:7} → {mt5.mapa.get(symbol, '— nenalezeno (uprav kandidati v config/agresivni.yaml)')}")
        spec = mt5.specifikace()
        nastaveni.zapis_json(nastaveni.SPECIFIKACE, spec)
        print(f"\nSpecifikace (hodnota bodu, krok lotu) uložena do {nastaveni.SPECIFIKACE}")
        for s, x in spec.items():
            print(f"  {s:7} tick {x['trade_tick_size']} = {x['trade_tick_value']} {x.get('currency_profit')}, "
                  f"lot min {x['volume_min']} krok {x['volume_step']}")
    finally:
        mt5.odpoj()


def pokryti(data: dict, den: date) -> dict[str, str]:
    """Od–do svíček v přehrávaném dni (čas Praha) pro každý trh; prázdný den = trh ten den nejede."""
    vysledek = {}
    for symbol, df in data.items():
        mistni = df.index.tz_convert(nastaveni.PRAHA)
        dnes = mistni[mistni.date == den]
        vysledek[symbol] = f"{dnes[0]:%H:%M}–{dnes[-1]:%H:%M}" if len(dnes) else "žádná data"
    return vysledek


def jen_obchodovane(data: dict, den: date, min_svicek: int = 120) -> dict:
    """Trhy, které mají v přehrávaném dni aspoň `min_svicek` minut dat (o víkendu jen krypto)."""
    vysledek = {}
    for symbol, df in data.items():
        mistni = df.index.tz_convert(nastaveni.PRAHA)
        if (mistni.date == den).sum() >= min_svicek:
            vysledek[symbol] = df
    return vysledek

