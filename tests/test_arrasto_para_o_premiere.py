"""Arrastar uma timeline da Carta para o PREMIERE (autor, 2026-11-29: a sequência chegava VAZIA — o envelope era só do
Media Composer): o envelope é achado pelo nome-senha, sai, e a timeline entra na bin onde ele caiu."""

from cicloassist.carta import arrasto_saida as A
from cicloassist.nle.premiere import ponte

SENHA = "C07 · CARTA 8DF901"


def _ponte(chamadas, com_envelope=True):
    def chamar(funcao, *args, prazo=0.0):
        chamadas.append((funcao, args))
        if funcao == "cicloSequencias":
            return {"sequencias": [{"nome": "C04", "id": "s1"}] + ([{"nome": SENHA, "id": "env"}] if com_envelope else [])}
        if funcao == "cicloArvore":
            return {"itens": [{"nome": "Carta Aberta", "id": "b1", "especie": "bin", "bin": ""},
                              {"nome": "CENAS", "id": "b2", "especie": "bin", "bin": "Carta Aberta"},
                              {"nome": SENHA, "id": "n9", "especie": "sequencia", "bin": "Carta Aberta/CENAS"}]}
        return {}
    return chamar


def test_o_envelope_e_achado_com_a_bin_onde_caiu(monkeypatch):
    chamadas = []
    monkeypatch.setattr(ponte, "chamar", _ponte(chamadas))
    seq, destino = A._envelope_no_premiere(SENHA)
    assert seq == "env" and destino == {"caminho": "Carta Aberta/CENAS", "nodeId": "b2", "raiz": False}


def test_sem_envelope_no_premiere_e_none(monkeypatch):
    monkeypatch.setattr(ponte, "chamar", _ponte([], com_envelope=False))
    assert A._envelope_no_premiere(SENHA) is None


def test_premiere_fechado_nao_derruba(monkeypatch):
    def fora(*a, **k):
        raise RuntimeError("A ponte do Ciclo Assist no Premiere não respondeu")
    monkeypatch.setattr(ponte, "chamar", fora)
    assert A._envelope_no_premiere(SENHA) is None


def test_o_envelope_sai_e_a_timeline_entra_na_bin(monkeypatch, tmp_path):
    from cicloassist.carta import importar_premiere, itens, projeto as P
    chamadas, pedidos = [], {}
    monkeypatch.setattr(ponte, "chamar", _ponte(chamadas))
    proj = P.novo(tmp_path, "t", "24")
    monkeypatch.setattr(itens, "todos", lambda p: [("b", {"id": "tl1", "timeline": True, "nome": "C07"})])

    def importar(p, item, chamar, destino=None, relatar=None, **k):
        pedidos.update(item=item["id"], destino=destino)
        relatar("midia")
        return {"escrita": {"clipes": 60, "merged": 19, "subclipes": 0}, "premiere": "23.6.0"}
    monkeypatch.setattr(importar_premiere, "importar_timeline", importar)
    A._trabalhar_premiere({"raiz": str(proj.raiz), "ids": ["tl1"], "senha": SENHA}, "env",
                          {"caminho": "Carta Aberta/CENAS", "nodeId": "b2", "raiz": False}, 0.0)
    assert ("cicloApagarSequencia", ("env", "")) in chamadas            # nunca fica a sequência vazia
    assert pedidos == {"item": "tl1", "destino": {"caminho": "Carta Aberta/CENAS", "nodeId": "b2", "raiz": False}}
    st = A.estado()
    assert st["fase"] == "feito" and st["nle"] == "premiere" and st["clipes"] == 60
