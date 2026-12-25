"""A frase do aviso desconhecido (autor, 2026-12-24): lida da foto da janela, dita ao editor, sem clicar."""
from __future__ import annotations

import subprocess
import sys
import time

import numpy as np
import pytest

from cicloassist.avid import avisos as A
from cicloassist.piloto import leitura


def _vigia(monkeypatch, tmp_path, lida):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(A.Vigia, "_ler_taxa", staticmethod(lambda: "23.98"))
    monkeypatch.setattr(A, "resolver", lambda contexto="", relatar=None, taxa="": [])
    monkeypatch.setattr(A, "modal_desconhecido", lambda entradas=None, contexto="": (
        77, "Avid Media Composer", np.full((100, 300), 90, np.uint8)))
    monkeypatch.setenv("CICLOASSIST_DADOS", str(tmp_path))
    for gesto in ("msg_clicar", "clicar", "tecla"):
        monkeypatch.setattr(A.maos, gesto, lambda *a, **k: pytest.fail("a leitura não pode agir na máquina"))
    monkeypatch.setattr(leitura, "linhas", lambda foto: lida)
    A._desconhecidas_guardadas.clear()
    ditos = []
    with A.Vigia("teste", lambda f, *a: ditos.append(f), intervalo=0.1) as v:
        fim = time.monotonic() + 5
        while "frase" not in (v.desconhecido or {}) and time.monotonic() < fim:
            time.sleep(0.05)
    return v, ditos


def test_a_vigia_avisa_na_hora_e_depois_diz_a_frase(monkeypatch, tmp_path):
    v, ditos = _vigia(monkeypatch, tmp_path, [{"t": "Avid Media Comooser", "x": 0, "y": 5}, {"t": "Disk full.", "x": 9, "y": 40}])
    assert v.desconhecido["frase"] == "Disk full."
    assert len(ditos) == 2 and "“" not in ditos[0] and "“Disk full.”" in ditos[1] and "responda na tela dele" in ditos[1]


def test_sem_leitura_fica_o_aviso_de_sempre(monkeypatch, tmp_path):
    v, ditos = _vigia(monkeypatch, tmp_path, [])
    assert v.desconhecido["frase"] == "" and len(ditos) == 1 and "não conhece" in ditos[0]


def test_frase_tem_teto_e_mostra_o_invisivel(monkeypatch):
    monkeypatch.setattr(leitura, "linhas", lambda foto: [{"t": "a\u202eb"}, {"t": "palavra " * 200}])
    f = leitura.frase("x")
    assert "\u202e" not in f and len(f) <= leitura.TETO + 1 and f.endswith("…")


@pytest.mark.parametrize("falha", [subprocess.TimeoutExpired("ps", 1), OSError("sem powershell")])
def test_a_leitura_que_falha_nao_derruba_nada(monkeypatch, tmp_path, falha):
    foto = tmp_path / "f.bmp"
    foto.write_bytes(b"BM")
    monkeypatch.setattr(sys, "platform", "win32")

    def cai(*a, **k):
        raise falha
    monkeypatch.setattr(leitura.subprocess, "run", cai)
    assert leitura.frase(foto) == ""


@pytest.mark.skipif(sys.platform != "win32", reason="o OCR do Windows")
def test_o_ocr_do_windows_le_a_foto_de_verdade(tmp_path):
    imagem = pytest.importorskip("PIL.Image")
    from PIL import ImageDraw, ImageFont
    im = imagem.new("L", (420, 110), 240)
    fonte = ImageFont.truetype("segoeui.ttf", 15)
    ImageDraw.Draw(im).multiline_text((15, 15), "The project cannot be opened.\nMove the bin first.", fill=0, font=fonte, spacing=12)
    foto = tmp_path / "com espaço e acentuação.bmp"
    im.save(foto)
    if not leitura.linhas(foto):
        pytest.skip("esta máquina não tem o OCR do Windows")
    assert leitura.frase(foto) == "The project cannot be opened. Move the bin first."


def test_a_pesquisa_da_adobe_e_cancelada_e_so_ela():
    """Autorizado pelo autor em 2026-12-24. As perguntas que mexem no projeto continuam com o editor."""
    from cicloassist.nle.premiere import avisos as P
    cat = {e.nome: e for e in A.catalogo(P.PASTA)}
    e = cat["pesquisa_da_adobe"]
    achada = A.reconhecer(e.foto(), "", list(cat.values()))
    assert achada is e and e.acao.startswith("Cancel") and not e.especial
    x, y = e.clique[0] * e.largura, e.clique[1] * e.altura
    assert 394 < x < 491 and 521 < y < 551                      # dentro do botão Cancel da foto; o Submit começa em 502
    outra = A.reconhecer(cat["apagar_render"].foto(), "", list(cat.values()))
    assert outra.nome == "apagar_render" and cat["apagar_render"].clique is None and cat["salvar_projeto"].clique is None
