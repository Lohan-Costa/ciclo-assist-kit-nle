"""O relink automático em lote da Carta (etapa 5.4, `cicloassist/carta/relink.py`).

Os volumes são pastas do `tmp_path` passadas em `vols` (o HD "renomeado" é a mesma árvore com outro nome), e os fatos
`forma` são escritos direto no diário, como outra máquina os escreveria.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from cicloassist.carta import anexar, diario, projeto, referencias, relink
from cicloassist.carta.projeto import maquina
from _bins_de_teste import bin_  # noqa: E402

OUTRA = "EDITOR2-WIN"


@pytest.fixture
def proj(tmp_path):
    raiz = tmp_path / "PROJETO"
    raiz.mkdir()
    p = projeto.novo(raiz, "Projeto", "24000/1001")
    bin_(p, "D01")
    return p


def _ref(proj, nome="A001_C001", tipo="video"):
    _, d = referencias.criar(proj, "D01", nome, {"nome_da_fonte": nome, "tipo": tipo}, {})
    return d["id"]


def _vol(tmp_path, nome, rel="DIA01/A001_C001.mov", conteudo=b"mesmo"):
    v = tmp_path / nome
    a = v.joinpath(*rel.split("/"))
    a.parent.mkdir(parents=True, exist_ok=True)
    a.write_bytes(conteudo)
    return {"nome": nome, "caminho": str(v)}, a


def _forma(proj, midia, forma="trabalho", rel="DIA01/A001_C001.mov", quem=None, **extra):
    return diario.acrescentar(proj, {"fato": "forma", "midia": midia, "forma": forma, "volume": "HD1", "relativo": rel,
                                     "arquivo": f"/nao/existe/HD1/{rel}", "por": "teste", **extra}, quem=quem)


def test_o_hd_com_outro_nome_volta_sem_varrer_e_tira_o_vinculo_antigo(proj, tmp_path):
    m = _ref(proj)
    antigo = _forma(proj, m)
    v, arq = _vol(tmp_path, "HD2")
    r = relink.relinkar(proj, [m], vols=[v])
    assert [x["arquivo"] for x in r["religadas"]] == [str(arq)] and r["faltam"] == []
    (f,) = diario.formas(proj)[m]                       # o antigo saiu (tirado), o novo é desta máquina
    assert f["arquivo"] == str(arq) and f["maquina"] == maquina() and f["por"].startswith("relink: mesmo caminho em HD2")
    assert f["tamanho"] == len(b"mesmo")
    assert any(x["fato"] == "tirar" and x["vinculo"] == antigo["id"] for x in diario.fatos(proj))
    # de novo: já está online, nada se grava
    r2 = relink.relinkar(proj, [m], vols=[v])
    assert r2["ja_online"] == 1 and r2["religadas"] == []


def test_fazer_falso_so_conta(proj, tmp_path):
    m = _ref(proj)
    _forma(proj, m)
    v, _ = _vol(tmp_path, "HD2")
    antes = len(diario.fatos(proj))
    r = relink.relinkar(proj, [m], vols=[v], fazer=False)
    assert len(r["religadas"]) == 1 and len(diario.fatos(proj)) == antes


def test_o_mesmo_caminho_com_outro_arquivo_nao_e_a_midia(proj, tmp_path):
    m = _ref(proj)
    v, arq = _vol(tmp_path, "HD2", conteudo=b"outro conteudo")
    from cicloassist.midia import identidade
    certo = tmp_path / "certo.mov"
    certo.write_bytes(b"mesmo")
    _forma(proj, m, impressao=identidade.impressao(certo))
    r = relink.relinkar(proj, [m], vols=[v])
    assert r["religadas"] == [] and r["faltam"][0]["forma"] == "trabalho"
    assert "impressão" in r["recusas"][m][0]


def test_o_relativo_de_fora_nunca_e_seguido(proj, tmp_path):
    m = _ref(proj)
    _forma(proj, m, rel="../../fora.mov")
    v = {"nome": "HD2", "caminho": str(tmp_path / "HD2" / "a" / "b")}
    (tmp_path / "HD2" / "a" / "b").mkdir(parents=True)
    (tmp_path / "HD2" / "fora.mov").write_bytes(b"x")
    r = relink.relinkar(proj, [m], vols=[v])
    assert r["religadas"] == []
    for ruim in ("/abs/x.mov", "\\\\host\\share\\x.mov", "C:\\x.mov", "a/../b.mov", ""):
        assert relink._relativo_seguro(ruim) is None
    assert relink._relativo_seguro("DIA01\\A.mov") == ["DIA01", "A.mov"]


def test_so_a_forma_que_esta_maquina_usa(proj, tmp_path):
    m = _ref(proj)
    _forma(proj, m, "original", rel="ORIG/A001_C001.braw", quem=OUTRA)
    _forma(proj, m, "trabalho", rel="CONV/A001_C001.mov")              # esta máquina usava o convertido
    v, _ = _vol(tmp_path, "HD2", rel="ORIG/A001_C001.braw")
    _vol(tmp_path, "HD2", rel="CONV/A001_C001.mov")
    r = relink.relinkar(proj, [m], vols=[v])
    assert [x["forma"] for x in r["religadas"]] == ["trabalho"]


def test_a_duvida_vira_pergunta_e_o_destino_resolve(proj, tmp_path):
    m = _ref(proj)
    _forma(proj, m, "original", rel="ORIG/A001_C001.braw", quem=OUTRA)
    _forma(proj, m, "trabalho", rel="CONV/A001_C001.mov", quem=OUTRA)
    v, _ = _vol(tmp_path, "HD2", rel="ORIG/A001_C001.braw")
    _vol(tmp_path, "HD2", rel="CONV/A001_C001.mov")
    r = relink.relinkar(proj, [m], vols=[v])
    assert r["religadas"] == [] and r["pergunta"]["midias"] == 1
    assert [o["forma"] for o in r["pergunta"]["opcoes"]] == ["trabalho", "original"]
    assert r["pergunta"]["opcoes"][1]["texto"] == "mídia original"
    r2 = relink.relinkar(proj, [m], vols=[v], destino="original")
    assert [x["forma"] for x in r2["religadas"]] == ["original"] and r2["pergunta"] is None


def test_os_vizinhos_decidem_antes_de_perguntar(proj, tmp_path):
    a, b = _ref(proj, "A"), _ref(proj, "B")
    on = tmp_path / "LOCAL" / "A.mov"
    on.parent.mkdir()
    on.write_bytes(b"a")
    diario.acrescentar(proj, {"fato": "forma", "midia": a, "forma": "trabalho", **referencias.onde(on), "por": "t"})
    _forma(proj, b, "original", rel="ORIG/B.braw", quem=OUTRA)
    _forma(proj, b, "trabalho", rel="CONV/B.mov", quem=OUTRA)
    v, _ = _vol(tmp_path, "HD2", rel="CONV/B.mov")
    _vol(tmp_path, "HD2", rel="ORIG/B.braw")
    r = relink.relinkar(proj, [a, b], vols=[v])
    assert r["ja_online"] == 1 and [(x["nome"], x["forma"]) for x in r["religadas"]] == [("B", "trabalho")]


def test_dois_volumes_com_o_mesmo_caminho(proj, tmp_path):
    """Sem impressão no diário: dois arquivos diferentes = empate do editor; a escolha dele grava. Com a mesma
    impressão (o HD e o backup), um só, sem perguntar."""
    m = _ref(proj)
    _forma(proj, m)
    v2, a2 = _vol(tmp_path, "HD2", conteudo=b"um")
    v3, _a3 = _vol(tmp_path, "HD3", conteudo=b"dois")
    r = relink.relinkar(proj, [m], vols=[v2, v3])
    assert r["religadas"] == [] and len(r["empates"][0]["candidatos"]) == 2
    relink.escolher(proj, m, "trabalho", [str(a2)])
    assert relink.relinkar(proj, [m], vols=[v2, v3])["ja_online"] == 1

    n = _ref(proj, "A001_C002")
    _forma(proj, n, rel="DIA01/A001_C002.mov")
    v4, _ = _vol(tmp_path, "HD4", rel="DIA01/A001_C002.mov", conteudo=b"igual")
    v5, _ = _vol(tmp_path, "HD5", rel="DIA01/A001_C002.mov", conteudo=b"igual")
    r = relink.relinkar(proj, [n], vols=[v4, v5])
    assert len(r["religadas"]) == 1 and r["empates"] == []


def test_escolher_recusa_o_que_nao_existe_ou_vem_de_fora(proj, tmp_path):
    m = _ref(proj)
    with pytest.raises(projeto.CartaErro):
        relink.escolher(proj, m, "trabalho", [str(tmp_path / "nao.mov")])
    with pytest.raises(projeto.CartaErro):
        relink.escolher(proj, m, "trabalho", ["\\\\host\\x.mov"])
    with pytest.raises(projeto.CartaErro):
        relink.escolher(proj, "nao-e-midia", "trabalho", [str(tmp_path)])


def test_sem_arquivo_conhecido_e_sem_pasta(proj, tmp_path):
    m, n = _ref(proj, "SEM"), _ref(proj, "LONGE")
    _forma(proj, n)
    r = relink.relinkar(proj, [m, n], vols=[])
    motivos = {x["nome"]: x["motivo"] for x in r["faltam"]}
    assert "Adicionar referência" in motivos["SEM"] and "indique a pasta" in motivos["LONGE"]


# ── a pasta (mídia de verdade, gerada pelo ffmpeg) ─────────────────────────────────────────────────────────────────

def _video(caminho, tc, fonte="testsrc2", q="3"):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"{fonte}=s=320x180:r=24000/1001:d=2",
                    "-timecode", tc, "-c:v", "mpeg4", "-q:v", q, str(caminho)], check=True)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sem ffmpeg")
def test_a_pasta_acha_a_copia_e_o_casador_o_resto_e_so_a_forma_certa(proj, tmp_path):
    """Os convertidos saíram do lugar: um copiado para outra pasta (a impressão), outro refeito (o casador). Na mesma
    pasta, os ORIGINAIS com o mesmo nome e TC (`.mov`) nunca viram o convertido (`.mp4`), e a cópia de dentro de
    `.sync/` não conta."""
    conv = tmp_path / "CONV"
    _video(conv / "A001_C001.mp4", "10:00:00:00")
    _video(conv / "A001_C002.mp4", "11:00:00:00")
    anexar.mandar_arquivos(proj, "D01", sorted(conv.iterdir()), "trabalho", "premiere")
    ids = {d["nome"]: d["id"] for _, d in referencias.todas(proj)}
    nova = tmp_path / "NOVA"
    (nova / "copia").mkdir(parents=True)
    shutil.move(str(conv / "A001_C001.mp4"), str(nova / "copia" / "A001_C001.mp4"))
    _video(nova / "refeito" / "A001_C002.mp4", "11:00:00:00", q="8")         # refeito: outros bytes, a mesma mídia
    (conv / "A001_C002.mp4").unlink()
    _video(nova / "originais" / "A001_C001.mov", "10:00:00:00")              # a outra forma: não pode ser aberta
    _video(nova / ".sync" / "A001_C002.mp4", "11:00:00:00")
    r = relink.relinkar(proj, list(ids.values()), vols=[])
    assert len(r["faltam"]) == 2 and r["religadas"] == []
    r = relink.relinkar(proj, list(ids.values()), pasta=nova, vols=[])
    por = {x["nome"]: (x["arquivo"], x["por"]) for x in r["religadas"]}
    assert por["A001_C001"] == (str(nova / "copia" / "A001_C001.mp4"), "a cópia na pasta (impressão)")
    assert por["A001_C002"][0] == str(nova / "refeito" / "A001_C002.mp4") and por["A001_C002"][1].endswith("na pasta")
    assert r["faltam"] == [] and r["empates"] == []
    vivos = diario.formas(proj)
    assert all(len(vivos[i]) == 1 for i in ids.values())                  # os antigos tirados


def test_as_rotas_so_para_o_projeto_aberto_por_aqui(proj, tmp_path, monkeypatch):
    import json
    from cicloassist.servico import rotas_carta as R
    estado = {}
    monkeypatch.setattr(R._config, "ler_estado", lambda: dict(estado))
    monkeypatch.setattr(R._config, "gravar_estado", lambda d: estado.update(d))
    monkeypatch.setattr(relink, "relinkar", lambda p, ids, **k: {"ids": ids, **{x: str(y) for x, y in k.items()}})

    class P:
        def __init__(self, corpo): self._c = corpo
        def json(self): return self._c

    m = _ref(proj)
    bin_c = str(proj.raiz / "D01.cartabin")
    r = json.loads(R.rota_carta_relink(P({"caminho": bin_c, "ids": [m]})).corpo)
    assert not r["ok"] and "não foi aberto" in r["motivo"]
    R._autorizar(proj.raiz)
    r = json.loads(R.rota_carta_relink(P({"caminho": bin_c, "ids": [m, 3], "destino": "original"})).corpo)
    assert r["ok"] and r["ids"] == [m] and r["destino"] == "original" and r["pasta"] == "None"
    monkeypatch.setattr(R, "_escolher_pasta", lambda titulo: None)
    r = json.loads(R.rota_carta_relink(P({"caminho": bin_c, "ids": [m], "procurar": True})).corpo)
    assert r == {"ok": True, "cancelado": True}
    r = json.loads(R.rota_carta_relink_escolher(P({"caminho": bin_c, "midia": m, "forma": "trabalho",
                                                   "arquivos": [str(tmp_path / "nao.mov")]})).corpo)
    assert not r["ok"] and "não está mais lá" in r["motivo"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sem ffmpeg")
def test_o_anexar_tambem_nao_desce_em_pasta_oculta(proj, tmp_path):
    conv = tmp_path / "CONV"
    _video(conv / "A001_C001.mp4", "10:00:00:00")
    anexar.mandar_arquivos(proj, "D01", [conv / "A001_C001.mp4"], "trabalho", "premiere")
    outra = tmp_path / "OUTRA"
    _video(outra / ".sync" / "Archive" / "A001_C001.mp4", "10:00:00:00", q="8")
    c = anexar.anexar(proj, outra, "original")
    assert c.vinculos == [] and c.sem_par == [] and c.empates == {}


# ── a 5.5: o pontual e o Adicionar referência ─────────────────────────────────────────────────────────────────────

def test_o_pontual_so_mexe_nas_escolhidas(proj, tmp_path):
    """5 mídias offline que voltariam pelo outro volume; o editor escolhe 3 — as outras 2 ficam intocadas."""
    ids = []
    for i in range(5):
        m = _ref(proj, f"C{i}")
        _forma(proj, m, rel=f"DIA01/C{i}.mov")
        _vol(tmp_path, "HD2", rel=f"DIA01/C{i}.mov")
        ids.append(m)
    v = {"nome": "HD2", "caminho": str(tmp_path / "HD2")}
    antes = {m: [f["id"] for f in diario.formas(proj)[m]] for m in ids}
    r = relink.relinkar(proj, ids[:3], vols=[v], formas_pedidas={m: ["trabalho"] for m in ids[:3]})
    assert sorted(x["nome"] for x in r["religadas"]) == ["C0", "C1", "C2"]
    depois = diario.formas(proj)
    assert all(depois[m][0]["arquivo"].startswith(str(tmp_path / "HD2")) for m in ids[:3])
    assert all([f["id"] for f in depois[m]] == antes[m] for m in ids[3:])         # intocadas


def test_a_forma_apontada_vale_mais_que_a_escolha_do_programa(proj, tmp_path):
    m = _ref(proj)
    _forma(proj, m, "trabalho", rel="CONV/A001_C001.mov")                       # a que esta máquina usava
    _forma(proj, m, "original", rel="ORIG/A001_C001.braw", quem=OUTRA)
    v, _ = _vol(tmp_path, "HD2", rel="ORIG/A001_C001.braw")
    _vol(tmp_path, "HD2", rel="CONV/A001_C001.mov")
    assert [x["forma"] for x in relink.relinkar(proj, [m], vols=[v], fazer=False)["religadas"]] == ["trabalho"]
    r = relink.relinkar(proj, [m], vols=[v], formas_pedidas={m: ["original"]})
    assert [x["forma"] for x in r["religadas"]] == ["original"] and r["pergunta"] is None


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sem ffmpeg")
def test_adicionar_referencia_so_nas_escolhidas_e_sem_tirar_nada(proj, tmp_path):
    mxf = tmp_path / "MC"
    for i in range(4):
        _video(mxf / f"A001_C00{i}.mov", f"1{i}:00:00:00")
    anexar.mandar_arquivos(proj, "D01", sorted(mxf.iterdir()), "avid", "avid")
    ids = {d["nome"]: d["id"] for _, d in referencias.todas(proj)}
    conv = tmp_path / "CONV"
    for i in range(4):
        _video(conv / "dia1" / f"A001_C00{i}.mp4", f"1{i}:00:00:00")
    _video(conv / "dia1" / "OUTRA.mp4", "20:00:00:00")
    escolhidas = [ids["A001_C000"], ids["A001_C002"]]
    antes = {m: len(diario.formas(proj)[m]) for m in ids.values()}
    r = relink.adicionar(proj, escolhidas, conv, "trabalho")
    assert sorted(x["nome"] for x in r["adicionadas"]) == ["A001_C000", "A001_C002"] and r["faltam"] == []
    depois = diario.formas(proj)
    for nome, m in ids.items():
        fs = sorted(f["forma"] for f in depois[m])
        assert fs == (["avid", "trabalho"] if m in escolhidas else ["avid"]), nome   # a do MC ficou; as outras intocadas
    assert antes[ids["A001_C001"]] == len(depois[ids["A001_C001"]])
    r2 = relink.adicionar(proj, escolhidas, conv, "trabalho")
    assert r2["ja_tinham"] == 2 and r2["adicionadas"] == []
    # numa pasta sem nada delas: dito, nada gravado
    vazia = tmp_path / "VAZIA"
    _video(vazia / "SOBRA.mp4", "21:00:00:00")
    r3 = relink.adicionar(proj, [ids["A001_C003"]], vazia, "trabalho")
    assert r3["adicionadas"] == [] and r3["faltam"][0]["motivo"].startswith("não achei")
    with pytest.raises(projeto.CartaErro):
        relink.adicionar(proj, escolhidas, conv, "outra")


def test_as_rotas_do_pontual_e_do_adicionar(proj, tmp_path, monkeypatch):
    import json
    from cicloassist.servico import rotas_carta as R
    estado = {}
    monkeypatch.setattr(R._config, "ler_estado", lambda: dict(estado))
    monkeypatch.setattr(R._config, "gravar_estado", lambda d: estado.update(d))
    visto = {}
    monkeypatch.setattr(relink, "relinkar", lambda p, ids, **k: visto.update(k) or {"ok": 1})
    monkeypatch.setattr(relink, "adicionar", lambda p, ids, pasta, forma: {"ids": ids, "pasta": pasta, "forma": forma})

    class P:
        def __init__(self, corpo): self._c = corpo
        def json(self): return self._c

    m = _ref(proj)
    R._autorizar(proj.raiz)
    bin_c = str(proj.raiz / "D01.cartabin")
    json.loads(R.rota_carta_relink(P({"caminho": bin_c, "ids": [m], "formas": {m: ["original", 7]}})).corpo)
    assert visto["formas_pedidas"] == {m: ["original"]}
    monkeypatch.setattr(R, "_escolher_pasta", lambda titulo: "/x")
    r = json.loads(R.rota_carta_referencia_adicionar(P({"caminho": bin_c, "ids": [m], "forma": "trabalho"})).corpo)
    assert r == {"ok": True, "ids": [m], "pasta": "/x", "forma": "trabalho"}
    r = json.loads(R.rota_carta_referencia_adicionar(P({"caminho": bin_c, "ids": [m], "forma": "x"})).corpo)
    assert not r["ok"]
    monkeypatch.setattr(R, "_escolher_pasta", lambda titulo: None)
    r = json.loads(R.rota_carta_referencia_adicionar(P({"caminho": bin_c, "ids": [m], "forma": "trabalho"})).corpo)
    assert r == {"ok": True, "cancelado": True}


# ── a 5.6: a referência INDICADA pelo editor ──────────────────────────────────────────────────────────────────────

def _som(caminho, segundos=2, canais=2):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:duration={segundos}",
                    "-ac", str(canais), str(caminho)], check=True)


def _video_de(caminho, tc, segundos):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=320x180:r=24000/1001:d={segundos}",
                    "-timecode", tc, "-c:v", "mpeg4", str(caminho)], check=True)


@pytest.fixture
def com_recorte(proj, tmp_path):
    """Uma mídia de vídeo de 2 s (TC 10:00:00:00), um recorte que usa os quadros 0–40 (1,67 s) e o original que sumiu."""
    from cicloassist.carta import itens
    orig = tmp_path / "ORIG" / "A001_C001.mov"
    _video_de(orig, "10:00:00:00", 2)
    anexar.mandar_arquivos(proj, "D01", [orig], "original", "avid")
    (m,) = [d["id"] for _, d in referencias.todas(proj)]
    itens.criar(proj, "D01", "RECORTE", {"tipo": "recorte", "midia": m, "entrada_q": 0, "saida_q": 40}, {})
    orig.unlink()
    return m


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sem ffmpeg")
def test_indicar_aceita_o_arquivo_certo_e_a_antiga_fica(proj, tmp_path, com_recorte):
    m = com_recorte
    certo = tmp_path / "PERDIDO" / "A001_Cxx1.mov"                                   # o nome com o caractere perdido
    _video_de(certo, "10:00:00:00", 2)
    r = relink.indicar(proj, m, "original", [str(certo)])
    assert r["nivel"] == "aceita" and r["gravada"] and r["por"] == "indicada pelo editor"
    fs = diario.formas(proj)[m]
    assert len(fs) == 2 and {f["por"] for f in fs} >= {"indicada pelo editor"}          # a antiga NÃO saiu
    assert any(f["fato"] == "provas" and f["nivel"] == "aceita" for f in diario.fatos(proj))
    assert all(p["bate"] is not False for p in r["provas"])


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sem ffmpeg")
def test_indicar_recusa_o_mais_curto_que_o_trecho_usado(proj, tmp_path, com_recorte):
    m = com_recorte
    curto = tmp_path / "X" / "curto.mov"
    _video_de(curto, "10:00:00:00", 1)
    antes = len(diario.fatos(proj))
    r = relink.indicar(proj, m, "original", [str(curto)])
    assert r["nivel"] == "recusa" and not r["gravada"] and "RECORTE" in r["porque"]
    assert len(diario.fatos(proj)) == antes                                           # nada gravado
    assert relink.indicar(proj, m, "original", [str(curto)], confirmar=True)["gravada"] is False   # recusa é recusa
    som = tmp_path / "X" / "som.wav"
    _som(som, 2)
    assert "não tem vídeo" in relink.indicar(proj, m, "original", [str(som)])["porque"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sem ffmpeg")
def test_indicar_pede_confirmacao_na_diferenca(proj, tmp_path, com_recorte):
    m = com_recorte
    longo = tmp_path / "X" / "longo.mov"
    _video_de(longo, "11:00:00:00", 3)                                     # mais longo e com outro TC: cobre o trecho
    r = relink.indicar(proj, m, "original", [str(longo)])
    assert r["nivel"] == "confirma" and not r["gravada"] and "duração" in r["porque"] and "TC" in r["porque"]
    assert {p["criterio"]: p["bate"] for p in r["provas"]}["trecho usado"] is True
    r2 = relink.indicar(proj, m, "original", [str(longo)], confirmar=True)
    assert r2["gravada"] and r2["por"] == "indicada com diferença"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sem ffmpeg")
def test_indicar_recusa_o_som_sem_o_canal_usado(proj, tmp_path):
    from cicloassist.carta import itens
    est = tmp_path / "SOM" / "CENA_SALAO.wav"
    _som(est, 2, canais=2)
    anexar.mandar_arquivos(proj, "D01", [est], "original", "avid")
    (m,) = [d["id"] for _, d in referencias.todas(proj)]
    itens.criar(proj, "D01", "SO O CANAL 2", {"tipo": "recorte", "midia": m, "entrada_q": 0, "saida_q": 24,
                                              "canais": [2]}, {})
    mono = tmp_path / "X" / "CENA_SALÃO.wav"
    _som(mono, 2, canais=1)
    r = relink.indicar(proj, m, "original", [str(mono)])
    assert r["nivel"] == "recusa" and "canal 2" in r["porque"]
    with pytest.raises(projeto.CartaErro):
        relink.indicar(proj, m, "original", ["\\\\host\\x.wav"])


def test_a_rota_do_indicar(proj, tmp_path, monkeypatch):
    import json
    from cicloassist.servico import rotas_carta as R
    from cicloassist.servico import seletor
    estado = {}
    monkeypatch.setattr(R._config, "ler_estado", lambda: dict(estado))
    monkeypatch.setattr(R._config, "gravar_estado", lambda d: estado.update(d))
    visto = {}
    monkeypatch.setattr(relink, "indicar", lambda p, m, f, a, confirmar=False: visto.update(m=m, f=f, a=a, c=confirmar)
                        or {"nivel": "aceita", "gravada": True})

    class P:
        def __init__(self, corpo): self._c = corpo
        def json(self): return self._c

    m = _ref(proj)
    R._autorizar(proj.raiz)
    bin_c = str(proj.raiz / "D01.cartabin")
    monkeypatch.setattr(seletor, "escolher", lambda *a, **k: [])
    assert json.loads(R.rota_carta_referencia_indicar(P({"caminho": bin_c, "midia": m, "forma": "original"})).corpo) \
        == {"ok": True, "cancelado": True}
    monkeypatch.setattr(seletor, "escolher", lambda *a, **k: ["/x/escolhido.wav"])
    r = json.loads(R.rota_carta_referencia_indicar(P({"caminho": bin_c, "midia": m, "forma": "original"})).corpo)
    assert r["arquivos"] == ["/x/escolhido.wav"] and visto["c"] is False
    json.loads(R.rota_carta_referencia_indicar(P({"caminho": bin_c, "midia": m, "forma": "original",
                                                  "arquivos": ["/y.wav"], "confirmar": True})).corpo)
    assert visto["a"] == ["/y.wav"] and visto["c"] is True
