"""As decisões do autor de 2026-12-24: recusar o `claude.cmd`, e o clique para o modelo trocar argumento de um passo."""

from __future__ import annotations

import os

import pytest

from cicloassist import binarios
from cicloassist.motor import claude as C

so_windows = pytest.mark.skipif(os.name != "nt", reason="o atalho .cmd só existe no Windows")


@pytest.fixture
def maquina(tmp_path, monkeypatch):
    """Um PATH e uma pasta de usuário só do teste."""
    npm, casa = tmp_path / "npm", tmp_path / "casa"
    npm.mkdir()
    (casa / ".local" / "bin").mkdir(parents=True)
    monkeypatch.setenv("PATH", str(npm))
    monkeypatch.setattr(binarios.Path, "home", classmethod(lambda cls: casa))
    monkeypatch.chdir(tmp_path)
    return npm, casa


@so_windows
def test_o_claude_do_npm_e_recusado_com_o_motivo(maquina):
    npm, _ = maquina
    (npm / "claude.cmd").write_text("@echo off\r\n", encoding="ascii")
    with pytest.raises(C.MotorIndisponivel) as e:
        C.achar_o_cli()
    assert "npm" in str(e.value) and "claude.com/claude-code" in str(e.value)


@so_windows
@pytest.mark.parametrize("onde", ["path", "casa"])
def test_o_exe_ganha_do_atalho(maquina, onde, tmp_path, monkeypatch):
    npm, casa = maquina
    (npm / "claude.cmd").write_text("@echo off\r\n", encoding="ascii")
    pasta = casa / ".local" / "bin"
    if onde == "path":                          # depois do npm no PATH: o which comum devolveria o .cmd
        pasta = tmp_path / "outro"
        pasta.mkdir()
        monkeypatch.setenv("PATH", os.pathsep.join([str(npm), str(pasta)]))
    (pasta / "claude.exe").write_bytes(b"MZ")
    assert os.path.normcase(C.achar_o_cli()) == os.path.normcase(str(pasta / "claude.exe"))


@so_windows
def test_sem_nenhum_diz_que_nao_achou(maquina):
    with pytest.raises(C.MotorIndisponivel, match="não foi encontrado"):
        C.achar_o_cli()


@pytest.mark.parametrize("entrada, sozinho", [
    ({"acao": "tentar_de_novo", "args": {"destino": "/OUTRO"}}, False),
    ({"acao": "tentar_de_novo"}, True), ({"acao": "tentar_de_novo", "args": {}}, True), ({"acao": "pular"}, True),
])
def test_no_automatico_so_a_troca_de_argumento_pede_o_clique(tmp_path, monkeypatch, entrada, sozinho):
    monkeypatch.setenv("CICLOASSIST_DADOS", str(tmp_path))
    from cicloassist.mcp import servidor
    from cicloassist.mcp.ferramentas import portao
    from cicloassist.servico import config, pendencias
    monkeypatch.setattr(config, "ler", lambda: {"auto": True})
    monkeypatch.setattr(servidor, "recusa_para_esta_conversa", lambda n: "")
    monkeypatch.setattr(portao, "_motivo_para_nao_mostrar", lambda c, e: "")
    abertas = []
    monkeypatch.setattr(pendencias, "abrir", lambda c, r, e: abertas.append(e) or type(
        "P", (), {"id": "1", "para_o_painel": lambda s: {"id": "1", "ferramenta": r, "entrada": e}})())
    r = portao.pedir_confirmacao(tool_name="mcp__ciclo__continuar_fluxo", input=entrada)
    assert (r["behavior"] == "allow") is sozinho and len(abertas) == (0 if sozinho else 1)
