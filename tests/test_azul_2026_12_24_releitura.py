"""A releitura do azul de 24/12: o que o conserto deixou passar. Nada aqui toca em rede, NLE ou pasta do editor."""
from __future__ import annotations

import json

import pytest

from tests.test_azul_2026_12_24_ia import FEITO, _esperar, _pedir, _rpc, limpo  # noqa: F401 — `limpo` é o autouse

#: nenhum pedaço é caminho de rede; juntos, são `//atacante.example/s`
PARTES = {"parametros": {"p": "/atacante.example/s"},
          "passos": [{"id": "c", "op": "converter_para_opatom", "args": {"projeto": "P", "pasta": "/{p}"}}]}


def test_o_caminho_de_rede_montado_por_pedacos_nao_roda():
    from cicloassist.servico import arrastados, fluxo
    assert not arrastados.rede_nos_argumentos(PARTES)                # o plano, como veio, não o mostra
    f = fluxo.criar({"nome": "X", **PARTES})
    fluxo.iniciar(f.id)
    f = _esperar()
    assert not FEITO and f.passos[0].estado == "falhou" and "rede" in f.passos[0].motivo


@pytest.mark.parametrize("campo", ["conferir", "previa"])
def test_nem_a_conferencia_antes_do_cartao_o_ve(monkeypatch, campo):
    import dataclasses

    from cicloassist.mcp.registro import FERRAMENTAS
    vistos = []
    f = FERRAMENTAS["converter_para_opatom"]
    monkeypatch.setitem(FERRAMENTAS, f.nome, dataclasses.replace(f, **{campo: lambda **a: vistos.append(a) or ""}))
    r, p = _pedir("executar_fluxo", {"plano": {"nome": "X", **PARTES}})
    assert r["behavior"] == "deny" and "rede" in r["message"] and p is None and not vistos


def test_a_rede_que_o_editor_deu_continua_rodando_no_fluxo():
    from cicloassist.servico import arrastados, fluxo
    arrastados.autorizar("\\\\nas\\producao\\D01")
    f = fluxo.criar({"nome": "X", "parametros": {"p": "\\\\nas\\producao\\D01"},
                     "passos": [{"id": "c", "op": "converter_para_opatom", "args": {"projeto": "P", "pasta": "{p}"}}]})
    fluxo.iniciar(f.id)
    assert _esperar().estado == "pronto" and FEITO


def test_ler_a_arvore_pelo_agente_nao_move_arquivo(tmp_path):
    from cicloassist.carta import projeto
    from cicloassist.servico import config, rotas_carta
    from cicloassist.servico.http import Pedido
    raiz = tmp_path / "PROJ"
    raiz.mkdir()
    projeto.novo(raiz, "Teste", "25")
    config.gravar_estado({"carta_projetos": [str(raiz)]})
    solto = raiz / "solto.txt"
    solto.write_text("x")
    corpo = {"raiz": str(raiz), "abrindo": True}
    for papel in ("chat", "externo"):
        assert json.loads(_rpc("carta_ler", {"rota": "/carta/arvore", "corpo": corpo}, papel))["ok"] and solto.exists(), papel
    rotas_carta.rota_carta_arvore(Pedido("POST", "/carta/arvore", {}, json.dumps(corpo).encode()))
    assert not solto.exists()                                        # a janela segue pondo de lado, e dizendo
