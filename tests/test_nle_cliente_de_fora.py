"""O cliente MCP de fora (`/externo`) sem turno do app: o editor é o que está ABERTO (PRODUCAO-P, 2026-12-23)."""
import threading

import pytest

from cicloassist import nle
from cicloassist.servico import turno


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    monkeypatch.setattr(nle, "_atual", nle.AVID)
    monkeypatch.setattr(nle, "_cache_aberto", {"quando": 0.0, "valor": None})
    monkeypatch.setattr(turno, "_atual", None)


def _abertos(monkeypatch, premiere, avid):
    monkeypatch.setattr(nle, "_premiere_aberto", lambda: premiere)
    monkeypatch.setattr(nle, "_avid_aberto", lambda: avid)


def test_so_o_premiere_aberto_vira_premiere_e_volta_depois(monkeypatch):
    _abertos(monkeypatch, True, False)
    with nle.do_cliente_de_fora() as qual:
        assert qual == nle.PREMIERE and nle.atual() == nle.PREMIERE
    assert nle.atual() == nle.AVID          # o global não mudou


@pytest.mark.parametrize("premiere,avid,esperado", [(False, True, "avid"), (True, True, "avid"), (False, False, "avid")])
def test_avid_os_dois_ou_nenhum_fica_como_estava(monkeypatch, premiere, avid, esperado):
    _abertos(monkeypatch, premiere, avid)
    with nle.do_cliente_de_fora():
        assert nle.atual() == esperado


def test_os_dois_abertos_respeita_o_global(monkeypatch):
    monkeypatch.setattr(nle, "_atual", nle.PREMIERE)
    _abertos(monkeypatch, True, True)
    with nle.do_cliente_de_fora():
        assert nle.atual() == nle.PREMIERE


def test_com_turno_vivo_do_app_vale_o_do_turno(monkeypatch):
    _abertos(monkeypatch, True, False)
    t = turno.comecar()
    try:
        with nle.do_cliente_de_fora() as qual:
            assert qual is None and nle.atual() == nle.AVID
    finally:
        turno.terminar(t)


def test_outra_thread_nao_ve_o_valor_de_fora(monkeypatch):
    _abertos(monkeypatch, True, False)
    visto = []
    with nle.do_cliente_de_fora():
        th = threading.Thread(target=lambda: visto.append(nle.atual())); th.start(); th.join()
    assert visto == [nle.AVID]


def test_falha_na_deteccao_nao_quebra_o_pedido(monkeypatch):
    def explode():
        raise RuntimeError("ponte")
    monkeypatch.setattr(nle, "_premiere_aberto", explode)
    with nle.do_cliente_de_fora() as qual:
        assert qual is None and nle.atual() == nle.AVID
