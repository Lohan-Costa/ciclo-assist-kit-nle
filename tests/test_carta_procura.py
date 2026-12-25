"""A aba Análise visual e a busca por palavra (C3, plano 2026-12-07): sem modelo, nas duas camadas da Carta."""
import json

from cicloassist.carta import analise, dos_brutos, procura, projeto
from test_carta_dos_brutos import _brutos, sonda_falsa  # noqa: F401 — a fixture


def _carta(tmp_path):
    b, cam, fx3, mix, iso, px, px3 = _brutos(tmp_path)
    carta = tmp_path / "CARTA_ABERTA"
    sync = {"imagem": cam, "som": mix, "offset_q": 30, "quadros": 300, "taxa_clipe": "30000/1001", "nome": "A001C001",
            "procedencia": {"confianca": "confirmado", "fonte": "forma de onda", "medida": "3.0"}}
    dos_brutos.montar(carta, b, {"taxa": "30000/1001", "sincronias": [sync]}, "X", confirmado=True)
    A = tmp_path / "ANALISE"
    A.mkdir()
    (A / "T001.json").write_text(json.dumps({
        "ouvido": [{"arquivo": mix}], "asr": {"motor": "faster-whisper", "modelo": "small"},
        "falas": [{"inicio": 2.0, "fim": 2.5, "texto": "Minha avó jogava bola"},
                  {"inicio": 20.0, "fim": 21.0, "texto": "a vó voltou"}]}), encoding="utf-8")
    (A / "A001C001.json").write_text(json.dumps({"original": cam, "modelo": "claude-sonnet-5-5", "quadros": 6,
        "nota": {"descricao": "Senhora de óculos na varanda.", "etiquetas": ["senhora", "óculos", "carros"],
                 "enquadramento": "médio", "claquete": {"legivel": True, "cena": "DEP TESTE", "texto": "SCENE: DEP TESTE"}}}),
        encoding="utf-8")
    (A / "C0001.json").write_text(json.dumps({"original": fx3, "modelo": "claude-sonnet-5-5",
                                             "nota": {"descricao": "Campo de futebol à noite.", "etiquetas": ["futebol"]}}),
                                  encoding="utf-8")
    analise.trazer(carta, [A], [], confirmado=True)
    proj = projeto.abrir(carta)
    return proj, dos_brutos._midia_por_arquivo(proj), cam, fx3, mix


def test_a_busca_acha_pela_fala_no_tc_da_camera_e_pela_imagem(tmp_path, sonda_falsa):
    proj, por, cam, fx3, mix = _carta(tmp_path)
    r = procura.procurar(proj, "avo bola")                                 # sem acento, todos os termos na frase
    assert [x["nome"] for x in r["resultados"]] == ["A001C001"]
    a = r["resultados"][0]["achados"][0]
    assert a["camada"] == "fala" and a["tc"] == "01:00:01;00" and r["resultados"][0]["mora"].endswith("A001.cartabin")
    # a fala fora do trecho da câmera não vira achado da câmera: fica no próprio som
    r = procura.procurar(proj, "voltou")
    assert [(x["nome"], x["tipo"]) for x in r["resultados"]] == [("T001_TrL_R", "audio")]
    assert procura.procurar(proj, "vo")["total"] == 1                     # termo curto: só a palavra inteira ("vó")
    assert procura.procurar(proj, "carro")["resultados"][0]["achados"][0]["camada"] == "visual"   # o começo da palavra
    assert procura.procurar(proj, "teste")["resultados"][0]["achados"][0]["trecho"].startswith("claquete:")
    assert [x["nome"] for x in procura.procurar(proj, "futebol")["resultados"]] == ["C0001"]
    assert procura.procurar(proj, "senhora futebol")["total"] == 0         # os termos na MESMA nota
    assert procura.procurar(proj, "")["total"] == 0


def test_a_aba_analise_visual(tmp_path, sonda_falsa):
    proj, por, cam, fx3, mix = _carta(tmp_path)
    v = procura.visual_da_linha(proj, por[dos_brutos._n(cam)])
    assert v["estado"] == "ok" and v["nota"]["etiquetas"][0] == "senhora" and "claude-sonnet-5-5" in v["gerador"]
    assert procura.visual_da_linha(proj, por[dos_brutos._n(mix)])["estado"] == "som"
