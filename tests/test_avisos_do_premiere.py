"""A vigia dos diálogos do Premiere (`nle/premiere/avisos.py`): o andamento pelo TÍTULO, a decisão que não se escolhe,
o catálogo."""

import numpy as np
import pytest

from cicloassist.avid import avisos as base
from cicloassist.nle.premiere import avisos as A


@pytest.mark.parametrize("titulo, esperado", [
    ("Rendering : 31.16%", ("Rendering", 0.3116)),        # MEDIDO (27.0.0 Windows, 30/11)
    ("Rendering : 3.79%", ("Rendering", 0.0379)),
    ("Exporting : 100%", ("Exporting", 1.0)),
    ("Save project", None), ("", None), ("Adobe Premiere", None),
])
def test_andamento_pelo_titulo(titulo, esperado):
    r = A.andamento_do_titulo(titulo)
    if esperado is None:
        assert r is None
    else:
        assert r[0] == esperado[0] and abs(r[1] - esperado[1]) < 1e-6


def test_o_catalogo_do_premiere_decisoes_e_andamento():
    cat = base.catalogo(A.PASTA)
    nomes = {e.nome: e for e in cat}
    assert {"salvar_projeto", "apagar_render", "abrindo_projeto"} <= set(nomes)
    assert nomes["abrindo_projeto"].so_titulo and nomes["abrindo_projeto"].especial == "andamento"
    for e in cat:
        assert e.foto() is not None and e.foto().shape == (e.altura, e.largura)
        if e.nome == "pesquisa_da_adobe":       # a ÚNICA que a vigia clica (Cancel; o autor autorizou em 2026-12-24)
            assert e.clique and e.acao.startswith("Cancel")
        else:
            assert e.especial in ("decisao", "andamento") and e.clique is None      # a vigia NUNCA escolhe por eles
        assert base.reconhecer(e.foto(), e.titulo, cat) is e


def test_a_decisao_e_dita_uma_vez_e_nada_e_clicado(monkeypatch):
    cat = base.catalogo(A.PASTA)
    salvar = next(e for e in cat if e.nome == "salvar_projeto")
    monkeypatch.setattr(A, "_dialogos", lambda: [(7, "", (0, 0, salvar.largura, salvar.altura))])
    monkeypatch.setattr(A, "_principal", lambda: 1)
    monkeypatch.setattr(A._janela, "habilitada", lambda h: h == 7)
    monkeypatch.setattr(base, "foto_da_janela", lambda h: salvar.foto())
    monkeypatch.setattr(A.maos, "msg_clicar", lambda *a: pytest.fail("a vigia não escolhe numa decisão"))
    ditos = []
    v = A.Vigia("teste", lambda f, fr=None, d="": ditos.append(f))
    v.passada()
    v.passada()
    assert v.decisoes == [{"nome": "salvar_projeto", "acao": salvar.acao}] and len(ditos) == 1


@pytest.mark.parametrize("titulo, ret, esperado", [
    ("Open Project", (707, 414, 1213, 605), True),           # MEDIDO, 506×191
    ("Save Project", (707, 414, 1213, 605), True),
    ("Importing", (700, 400, 1332, 639), True),                # a mesma forma a 125 %
    ("", (707, 414, 1213, 605), False),                        # sem título: pode ser a DECISÃO
    ("Save project", (703, 361, 1217, 659), False),            # outra forma (514×298)
])
def test_a_forma_do_progresso(titulo, ret, esperado):
    assert A.e_progresso(titulo, ret) is esperado
