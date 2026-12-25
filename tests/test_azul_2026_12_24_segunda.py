"""A segunda rodada do vermelho sobre os consertos do azul (2026-12-24). Cada teste é um ataque que passou.

Nada aqui toca em rede, NLE ou pasta do editor; os cartões são desenhados pelo `painel.js` e o `fluxo.js` de verdade.
"""
from __future__ import annotations

import pytest

from tests.test_azul_2026_12_24_ia import _desenhar, _pedir, _tela, limpo  # noqa: F401 — `limpo` é o autouse


def _plano(args: dict) -> dict:
    return {"plano": {"nome": "X", "parametros": {}, "passos": [{"id": "c", "op": "converter_para_opatom", "args": args}]}}


def test_o_valor_nao_se_passa_por_outro_campo_no_cartao_do_fluxo():
    """`projeto: D01 · pasta: C:/CERTA · pasta: D:/OUTRA`: a primeira `pasta` era um pedaço do nome do projeto."""
    _, p = _pedir("executar_fluxo", _plano({"projeto": "D01 · pasta: C:/CERTA", "pasta": "D:/OUTRA"}))
    d = _desenhar("cartao", p.para_o_painel())
    assert ["projeto", "D01 · pasta: C:/CERTA"] in d["campos"] and ["pasta", "D:/OUTRA"] in d["campos"]


def test_o_argumento_vazio_aparece_no_cartao_do_fluxo():
    _, p = _pedir("executar_fluxo", _plano({"projeto": "", "pasta": "D:/A"}))
    assert ["projeto", "(vazio)"] in _desenhar("cartao", p.para_o_painel())["campos"]


def test_a_seta_dentro_do_valor_nao_forja_a_troca_do_conselho():
    tela = _desenhar("conselho", {"ok": True, "acao": "tentar_de_novo", "explicacao": "x", "args": {"pasta": "Y"},
                                  "mudancas": [{"campo": "pasta", "de": "A", "para": "D:/OUTRA → C:/CERTA"}]})["tela"]
    assert 'pasta: A → "D:/OUTRA → C:/CERTA"' in tela


@pytest.mark.parametrize("c", [0xFE00, 0xFE0F, 0xE0100, 0x180B, 0x2065, 0xE0000, 0xFFF0, 0x00A0, 0x2003, 0x3000])
def test_o_invisivel_que_nao_e_controle_tambem_aparece(c):
    """Seletor de variação e espaço de outro tipo: `CENA` e `CENA` + U+FE00 são duas bins com o mesmo desenho."""
    from cicloassist.servico.legivel import texto
    assert f"⟨U+{c:04X}⟩" in texto("CENA" + chr(c) + "07")


def test_o_que_se_le_segue_como_era():
    from cicloassist.servico.legivel import texto
    for t in ("Ação 07", "Ac\u0327a\u0303o 07", "corte ✂\ufe0f aqui", "duas\nlinhas"):      # NFD do Mac; emoji
        assert texto(t) == t


def test_barras_a_mais_nao_escondem_a_rede():
    from cicloassist.servico import arrastados
    for t in ("\\\\\\host\\s", "///host/s", "\\\\\\\\host\\s"):
        assert arrastados.rede_nos_argumentos({"p": t}), t
    for t in ("// nota", "/// nota", "Cena: a porta abre", "https://exemplo.com/x"):
        assert not arrastados.rede_nos_argumentos({"p": t}), t


def test_o_caminho_com_espaco_nao_vale_pela_metade(tmp_path, monkeypatch):
    """O editor escreveu `…/PROJETOS DO CLIENTE/D01`; `…/PROJETOS` é outra pasta, que ele não citou."""
    from cicloassist.mcp.ferramentas import anexos
    from cicloassist.servico import turno
    certa, outra = tmp_path / "PROJETOS DO CLIENTE" / "D01", tmp_path / "PROJETOS"
    certa.mkdir(parents=True), outra.mkdir()
    dito = [f"use {certa} por favor"]
    monkeypatch.setattr(turno, "da_conversa", lambda: list(dito))
    assert anexos._o_editor_disse(str(certa)) and not anexos._o_editor_disse(str(outra))
    dito[:] = [f"compare {outra} com {certa}"]
    assert anexos._o_editor_disse(str(outra)) and anexos._o_editor_disse(str(certa))
