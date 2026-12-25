"""A Location da Select Project vem do MCState (MEDIDO 2026-11-19: o projeto existia e o abrir pedia formato para criar)."""
import sys

import pytest

from cicloassist.avid import abrir


@pytest.fixture(autouse=True)
def registro(monkeypatch):
    """O registro da máquina de quem roda não decide teste; cada um põe as pastas que quiser."""
    pastas = []
    monkeypatch.setattr(abrir, "_locations_do_registro", lambda: pastas)
    return pastas


def test_a_location_da_tela_ganha_do_ultimo_projeto(tmp_path, monkeypatch, registro):
    """MEDIDO 2026-12-24: trocada na tela, ela fica; o MCState segue com a pasta do último projeto."""
    tela, velha, outra = tmp_path / "TELA", tmp_path / "VELHA", tmp_path / "OUTRA"
    for p in (tela, velha, outra / "X"):
        p.mkdir(parents=True)
    monkeypatch.setattr(abrir, "_location_do_mcstate", lambda: velha)
    registro[:] = [tela, outra]
    assert abrir.pasta_de_projetos() == tela and abrir._onde_mora("X") == outra
    registro[:] = [tmp_path / "SUMIU"]
    assert abrir.pasta_de_projetos() == velha


@pytest.mark.skipif(sys.platform != "win32", reason="o MCState do Windows")
def test_location_e_a_pasta_de_cima_do_ultimo_projeto(tmp_path, monkeypatch):
    loc = tmp_path / "PROJETOS"
    (loc / "ENSAIO").mkdir(parents=True)
    perfil = tmp_path / "Documents" / "Avid Media Composer" / "Avid Users" / "Editor"
    perfil.mkdir(parents=True)
    letra, resto = str(loc).split(":\\", 1)
    caminho = f"{letra}//{resto.replace(chr(92), '/')}/ENSAIO/".encode()
    perfil_avid = f"C//Users/Public/Documents/Avid Media Composer/Avid Users/Editor/".encode()
    (perfil / "MCState").write_bytes(b"\x00\x02" + perfil_avid + b"\x01\x00junk\x12\x00" + caminho + b"\x01\x01LE\x00")
    monkeypatch.setenv("PUBLIC", str(tmp_path))
    assert abrir.pasta_de_projetos() == loc


def test_sem_mcstate_fica_a_padrao(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLIC", str(tmp_path))
    assert abrir.pasta_de_projetos().name == "Avid Projects"


# ── o projeto fora da Location (2026-12-24) ──────────────────────────────────

@pytest.mark.skipif(sys.platform != "win32", reason="a lista Location do Windows")
def test_acha_o_projeto_fora_da_location(tmp_path, monkeypatch):
    atual, casa = tmp_path / "AULA", tmp_path / "casa"
    padrao, publica = casa / "Documents" / "Avid Projects", tmp_path / "Documents" / "Shared Avid Projects"
    for p in (atual / "A", padrao / "A", padrao / "B", publica / "C"):
        p.mkdir(parents=True)
    monkeypatch.setenv("PUBLIC", str(tmp_path))
    monkeypatch.setattr(abrir.Path, "home", lambda: casa)
    monkeypatch.setattr(abrir, "pasta_de_projetos", lambda: atual)
    assert [abrir._onde_mora(x) for x in "ABCD"] == [atual, padrao, publica, None]      # a Location atual ganha


def _tela(monkeypatch, achados, lista=(0, 0, 390, 60)):
    """Um `_Piloto` com as respostas do localizador marcadas; devolve (piloto, cliques)."""
    cliques = []
    monkeypatch.setattr(abrir, "_regiao_select_project", lambda: (0, 0, 1082, 759))
    monkeypatch.setattr(abrir._Piloto, "achar_varios", lambda s, alvos, regiao=None: {
        k: abrir.localizador.Achado(1, 1) if achados.get(k, True) else abrir.localizador.NaoAchei(k) for k in alvos})
    monkeypatch.setattr(abrir._Piloto, "abrir_lista", lambda s, a, rotulo, prazo=3.0: lista)
    monkeypatch.setattr(abrir._Piloto, "clicar_em", lambda s, a, rotulo, espera=0.3: cliques.append(rotulo))
    return abrir._Piloto(lambda *a: None), cliques


def test_troca_a_location_e_so_vale_depois_da_prova(tmp_path, monkeypatch):
    p, cliques = _tela(monkeypatch, {})
    abrir._trocar_location(p, tmp_path)
    assert p.pasta == tmp_path and cliques == [f"Location: {tmp_path}"]


@pytest.mark.parametrize("falta, lista", [("pasta", (0, 0, 9, 9)), ("prova", (0, 0, 9, 9)), ("", None)])
def test_sem_a_prova_da_troca_nao_segue(tmp_path, monkeypatch, falta, lista):
    """⛔ A lista antiga tem um projeto SELECIONADO: digitar e dar Enter nela abriria o projeto do editor."""
    p, _ = _tela(monkeypatch, {falta: False}, lista)
    with pytest.raises(abrir.McNaoAbre):
        abrir._trocar_location(p, tmp_path)
    assert p.pasta is None


@pytest.mark.skipif(sys.platform != "win32", reason="janelas do MC: só Windows")
def test_a_dica_da_location_nao_e_aviso(monkeypatch):
    monkeypatch.setattr(abrir._janela, "_area_do_monitor", lambda r: 1920 * 1080)
    assert not abrir._janela.aviso((3156, -211, 3273, -165)) and not abrir._janela.aviso((3156, -211, 3388, -171))
    assert abrir._janela.aviso((0, 0, 238, 117)) and abrir._janela.aviso((0, 0, 518, 190))
