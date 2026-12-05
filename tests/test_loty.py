import json
import subprocess

import pytest

from budik import loty
from budik.config import KOREN

USD = {"mena": "USD", "zustatek": 10000.0, "kontrakt": 100000, "min_lot": 0.01, "krok": 0.01}
EUR = USD | {"mena": "EUR"}


def test_usd_ucet():
    v = loty.spocitej(1.08420, 1.08305, 0.5, USD)
    assert (v["loty"], v["riziko_castka"], v["sl_pipy"], v["hodnota_pipu"]) == (0.43, 50.0, 11.5, 10.0)
    assert v["skutecne_riziko"] == 49.45


def test_eur_ucet():
    v = loty.spocitej(1.08420, 1.08305, 0.5, EUR)
    assert v["hodnota_pipu"] == pytest.approx(9.2234, abs=1e-4)
    assert v["loty"] == 0.47 and v["skutecne_riziko"] <= 50


def test_vzdy_dolu_a_presna_hodnota_se_neztrati():
    assert loty.spocitej(1.08000, 1.07000, 0.5, USD)["loty"] == 0.05       # přesně 0,05
    assert loty.spocitej(1.08000, 1.06999, 0.5, USD)["loty"] == 0.04       # 0,0495 → dolů
    assert loty.spocitej(1.08000, 1.09000, 0.5, USD)["loty"] == 0.05       # short


@pytest.mark.parametrize("riziko", [1.01, 2, 0, -0.5])
def test_riziko_mimo_meze(riziko):
    with pytest.raises(ValueError):
        loty.spocitej(1.08420, 1.08305, riziko, USD)


def test_sl_moc_daleko():
    v = loty.spocitej(1.08, 1.03, 0.5, USD | {"zustatek": 500})
    assert v["loty"] == 0 and v["hlaska"] == "SL moc daleko pro toto riziko"


def test_chyba_jako_json(tmp_path, capsys):
    assert loty.main(["--entry", "1.08", "--sl", "1.08", "--riziko", "0.5"], tmp_path / "neni.json") == 1
    assert "chyba" in json.loads(capsys.readouterr().out)


def test_spusteni_jako_agent():
    """Přesně tak, jak to volají agenti: systémový `python` a cesta ke skriptu."""
    prikaz = ["python", "budik/loty.py", "--entry", "1.08420", "--sl", "1.08305", "--riziko", "0.5",
              "--zustatek", "10000"]
    beh = subprocess.run(prikaz, cwd=KOREN, capture_output=True, encoding="utf-8")
    assert beh.returncode == 0, beh.stderr
    assert json.loads(beh.stdout)["sl_pipy"] == 11.5
