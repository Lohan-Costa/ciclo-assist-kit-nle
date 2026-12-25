"""Fechar a janela com trabalho em andamento: avisar e deixar escolher (autor, 2026-12-24)."""

import json
from types import SimpleNamespace

import pytest

from cicloassist.servico import andamento, aplicativo, http, pendencias, rotas, tarefas, turno  # noqa: F401


@pytest.fixture(autouse=True)
def parado(monkeypatch):
    monkeypatch.setattr(turno, "atual", lambda: None)
    monkeypatch.setattr(tarefas, "atual", lambda: None)
    monkeypatch.setattr(pendencias, "para_mostrar", lambda: [])
    monkeypatch.setattr(andamento, "_tarefas", {})


def test_parado_nao_ha_o_que_avisar():
    assert aplicativo.trabalhos() == [] and aplicativo.ocupado() is False


def test_cada_tipo_de_trabalho_aparece(monkeypatch):
    monkeypatch.setattr(turno, "atual", lambda: object())
    monkeypatch.setattr(tarefas, "atual", lambda: tarefas.Tarefa("1", "varredura", "DIARIA 03"))
    monkeypatch.setattr(pendencias, "para_mostrar", lambda: [
        SimpleNamespace(estado="executando", rotulo="Separar as falas", ferramenta="separar_falas"),
        SimpleNamespace(estado="aberta", rotulo="Esperando o clique", ferramenta="x")])
    with andamento.rodando("tarefa-01", "Importar no Premiere"):
        frases = aplicativo.trabalhos()
    assert len(frases) == 4 and aplicativo.ocupado()
    texto = " | ".join(frases)
    for pedaco in ("chat", "DIARIA 03", "Separar as falas", "Importar no Premiere"):
        assert pedaco in texto
    assert "Esperando o clique" not in texto, "cartão aberto espera sem prazo: não segura o fechamento"


def test_tarefa_terminada_nao_segura(monkeypatch):
    monkeypatch.setattr(tarefas, "atual", lambda: tarefas.Tarefa("1", "varredura", estado="pronta"))
    with andamento.rodando("tarefa-02", "Mover"):
        pass
    assert aplicativo.trabalhos() == []


def test_a_rota_so_atende_o_painel():
    fn, exige = http.ROTAS[("GET", "/app/trabalhos")]
    assert exige is True
    assert json.loads(fn(http.Pedido("GET", "/app/trabalhos", {}, b"")).corpo) == {"trabalhos": []}
