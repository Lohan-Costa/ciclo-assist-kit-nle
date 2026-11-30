"""A PORTA da Carta para agentes (autor, 2026-11-29): "botão novo = rota + ferramenta", o token no lugar de imitar a
janela, e o caminho no corpo onde a janela abriria o seletor."""

import json
import re
from pathlib import Path

import pytest

from cicloassist.mcp.ferramentas import carta as F
from cicloassist.servico import http, nucleo
from cicloassist.servico import rotas  # noqa: F401  (registra as rotas)
from cicloassist.servico import rotas_carta as RC

PAGINA = Path(__file__).resolve().parents[1] / "cicloassist" / "painel" / "carta.js"


def test_toda_rota_da_carta_esta_numa_classe_so():
    rotas_ = set(F.rotas_da_carta())
    classes = [F.LEITURA, F.ESCRITA, F.SO_TELA]
    sem = rotas_ - set().union(*classes)
    assert not sem, f"rota da Carta sem classe (leitura/escrita/tela) em mcp/ferramentas/carta.py: {sorted(sem)}"
    assert not (F.LEITURA & F.ESCRITA) and not (F.LEITURA & F.SO_TELA) and not (F.ESCRITA & F.SO_TELA)
    sobra = set().union(*classes) - rotas_
    assert not sobra, f"classificada mas sem rota: {sorted(sobra)}"


def test_todo_botao_da_pagina_tem_rota():
    texto = PAGINA.read_text(encoding="utf-8")
    pedidas = set(re.findall(r'postar\(\s*"(/(?:carta|app/carta)[^"?]*)"', texto))
    assert pedidas, "o padrão do postar mudou: o teste não acha mais os botões"
    existentes = {c for _m, c in F.rotas_da_carta()}
    assert pedidas <= existentes, f"botão sem rota: {sorted(pedidas - existentes)}"


def test_o_token_passa_no_porteiro_e_o_resto_nao():
    p = http.Pedido("POST", "/carta/estado", {http.CABECALHO_DO_AGENTE: nucleo.token()})
    assert http.veio_de_agente(p) and not http.veio_do_painel(p)
    assert not http.veio_de_agente(http.Pedido("POST", "/x", {http.CABECALHO_DO_AGENTE: "errado"}))
    assert not http.veio_de_agente(http.Pedido("POST", "/x", {}))


def test_a_pasta_do_agente_no_lugar_do_seletor(tmp_path, monkeypatch):
    monkeypatch.setattr(RC, "_autorizar", lambda raiz: None)
    vista = []
    monkeypatch.setattr(RC._projeto, "novo", lambda raiz, nome, taxa: vista.append(raiz) or type("P", (), {
        "raiz": Path(raiz), "nome": nome, "taxa": taxa})())
    import cicloassist.servico.seletor as S
    monkeypatch.setattr(S, "escolher", lambda *a, **k: pytest.fail("o agente não pode abrir o seletor"))
    r = http.chamar_como_agente("POST", "/carta/novo", {"nome": "t", "taxa": "24", "pasta": str(tmp_path)})
    assert vista == [str(tmp_path)], r
    for ruim in ("relativa/x", "//servidor/share", str(tmp_path / "nao-existe"), ""):
        r = http.chamar_como_agente("POST", "/carta/novo", {"nome": "t", "taxa": "24", "pasta": ruim})
        assert "pasta" in json.dumps(r, ensure_ascii=False), (ruim, r)


def test_as_ferramentas_respeitam_a_classe():
    assert "carta_fazer" in F.carta_ler("/carta/bin", {})
    assert "carta_ler" in F.carta_fazer("/carta/estado", {})
    assert "janela" in F.carta_fazer("/carta/arrasto/armar", {})
    assert "não existe" in F.carta_ler("/carta/inventada", {})
    cat = json.loads(F.carta_catalogo())
    assert {"/carta/bin", "/carta/mandar", "/carta/premiere/importar"} <= {x["rota"] for x in cat}
    assert all(x["classe"] != "tela" for x in cat)


def test_a_ferramenta_e_o_botao(tmp_path, monkeypatch):
    """`carta_fazer /carta/bin` cria a Carta como o botão: o mesmo handler, o mesmo arquivo."""
    from cicloassist.carta import projeto as P
    proj = P.novo(tmp_path, "t", "24")
    monkeypatch.setattr(RC, "_autorizadas", lambda: [str(proj.raiz)])
    r = json.loads(F.carta_fazer("/carta/bin", {"raiz": str(proj.raiz), "dentro": "", "nome": "PELA PORTA"}))
    assert r.get("ok"), r
    assert (proj.raiz / "PELA PORTA.cartabin").is_file()
