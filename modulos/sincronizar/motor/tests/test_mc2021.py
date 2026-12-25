"""O MC 2021 para o Sincronizar (`avid/mc2021.py`) — sem Media Composer.

Medido no 21.12.10 em 2026-12-01: a leitura pelo disco (colunas `Tracks` "V1 A1-2", `Frame Count Duration`, `Drive`
"RÓTULO (D:)") e as ações pelo núcleo sincronizaram 4 de 4 takes e escreveram os subclipes.
"""
from __future__ import annotations

import pytest

from avid import mc2021
from avid.mcapi import McApiError, MediaComposer


def test_para_api_e_a_chave():
    urn = "urn:smpte:umid:060a2b34.01010105.01010f10.13000000.07b30e5e.13758306.b21a04bf.1b65d319"
    api = mc2021.para_api(urn)
    assert api == "060a2b340101010501010f1013-000000-07b30e5e13758306-b21a04bf1b65-d319"
    assert mc2021._chave(api) == mc2021._chave(urn)
    assert mc2021._urn_de(api) == urn


def test_o_mediacomposer_vira_o_do_2021_so_quando_e_o_2021(monkeypatch):
    monkeypatch.setattr(mc2021, "e_o_2021", lambda: True)
    assert type(MediaComposer()) is mc2021.MediaComposer2021
    monkeypatch.setattr(mc2021, "e_o_2021", lambda: False)
    assert type(MediaComposer()) is MediaComposer


def test_salvar_bin_ativa_manda_gravar_a_bin(monkeypatch):
    """⛔ No 2021 o Save All não grava a bin escrita por fora: `salvar_bin_ativa` diz False e quem chama cai no
    `gravar_bin_fechando(bin)`, que pede ao núcleo o `gravar_bin` daquela bin — e acusa se ela não mudou."""
    m = mc2021.MediaComposer2021()
    pedidos = []
    respostas = {"gravar_bin": {"antes": 7129, "depois": 158227}}
    monkeypatch.setattr(m, "_fazer", lambda op, prazo=180.0, **a: pedidos.append((op, a)) or respostas.get(op, True))
    assert m.salvar_bin_ativa() is False
    m.gravar_bin_fechando(r"D:\P\M06.avb")
    assert pedidos[-1] == ("gravar_bin", {"caminho": r"D:\P\M06.avb"})
    respostas["gravar_bin"] = {"antes": 7129, "depois": 7129}
    with pytest.raises(McApiError, match="não gravou"):
        m.gravar_bin_fechando(r"D:\P\M06.avb")


def test_rpc_fora_da_lista_levanta():
    with pytest.raises(McApiError, match="GetBinColumnInfo"):
        mc2021.MediaComposer2021()._chamar("GetBinColumnInfo", bin_path="x")
