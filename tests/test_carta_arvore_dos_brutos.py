"""A árvore proposta pelo caminho dos brutos (C0, plano 2026-12-07-carta-transcricao-e-analise-visual)."""
import os
from pathlib import Path

from cicloassist.carta import arvore_dos_brutos as a

#: Pasta com espaço no fim, criada no Mac: o Windows a vê com U+F028 no lugar dele (banco, matriz de plataforma)
MAKING = "Making of\uf028" if os.name == "nt" else "Making of "


def _f(raiz: Path, rel: str, conteudo: bytes = b"x") -> None:
    p = raiz / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(conteudo)


def test_os_tres_formatos_de_caminho_viram_dia_camera_cartao(tmp_path):
    _f(tmp_path, "DIA01_20261005/01_CAMERA/A001/XDROOT/Clip/A001C001.MXF")
    _f(tmp_path, "DIA01_20261005/01_CAMERA/A001/XDROOT/Clip/A001C001M01.XML")      # sidecar: não é mídia
    _f(tmp_path, "DIA01_20261005/01_CAMERA/A001/XDROOT/Thmbnl/A001C001T01.JPG")    # miniatura do cartão
    _f(tmp_path, "DIA01_20261005/01_CAMERA/B001/M4ROOT/CLIP/C0001.MP4")
    _f(tmp_path, "DIA10_20261120/Camera_Media/Cam_A/A013/Untitled/XDROOT/Clip/A013C001.MXF")
    _f(tmp_path, "DIA07_20261104/02_SOM/SOM_041126_DIA07/EP01-T001.TAKE/EP01-T001_TrL_R.WAV")
    _f(tmp_path, "DIA10_20261120/Sound_Media/SOM01/26-11-20/AMBIENTE-001.WAV")
    p = a.propor(tmp_path)
    assert set(p["bins"]) == {"DIA01_20261005/CAM_A/A001", "DIA01_20261005/CAM_B/B001",
                              "DIA10_20261120/CAM_A/A013", "DIA07_20261104/SOM", "DIA10_20261120/SOM"}
    assert p["bins"]["DIA01_20261005/CAM_A/A001"]["imagem"] == 1
    assert p["fora"] == {}
    # a câmera pela letra do cartão é inferida; pela pasta Cam_A, confirmada
    assert p["bins"]["DIA01_20261005/CAM_A/A001"]["procedencia"]["confianca"] == "inferido"
    assert p["bins"]["DIA10_20261120/CAM_A/A013"]["procedencia"]["confianca"] == "confirmado"


def test_nada_some_calado(tmp_path):
    _f(tmp_path, "DIA04_20261008/03_STILL_MOF/01_FOTOS/BRUTO/Raw/X.NEF")
    _f(tmp_path, "DIA04_20261008/03_STILL_MOF/02_VIDEOS/ZR/CLIP/Y.MOV")
    _f(tmp_path, "DIA01_20261005/02_SOM/FALSE TAKE/T009.WAV")
    (tmp_path / "DIA01_20261005/02_SOM/TRASH").mkdir(parents=True)
    p = a.propor(tmp_path)
    assert p["bins"] == {}
    assert p["fora"]["DIA04_20261008/03_STILL_MOF"]["arquivos"] == 2          # o making-of: o editor decide
    assert p["atencao"][0]["pasta"].endswith("FALSE TAKE") and p["atencao"][0]["arquivos"] == 1
    assert any(v.endswith("TRASH") for v in p["vazias_ignoradas"])
    assert "FALSE TAKE" in a.texto(p)


def test_ler_nao_cria_nada(tmp_path):
    _f(tmp_path, "DIA01_20261005/01_CAMERA/A001/XDROOT/Clip/A001C001.MXF")
    antes = sorted(str(x) for x in tmp_path.rglob("*"))
    a.propor(tmp_path)
    assert sorted(str(x) for x in tmp_path.rglob("*")) == antes


def test_a_pasta_com_a_data_sozinha_e_o_dia(tmp_path):
    """O DIT de dezembro do PRODUCAO-P nomeou as diárias pela data (`2026_12_01`), sem `DIA`."""
    _f(tmp_path, "2026_12_01/Camera_Media/Cam_A/A015/Untitled/XDROOT/Clip/A015C001.MXF")
    _f(tmp_path, "2026_12_01/Sound_Media/SOM011/SOM_011226_DIA13/X-T001.TAKE/X-T001_TrL_R.WAV")
    _f(tmp_path, "2026-12-02/Camera_Media/Cam_C/C001/DCIM/DJI_0001.MP4")
    p = a.propor(tmp_path)
    assert set(p["bins"]) == {"2026_12_01/CAM_A/A015", "2026_12_01/SOM", "2026-12-02/CAM_C/C001"}


def test_imagem_sem_camera_nem_cartao_pede_atencao(tmp_path):
    """PRODUCAO-P (2026-12-23): o making of caía calado na raiz do dia."""
    _f(tmp_path, "2026_12_06/Camera_Media/Cam_A/A028/XDROOT/Clip/A028C001.MXF")
    _f(tmp_path, f"2026_12_06/Camera_Media/{MAKING}/Untitled/M4ROOT/CLIP/MOF7748.MP4")
    p = a.propor(tmp_path)
    assert p["bins"]["2026_12_06"]["procedencia"]["confianca"] == "hipotese"
    assert [x["pasta"] for x in p["atencao"]] == [f"2026_12_06/Camera_Media/{MAKING}"]
    assert "Atenção" in a.texto(p)
