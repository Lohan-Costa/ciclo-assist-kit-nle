"""Releitura de 24/12 do `avid/masters.py`: o clipe lido DE PASSAGEM numa busca, e a câmera e o som de mesmo nome."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import avid.masters as masters
from avid.mcapi import mob_id_para_pyavb
from media import opatom
from test_avid_busca_dirigida import arquivo, falsear_leitura, umid

CAM, OUTRO = 1, 2


def _buscar(monkeypatch, mapa, pedidos):
    """Uma busca por pedido, com o índice guardado entre elas; devolve a última."""
    masters.esquecer_indice_da_midia()
    falsear_leitura(monkeypatch, mapa)
    monkeypatch.setattr(opatom, "arquivos_mxf", lambda raizes: sorted(mapa))
    for clipe, quantos in pedidos:
        r = masters.indice_da_midia_do_avid(["/m"], alvos={mob_id_para_pyavb(umid(clipe)): {"nome": "", "arquivos": quantos}})
    masters.esquecer_indice_da_midia()
    return r


def test_a_camera_lida_de_passagem_pelo_som_nao_vira_som(monkeypatch):
    mapa = {"/m/a.mxf": arquivo("/m/a.mxf", CAM, "audio"), "/m/b.mxf": arquivo("/m/b.mxf", OUTRO, "video"),
            "/m/c.mxf": arquivo("/m/c.mxf", CAM, "video")}
    por_umid, so_audio = _buscar(monkeypatch, mapa, [(OUTRO, 1), (CAM, 2)])
    cam = mob_id_para_pyavb(umid(CAM))
    assert sorted(por_umid[cam]) == ["/m/a.mxf", "/m/c.mxf"] and cam not in so_audio


def test_a_segunda_metade_nao_apaga_a_primeira(monkeypatch):
    """O vídeo lido na 1ª busca; o som, na 2ª, que foi até o fim da fila por causa de outro clipe."""
    mapa = {"/m/a.mxf": arquivo("/m/a.mxf", CAM, "video"), "/m/b.mxf": arquivo("/m/b.mxf", OUTRO, "video"),
            "/m/c.mxf": arquivo("/m/c.mxf", CAM, "audio")}
    por_umid, so_audio = _buscar(monkeypatch, mapa, [(OUTRO, 1), (3, None), (CAM, 2)])
    cam = mob_id_para_pyavb(umid(CAM))
    assert sorted(por_umid[cam]) == ["/m/a.mxf", "/m/c.mxf"] and cam not in so_audio


def test_camera_e_som_de_mesmo_nome_nao_recebem_o_mesmo_master():
    bins = {"/p/CAM.avb": [SimpleNamespace(name="A001", mob_id="cam", length_frames=100)],
            "/p/SOM.avb": [SimpleNamespace(name="A001", mob_id="som", length_frames=100)]}
    mc = SimpleNamespace(bins=lambda: list(bins), bins_abertas=lambda: [], masters=lambda c: bins[c[0]])
    with pytest.raises(ValueError, match="mesmo nome"):
        masters.resolver(["/x/A001.mov", "/y/A001.wav"], mc)


@pytest.mark.parametrize("pedido, aberto, recusa", [("DIARIA", "OUTRO", True), ("DIARIA", "Diaria", False), (None, "OUTRO", False)])
def test_a_bin_nao_nasce_em_outro_projeto(monkeypatch, tmp_path, pedido, aberto, recusa):
    import json

    import avid.mcapi as mcapi
    import main as M

    class MC:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def projeto(self): return {"path": str(tmp_path / aberto) + "\\"}
    linhas = []
    monkeypatch.setattr(mcapi, "MediaComposer", MC)
    monkeypatch.setattr(M, "_write_line", lambda s: linhas.append(json.loads(s)))
    monkeypatch.setattr("sync.serialize.project_from_dict",
                        lambda r: SimpleNamespace(groups=[SimpleNamespace(camera_groups=[], all_sounds=[], fps=24.0)]))
    params = {"result": {"name": "x", "groups": []}}
    if pedido:
        params["projeto"] = pedido
    M.handle_command({"id": "1", "command": "export_avid", "params": params})
    dito = json.dumps(linhas, ensure_ascii=False)
    assert ("Nada foi montado" in dito) is recusa, dito
    if not recusa:
        assert "nenhuma diária com clipes" in dito
