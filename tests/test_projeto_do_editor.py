"""A cópia de trabalho da Carta nunca é o projeto do editor (2026-11-29: o CORTE entrou na cópia que sobrou aberta)."""

import pytest

from cicloassist.carta import importar_premiere as I
from cicloassist.carta.projeto import CartaErro

COPIA = "/Volumes/X/CARTA/.carta/premiere/teste - PRODA TRABALHO v02.prproj"
EDITOR = "/Users/ed/Documents/teste de troca.prproj"


def test_reconhece_a_copia_de_trabalho():
    assert I.e_copia_de_trabalho(COPIA)
    assert I.e_copia_de_trabalho(COPIA.replace("/", "\\"))
    assert not I.e_copia_de_trabalho(EDITOR)


def test_com_a_copia_ativa_vale_o_projeto_do_editor():
    assert I.escolher_o_do_editor(COPIA, [COPIA, EDITOR]) == EDITOR
    assert I.escolher_o_do_editor(EDITOR, [COPIA, EDITOR]) == EDITOR


def test_so_a_copia_aberta_e_erro_dito():
    with pytest.raises(CartaErro, match="cópia de trabalho"):
        I.escolher_o_do_editor(COPIA, [COPIA])


def test_dois_do_editor_e_a_copia_na_frente_pede_ao_editor():
    with pytest.raises(CartaErro, match="ponha o seu projeto à frente"):
        I.escolher_o_do_editor(COPIA, [COPIA, EDITOR, "/Users/ed/outro.prproj"])
