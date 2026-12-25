"""Arquivos e Carta hostis (S8 a S12 de `docs/seguranca/2026-12-24-vermelho-azul.md`).

A pasta da Carta é escrita por outras ilhas. Aqui, cada caso é uma pasta feita de propósito para atacar quem a abre; a rede
nunca é tocada de verdade: o toque é interceptado e anotado."""
from __future__ import annotations

import gzip
import json
import ntpath
import os
import time
import zipfile

import pytest

from cicloassist import descompactar, documento
from cicloassist.carta import analise, bins, diario, entrega_prproj, forma, itens, miniatura, projeto, relacoes, vetores, vista
from cicloassist.nle.premiere import headless

HOST = "\\\\hostil.invalid\\share"


@pytest.fixture
def carta(tmp_path, monkeypatch):
    monkeypatch.setenv("CICLOASSIST_DADOS", str(tmp_path / "dados"))
    (tmp_path / "carta").mkdir()
    return projeto.novo(tmp_path / "carta", "P", "24")


@pytest.fixture
def rede(monkeypatch):
    tocou = []

    def espia(mod, nome):
        velho = getattr(mod, nome)

        def f(a, *r, **k):
            if "hostil.invalid" in str(a):
                tocou.append((nome, str(a)))
                raise FileNotFoundError(2, "o teste não vai à rede")
            return velho(a, *r, **k)
        monkeypatch.setattr(mod, nome, f)

    for nome in ("stat", "lstat", "scandir", "mkdir", "open"):
        espia(os, nome)
    for nome in ("realpath", "exists", "isfile", "isdir"):
        espia(os.path if os.name == "nt" else ntpath, nome)
    return tocou


def _item(i="a", arquivo=None, **k):
    return {"arquivo": arquivo or f"{i}.item.json", "oculta": False,
            "dados": {"carta_aberta": itens.FORMATO, "id": i, "nome": f"item {i}", "tipo": "recorte", "midia": "m", **k}}


def _bin(proj, entradas, id_="b1", nome="X"):
    b = proj.raiz / f"{nome}.cartabin"
    b.write_text(json.dumps({"carta_aberta": bins.FORMATO, "id": id_, "nome": nome, "entradas": entradas}), encoding="utf-8")
    return b


def _diario(pasta, *linhas):
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "outra-ilha.jsonl").write_text("\n".join(json.dumps(x) for x in linhas) + "\n", encoding="utf-8")


# ── S8 · um nome que vira caminho ───────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("s, ok", [
    ("A001_C003.ref.json", True), ("cena 07 – cópia.item.json", True), ("a" * 32, True), (".ocultas", True),
    (HOST + "\\a.item.json", False), ("//h/s", False), ("../../x", False), ("..", False), (".", False), ("C:x", False),
    ("a/b", False), ("a\0b", False), ("", False), (" ", False), ("x ", False), ("x.", False), (5, False), (None, False)])
def test_nome_simples(s, ok):
    assert forma.nome_simples(s) is ok


def test_olhar_uma_bin_nao_procura_o_host_escrito_nela(carta, rede):
    b = _bin(carta, [_item("ruim", HOST + "\\a.item.json"), _item("bom")])
    linhas = json.dumps(vista.conteudo(carta, ["X.cartabin"], True), ensure_ascii=False)
    assert "item bom" in linhas and "item ruim" not in linhas
    miniatura.alvo(carta, "ruim")
    assert bins.entrada(b / "bom.item.json")["id"] == "bom"
    assert rede == []


@pytest.mark.parametrize("ident", ["../../../fora", HOST + "\\x", "C:/fora", 5, ["a"]])
def test_o_id_da_bin_nao_escolhe_onde_a_versao_e_gravada(carta, rede, ident, tmp_path):
    b = _bin(carta, [_item()], ident)
    antes = b.read_bytes()
    with pytest.raises(projeto.CartaErro), bins.editar(carta, b) as ed:
        ed.mudou = True
    assert rede == [] and b.read_bytes() == antes
    assert not (tmp_path / "fora").exists() and not list(tmp_path.rglob("*__*.cartabin"))


def test_a_entrada_torta_sai_da_vista_e_continua_na_bin(carta):
    torta = {"arquivo": "../fora.item.json", "dados": {"id": "z", "nome": "z"}}
    b = _bin(carta, [_item("a"), torta, 7])
    for _ in range(2):                   # gravar duas vezes não perde nem repete
        with bins.editar(carta, b) as ed:
            ed.mudou = True
    d = json.loads(b.read_text(encoding="utf-8"))
    assert [e["dados"]["id"] for e in d["entradas"]] == ["a"] and d["ilegiveis"] == [torta, 7]


# ── S9 · o bloco dos vetores e o manifesto ──────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("bloco", [HOST + "\\v.f16", "../../../alvo.f16", "vetores/../../alvo.f16", "C:/alvo.f16", None, 5])
def test_o_bloco_dos_vetores_so_sai_da_pasta_dele(carta, rede, bloco):
    with pytest.raises(ValueError):
        vetores.ler_bloco(carta, {"dados": {"bloco": bloco, "n": 2, "dim": 2}})
    assert rede == []


def test_o_bloco_de_verdade_continua_sendo_lido(carta):
    vetores.pasta_dos_blocos(carta).mkdir(parents=True)
    (vetores.pasta_dos_blocos(carta) / "a.f16").write_bytes(b"\0" * 8)
    assert vetores.ler_bloco(carta, {"dados": {"bloco": "vetores/a.f16", "n": 2, "dim": 2, "dtype": "<f2"}}).shape == (2, 2)


def test_o_manifesto_nao_manda_procurar_na_rede(carta, rede, tmp_path):
    pasta = tmp_path / "convertidos"
    pasta.mkdir()
    (pasta / relacoes.ARQUIVO).write_text(json.dumps({"formato": relacoes.FORMATO, "pares": [
        5, {"convertido": "x"}, {"convertido": {"arquivo": HOST + "\\a.mov"}, "original": {"arquivo": "C:/a.mov"}},
        {"convertido": {"arquivo": "a.mov"}, "original": {"arquivo": HOST + "\\a.mov"}}]}), encoding="utf-8")
    assert relacoes.registrar_do_manifesto(carta, pasta, "trabalho") == [] and rede == []


# ── S10 · um valor do tipo errado não leva a Carta inteira ──────────────────────────────────────────────────────────

BOA = {"fato": "forma", "id": "b", "midia": "m2", "ts": "2", "arquivo": "C:/bom.mov"}


@pytest.mark.parametrize("ruim", [
    {"fato": "forma", "midia": "m", "arquivo": "C:/x"}, {**BOA, "id": "a", "ts": 5}, {**BOA, "id": "a", "midia": ["m"]},
    {**BOA, "id": ["a"]}, {"fato": "tirar", "id": "a", "vinculo": ["m"], "ts": "1"}, {"fato": {"a": 1}, "id": "q"},
    {"fato": "angulo", "id": "z", "item": ["a"], "ts": "1"}, {**BOA, "id": "a", "arquivos": [{"x": 1}]},
    {**BOA, "id": "a", "arquivo": [HOST]}, 5, []])
def test_uma_linha_torta_do_diario_nao_derruba_as_outras(carta, ruim):
    _diario(carta.registro, ruim, BOA)
    assert list(diario.formas(carta)) == ["m2"] and itens.todos(carta) == []


def test_uma_linha_torta_da_analise_nao_derruba_as_outras(carta):
    boa = {"fato": "analise", "id": "1", "midia": "m", "camada": "vetores", "ts": "1", "dados": {}}
    _diario(analise.pasta(carta), {**boa, "ts": 3}, {**boa, "midia": {}}, {**boa, "camada": None}, {**boa, "dados": 5}, boa)
    assert list(analise.indice(carta)) == ["m"] and len(analise.indice(carta)["m"]) == 1
    assert vetores._indice(carta) == []


@pytest.mark.parametrize("ruim", [
    {"tipo": "sincronizado"}, {"tipo": "grupo"}, {"tipo": "grupo", "fontes": [5]}, {"tipo": "sequencia", "trilhas": [5]},
    {"tipo": "sequencia", "trilhas": [{"clipes": {"a": 1}}]}, {"id": ["x"]}, {"nome": 5}, {"identidade": []},
    {"entrou_por": {"nle": []}}, {"identidade": {"quadros": "x"}}, {"entrada_q": "x"}, {"tipo": []}])
def test_uma_entrada_torta_nao_derruba_a_bin(carta, ruim):
    _bin(carta, [{"arquivo": "r.item.json", "dados": {**_item("r")["dados"], **ruim}}, _item("bom")])
    assert "item bom" in json.dumps(vista.conteudo(carta, ["X.cartabin"], True), ensure_ascii=False)
    assert miniatura.alvo(carta, "bom") is None and [d["id"] for _, d in itens.todos(carta)] == ["bom"]


def test_a_entrada_sem_nome_fica_com_o_do_arquivo(carta):
    e = _item("a", "A001.item.json")
    del e["dados"]["nome"]
    _bin(carta, [e])
    assert "A001" in json.dumps(vista.conteudo(carta, ["X.cartabin"], True)) and itens.todos(carta)[0][1]["nome"] == "A001"


def test_grupos_que_se_contem_nao_prendem_a_leitura(carta):
    _bin(carta, [_item("a", tipo="grupo", midia=None, fontes=[{"item": "b"}]),
                 _item("b", tipo="grupo", midia=None, fontes=[{"item": "a"}])])
    assert vista.conteudo(carta, ["X.cartabin"], True) and miniatura.alvo(carta, "a") is None


@pytest.mark.parametrize("d", [[1], 5, {"carta_aberta": projeto.FORMATO, "nome": 5}, None])
def test_o_projeto_json_torto_e_dito(carta, d):
    (carta.interna / "projeto.json").write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(projeto.CartaErro):
        projeto.abrir(carta.raiz)


# ── S11 e S12 · o documento e o projeto que crescem ao abrir ────────────────────────────────────────────────────────

def _docx(tmp_path, corpo):
    p = tmp_path / "roteiro.docx"
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", corpo)
    return p


@pytest.mark.parametrize("pedaco", ["<w:br ", "<w:tab ", "<", "<w:p "])
def test_etiqueta_sem_fechar_nao_prende_o_docx(tmp_path, pedaco):
    t = time.monotonic()
    documento.ler(_docx(tmp_path, pedaco * 20_000))      # `<w:br `: 9 s antes
    assert time.monotonic() - t < 2


def test_o_docx_normal_le_igual(tmp_path):
    corpo = '<w:p><w:t>INT. CASA</w:t><w:br w:type="x"/><w:t>A &amp; B</w:t></w:p><w:p><w:tab/><w:t>fala</w:t></w:p>'
    assert documento.ler(_docx(tmp_path, corpo)) == "INT. CASA\nA & B\n\tfala"


def test_o_docx_bomba_e_recusado_com_frase(tmp_path, monkeypatch):
    monkeypatch.setattr(documento, "TETO_DO_CORPO", 1 << 20)
    with pytest.raises(documento.DocumentoIlegivel, match="não parece um roteiro"):
        documento.ler(_docx(tmp_path, b"a" * (2 << 20)))


def test_o_prproj_bomba_para_antes_de_encher_a_memoria(tmp_path, monkeypatch):
    monkeypatch.setattr(descompactar, "LIVRE_BYTES", 1 << 20)
    p = tmp_path / "bomba.prproj"
    p.write_bytes(gzip.compress(b"<a>" + b"b" * (24 << 20) + b"</a>"))
    with pytest.raises(descompactar.GrandeDemais):
        entrega_prproj._ler_prproj(str(p))
    assert headless.midias_do_prproj(str(p)) == set()


def test_gunzip_e_o_da_stdlib_no_que_e_de_verdade():
    dados = os.urandom(3 << 20)
    assert descompactar.gunzip(gzip.compress(dados) + gzip.compress(b"fim")) == dados + b"fim"
    assert descompactar.passa(40 << 20, 812 << 20)       # o maior projeto de verdade medido abre em 812 MB


def test_o_gzip_roto_nao_escapa_do_vigia(tmp_path):
    p = tmp_path / "roto.prproj"
    p.write_bytes(gzip.compress(b"x" * 1000)[:20] + b"\xff" * 20)
    assert headless.midias_do_prproj(str(p)) == set()
