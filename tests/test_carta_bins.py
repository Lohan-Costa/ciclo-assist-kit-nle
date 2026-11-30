"""A bin num arquivo só, com cadeado (proposta 2026-11-28-bin-com-cadeado): o cadeado (pegar, conferir, renovar,
liberar, parado, assumir), a gravação só com o cadeado, o Attic, a cópia de quem perdeu, e o conversor."""
from __future__ import annotations

import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from cicloassist.carta import bins, cadeado, itens, projeto, referencias
from cicloassist.carta.projeto import CartaErro


@pytest.fixture
def proj(tmp_path):
    raiz = tmp_path / "O FILME"
    (raiz / "Cenas").mkdir(parents=True)
    return projeto.novo(raiz, "O Filme", "24000/1001")


def _disputar(arq, fila, largada):
    while time.time() < largada:
        pass
    fila.put(cadeado.pegar(arq, "b1") is not None)


# ── o cadeado ─────────────────────────────────────────────────────────────────

def test_o_cadeado_mora_ao_lado_da_bin_com_o_mesmo_nome(tmp_path):
    assert cadeado.do_arquivo(tmp_path / "CENA 07.cartabin") == tmp_path / "CENA 07.cartalck"


def test_so_um_pega_o_cadeado_mesmo_ao_mesmo_tempo(tmp_path):
    arq = tmp_path / "D01.cartabin"
    for _ in range(5):
        cadeado.do_arquivo(arq).unlink(missing_ok=True)
        fila, largada = mp.Queue(), time.time() + 0.3
        ps = [mp.Process(target=_disputar, args=(arq, fila, largada)) for _ in range(4)]
        [p.start() for p in ps]
        [p.join() for p in ps]
        assert sorted(fila.get() for _ in ps) == [False, False, False, True]


def test_quem_tem_o_cadeado_sabe_na_hora_que_o_perdeu(tmp_path):
    arq = tmp_path / "D01.cartabin"
    c = cadeado.pegar(arq, "b1", "lohan", "MAC")
    assert c and c.conferir() and cadeado.pegar(arq, "b1") is None
    cadeado.do_arquivo(arq).unlink()                       # apagado à mão, como o .binlck
    assert not c.conferir() and c.perdido
    assert not c.renovar(forcar=True)                      # perdido não ressuscita o cadeado
    assert cadeado.ler(arq) is None


def test_renovar_soma_no_contador_so_quando_e_hora(tmp_path, monkeypatch):
    arq = tmp_path / "D01.cartabin"
    c = cadeado.pegar(arq, "b1")
    assert c.ciclo() and cadeado.ler(arq)["n"] == 0        # conferir a cada 5 s não grava
    monkeypatch.setattr(cadeado, "RENOVAR_S", 0.0)
    assert c.ciclo() and cadeado.ler(arq)["n"] == 1


def test_de_fora_o_parado_e_pelo_relogio_de_quem_olha(tmp_path, monkeypatch):
    arq = tmp_path / "D01.cartabin"
    c = cadeado.pegar(arq, "b1", "lohan", "MAC")
    o = cadeado.Observador()
    assert o.olhar(arq, agora=0)["estado"] == "de_outro"
    monkeypatch.setattr(cadeado, "PARADO_S", 60.0)
    assert o.olhar(arq, agora=59)["estado"] == "de_outro"
    visto = o.olhar(arq, agora=61)
    assert visto["estado"] == "parado" and visto["quem"] == "lohan"
    c.renovar(forcar=True)                                 # o dono voltou: o contador mudou, a conta zera
    assert o.olhar(arq, agora=62)["estado"] == "de_outro"


def test_o_padrao_do_parado_e_2_minutos_e_a_renovacao_cabe_nele():
    """Autor, 2026-11-29: o prazo é para o app que sumiu sem avisar (era 30 min). Renovar a cada 30 s deixa 4 sinais
    dentro do prazo: um que falhe na rede não deixa a bin parada."""
    import importlib
    import os
    if "CICLO_CARTA_PARADO_S" not in os.environ:
        m = importlib.reload(cadeado)
        assert m.PARADO_S == 2 * 60 and m.PARADO_S / m.RENOVAR_S >= 4


def test_assumir_a_bin_parada_e_o_dono_antigo_perde(tmp_path):
    arq = tmp_path / "D01.cartabin"
    dono = cadeado.pegar(arq, "b1", "lohan", "MAC")
    visto = cadeado.Observador().olhar(arq)
    novo = cadeado.assumir(arq, "b1", visto, "ana", "WIN", espera_s=0)
    assert novo and novo.conferir() and cadeado.ler(arq)["quem"] == "ana"
    assert not dono.conferir()


def test_nao_assume_se_o_dono_voltou_depois_de_visto(tmp_path):
    arq = tmp_path / "D01.cartabin"
    dono = cadeado.pegar(arq, "b1")
    visto = cadeado.Observador().olhar(arq)
    dono.renovar(forcar=True)
    assert cadeado.assumir(arq, "b1", visto, espera_s=0) is None and dono.conferir()


def test_liberar_so_tira_o_cadeado_que_e_meu(tmp_path):
    arq = tmp_path / "D01.cartabin"
    dono = cadeado.pegar(arq, "b1")
    outro = cadeado.assumir(arq, "b1", None, espera_s=0)
    dono.liberar()
    assert cadeado.ler(arq)["token"] == outro.token
    outro.liberar()
    assert cadeado.ler(arq) is None


# ── a bin ─────────────────────────────────────────────────────────────────────

def test_a_bin_nova_nunca_nasce_por_cima_de_outra(proj):
    a, da = bins.nova(proj, "Cenas", "CENA 07")
    b, db = bins.nova(proj, "Cenas", "CENA 07")
    assert a.name == "CENA 07.cartabin" and b.name == "CENA 07 (2).cartabin" and da["id"] != db["id"]
    assert bins.ler(a)["entradas"] == [] and sorted(bins.todas(proj)) == sorted([a, b])
    with pytest.raises(CartaErro):
        bins.nova(proj, "Nao Existe", "X")


def test_so_grava_com_o_cadeado_e_a_versao_anterior_vai_para_o_attic(proj):
    caminho, dados = bins.nova(proj, "Cenas", "CENA 07")
    c = cadeado.pegar(caminho, dados["id"])
    dados["entradas"].append({"arquivo": "A.ref.json", "oculta": False, "dados": {"id": "m1"}})
    bins.gravar(proj, caminho, dados, c)
    assert len(bins.ler(caminho)["entradas"]) == 1
    versoes = list((proj.interna / "versoes" / dados["id"]).iterdir())
    assert len(versoes) == 1 and bins.ler(versoes[0])["entradas"] == []      # a de antes, vazia
    cadeado.do_arquivo(caminho).unlink()
    with pytest.raises(bins.CadeadoPerdido):
        bins.gravar(proj, caminho, dados, c)


def test_quem_perdeu_o_cadeado_grava_uma_copia_ao_lado(proj):
    caminho, dados = bins.nova(proj, "Cenas", "CENA 07")
    dados["entradas"].append({"arquivo": "A.ref.json", "oculta": False, "dados": {"id": "m1"}})
    copia = bins.copia_de_quem_perdeu(proj, caminho, dados)
    d = bins.ler(copia)
    assert copia.parent == caminho.parent and "CENA 07 – cópia de" in copia.name
    assert d["id"] != dados["id"] and d["entradas"][0]["dados"]["id"] == "m1"
    assert bins.ler(caminho)["entradas"] == []                                 # a de outro, intocada


def test_a_quarentena_nao_leva_a_bin_nem_o_cadeado(proj):
    caminho, dados = bins.nova(proj, "Cenas", "CENA 07")
    cadeado.pegar(caminho, dados["id"])
    (proj.raiz / "Cenas" / "solto.txt").write_text("x")
    movidos = projeto.quarentena(proj)
    assert [m[0].name for m in movidos] == ["solto.txt"]
    assert caminho.exists() and cadeado.do_arquivo(caminho).exists()


# ── o conversor ───────────────────────────────────────────────────────────────

def _solto(pasta: Path, nome: str, dados: dict) -> dict:
    """Um arquivo do formato de ANTES (`.ref.json`/`.item.json` solto na pasta)."""
    pasta.mkdir(parents=True, exist_ok=True)
    d = {"id": __import__("uuid").uuid4().hex, "nome": nome.split(".")[0], **dados}
    (pasta / nome).write_text(json.dumps(d), encoding="utf-8")
    return d


def test_o_conversor_leva_cada_pasta_a_uma_bin_com_o_que_ela_usa(proj):
    ref = {"carta_aberta": referencias.FORMATO, "tipo": "video"}
    a = _solto(proj.raiz / "Diarias" / "D01", "A001.ref.json", {**ref, "identidade": {"tc": "01:00:00:00"}})
    b = _solto(proj.raiz / "Diarias" / "D01", "B001.ref.json", {**ref, "identidade": {"tc": "02:00:00:00"}})
    som = _solto(proj.ocultas, "x.ref.json", {**ref, "nome": "SOM", "identidade": {}})
    sub = _solto(proj.raiz / "Cenas", "SUB.item.json", {"carta_aberta": itens.FORMATO, "tipo": "recorte",
                                                        "midia": som["id"], "entrada_q": 0, "saida_q": 10})
    (proj.raiz / "Cenas" / ".colunas.carta.json").write_text(json.dumps({"colunas": ["nome", "tc"], "larguras": {}}))
    plano = bins.converter(proj)
    assert sorted(plano["bins"]) == ["Cenas.cartabin", "Diarias/D01.cartabin"] and plano["ocultas"] == 1
    assert (proj.raiz / "Diarias" / "D01").is_dir()                            # o plano não mexe em nada
    bins.converter(proj, fazer=True)
    d01 = bins.ler(proj.raiz / "Diarias" / "D01.cartabin")
    assert [e["dados"]["id"] for e in d01["entradas"]] == [a["id"], b["id"]] and d01["nome"] == "D01"
    cenas = bins.ler(proj.raiz / "Cenas.cartabin")
    assert [(e["dados"]["id"], e["oculta"]) for e in cenas["entradas"]] == [(sub["id"], False), (som["id"], True)]
    assert cenas["colunas"]["colunas"] == ["nome", "tc"]
    assert not (proj.raiz / "Diarias" / "D01").exists()                        # vazia: foi para o antigo
    antigo = list((proj.interna / "antigo").rglob("*.ref.json"))
    assert len(antigo) == 3                                                    # nada se apagou
    assert {d["id"] for _c, d in referencias.todas(proj)} == {a["id"], b["id"], som["id"]}   # e a Carta lê as bins


# ── a troca: os gestos da Carta sobre as bins ─────────────────────────────────

def test_a_bin_de_outro_nao_se_muda_e_diz_quem_esta_com_ela(proj):
    caminho, dados = bins.nova(proj, "Cenas", "CENA 07")
    cadeado.pegar(caminho, dados["id"], "ana", "WIN")                          # outra pessoa abriu a bin
    with pytest.raises(bins.BinDeOutro, match="ana"):
        referencias.criar(proj, "Cenas/CENA 07", "A001", {"tipo": "video"}, {})
    assert bins.ler(caminho)["entradas"] == []


def test_o_mandar_com_a_bin_fechada_pega_e_solta_o_cadeado(proj):
    caminho, _ = bins.nova(proj, "Cenas", "CENA 07")
    referencias.criar(proj, "Cenas/CENA 07", "A001", {"tipo": "video"}, {})
    assert len(bins.ler(caminho)["entradas"]) == 1 and cadeado.ler(caminho) is None


def test_a_janela_abre_a_bin_e_quem_perde_o_cadeado_grava_a_copia(proj):
    caminho, _ = bins.nova(proj, "Cenas", "CENA 07")
    assert bins.abrir_para_editar(proj, caminho)["estado"] == "meu"
    referencias.criar(proj, "Cenas/CENA 07", "A001", {"tipo": "video"}, {})
    assert cadeado.ler(caminho) is not None                                    # a janela continua com ele
    cadeado.do_arquivo(caminho).unlink()                                       # apagado à mão (o .binlck preso)
    cadeado.pegar(caminho, "x", "ana", "WIN")                                  # e outra pessoa pegou
    with pytest.raises(bins.CadeadoPerdido, match="cópia"):
        referencias.criar(proj, "Cenas/CENA 07", "B001", {"tipo": "video", "tc": "1"}, {})
    copias = [b for b in bins.todas(proj) if "cópia de" in b.name]
    assert len(copias) == 1 and len(bins.ler(copias[0])["entradas"]) == 2      # o trabalho não se perdeu
    assert len(bins.ler(caminho)["entradas"]) == 1                             # e a bin da ana ficou intocada


def test_o_item_leva_para_a_bin_dele_a_copia_oculta_do_que_usa(proj):
    bins.nova(proj, "", "D01")
    bins.nova(proj, "", "CENAS")
    _, cam = referencias.criar(proj, "D01", "CAM", {"tipo": "video", "tc": "10:00:00:00"}, {})
    _, sub, _ = itens.criar(proj, "CENAS", "SUB", {"tipo": "recorte", "midia": cam["id"], "entrada_q": 0, "saida_q": 5}, {})
    cenas = bins.ler(proj.raiz / "CENAS.cartabin")
    assert [(e["dados"]["id"], e["oculta"]) for e in cenas["entradas"]] == [(sub["id"], False), (cam["id"], True)]
    assert [d["id"] for _c, d in referencias.todas(proj)] == [cam["id"]]       # a mesma mídia: uma só no projeto
    assert not bins.e_oculto(next(c for c, d in referencias.todas(proj)))      # a visível vale


def test_o_ciclo_avisa_a_bin_perdida(proj):
    caminho, _ = bins.nova(proj, "", "D01")
    bins.abrir_para_editar(proj, caminho)
    assert bins.ciclo() == []
    cadeado.do_arquivo(caminho).unlink()
    assert [p["nome"] for p in bins.ciclo()] == ["D01"] and bins.estado(caminho)["estado"] == "livre"
