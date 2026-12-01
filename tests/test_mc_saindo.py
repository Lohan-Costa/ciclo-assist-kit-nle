"""⛔⛔ O MC que demora a SAIR (2026-11-04, a diária D05 pelo chat).

Depois do Leave ele ficou ~3,5 min "Not Responding" gravando o projeto; o fechar desistia aos 120 s, o modelo
tentava de novo e o File → Exit caía numa janela travada. Com o Leave dado, a saída está em curso: esperar.
"""

from __future__ import annotations

import sys

import pytest

from cicloassist.avid import abrir

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="o fechar do MC é só Windows")


def _vivo_por(n):
    estado = {"n": n}

    def vivo():
        estado["n"] -= 1
        return estado["n"] >= 0
    return vivo


def test_ja_saindo_so_espera_o_processo(monkeypatch):
    monkeypatch.setattr(abrir, "projeto_aberto", lambda: "X")
    monkeypatch.setattr(abrir._janela, "janelas", lambda exe: [(1, "Avid Media Composer  - X", (0, 0, 9, 9))])
    monkeypatch.setattr(abrir._janela, "janela_principal", lambda exe, t="": 1)
    monkeypatch.setattr(abrir._janela, "travada", lambda h: True)
    monkeypatch.setattr(abrir, "_processo_vivo", _vivo_por(3))
    monkeypatch.setattr(abrir.time, "sleep", lambda s: None)
    monkeypatch.setattr(abrir, "_Piloto", lambda *a: pytest.fail("não pode mexer no menu de um MC travado"))
    frases = []
    r = abrir._fechar(lambda f, *_: frases.append(f))
    assert r["ja_estava_fechado"] is False
    assert "o Media Composer já está saindo" in frases


def test_leave_dado_e_saida_longa_nao_e_falha(monkeypatch):
    relogio = {"t": 0.0}
    monkeypatch.setattr(abrir.time, "monotonic", lambda: relogio["t"])
    monkeypatch.setattr(abrir.time, "sleep", lambda s: relogio.__setitem__("t", relogio["t"] + s))
    vivo = {"ate": abrir.PRAZO_DE_SAIR_S + 90}           # sai DEPOIS do prazo de 120 s
    monkeypatch.setattr(abrir, "_processo_vivo", lambda: relogio["t"] < vivo["ate"])
    r = abrir._esperar_sair(lambda *a: None, 0.0, "X", 0.0, ["leave"], "saindo")
    assert r["segundos"] >= abrir.PRAZO_DE_SAIR_S


def test_leave_dado_e_nunca_sai_diz_o_que_fazer(monkeypatch):
    relogio = {"t": 0.0}
    monkeypatch.setattr(abrir.time, "monotonic", lambda: relogio["t"])
    monkeypatch.setattr(abrir.time, "sleep", lambda s: relogio.__setitem__("t", relogio["t"] + s))
    monkeypatch.setattr(abrir, "_processo_vivo", lambda: True)
    with pytest.raises(abrir.McNaoAbre, match="não force"):
        abrir._esperar_sair(lambda *a: None, 0.0, "X", 0.0, [], "saindo")


def test_leave_sempre_sem_foto_nem_modelo(monkeypatch):
    """⭐⭐⭐ Regra absoluta (autor, 2026-12-01): depois do pedido de sair a pergunta "Leave the application?" vem
    SEMPRE. WM_CLOSE na principal, a janela nova e pequena achada pelos títulos, foco + ENTER — sem foto, sem modelo,
    sem o menu File (medido no 21.12.10: pergunta em 0,5 s, Leave em 1,4 s, MC fora em 10 s, custo 0)."""
    relogio = {"t": 0.0}
    monkeypatch.setattr(abrir.time, "monotonic", lambda: relogio["t"])
    monkeypatch.setattr(abrir.time, "sleep", lambda s: relogio.__setitem__("t", relogio["t"] + s))
    principal = (1, "Avid Media Composer Ultimate  - X", (0, 0, 1920, 1030))
    pergunta = (2, "Avid Media Composer", (841, 461, 1079, 578))
    estado = {"pedido": None, "enter": None, "saiu_em": None}

    def janelas(exe):
        if estado["enter"] is not None:
            return [principal]
        return [principal, pergunta] if estado["pedido"] is not None and relogio["t"] >= estado["pedido"] + 0.5 \
            else [principal]

    monkeypatch.setattr(abrir._janela, "janelas", janelas)
    monkeypatch.setattr(abrir._janela, "janela_principal", lambda exe, t="": 1)
    monkeypatch.setattr(abrir._janela, "travada", lambda h: False)
    monkeypatch.setattr(abrir._janela, "existe_aviso", lambda t: False)
    monkeypatch.setattr(abrir._janela, "focar", lambda h: h == 2)
    monkeypatch.setattr(abrir, "_janela_com_titulo", lambda t: 0)
    monkeypatch.setattr(abrir, "projeto_aberto", lambda: "X")
    monkeypatch.setattr(abrir._conhecidos, "resolver", lambda *a: [])
    monkeypatch.setattr(abrir, "_pedir_para_sair", lambda h: estado.__setitem__("pedido", relogio["t"]) or True)

    def tecla(h, vk, *m):
        assert (h, vk) == (2, abrir.maos.VK_RETURN)
        estado["enter"] = relogio["t"]

    monkeypatch.setattr(abrir.maos, "tecla", tecla)
    monkeypatch.setattr(abrir, "_processo_vivo",
                        lambda: estado["enter"] is None or relogio["t"] < estado["enter"] + 9)

    class SemFoto(abrir._Piloto):
        def no_menu(self, *a, **k):
            pytest.fail("o pedido de sair não passa pelo menu File (foto)")

        def achar_varios(self, *a, **k):
            pytest.fail("o Leave não se procura pela foto")

    monkeypatch.setattr(abrir, "_Piloto", SemFoto)
    r = abrir._fechar(lambda *a: None)
    assert r["custo_usd"] == 0.0 and r["ja_estava_fechado"] is False
    assert estado["enter"] - estado["pedido"] <= abrir.ESPERA_DO_LEAVE_S
    assert r["passos"][0].startswith("pedido de sair (WM_CLOSE")
