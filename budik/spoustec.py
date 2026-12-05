"""Spouští `claude -p` (SPEC 6). Po doběhnutí se čte výhradně očekávaný JSON.

`python -m budik.spoustec --ranni`  zkušební ranní příprava na dnešních datech (stojí předplatné)
"""
import argparse
import csv
import json
import os
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

from .config import KOREN, PRAHA, VYSTUPY, nacti_config

STAVY_SIGNALU = ("NIC", "CEKAT", "ANO", "NE", "CHYBA")
OCEKAVANE = {"ranni-priprava": ("plan.json", "urovne.json"), "setup": ("signal.json",),
             "denni-review": ("review.json",), "review-tydne": ("tyden.json",)}


class Beh:
    """Jedno spuštění skillu. Neblokuje: `hotovo()` volat opakovaně, nebo `pockej()`.

    `koren` = složka, ve které Claude běží (projekt, v replay izolovaná kopie).
    `slozka` = kde vznikají očekávané soubory a claude-log.json.
    """

    def __init__(self, skill: str, slozka: Path, config: dict, koren: Path = KOREN, dodatek: str = "",
                 spotreba: Path | None = None, popen=subprocess.Popen):
        self.skill, self.slozka, self.koren = skill, Path(slozka), Path(koren)
        self.spotreba = spotreba or KOREN / "journal" / "spotreba.csv"
        self.timeout_s = config["claude"]["timeout_min"] * 60
        self.slozka.mkdir(parents=True, exist_ok=True)
        for nazev in OCEKAVANE.get(skill, ()):      # starý výsledek se nesmí vydávat za nový
            (self.slozka / nazev).unlink(missing_ok=True)
        text = f"Proveď skill .claude/skills/{skill}/SKILL.md."
        if skill == "setup":
            text += (f" SLOZKA={self.slozka.relative_to(self.koren).as_posix()}"
                     " I u verdiktu NIC a CEKAT vyplň v analytik.json pole kratke_proc (proč nevstupovat).")
        if dodatek:
            text += " " + dodatek
        self.prikaz = [shutil.which("claude") or "claude", "-p", text, "--output-format", "json",
                       "--model", config["claude"]["model_hlavni_chat"],
                       "--setting-sources", "project",          # bez osobních pluginů a hooků (šetří předplatné)
                       "--settings", str(self.koren / ".claude" / "settings.json"),
                       "--strict-mcp-config", "--no-chrome", "--permission-prompts", "none",
                       "--disallowedTools", "WebFetch", "WebSearch"]
        prostredi = {k: v for k, v in os.environ.items()
                     if k != "ANTHROPIC_API_KEY" and not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))
                     or k == "CLAUDE_CODE_OAUTH_TOKEN"}
        venv = KOREN / ".venv" / ("Scripts" if os.name == "nt" else "bin")
        prostredi |= {"PATH": f"{venv}{os.pathsep}{prostredi.get('PATH', '')}", "PYTHONIOENCODING": "utf-8",
                      "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
        self.vystup = self.slozka / "claude-vystup.tmp"
        self.chyby = self.slozka / "claude-chyby.tmp"
        self.start = time.monotonic()
        with open(self.vystup, "wb") as o, open(self.chyby, "wb") as e:
            self.proces = popen(self.prikaz, cwd=self.koren, env=prostredi, stdin=subprocess.DEVNULL,
                                stdout=o, stderr=e)
        self.vysledek = None

    def hotovo(self) -> dict | None:
        if self.vysledek is not None:
            return self.vysledek
        kod = self.proces.poll()
        if kod is None:
            if time.monotonic() - self.start <= self.timeout_s:
                return None
            _zabij(self.proces)
            return self._uzavri(f"timeout {self.timeout_s // 60} min")
        return self._uzavri(None if kod == 0 else f"claude skončil s kódem {kod}")

    def pockej(self, krok_s: float = 2) -> dict:
        while (v := self.hotovo()) is None:
            time.sleep(krok_s)
        return v

    def _uzavri(self, chyba: str | None) -> dict:
        trvani = round(time.monotonic() - self.start)
        surovy = self.vystup.read_text(encoding="utf-8", errors="replace")
        try:
            log = json.loads(surovy)
        except ValueError:
            log = {"surovy_vystup": surovy[-4000:]}
        stderr = self.chyby.read_text(encoding="utf-8", errors="replace")[-2000:]
        if chyba and stderr.strip():
            chyba += f": {stderr.strip()[-300:]}"
        chyba = chyba or (f"claude hlásí chybu: {str(log.get('result'))[:300]}" if log.get("is_error") else None)
        chyba = chyba or zkontroluj(self.skill, self.slozka)
        spotreba = shrn_spotrebu(log)
        _json(self.slozka / "claude-log.json", log | {"trvani_s": trvani, "skill": self.skill, "chyba_budiku": chyba})
        self.vystup.unlink(missing_ok=True)
        self.chyby.unlink(missing_ok=True)
        self.vysledek = {"ok": chyba is None, "chyba": chyba, "trvani_s": trvani, **spotreba,
                         "zamitnuta_opravneni": log.get("permission_denials") or []}
        _zapis_spotrebu(self.spotreba, self.skill, self.slozka, self.vysledek)
        return self.vysledek


def _zabij(proces) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proces.pid)], capture_output=True)
    else:
        proces.kill()
    proces.wait(timeout=30)


def _json(cesta: Path, obsah) -> None:
    cesta.write_text(json.dumps(obsah, ensure_ascii=False, indent=2), encoding="utf-8")


def zkontroluj(skill: str, slozka: Path) -> str | None:
    """None = očekávané soubory existují a mají správný tvar."""
    for nazev in OCEKAVANE.get(skill, ()):
        try:
            obsah = json.loads((slozka / nazev).read_text(encoding="utf-8-sig"))
        except OSError:
            return f"chybí {nazev}"
        except ValueError as e:
            return f"{nazev} není platný JSON: {e}"
        if nazev == "signal.json" and obsah.get("stav") not in STAVY_SIGNALU:
            return f"signal.json: neznámý stav {obsah.get('stav')!r}"
        if nazev == "signal.json" and obsah.get("stav") == "CHYBA":
            return f"tým hlásí chybu: {obsah.get('chyba')}"
        if nazev == "plan.json" and not obsah.get("verdikt_dne"):
            return "plan.json: chybí verdikt_dne"
        if nazev == "urovne.json" and not (isinstance(obsah, list) and all(
                {"cena", "strana", "nazev"} <= set(u) for u in obsah)):
            return "urovne.json: špatný tvar"
    return None


def shrn_spotrebu(log: dict) -> dict:
    """Cena je přepočet na API ceník (na předplatném se neplatí, slouží k porovnání spotřeby)."""
    modely = {}
    for model, u in (log.get("modelUsage") or {}).items():
        modely[model] = {"vstup": u.get("inputTokens", 0), "vystup": u.get("outputTokens", 0),
                         "cache_cteni": u.get("cacheReadInputTokens", 0),
                         "cache_zapis": u.get("cacheCreationInputTokens", 0),
                         "usd": round(u.get("costUSD", 0), 4)}
    return {"usd": round(log.get("total_cost_usd") or 0, 4), "modely": modely}


def _zapis_spotrebu(cesta: Path, skill: str, slozka: Path, v: dict) -> None:
    novy = not cesta.exists()
    cesta.parent.mkdir(parents=True, exist_ok=True)
    ted = datetime.now(PRAHA)
    soucet = {k: sum(m[k] for m in v["modely"].values()) for k in ("vstup", "vystup", "cache_cteni", "cache_zapis")}
    with open(cesta, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if novy:
            w.writerow(["datum", "cas", "skill", "slozka", "trvani_s", "usd", *soucet, "chyba"])
        w.writerow([f"{ted:%Y-%m-%d}", f"{ted:%H:%M}", skill, slozka.name, v["trvani_s"], v["usd"],
                    *soucet.values(), v["chyba"] or ""])


def main() -> None:
    from . import grafy, kalendar
    from .data import vytvor_zdroj

    parser = argparse.ArgumentParser(description="Zkouška spuštění týmu")
    parser.add_argument("--ranni", action="store_true", required=True, help="ranní příprava na dnešních datech")
    parser.parse_args()
    config = nacti_config()
    ted = datetime.now(PRAHA)
    datum = ted.date().isoformat()
    zdroj = vytvor_zdroj(config)
    try:
        for par in config["data"]["pary"]:
            zdroj.aktualizuj(par)
    finally:
        zdroj.odpoj()
    kal = kalendar.obnov(config, ted)
    data = grafy.priprav_data(zdroj.sklad, ted, config)
    grafy.balik_rano(VYSTUPY / "rano" / datum, data, ted, config, kal)
    den = KOREN / "journal" / datum
    print(f"Data připravená ({ted:%H:%M}). Spouštím claude -p (několik minut)…", flush=True)
    v = Beh("ranni-priprava", den, config).pockej()
    print(json.dumps(v, ensure_ascii=False, indent=2))
    if v["ok"]:
        print((den / "plan.json").read_text(encoding="utf-8"))
        print((den / "urovne.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
