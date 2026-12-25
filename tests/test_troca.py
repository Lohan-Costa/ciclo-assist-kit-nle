"""`cicloassist/troca.py`: a troca de arquivo com um leitor em cima (Windows, 2026-12-24)."""
import os
import threading

import pytest

from cicloassist import troca


def test_espera_o_leitor_largar(tmp_path):
    novo, destino = tmp_path / "x.parcial", tmp_path / "x"
    destino.write_text("velho"); novo.write_text("novo")
    leitor = open(destino, encoding="utf-8")
    threading.Timer(0.2, leitor.close).start()
    troca.trocar(novo, destino)
    assert destino.read_text() == "novo" and not novo.exists()


@pytest.mark.skipif(os.name != "nt", reason="só o Windows recusa a troca com o destino aberto")
def test_preso_de_vez_ainda_e_erro(tmp_path):
    novo, destino = tmp_path / "x.parcial", tmp_path / "x"
    destino.write_text("velho"); novo.write_text("novo")
    with open(destino, encoding="utf-8"), pytest.raises(PermissionError):
        troca.trocar(novo, destino, prazo=0.1)
    assert destino.read_text() == "velho"
