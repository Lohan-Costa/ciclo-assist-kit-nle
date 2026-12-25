"""Os defeitos achados na revisão de código de 2026-12-10 (a Carta, depois da C3), um teste por conserto.

1. A OP-Atom de uma Avid MediaFiles que entra arquivo a arquivo (o Premiere manda cada MXF) é LIDA como `avid` desde
   a manhã de 10/12 — e os canais 2–N deixavam de ser juntados, porque o código juntava só quando a forma não era `avid`.
2. Só o `.mxf` de uma Avid MediaFiles vira `avid`; um MOV/WAV guardado lá continua o que é.
3. O sincronizado leva os DOIS lados ao Premiere em qualquer forma (a "mídia preferida" nunca pede `avid`).
4. O canal do MXF nomeado pelo próprio MC (`XA02.E69C….mxf`) é lido, não vira canal 1.
5. O caminho com acento acha a mídia em NFC ou NFD.
"""
from __future__ import annotations

import unicodedata

from cicloassist.carta import anexar, diario, entrega_premiere as EP, itens as I
from cicloassist.carta import projeto as P


def _opatom_arquivo_a_arquivo(tmp_path):
    (tmp_path / "carta").mkdir()
    proj = P.novo(tmp_path / "carta", "t", "24")
    pasta = tmp_path / "Avid MediaFiles" / "MXF" / "1"
    pasta.mkdir(parents=True)
    nomes = ("SOM_A01.mxf", "SOM_A02.mxf", "SOM_A03.mxf")
    conta = anexar.Conta()
    for n in nomes:
        (pasta / n).write_bytes(n.encode())
        anexar._vincular(proj, "m1", "trabalho", pasta / n, "veio do Premiere", conta, impressao=False)
    return proj, [str(pasta / n) for n in nomes]


def test_1_a_opatom_que_entrou_arquivo_a_arquivo_leva_todos_os_canais(tmp_path):
    proj, arqs = _opatom_arquivo_a_arquivo(tmp_path)
    assert {f["forma"] for f in diario.formas(proj)["m1"]} == {"avid"}      # o lugar diz a forma
    forma, achados = EP._forma_aqui(proj, "m1", ("trabalho", "original", "avid"))
    assert forma == "avid" and sorted(achados) == arqs
    m = EP.mapa_da_forma((forma, achados))
    assert [m.get(f"A{k}") for k in (1, 2, 3)] == arqs


def test_2_so_o_mxf_da_avid_mediafiles_vira_avid():
    assert diario.na_avid_mediafiles("/Volumes/X/Avid MediaFiles/MXF/1/a_A01.mxf")
    assert not diario.na_avid_mediafiles("/Volumes/X/Avid MediaFiles/UME/som.wav")
    assert not diario.na_avid_mediafiles("D:\\Avid MediaFiles\\UME\\camera.mov")


def test_3_o_sincronizado_leva_a_camera_na_forma_convertida(tmp_path, monkeypatch):
    from cicloassist.carta import entrega_prproj as E
    (tmp_path / "carta").mkdir()
    proj = P.novo(tmp_path / "carta", "t", "24")
    cam, som = tmp_path / "CAM.mp4", tmp_path / "SOM.wav"
    for a in (cam, som):
        a.write_bytes(b"x")
    conta = anexar.Conta()
    anexar._vincular(proj, "cam", "trabalho", cam, "convertido", conta, impressao=False)
    anexar._vincular(proj, "som", "trabalho", som, "convertido", conta, impressao=False)
    sinc = {"id": "s1", "tipo": "sincronizado", "imagem": {"midia": "cam"}, "som": {"midia": "som", "canais": [1, 2]}}
    monkeypatch.setattr(I, "todos", lambda proj: [(None, sinc)])
    # a timeline só toca o SOM do merged (o `11-01-01` da PRODA_CORTE)
    tl = {"timeline": True, "trilhas": [{"tipo": "A", "k": 1, "clipes": [{"midia": "som", "canal": 1, "item": "s1"}]}]}
    arquivos, offline = E.arquivos_da_timeline(proj, tl, "trabalho")
    assert set(arquivos) == {str(cam), str(som)} and offline == {}


def test_4_o_canal_do_mxf_com_o_nome_do_mc():
    assert I._canal_do_mxf("/A/Avid MediaFiles/MXF/1/clipA02.5F2E3A_6A7F0E.mxf") == 2
    assert I._canal_do_mxf("/A/Avid MediaFiles/MXF/1/SOM_A03.mxf") == 3
    assert I._canal_do_mxf("/A/Avid MediaFiles/MXF/1/clipV01.5F2E3A_6A7F0E.mxf") is None
    assert I._canal_do_mxf("/A/a001_03170214_C001.mxf") is None          # o rolo da câmera não é canal
    assert I._canal_do_mxf("/A/SOM_A02.wav") is None
    assert I._canais_opatom([{"arquivo": "/x/clipA01.5F2E.mxf"}, {"arquivo": "/x/clipA02.5F2E.mxf"}],
                            lambda t: "m") == [1, 2]


def test_5_o_caminho_com_acento_em_nfd_ou_nfc():
    nfd = unicodedata.normalize("NFD", "/Volumes/X/CENA_AÇÃO.mov")
    nfc = unicodedata.normalize("NFC", "/Volumes/X/CENA_AÇÃO.mov")
    pa = I._PorArquivo()
    pa[nfd] = "m1"
    assert nfc in pa and pa[nfc] == "m1" and pa.get(nfc) == "m1"
    pa["D:\\X\\b.mov"] = "m2"
    assert pa.get("D:/X/b.mov") == "m2"
