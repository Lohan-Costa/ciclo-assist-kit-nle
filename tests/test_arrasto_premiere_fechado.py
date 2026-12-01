"""O arrasto da Carta para o MC com o Premiere FECHADO e muitas bins abertas (MC 24.6 Windows, 2026-11-30): o envelope
estava na 40ª+ bin e o serviço desistia em 30 s — a ponte do Premiere fechado esperava 10 s por volta e a busca no MC
recomeçava da primeira bin com só 3 s."""

import sys
import types

from cicloassist.carta import arrasto_saida as A


class _Item:
    def __init__(self, nome):
        self.nome = nome


class _MC:
    def __init__(self, n, onde, senha):
        self.bins = [f"B{k:02d}.avb" for k in range(n)]
        self.onde, self.senha, self.lidas = onde, senha, 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def itens_da_bin(self, b, flags):
        self.lidas += 1
        return [_Item(self.senha)] if b == self.onde else []


def test_premiere_fechado_nao_e_perguntado_e_a_busca_chega_ao_fim(monkeypatch):
    senha = "PRODA · CARTA ABC123"
    mc = _MC(56, "B50.avb", senha)
    monkeypatch.setitem(sys.modules, "cicloassist.avid.mcapi", types.SimpleNamespace(MediaComposer=lambda: mc))
    monkeypatch.setattr(A, "_bins_na_ordem", lambda m: list(m.bins))
    monkeypatch.setattr("cicloassist.premiere_app.processo_vivo", lambda: False)
    perguntas = []
    monkeypatch.setattr(A, "_envelope_no_premiere", lambda s: perguntas.append(s))
    achado = {}
    monkeypatch.setattr(A, "_trabalhar_mc", lambda a, m, rel, env, t0: achado.update(rel=rel))
    A._trabalhar({"senha": senha})
    assert achado.get("rel") == "B50.avb"
    assert perguntas == []                     # a ponte do Premiere fechado não foi chamada
