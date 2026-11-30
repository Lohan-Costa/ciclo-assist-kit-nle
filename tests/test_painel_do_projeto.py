"""O painel PROJECT à frente pelo menu Window › Projects › <projeto> (autor, 2026-11-29)."""

from cicloassist.nle.premiere import painel


def test_o_menu_pelo_nome_do_arquivo_com_aspas_escapadas():
    s = painel.script_do_menu('/x/Meu "teste" de troca.prproj')
    assert 'click menu item "Meu \\"teste\\" de troca.prproj"' in s
    assert '"Window", "Janela"' in s and '"Projects", "Projetos"' in s


def test_fora_do_mac_nao_faz_nada(monkeypatch):
    monkeypatch.setattr(painel.sys, "platform", "win32")
    assert painel.mostrar_projeto("/x/a.prproj") is False
