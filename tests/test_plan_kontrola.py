from budik.plan_kontrola import zkontroluj

HTF = {"fvg": [{"tf": "D1", "od": 1.08441, "do": 1.08524, "stav": "NEDOTČENÁ od vzniku"}]}


def plan(**x):
    p = {"verdikt_dne": "OBCHODOVAT", "bias": "MEDVEDI", "if_then": "a", "dol": "b", "pravidla": [{"bod": "3.1", "proc": "x"}],
         "invalidace": "1H close nad 1.08365", "po_vybrani_cile": "bez obchodu", "bias_mss_1h": "1H MSS dolů 02:00",
         "vcera": {"co_trh_udelal": "x", "co_plati_dnes": "y"}, "telegram": "Plán. Invalidace: 1H close nad 1.08365"}
    return p | x


def test_ok():
    assert zkontroluj(plan(), HTF) == []


def test_chybi_pole():
    assert len(zkontroluj(plan(invalidace="", po_vybrani_cile="", vcera=None, bias_mss_1h=""), HTF)) == 4


def test_telegram_musi_mit_invalidaci_doslova():
    assert any("doslova" in c for c in zkontroluj(plan(telegram="bias padá po 1H nad 1.08365"), HTF))


def test_neutralni_bias_nepotrebuje_mss():
    assert zkontroluj(plan(bias="NEUTRALNI", bias_mss_1h=""), HTF) == []


def test_respektovana_fvg_musi_sedet_s_daty():
    spatne = plan(fvg_pouzite=[{"tf": "D1", "od": 1.08441, "do": 1.08524, "stav": "TESTOVANÁ 1× respektovaná"}])
    assert any("neodpovídá" in c for c in zkontroluj(spatne, HTF))
    dobre = plan(fvg_pouzite=[{"tf": "D1", "od": 1.08441, "do": 1.08524, "stav": "NEDOTČENÁ od vzniku"}])
    assert zkontroluj(dobre, HTF) == []
    assert any("není v htf.json" in c for c in zkontroluj(plan(fvg_pouzite=[{"tf": "4H", "od": 1, "do": 2, "stav": "x"}]), HTF))


def test_riziko_podle_red_folder():
    def vadi(riziko, okna):
        return any("max_riziko_pct" in c for c in zkontroluj({"max_riziko_pct": riziko, "zakazana_okna": okna}, {}))

    okna = [["14:00", "14:40", "USD CPI"]]
    assert not vadi(1.0, []) and not vadi(0.5, okna)
    assert vadi(0.5, []) and vadi(1.0, okna)
