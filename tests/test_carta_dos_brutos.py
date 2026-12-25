"""O agente que monta a Carta dos brutos (C0, plano 2026-12-07-carta-transcricao-e-analise-visual)."""
import os
from pathlib import Path

import pytest

from cicloassist.carta import bins, dos_brutos, projeto
from cicloassist.midia import identidade as _id

#: Pasta com espaço no fim, criada no Mac: o Windows a vê com U+F028 no lugar dele (banco, matriz de plataforma)
MAKING = "Making of\uf028" if os.name == "nt" else "Making of "


def _f(raiz: Path, rel: str) -> str:
    p = raiz / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x")
    return str(p)


@pytest.fixture
def sonda_falsa(monkeypatch, tmp_path):
    """A sonda pelo NOME do arquivo (sem ffprobe): o vídeo tem 300 quadros a 29,97 e o TC 01:00:00;00."""
    monkeypatch.setattr("cicloassist.midia.cache.raiz", lambda: tmp_path / "cache")
    _id.esquecer()

    def sondar(arq):
        a = Path(arq)
        if a.suffix.lower() == ".wav":
            return {"nome_da_fonte": a.stem, "tipo": "audio", "duracao_s": 60.0}
        return {"nome_da_fonte": a.stem, "tipo": "video", "fps": "30000/1001", "quadros": 300,
                "tc": "01:00:00:00" if a.suffix.lower() == ".mp4" else "01:00:00;00", "duracao_s": 10.0}
    monkeypatch.setattr(_id, "sondar", sondar)
    monkeypatch.setattr(_id, "impressao", lambda a: "0" * 64)


def _brutos(tmp_path):
    b = tmp_path / "BRUTO"
    cam = _f(b, "DIA01_20261005/01_CAMERA/A001/XDROOT/Clip/A001C001.MXF")
    fx3 = _f(b, "DIA01_20261005/01_CAMERA/B001/M4ROOT/CLIP/C0001.MP4")
    (Path(fx3).parent / "C0001M01.XML").write_text('<LtcChangeTable><LtcChange frameCount="0" value="40000001"/>')
    mix = _f(b, "DIA01_20261005/02_SOM/S/T001.TAKE/T001_TrL_R.WAV")
    iso = _f(b, "DIA01_20261005/02_SOM/S/T001.TAKE/T001_Tr1.WAV")
    px = _f(tmp_path, "MIDIAS/A001C001.mov")
    px3 = _f(tmp_path, "MIDIAS/C0001.mov")
    return b, cam, fx3, mix, iso, px, px3


def test_sem_confirmar_nada_e_criado(tmp_path, sonda_falsa):
    b, *_ = _brutos(tmp_path)
    r = dos_brutos.montar(tmp_path / "CARTA_ABERTA", b, {}, "X")
    assert not r["criado"] and not (tmp_path / "CARTA_ABERTA").exists()
    assert "DIA01_20261005/CAM_A/A001" in r["proposta"]["bins"]


def test_monta_mistura_visivel_isoladas_ocultas_sync_numa_bin_e_nao_duplica(tmp_path, sonda_falsa):
    b, cam, fx3, mix, iso, px, px3 = _brutos(tmp_path)
    cas = {"taxa": "30000/1001",
           "trabalho": [{"original": cam, "trabalho": px}, {"original": fx3, "trabalho": px3}],
           "sincronias": [{"imagem": cam, "som": mix, "offset_q": 30, "quadros": 300, "taxa_clipe": "30000/1001",
                           "nome": "A001C001", "procedencia": {"confianca": "confirmado", "fonte": "forma de onda",
                                                               "medida": "2.5"}},
                          {"imagem": fx3, "som": mix, "offset_q": -400, "quadros": 300, "taxa_clipe": "30000/1001",
                           "nome": "C0001", "procedencia": {"confianca": "inferido", "fonte": "timecode", "medida": ""}}]}
    carta = tmp_path / "CARTA_ABERTA"
    m = dos_brutos.montar(carta, b, cas, "X", confirmado=True)["montagem"]
    proj = projeto.abrir(carta)
    som = bins.ler(carta / "DIA01_20261005" / "SOM.cartabin")
    assert sorted((e["oculta"], e["dados"]["nome"]) for e in som["entradas"]) == [(False, "T001_TrL_R"),
                                                                                   (True, "T001_Tr1")]
    # o proxy da FX3: TC difere só no separador, e o XML da câmera diz DF → vinculado, com o aviso
    assert len(m["trabalho"]) == 2 and "C0001.MP4" in m["avisos"]
    sync = bins.ler(carta / "SYNC.cartabin")
    vistos = [e["dados"] for e in sync["entradas"] if not e["oculta"]]
    assert [d["nome"] for d in vistos] == ["A001C001"]
    assert vistos[0]["imagem"]["inicio_q"] == 0 and vistos[0]["som"]["inicio_q"] == 30
    assert vistos[0]["procedencia"]["confianca"] == "confirmado"
    assert "sem trecho em comum" in m["sync_recusados"]["C0001"]          # som depois do fim da câmera: dito
    assert len([e for e in sync["entradas"] if e["oculta"]]) == 2          # a bin carrega as mídias que usa
    # de novo: nada duplica
    m2 = dos_brutos.montar(carta, b, cas, "X", confirmado=True)["montagem"]
    assert m2["sincronizados"] == [] and m2["sync_ja_estavam"] == ["A001C001"] and m2["bins_criadas"] == []
    assert len(bins.ler(carta / "SYNC.cartabin")["entradas"]) == 3
    assert proj.raiz == carta


def test_takes_de_som():
    t = dos_brutos.takes_de_som(["/a/X.TAKE/X_Tr2.WAV", "/a/X.TAKE/X_TrL_R.WAV", "/a/Y.WAV"])
    assert t == [("/a/Y.WAV", []), ("/a/X.TAKE/X_TrL_R.WAV", ["/a/X.TAKE/X_Tr2.WAV"])]


def test_fora_tira_o_making_of_e_a_bin_que_esvazia(tmp_path, sonda_falsa):
    """PRODUCAO-P (2026-12-23): o making of caía na bin do dia, na raiz; `fora` o deixa fora da proposta e da montagem."""
    b, *_ = _brutos(tmp_path)
    _f(b, f"DIA01_20261005/Camera_Media/{MAKING}/Untitled/M4ROOT/CLIP/MOF0001.MP4")
    _f(b, f"DIA01_20261005/Camera_Media/{MAKING}/Untitled/M4ROOT/CLIP/MOF0002.MP4")
    sem = dos_brutos.montar(tmp_path / "CARTA_ABERTA", b, {}, "X")
    assert "DIA01_20261005" in sem["proposta"]["bins"]          # sem `fora`: o making of entra na raiz do dia
    r = dos_brutos.montar(tmp_path / "CARTA_ABERTA", b, {}, "X", fora=[f"DIA01_20261005/Camera_Media/{MAKING}"])
    assert "DIA01_20261005" not in r["proposta"]["bins"]
    assert r["proposta"]["fora_pedido"] == {f"DIA01_20261005/Camera_Media/{MAKING}": 2}
    assert "DIA01_20261005/CAM_A/A001" in r["proposta"]["bins"]
    assert not r["proposta"]["atencao"]                          # o que o editor já deixou de fora não pede atenção
    feito = dos_brutos.montar(tmp_path / "CARTA_ABERTA", b, {}, "X", confirmado=True,
                              fora=[f"DIA01_20261005/Camera_Media/{MAKING}"])
    assert not any("MOF0" in p.name for p in (tmp_path / "CARTA_ABERTA").rglob("*"))
    assert "DIA01_20261005" not in feito.get("bins_criadas", [])


def test_df_pelo_xml_de_outro_nome_achado_pelo_tc(tmp_path):
    """FX3 do PRODUCAO-P (2026-12-23): o MP4 `…13_0001` tem o XML `…14_0002`; o LTC 15:11:46;13 os casa."""
    mp4 = tmp_path / "B042C00120261213_0001.MP4"
    mp4.write_bytes(b"")
    (tmp_path / "B042C00120261214_0002.XML").write_text('<LtcChangeTable><LtcChange frameCount="0" value="53461115"/>')
    assert dos_brutos._ltc('<LtcChange frameCount="0" value="53461115"/>') == ("15:11:46:13", True)
    assert dos_brutos._df_pelo_xml(str(mp4), "15:11:46:13")
    assert not dos_brutos._df_pelo_xml(str(mp4), "15:11:47:00")
    assert not dos_brutos._df_pelo_xml(str(mp4))
    assert dos_brutos._ltc('<LtcChange value="63163717"/>') == ("17:37:16:23", True)
