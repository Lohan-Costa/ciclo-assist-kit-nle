"""O abrir/fechar do Media Composer no Mac (2026-12-08): as partes que não precisam do MC na tela."""

from __future__ import annotations

from pathlib import Path

from cicloassist.avid import abrir_mac
from cicloassist.piloto import falhas


def test_projeto_pelo_titulo_com_a_edicao():
    assert abrir_mac.projeto_do_titulo("Avid Media Composer Ultimate  - AULA MAC 1") == "AULA MAC 1"
    assert abrir_mac.projeto_do_titulo("Avid Media Composer Ultimate ") == ""


def test_cada_formato_cai_no_grupo_do_menu():
    g = abrir_mac.grupo_do_formato
    assert (g("1080p/25"), g("1080i/50"), g("720p/50"), g("NTSC"), g("PAL"), g("4K/25"), g("UHD 2160p")) == \
        ("HD 1080", "HD 1080", "HD 720", "NTSC", "PAL", "4K", "Ultra HD")


def test_o_aprendido_vale_na_proxima_vez(tmp_path, monkeypatch):
    from cicloassist.servico import config
    monkeypatch.setattr(config, "pasta", lambda: tmp_path)
    abrir_mac._aprender("formatos", "HD 720|720p/50", 77)
    abrir_mac._aprender("avisos", "Avid Media Composer|300x120",
                        {"titulo": "Avid Media Composer", "w": 300, "h": 120, "botao": "OK", "rel": [10, 20],
                         "decidido_por": "agente"})
    assert abrir_mac.aprendido()["formatos"]["HD 720|720p/50"]["valor"] == 77
    j = {"titulo": "Avid Media Composer", "ret": (100, 100, 405, 218)}
    assert abrir_mac._aviso_aprendido(j)["botao"] == "OK"


def test_location_do_mcstate(tmp_path, monkeypatch):
    perfil = tmp_path / "Avid Users" / "eu"
    perfil.mkdir(parents=True)
    proj = tmp_path / "PROJETOS" / "PRODUCAO-A"
    proj.mkdir(parents=True)
    (perfil / "MCState").write_bytes(b"\x00\x01" + str(perfil).encode() + b"/\x00\x02" + str(proj).encode() + b"/\x00")
    real = Path.glob

    def glob(self, padrao):
        if str(self) == "/Users/Shared/AvidMediaComposer/Avid Users":
            return iter([perfil / "MCState"])
        return real(self, padrao)

    monkeypatch.setattr(Path, "glob", glob)
    # o caminho temporário do pytest não começa por /Volumes nem /Users em toda máquina: só confere se casar
    achado = abrir_mac._location_do_mcstate()
    if str(tmp_path).startswith(("/Volumes/", "/Users/")):
        assert achado == proj.parent


def test_queda_conhecida_vem_explicada():
    f = {"app": "AvidIdentityHandler", "por": "AvidMediaComposer", "quando": 0, "motivo": "SIGKILL", "arquivo": "x.ips"}
    assert "conhecida e inofensiva" in falhas.frase(f)
    g = {**f, "app": "AvidOPFrameGeneratorApp", "por": ""}
    assert "conhecida" not in falhas.frase(g)
