"""Os vetores do SigLIP na Carta e a busca por frase (C4, plano 2026-12-07): float16 ao lado do diário de análise."""
import json

import numpy as np

from cicloassist.carta import analise, dos_brutos, projeto, vetores
from test_carta_dos_brutos import _brutos, sonda_falsa  # noqa: F401 — a fixture

RECEITA = {"modelo": "siglip2", "visao_sha256": "aaa", "texto_sha256": "bbb", "lado": 256, "dim": 4}


def _par(pasta, nome, original, mat, tempos):
    pasta.mkdir(parents=True, exist_ok=True)
    np.asarray(mat, dtype="<f4").tofile(pasta / f"{nome}.f32")
    (pasta / f"{nome}.json").write_text(json.dumps({"clipe": nome, "original": original, "dim": 4, "dtype": "<f4",
                                                    "tempos": tempos, "gerador": {"receita": RECEITA}}), encoding="utf-8")


def test_traz_em_float16_e_acha_o_melhor_quadro_no_tc_da_camera(tmp_path, sonda_falsa):
    b, cam, fx3, mix, iso, px, px3 = _brutos(tmp_path)
    carta = tmp_path / "CARTA_ABERTA"
    dos_brutos.montar(carta, b, {}, "X", confirmado=True)
    V = tmp_path / "VETORES"
    _par(V, "A001C001", cam, [[1, 0, 0, 0], [0, 1, 0, 0]], [0.0, 2.0])
    _par(V, "C0001", fx3, [[0, 0, 1, 0]], [0.0])
    (V / "_resumo.json").write_text("{}")

    assert not vetores.trazer(carta, [V])["escrito"] and not vetores.pasta_dos_blocos(projeto.abrir(carta)).exists()
    r = vetores.trazer(carta, [V], confirmado=True)
    assert r["novas"] == 2 and r["quadros"] == 3 and r["bytes_f16"] == 3 * 4 * 2 and r["ignorados"] == []
    proj = projeto.abrir(carta)
    c = [f for f in analise.todas(proj) if f["camada"] == "vetores"][0]
    assert vetores.ler_bloco(proj, c).dtype == np.dtype("<f2")
    assert vetores.trazer(carta, [V], confirmado=True)["ja_estavam"] == 2          # de novo: nada duplica

    q = np.array([0, 1, 0, 0], dtype=np.float32)                                     # parece o 2º quadro do A001C001
    a = vetores.procurar_frase(proj, "x", vetor=q, receita=RECEITA)
    assert a["resultados"][0]["nome"] == "A001C001" and a["resultados"][0]["t"] == 2.0
    assert a["resultados"][0]["tc"] == "01:00:02;00" and a["resultados"][0]["q"] == 60
    outra = vetores.procurar_frase(proj, "x", vetor=q, receita={**RECEITA, "visao_sha256": "zzz"})
    assert outra["estado"] == "outro_modelo" and outra["resultados"] == []          # modelos diferentes não se comparam


def test_endereco_do_siglip_nunca_e_o_loopback(monkeypatch):
    monkeypatch.setenv("CICLOASSIST_SIGLIP", "http://127.0.0.1:7825")
    assert vetores.endereco() == ""
    monkeypatch.setenv("CICLOASSIST_SIGLIP", "192.168.1.4")
    assert vetores.endereco() == "http://192.168.1.4:7825"


def _carta_com_vetores(tmp_path):
    b, cam, fx3, mix, iso, px, px3 = _brutos(tmp_path)
    carta = tmp_path / "CARTA_ABERTA"
    dos_brutos.montar(carta, b, {}, "X", confirmado=True)
    V = tmp_path / "VETORES"
    _par(V, "A001C001", cam, [[1, 0, 0, 0], [0.9, 0.1, 0, 0]], [0.0, 2.0])
    _par(V, "C0001", fx3, [[0.8, 0.2, 0, 0]], [0.0])
    vetores.trazer(carta, [V], confirmado=True)
    A = tmp_path / "ANALISE"
    A.mkdir()
    (A / "n.json").write_text(json.dumps({"original": cam, "modelo": "m", "nota": {"descricao": "Pôr do sol",
                                                                                  "etiquetas": ["sol", "praia"]}}))
    analise.trazer(carta, [A], [], confirmado=True)
    return projeto.abrir(carta), cam, fx3


def test_sem_servidor_a_frase_vem_da_maquina_e_fica_guardada(tmp_path, sonda_falsa, monkeypatch):
    from cicloassist.carta import texto_siglip
    proj, cam, fx3 = _carta_com_vetores(tmp_path)
    monkeypatch.setattr(vetores, "endereco", lambda: "")                         # servidor nenhum
    feitas = []
    monkeypatch.setattr(texto_siglip, "disponivel", lambda: tmp_path)
    monkeypatch.setattr(texto_siglip, "vetor", lambda f: (feitas.append(f) or np.array([0, 0, 1, 0], np.float32),
                                                          dict(RECEITA)))
    r = vetores.procurar_frase(proj, "Uma Praia")
    assert r["estado"] == "ok" and r["como"] == "nesta máquina" and feitas == ["Uma Praia"]
    r = vetores.procurar_frase(proj, "uma  praia")                               # a mesma frase: guardada na Carta
    assert r["como"] == "guardada" and feitas == ["Uma Praia"]


def test_sem_modelo_nem_servidor_o_vocabulario_aproxima_e_diz(tmp_path, sonda_falsa, monkeypatch):
    from cicloassist.carta import texto_siglip
    proj, cam, fx3 = _carta_com_vetores(tmp_path)
    monkeypatch.setattr(vetores, "endereco", lambda: "")
    monkeypatch.setattr(texto_siglip, "disponivel", lambda: None)
    assert vetores.procurar_frase(proj, "praia")["estado"] == "sem_modelo"       # sem vocabulário ainda: dito
    base = {"sol": [1, 0, 0, 0], "praia": [0, 1, 0, 0]}
    feito = vetores.fazer_vocabulario(proj, lambda ts: (np.array([base.get(t, [0, 0, 0, 1]) for t in ts], np.float32),
                                                        dict(RECEITA)))
    assert feito["termos"] >= 3                                                  # sol, praia, pôr (3+ letras)
    r = vetores.procurar_frase(proj, "o sol na praia")
    assert r["estado"] == "ok" and r["como"] == "vocabulário" and "APROXIMADA" in r["avisos"][-1]


def test_parecidos_com_esta_imagem_sem_modelo(tmp_path, sonda_falsa):
    from cicloassist.carta import dos_brutos as db
    proj, cam, fx3 = _carta_com_vetores(tmp_path)
    m = db._midia_por_arquivo(proj)[db._n(cam)]
    r = vetores.procurar_parecidos(proj, m)
    assert r["como"] == "sem modelo" and [x["nome"] for x in r["resultados"]] == ["C0001"]   # sem ela mesma


def test_a_parte_de_texto_local_so_no_mac(monkeypatch):
    from cicloassist.carta import texto_siglip
    monkeypatch.setattr(texto_siglip.sys, "platform", "win32")
    assert not texto_siglip.permitido() and texto_siglip.disponivel() is None
