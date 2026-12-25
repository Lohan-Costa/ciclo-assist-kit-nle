"""O FECHAR do Premiere e a janela "Salvar projeto" (2026-12-10, Mac, Premiere 26.0.2, 7 projetos abertos): só o da frente
era salvo, o Premiere parou no "Salvar projeto" de outro, modificado, e o encerramento à força foi tentado. Agora: salva
TODOS; com um não salvo, nunca à força; com o Premiere perguntando, para e diz (a resposta é do editor). E a vigia do Mac
conhece a janela (`avisos_do_premiere/mac.json`), pela geometria, sem clicar."""

import pytest

from cicloassist import premiere_app as PA
from cicloassist.nle.premiere import avisos as A
from cicloassist.nle.premiere import ponte


class _Vigia:
    desconhecido = None

    def __init__(self, decisoes=None):
        self.decisoes = list(decisoes or [])

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


@pytest.fixture
def premiere(monkeypatch):
    """Um Premiere de mentira: `estado["vivo"]` cai quando ele sai; `estado["sai"]` diz se o cicloSair o fecha."""
    estado = {"vivo": True, "sai": True, "forca": 0, "chamadas": [], "resposta": None, "decisoes": []}

    def chamar(f, *a, prazo=0.0):
        estado["chamadas"].append(f)
        if f == "cicloSalvarTodos":
            if isinstance(estado["resposta"], Exception):
                raise estado["resposta"]
            return estado["resposta"]
        if f == "cicloSalvar":
            return {"salvo": True, "caminho": "/x/frente.prproj"}
        if f == "cicloSair" and estado["sai"]:
            estado["vivo"] = False
        return {}

    def forca():
        estado["forca"] += 1
        estado["vivo"] = False

    monkeypatch.setattr(ponte, "chamar", chamar)
    monkeypatch.setattr(PA, "processo_vivo", lambda: estado["vivo"])
    monkeypatch.setattr(PA, "_encerrar_a_forca", forca)
    monkeypatch.setattr(PA, "_janela_principal", lambda: 0)
    monkeypatch.setattr(PA, "PRAZO_DE_SAIR_S", 0.0)
    monkeypatch.setattr(PA, "_esquecer_o_projeto", lambda: None)
    monkeypatch.setattr(A, "vigiando", lambda *a, **k: _Vigia(estado["decisoes"]))
    return estado


def test_salva_todos_e_sai(premiere):
    premiere["resposta"] = {"todos": True, "projetos": [{"caminho": "/x/a.prproj", "salvo": True},
                                                       {"caminho": "/x/b.prproj", "salvo": True}]}
    r = PA.fechar()
    assert r["como"] == "quit" and r["salvo"] and premiere["chamadas"][0] == "cicloSalvarTodos"


def test_um_projeto_nao_salvo_nunca_e_encerrado_a_forca(premiere):
    premiere["sai"] = False
    premiere["resposta"] = {"todos": False, "projetos": [{"caminho": "/x/a.prproj", "salvo": True},
                                                        {"caminho": "", "salvo": False, "erro": "projeto sem caminho"}]}
    with pytest.raises(PA.PremiereNaoAbre, match="TODOS os projetos"):
        PA.fechar()
    assert premiere["forca"] == 0


def test_o_premiere_perguntando_para_o_fechar_e_diz(premiere):
    premiere["sai"] = False
    premiere["resposta"] = {"todos": True, "projetos": [{"caminho": "/x/a.prproj", "salvo": True}]}
    premiere["decisoes"] = [{"nome": "salvar_projeto_mac", "acao": "salvar as alterações do projeto antes de fechar"}]
    with pytest.raises(PA.PremiereNaoAbre, match="perguntando .*salvar as alterações.* não fechei à força"):
        PA.fechar()
    assert premiere["forca"] == 0


def test_a_ponte_de_antes_salva_a_frente_mas_nao_garante_os_outros(premiere):
    premiere["sai"] = False
    premiere["resposta"] = ponte.ExtendScriptFalhou("cicloSalvarTodos is not a function")
    with pytest.raises(PA.PremiereNaoAbre, match="TODOS os projetos"):
        PA.fechar()
    assert "cicloSalvar" in premiere["chamadas"] and premiere["forca"] == 0


def test_todos_salvos_e_ele_nao_sai_vai_a_forca(premiere):
    premiere["sai"] = False
    premiere["resposta"] = {"todos": True, "projetos": [{"caminho": "/x/a.prproj", "salvo": True}]}
    assert PA.fechar()["como"] == "forcado" and premiere["forca"] == 1


# ── a vigia do Mac ────────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_vigia_do_mac_reconhece_o_salvar_projeto_pela_geometria():
    cat = A._catalogo_mac()
    assert A.reconhecer_mac("", (767, 394, 1153, 654), cat)["nome"] == "salvar_projeto_mac"   # 386×260, medido
    assert A.reconhecer_mac("", (767, 394, 1167, 664), cat)["nome"] == "salvar_projeto_mac"   # +3,6 % / +3,8 %
    assert A.reconhecer_mac("", (0, 0, 600, 395), cat) is None                                # outro diálogo
    assert A.reconhecer_mac("Salvar", (767, 394, 1153, 654), cat) is None                     # com título: outro


def test_a_vigia_do_mac_diz_a_decisao_e_fotografa_o_desconhecido(monkeypatch):
    monkeypatch.setattr(A, "dialogos_mac", lambda: [(11, "", (767, 394, 1153, 654)), (12, "", (0, 0, 640, 300))])
    monkeypatch.setattr(A, "_foto_desconhecida_mac", lambda n, t: f"/fotos/{n}.png")
    ditos = []
    v = A.Vigia("fechar", lambda f, fr=None, d="": ditos.append(f))
    v.passada_mac()
    v.passada_mac()                                      # a mesma janela não é dita duas vezes
    assert [d["nome"] for d in v.decisoes] == ["salvar_projeto_mac"]
    assert v.desconhecido["foto"] == "/fotos/12.png" and len(ditos) == 2
    assert "responda na tela dele" in ditos[0]


# ── o Premiere que CAIU ao sair, preso ao relatório de erro da Adobe (2026-12-10) ────────────────────────────────────

def test_premiere_caido_e_salvo_o_relatorio_e_fechado(premiere, monkeypatch):
    premiere["sai"] = False
    premiere["resposta"] = {"todos": True, "projetos": [{"caminho": "/x/a.prproj", "salvo": True}]}
    premiere["decisoes"] = [{"nome": "salvar_projeto_mac", "acao": "salvar"}]   # a janela que ficou e não responde
    mortos = []
    monkeypatch.setattr(PA, "relatorios_de_queda", lambda: [] if mortos else [777])
    monkeypatch.setattr(PA.subprocess, "run", lambda cmd, **k: (mortos.append(cmd), premiere.update(vivo=False)))
    r = PA.fechar()
    assert r["como"] == "relatorio_de_queda" and mortos == [["kill", "777"]] and premiere["forca"] == 0


def test_premiere_caido_com_projeto_nao_salvo_nao_mexe_em_nada(premiere, monkeypatch):
    premiere["sai"] = False
    premiere["resposta"] = {"todos": False, "projetos": [{"caminho": "/x/b.prproj", "salvo": False, "erro": "x"}]}
    monkeypatch.setattr(PA, "relatorios_de_queda", lambda: [777])
    monkeypatch.setattr(PA.subprocess, "run", lambda *a, **k: pytest.fail("não podia encerrar nada"))
    with pytest.raises(PA.PremiereNaoAbre, match="caiu ao sair.*Não enviar"):
        PA.fechar()


def test_janela_desconhecida_na_tela_nunca_e_encerrada_a_forca(premiere, monkeypatch):
    """MEDIDO (2026-12-10): o "Salvar projeto" de UM projeto (470×229) não estava no catálogo; o fechar foi à força e o
    Premiere caiu com a janela aberta."""
    premiere["sai"] = False
    premiere["resposta"] = {"todos": True, "projetos": [{"caminho": "/x/a.prproj", "salvo": True}]}

    class _V(_Vigia):
        desconhecido = {"foto": "/f/x.png"}
    monkeypatch.setattr(A, "vigiando", lambda *a, **k: _V())
    monkeypatch.setattr(PA, "relatorios_de_queda", lambda: [])
    with pytest.raises(PA.PremiereNaoAbre, match="não conhece.*não fechei à força"):
        PA.fechar()
    assert premiere["forca"] == 0


def test_a_vigia_do_mac_conhece_as_variantes_do_salvar():
    cat = A._catalogo_mac()
    assert A.reconhecer_mac("", (725, 410, 1195, 639), cat)["nome"] == "salvar_projeto_um_mac"     # 470×229
    assert A.reconhecer_mac("", (0, 0, 502, 255), cat)["especial"] == "andamento"                   # "Salvando projeto"


def test_a_vigia_do_mac_conhece_o_importar_arquivos():
    """2026-12-10: a barra "Importar arquivos…" (390×143, com título) do passo da mídia do Importar da Carta era anotada
    como desconhecida; é andamento."""
    cat = A._catalogo_mac()
    e = A.reconhecer_mac("Importar arquivos", (765, 468, 1155, 611), cat)
    assert e["nome"] == "importando_arquivos_mac" and e["especial"] == "andamento"
    assert A.reconhecer_mac("", (765, 468, 1155, 611), cat) is None                     # sem o título: outra janela
