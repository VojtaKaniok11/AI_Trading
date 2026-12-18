"""Mechanická kontrola ranního plánu (bez AI): `python -m budik.plan_kontrola journal/<den>/plan.json vystupy/rano/<den>/htf.json`.

Vrací seznam problémů (prázdný = v pořádku). Skill ranni-priprava ho jednou vrátí Analytikovi k opravě.
"""
import json
import sys
from pathlib import Path

POVINNA = ("verdikt_dne", "bias", "if_then", "dol", "pravidla", "telegram")
SLOVO = lambda stav: str(stav).split()[0].upper().rstrip("×")


def _json(cesta) -> dict:
    try:
        return json.loads(Path(cesta).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def zkontroluj(plan: dict, htf: dict) -> list[str]:
    chyby = [f"chybí pole {k}" for k in POVINNA if not plan.get(k)]
    if not str(plan.get("invalidace") or "").strip():
        chyby.append("chybí pole invalidace (jedna věta, jediné místo pravdy)")
    elif str(plan["invalidace"]).strip() not in str(plan.get("telegram") or ""):
        chyby.append("ranní telegram neobsahuje invalidaci doslova (musí být zkopírovaná z pole invalidace)")
    if not str(plan.get("po_vybrani_cile") or "").strip():
        chyby.append("chybí po_vybrani_cile: co platí, když je DOL vybraný dřív, než cena dojde do vstupní zóny")
    vcera = plan.get("vcera")
    if not isinstance(vcera, dict) or not (vcera.get("co_trh_udelal") and vcera.get("co_plati_dnes") or vcera and vcera.get("stav") == "bez review"):
        chyby.append("chybí vcera {den, co_trh_udelal, co_plati_dnes} (nebo {stav: 'bez review'})")
    if plan.get("bias") not in (None, "NEUTRALNI") and not str(plan.get("bias_mss_1h") or "").strip():
        chyby.append("chybí bias_mss_1h: čas a úroveň 1H MSS z htf.json, na kterém bias stojí (bez 1H MSS je bias neutrální)")
    riziko, ocekavane = plan.get("max_riziko_pct"), 0.5 if plan.get("zakazana_okna") else 1.0
    if riziko is not None and riziko != ocekavane:
        chyby.append(f"max_riziko_pct {riziko} má být {ocekavane} (0.5 jen v den s Red Folder, TEAM_RULES 7)")
    existujici = {(f["tf"], round(f["od"], 5), round(f["do"], 5)): f["stav"] for f in htf.get("fvg", [])}
    for f in plan.get("fvg_pouzite") or []:
        klic = (f.get("tf"), round(float(f.get("od", 0)), 5), round(float(f.get("do", 0)), 5))
        if klic not in existujici:
            chyby.append(f"fvg_pouzite {klic}: taková FVG není v htf.json")
        elif SLOVO(f.get("stav")) != SLOVO(existujici[klic]):
            chyby.append(f"fvg_pouzite {klic}: stav '{f.get('stav')}' neodpovídá htf.json ('{existujici[klic][:30]}…')")
    return chyby


def main() -> None:
    plan = _json(sys.argv[1])
    chyby = zkontroluj(plan, _json(sys.argv[2]) if len(sys.argv) > 2 else {}) if plan else ["plan.json chybí nebo je poškozený"]
    print("\n".join(chyby) if chyby else "OK")
    sys.exit(1 if chyby else 0)


if __name__ == "__main__":
    main()
