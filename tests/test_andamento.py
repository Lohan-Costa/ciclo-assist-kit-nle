"""A barra e o PÂNICO (autor, 2026-11-29): a tarefa relata o andamento por passos reais e para no ponto seguro."""

import json
import threading
import time

from cicloassist.carta import anexar
from cicloassist.servico import andamento as A
from cicloassist.servico import http
from cicloassist.servico import rotas  # noqa: F401
from cicloassist.servico import rotas_carta as RC


def test_a_tarefa_anda_e_termina():
    with A.rodando("tarefa-1", "Mandando") as t:
        A.passo("masters", 3, 10)
        assert A.foto("tarefa-1")["fracao"] == 0.3
    assert t.estado == "pronta" and A.foto("tarefa-1")["feito"] == 3


def test_sem_total_nao_ha_fracao():
    with A.rodando("tarefa-2", "x"):
        A.passo("lendo a bin")
        assert A.foto("tarefa-2")["fracao"] is None      # nada de 0 % parado


def test_sem_id_nada_e_registrado():
    with A.rodando(None, "x") as t:
        A.passo("a", 1, 2)
        A.conferir()
    assert t is None
    with A.rodando("../../etc", "x") as t:                 # id que vira caminho: recusado
        pass
    assert t is None


def test_cancelar_para_no_ponto_seguro_e_o_que_entrou_fica(monkeypatch):
    feitos = []
    monkeypatch.setattr(anexar, "_sondar", lambda a, conta: feitos.append(a) or None)
    clipes = [type("C", (), {"arquivos": [f"/x/{i}.mxf"], "por_tipo": {}})() for i in range(5)]

    def no_meio(a, conta):
        feitos.append(a)
        if len(feitos) == 2:
            A.cancelar("tarefa-3")
    monkeypatch.setattr(anexar, "_sondar", no_meio)
    with A.rodando("tarefa-3", "Mandando") as t:
        anexar.mandar_do_avid(None, "", clipes)
    assert len(feitos) == 2 and t.estado == "cancelada"


def test_as_rotas_da_tarefa(monkeypatch):
    pronto = threading.Event()

    def devagar(pedido):
        A.passo("masters", 1, 4)
        pronto.wait(5)
        A.conferir()
        return http.Resposta.de_json({"ok": True})

    th = threading.Thread(target=lambda: caixa.append(
        RC._com_tarefa(http.Pedido("POST", "/x", {}, json.dumps({"tarefa": "tarefa-4"}).encode()), "t", devagar)))
    caixa: list = []
    th.start()
    for _ in range(50):
        if A.foto("tarefa-4"):
            break
        time.sleep(0.02)
    r = http.chamar_como_agente("POST", "/carta/tarefa", {"id": "tarefa-4"})
    assert r["tarefa"]["feito"] == 1 and r["tarefa"]["de"] == 4
    r = http.chamar_como_agente("POST", "/carta/tarefa/cancelar", {"id": "tarefa-4"})
    assert r["tarefa"]["estado"] == "cancelando"
    pronto.set()
    th.join(5)
    final = json.loads(caixa[0].corpo)
    assert final["cancelado"] is True and final["tarefa"]["estado"] == "cancelada"


def test_cancelado_nao_inventa_referencia_offline(monkeypatch):
    """A passada offline (o master sem mídia de uma timeline) não roda depois do Cancelar (medido 2026-11-29: 61 de 104
    masters da PRODA_CORTE viravam OFFLINE)."""
    from cicloassist.carta import itens as I

    chamadas = []

    class C:
        def __init__(self, faltam):
            self.sem_referencia = {"T": faltam} if faltam else {}
            self.novos, self.ja_estavam, self.angulos = [], [], []
            self.recusados, self.avisos, self.repetidas, self.a_decidir = {}, {}, {}, {}

    def do_avid(*a, offline=False, **k):
        chamadas.append(offline)
        return C(["m1", "m2"])
    monkeypatch.setattr(I, "do_avid", do_avid)
    monkeypatch.setattr(RC, "_clipes_do_avid", lambda *a, **k: [])
    monkeypatch.setattr(RC._anexar, "mandar_do_avid", lambda *a, **k: (A.cancelar("tarefa-5"), anexar.Conta())[1])
    soma = I.ContaItens()
    with A.rodando("tarefa-5", "x"):
        RC.mandar_itens_da_bin(None, "", "b.avb", {"t"}, RC._conta(anexar.Conta()), soma)
    assert chamadas == [False] and soma.sem_referencia == {"T": ["m1", "m2"]}
