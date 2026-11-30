"""O serviço do navegador da Carta (etapa 5.1): Locais, colunas, caminho, a lista em páginas, os grupos sob demanda, as
mídias abaixo de uma pasta — e a leitura guardada que faz uma Carta grande responder rápido."""
from __future__ import annotations

import inspect
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from cicloassist.carta import navegador as N
from cicloassist.carta import projeto, referencias
from cicloassist.carta.projeto import CartaErro


@pytest.fixture
def disco(tmp_path):
    """Um "volume": uma produção (Carta) com a bin Montagem e um sub-projeto; uma pasta comum; uma oculta."""
    raiz = tmp_path / "HD"
    prod = raiz / "PRODUCOES" / "O FILME"
    prod.mkdir(parents=True)
    proj = projeto.novo(prod, "O Filme", "24000/1001")
    from cicloassist.carta import bins
    bins.nova(proj, "", "Montagem")
    referencias.criar(proj, "Montagem", "A001_C001", {"tipo": "video", "tc": "10:00:00:00"}, {"nle": "avid"})
    sub = prod / "Cor"
    sub.mkdir()
    projeto.novo(sub, "Cor", "24000/1001")
    (raiz / "PRODUCOES" / "solta").mkdir()
    (raiz / "PRODUCOES" / ".sync").mkdir()
    return raiz


def test_o_caminho_da_pagina_so_entra_absoluto_local_e_existente(tmp_path):
    for ruim in ("", "relativo/x", "//servidor/share", "\\\\servidor\\share", str(tmp_path / ".." / "x"), str(tmp_path / "nao")):
        with pytest.raises(CartaErro):
            N.caminho_aceito(ruim)
    assert N.caminho_aceito(str(tmp_path)) == tmp_path


def test_a_coluna_diz_o_que_cada_pasta_e(disco):
    c = N.coluna(str(disco / "PRODUCOES"))
    tipos = {p["nome"]: p["tipo"] for p in c["pastas"]}
    assert tipos == {"O FILME": "carta", "solta": "pasta"}                       # a oculta (.sync) não entra
    assert c["carta"] is None
    dentro = N.coluna(str(disco / "PRODUCOES" / "O FILME"))
    assert dentro["carta"]["nome"] == "O Filme"
    assert {p["nome"]: (p["tipo"], p.get("n")) for p in dentro["pastas"]} == {"Cor": ("sub", None), "Montagem": ("bin", 1)}


def test_cada_pasta_da_coluna_traz_as_datas_para_a_janela_ordenar(disco):
    """O menu da navegação ordena por data de modificação e de criação (autor, 2026-11-29): a coluna manda as duas."""
    solta = disco / "PRODUCOES" / "solta"
    os.utime(solta, (1_700_000_000, 1_700_000_000))
    c = {p["nome"]: p for p in N.coluna(str(disco / "PRODUCOES"))["pastas"]}
    assert c["solta"]["mod"] == pytest.approx(1_700_000_000)
    assert "criado" in c["solta"]                      # None onde o sistema não guarda a criação (Linux)
    dentro = {p["nome"]: p for p in N.coluna(str(disco / "PRODUCOES" / "O FILME"))["pastas"]}
    assert dentro["Montagem"]["mod"] > 0               # a bin também


def test_o_caminho_vai_do_volume_ate_a_pasta(disco):
    degraus = N.caminho_ate(str(disco / "PRODUCOES" / "O FILME" / "Montagem.cartabin"))
    assert [d["nome"] for d in degraus[-3:]] == ["PRODUCOES", "O FILME", "Montagem"]   # a bin pelo nome
    assert degraus[-1]["caminho"] == str(disco / "PRODUCOES" / "O FILME" / "Montagem.cartabin")


def _sintetica(tmp_path, n=10):
    from carta_sintetica import gerar
    raiz = tmp_path / "SINT"
    gerar(raiz, n)
    return raiz


def test_a_lista_vem_em_paginas_e_o_item_vira_grupo(tmp_path):
    raiz = _sintetica(tmp_path)
    p1 = N.lista(str(raiz / "Diarias.cartabin"), 0, 4)
    p3 = N.lista(str(raiz / "Diarias.cartabin"), 8, 4)
    assert (p1["total"], len(p1["linhas"]), len(p3["linhas"])) == (10, 4, 2)
    assert p1["linhas"][0]["nome"] == "A000_C000"
    corte = N.lista(str(raiz / "Montagem.cartabin"), referenciados=True)["linhas"][0]
    assert (corte["nome"], corte["filhos"]) == ("CORTE", 5)                     # 5 subclipes = o grupo
    assert N.lista(str(raiz / "Montagem.cartabin"))["linhas"][0]["filhos"] == 0          # sem o interruptor, sem grupo


def test_abrir_o_grupo_traz_um_nivel_em_paginas(tmp_path):
    raiz = _sintetica(tmp_path)
    corte = N.lista(str(raiz / "Montagem.cartabin"), referenciados=True)["linhas"][0]
    g = N.filhos_de(str(raiz / "Montagem.cartabin"), corte["id"], 0, 3)
    assert (g["total"], len(g["linhas"])) == (5, 3)
    sub = g["linhas"][0]
    assert sub["tipo"] == "subclipe (A\\V)" and sub["revelada"] and sub["filhos"] == 2
    midias = N.filhos_de(str(raiz / "Montagem.cartabin"), sub["id"])["linhas"]
    assert [m["tipo"] for m in midias] == ["vídeo", "som"]                      # o vídeo antes do som
    with pytest.raises(CartaErro):
        N.filhos_de(str(raiz / "Montagem.cartabin"), "nao-existe")


def test_as_midias_abaixo_de_uma_pasta(tmp_path):
    raiz = _sintetica(tmp_path)
    assert N.midias_abaixo(str(raiz))["total"] == 20                            # 10 vídeos + 10 sons (ocultos)
    assert N.midias_abaixo(str(raiz / "Diarias.cartabin"))["total"] == 10
    # a bin da timeline: o que ela usa conta, mesmo morando oculto na Carta
    assert N.midias_abaixo(str(raiz / "Montagem.cartabin"))["total"] == 10
    fora = N.midias_abaixo(str(tmp_path))
    assert (len(fora["cartas"]), fora["total"], fora["completo"]) == (1, 20, True)


def test_a_leitura_guardada_ve_o_que_mudou(tmp_path):
    """A Carta lida fica guardada; criar um arquivo muda a data da pasta e a próxima leitura o vê."""
    raiz = _sintetica(tmp_path, 4)
    proj = projeto.abrir(raiz)
    antes = len(referencias.todas(proj))
    referencias.criar(proj, "Diarias", "NOVA", {"tipo": "video", "tc": "11:00:00:00"}, {"nle": "avid"})
    assert len(referencias.todas(proj)) == antes + 1
    assert N.lista(str(raiz / "Diarias.cartabin"))["total"] == 5


def test_os_favoritos_ficam_no_app(disco):
    alvo = str(disco / "PRODUCOES" / "O FILME")
    assert [f["caminho"] for f in N.mudar_favorito(alvo, True)] == [alvo]
    assert N.mudar_favorito(alvo, True) == N.favoritos()                         # guardar de novo não repete
    assert N.mudar_favorito(alvo, False) == []
    assert not (disco / "PRODUCOES" / "O FILME" / ".carta" / "favoritos.json").exists()


def test_os_volumes_desta_maquina():
    vs = N.volumes()
    assert vs and all(os.path.isdir(v["caminho"]) for v in vs)
    assert len({os.path.realpath(v["caminho"]) for v in vs}) == len(vs)          # sem repetir o mesmo disco
    assert vs[-1]["sistema"]                                                     # o do sistema por último


def test_o_codec_sondado_fica_gravado(tmp_path, monkeypatch):
    from cicloassist.carta import vista
    arq = tmp_path / "x.bin"
    arq.write_bytes(b"0" * 10)
    chamadas = []
    monkeypatch.setattr(vista.subprocess, "run", lambda *a, **k: chamadas.append(1) or type("R", (), {"stdout": json.dumps(
        {"streams": [{"codec_type": "video", "codec_name": "prores", "profile": "Proxy"}]}).encode()})())
    monkeypatch.setattr(vista, "_CODECS", {})
    monkeypatch.setattr(vista, "_CODECS_LIDO", False)
    assert vista.codec(str(arq)) == "ProRes Proxy" and len(chamadas) == 1
    vista._gravar_codecs()
    monkeypatch.setattr(vista, "_CODECS", {})
    monkeypatch.setattr(vista, "_CODECS_LIDO", False)
    assert vista.codec(str(arq)) == "ProRes Proxy" and len(chamadas) == 1      # lido do disco, sem sondar de novo


# ── a 5.2: o que a janela nova pede ao serviço ───────────────────────────────────────────────────────────────────

def test_a_quarentena_da_carta_nao_e_uma_bin_nas_colunas(disco):
    prod = disco / "PRODUCOES" / "O FILME"
    (prod / projeto.QUARENTENA).mkdir()
    nomes = [p["nome"] for p in N.coluna(str(prod))["pastas"]]
    assert projeto.QUARENTENA not in nomes and "Montagem" in nomes


def test_as_colunas_da_bin_ficam_na_pasta_dela_e_a_quarentena_nao_as_leva(disco):
    prod = disco / "PRODUCOES" / "O FILME"
    bin_ = str(prod / "Montagem.cartabin")
    assert N.colunas_da_bin(bin_) == {"colunas": None, "larguras": {}}           # nunca escolhidas: a página usa o padrão
    g = N.gravar_colunas(bin_, ["status", "tc", "inventada", "tc"], {"tc": 10, "inventada": 99, "codec": 5000})
    assert g == {"colunas": ["nome", "status", "tc"], "larguras": {"tc": 36, "codec": 2000}}   # o nome é fixo; o resto, conferido
    assert N.colunas_da_bin(bin_) == g
    from cicloassist.carta import bins
    assert bins.ler(prod / "Montagem.cartabin")["colunas"]["colunas"] == g["colunas"]   # na própria bin
    assert projeto.quarentena(projeto.abrir(prod)) == []                         # é NOSSO: fica onde está
    with pytest.raises(CartaErro):
        N.gravar_colunas(str(disco / "PRODUCOES" / "solta"), ["tc"])             # fora de uma Carta não grava


def test_entrar_numa_carta_pelas_colunas_a_autoriza(disco, monkeypatch):
    from cicloassist.servico import rotas_carta as R
    estado = {}
    monkeypatch.setattr(R._config, "ler_estado", lambda: dict(estado))
    monkeypatch.setattr(R._config, "gravar_estado", lambda d: estado.update(d))

    class P:
        def __init__(self, corpo): self._c = corpo
        def json(self): return self._c

    r = json.loads(R.rota_carta_nav_abrir(P({"caminho": str(disco / "PRODUCOES" / "O FILME" / "Montagem.cartabin")})).corpo)
    assert r["ok"] and r["projeto"]["nome"] == "O Filme"
    assert str(disco / "PRODUCOES" / "O FILME") in R._autorizadas()
    r = json.loads(R.rota_carta_nav_abrir(P({"caminho": str(disco / "PRODUCOES" / "solta")})).corpo)
    assert not r["ok"] and "não é um projeto" in r["motivo"]


# ── a 5.3: a aba Arquivos ─────────────────────────────────────────────────────────────────────────────────────────

def test_a_aba_arquivos_mede_aqui_e_diz_o_que_e_de_outra_maquina(disco, tmp_path):
    from cicloassist.carta import diario
    prod = disco / "PRODUCOES" / "O FILME"
    proj = projeto.abrir(prod)
    _c, ref = referencias.criar(proj, "Montagem", "A002_C001", {"tipo": "video", "tc": "11:00:00:00"}, {"nle": "avid"})
    aqui = tmp_path / "A002_C001.mov"
    aqui.write_bytes(b"x")
    diario.acrescentar(proj, {"fato": "forma", "midia": ref["id"], "forma": "trabalho", "arquivo": str(aqui),
                              "por": "entrou por aqui"})
    diario.acrescentar(proj, {"fato": "forma", "midia": ref["id"], "forma": "original", "arquivo": str(tmp_path / "sumiu.braw"),
                              "por": "entrou por aqui"})
    diario.acrescentar(proj, {"fato": "forma", "midia": ref["id"], "forma": "avid", "arquivo": "D:\\Avid MediaFiles\\MXF\\1\\a.mxf",
                              "volume": "D:", "relativo": "Avid MediaFiles/MXF/1/a.mxf", "por": "entrou por aqui"},
                      quem="EDITOR-WINDOWS")
    r = N.arquivos(str(prod / "Montagem.cartabin"), [ref["id"]])
    assert r["completo"] and len(r["midias"]) == 1
    fs = r["midias"][0]["formas"]
    assert [f["forma"] for f in fs] == ["avid", "original", "trabalho"]            # a ordem: MC, original, convertido
    estado = {f["forma"]: f["estado"] for f in fs}
    if os.name != "nt":
        assert estado == {"avid": "outra", "original": "offline", "trabalho": "online"}
        assert fs[0]["maquina"] == "EDITOR-WINDOWS" and not fs[0]["esta_maquina"]
    assert r["contas"]["online"] == 1 and r["contas"]["formas"] == {"avid": 1, "original": 1, "trabalho": 1}


def test_a_aba_arquivos_de_um_item_desce_ate_as_midias(disco):
    from cicloassist.carta import itens
    prod = disco / "PRODUCOES" / "O FILME"
    proj = projeto.abrir(prod)
    m = next(d for _c, d in referencias.todas(proj))
    sig = inspect.signature(itens.criar) if hasattr(itens, "criar") else None
    if sig is None:
        pytest.skip("sem criador de item simples")
    sub = itens.criar(proj, "Montagem", "SUB", {"tipo": "recorte", "midia": m["id"], "entrada_q": 0, "saida_q": 10},
                      {"nle": "avid"})
    sub_id = (sub[1] if isinstance(sub, tuple) else sub)["id"]
    r = N.arquivos(str(prod / "Montagem.cartabin"), [sub_id])
    assert [x["id"] for x in r["midias"]] == [m["id"]]
    assert r["contas"]["sem_forma"] == 1                                              # a mídia sem arquivo conhecido é dita
