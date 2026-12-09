"""O painel Project do Premiere de volta no fim do Importar, no Windows: Window › Projects › <projeto> pelo menu nativo
(medido 2026-11-30, 26.5.2: o Media Browser na frente → o Project, com o Premiere atrás). O item é achado pelo NOME."""

import sys

import pytest

from cicloassist.nle.premiere import painel


# o caminho `D:\x\…` só se parte em pastas no Windows (no Mac o nome sai inteiro e o item não casa)
@pytest.mark.skipif(sys.platform != "win32", reason="Windows")
def test_acha_o_projeto_em_ingles_e_em_portugues():
    barra = ["&File", "&Edit", "&Window", "&Help"]
    assert painel.item_do_projeto(barra, ["Workspaces", "Projects"], ["outro.prproj", "PROVA QUADRO 2026.prproj"],
                                  r"D:\x\PROVA QUADRO 2026.prproj") == (2, 1, 1)
    assert painel.item_do_projeto(["&Arquivo", "&Janela"], ["Projetos\tCtrl+1"], ["c07.PRPROJ"], "/v/C07.prproj") == (1, 0, 0)


def test_sem_o_projeto_no_menu_e_none():
    assert painel.item_do_projeto(["&Window"], ["Projects"], ["outro.prproj"], "/v/C07.prproj") is None
    assert painel.item_do_projeto(["&File"], [], [], "/v/C07.prproj") is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows")
def test_sem_premiere_aberto_nao_levanta(monkeypatch):
    monkeypatch.setattr(painel, "_mostrar_no_windows", lambda p: (_ for _ in ()).throw(OSError("x")))
    assert painel.mostrar_projeto(r"D:\x.prproj") is False
