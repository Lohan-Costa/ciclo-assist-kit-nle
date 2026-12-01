"""O arrasto da Carta para a bin do MC — o AAF como ENVELOPE (`carta/arrasto_saida.py`; plano 2026-11-27-carta-bilateral).
Sem MC: o envelope escrito, o armado com prazo, a fonte que ainda não existe (C4) e o soltar sem nada armado."""
from __future__ import annotations

import pytest

from cicloassist.carta import arrasto_saida as A


@pytest.fixture(autouse=True)
def _dados(tmp_path, monkeypatch):
    from cicloassist.servico import config
    monkeypatch.setattr(config, "pasta", lambda: tmp_path)
    A._armado.clear()
    yield


def test_armar_escreve_o_envelope_com_o_nome_senha_e_a_taxa():
    import aaf2
    r = A.armar("/carta", ["id1"], "CORTE 3", "25")
    with aaf2.open(r["arquivo"], "r") as f:
        mobs = list(f.content.mobs)
        assert [m.name for m in mobs] == [r["senha"]]
        assert "CORTE 3 · CARTA " in r["senha"]
        assert str(mobs[0].slots[0].edit_rate) == "25"
    assert A.armado()["senha"] == r["senha"] and A.estado()["fase"] == "armado"


def test_o_armado_vence(monkeypatch):
    A.armar("/carta", ["id1"], "X")
    monkeypatch.setattr(A, "VALIDADE_S", -1)
    assert A.armado() == {}
    assert A.soltou()["ok"] is False                      # nada armado: nenhum trabalho com o MC


def test_sem_o_escritor_da_c4_a_fonte_diz_que_nao_existe():
    with pytest.raises(A.NaoPronto):
        A.fonte("/carta", ["id1"])


def test_a_fonte_de_teste(tmp_path):
    (tmp_path / "carta").mkdir(exist_ok=True)
    (tmp_path / "carta" / "fonte_de_teste.json").write_text('{"bin_seq": "S.avb", "bin_midias": "M.avb"}', encoding="utf-8")
    assert A.fonte("/carta", []) == {"bin_seq": "S.avb", "bin_midias": "M.avb"}


def test_o_mesmo_envelope_para_a_mesma_timeline_mesmo_em_pedidos_juntos(monkeypatch):
    """⛔ (Windows, 2026-11-30) o armar do PASSAR o mouse e o do APERTAR chegavam juntos: dois envelopes, e o serviço
    procurava a senha do 2º enquanto o arrasto levava o 1º ("nenhum NLE importou"). Em fila, o 2º recebe o MESMO."""
    import threading
    import time as _t
    real = A.escrever_envelope

    def lento(*a, **k):
        _t.sleep(0.3)                       # o envelope demora a sair: o 2º pedido chega no meio
        real(*a, **k)
    monkeypatch.setattr(A, "escrever_envelope", lento)
    A._armado.clear()
    saidas = []
    ts = [threading.Thread(target=lambda: saidas.append(A.armar("R", ["t1"], "PRODA_CORTE.00.2"))) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len({s["senha"] for s in saidas}) == 1 and A.armado()["senha"] == saidas[0]["senha"]
    outra = A.armar("R", ["t2"], "C07")                   # outra timeline: envelope novo
    assert outra["senha"] != saidas[0]["senha"]
