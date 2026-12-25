"""A aba Transcrição (C2, plano 2026-12-07): a fala mora no som e a câmera herda pelo sincronizado, no TC dela."""
import json
from pathlib import Path

from cicloassist.carta import analise, bins, dos_brutos, fala, projeto
from test_carta_dos_brutos import _brutos, sonda_falsa  # noqa: F401 — a fixture


def test_a_camera_herda_a_fala_do_som_no_tc_dela(tmp_path, sonda_falsa):
    b, cam, fx3, mix, iso, px, px3 = _brutos(tmp_path)
    carta = tmp_path / "CARTA_ABERTA"
    sync = {"imagem": cam, "som": mix, "offset_q": 30, "quadros": 300, "taxa_clipe": "30000/1001", "nome": "A001C001",
            "procedencia": {"confianca": "inferido", "fonte": "timecode", "medida": ""}}
    dos_brutos.montar(carta, b, {"taxa": "30000/1001", "sincronias": [sync]}, "X", confirmado=True)
    A = tmp_path / "ANALISE"
    (A).mkdir()
    (A / "T001.json").write_text(json.dumps({
        "ouvido": [{"arquivo": mix}], "asr": {"motor": "faster-whisper", "modelo": "small"},
        "falas": [{"inicio": 0.5, "fim": 1.5, "texto": "rodando"},        # começa antes de a câmera rodar (1,001 s)
                  {"inicio": 2.0, "fim": 2.5, "texto": "ação"},           # na câmera: 0,999 s
                  {"inicio": 20.0, "fim": 21.0, "texto": "corta"}]}), encoding="utf-8")   # depois da câmera (10 s)
    analise.trazer(carta, [A], [], confirmado=True)
    proj = projeto.abrir(carta)
    por = dos_brutos._midia_por_arquivo(proj)

    r = fala.da_linha(proj, por[dos_brutos._n(cam)])
    assert r["estado"] == "ok" and len(r["blocos"]) == 1
    bl = r["blocos"][0]
    assert [f["texto"] for f in bl["frases"]] == ["rodando", "ação"] and bl["fora"] == 1
    assert bl["frases"][0]["antes"] and bl["frases"][0]["tc"] == "01:00:00;00"
    assert bl["frases"][1]["tc"] == "01:00:01;00"          # TC da câmera + 30 quadros, drop-frame, com ':' e ';'
    assert "timecode" in bl["avisos"][0]                    # sync só por TC: dito

    item = [e["dados"] for e in bins.ler(carta / "SYNC.cartabin")["entradas"] if not e["oculta"]][0]
    assert [f["texto"] for f in fala.da_linha(proj, item["id"])["blocos"][0]["frases"]] == ["rodando", "ação"]

    som = fala.da_linha(proj, por[dos_brutos._n(mix)])
    assert [f["t"] for f in som["blocos"][0]["frases"]] == [0.5, 2.0, 20.0]   # no som: o tempo do arquivo, tudo

    assert fala.da_linha(proj, por[dos_brutos._n(fx3)])["estado"] == "sem_som"
    assert fala.da_linha(proj, por[dos_brutos._n(iso)])["estado"] == "sem_transcricao"   # a isolada: não transcrita
