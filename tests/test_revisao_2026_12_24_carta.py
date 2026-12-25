"""A revisão da área da Carta (2026-12-24): um teste por achado aceito, cada um provado falhando no código de antes."""
import json
import os
import re
import threading
import time
import unicodedata
from pathlib import Path

import numpy as np
import pytest

from cicloassist.carta import (anexar, analise, bins, cadeado, diario, dos_brutos, entrega_premiere, itens, projeto,
                               referencias, relink, texto_siglip, vetores, vitrine)
from test_carta_dos_brutos import _brutos, _f, sonda_falsa  # noqa: F401 — a fixture

#: Pasta com espaço no fim, criada no Mac: o Windows a vê com U+F028 no lugar dele (banco, matriz de plataforma)
MAKING = "Making of\uf028" if os.name == "nt" else "Making of "

PRAZO = 60.0


@pytest.fixture(autouse=True)
def _cadeados_limpos():
    bins._MEUS.clear()
    yield
    bins.fechar_todas()


@pytest.fixture
def proj(tmp_path):
    raiz = tmp_path / "PROJ"
    raiz.mkdir()
    return projeto.novo(raiz.resolve(), "T", "24")


def _midia(proj, bin_, nome, tipo="video", **ident):
    return referencias.criar(proj, bin_, nome, {"tipo": tipo, "nome_da_fonte": nome, **ident}, {})[1]["id"]


def _sync(img, som, **mais):
    return {"tipo": "sincronizado", "duracao_q": 100, "imagem": {"midia": img, "inicio_q": 0},
            "som": {"midia": som, "inicio_q": 0}, **mais}


def _nomes(b):
    return sorted((e["dados"].get("nome"), bool(e.get("oculta"))) for e in bins.ler(b)["entradas"])


def _ids(b):
    return {e["dados"]["id"] for e in bins.ler(b)["entradas"]}


def _correr(*alvos):
    """As funções juntas, em threads, COM PRAZO: um travamento reprova em vez de pendurar a suíte."""
    erros, largada = [], threading.Barrier(len(alvos))

    def corre(f):
        try:
            largada.wait(10)
            f()
        except BaseException as e:  # noqa: BLE001
            erros.append(e)
    ts = [threading.Thread(target=corre, args=(f,), daemon=True) for f in alvos]
    fim = time.monotonic() + PRAZO
    for t in ts:
        t.start()
    for t in ts:
        t.join(max(0.0, fim - time.monotonic()))
    assert not any(t.is_alive() for t in ts), "travou: uma thread não terminou no prazo"
    return erros


def _rede_pisca(monkeypatch, vezes):
    """As próximas `vezes` leituras de um cadeado falham; devolve o contador do que falta."""
    ler, resta = Path.read_text, [vezes]

    def falha(self, *a, **k):
        if self.suffix == cadeado.SUFIXO and resta[0] > 0:
            resta[0] -= 1
            raise OSError(5, "a rede piscou")
        return ler(self, *a, **k)
    monkeypatch.setattr(Path, "read_text", falha)
    return resta


# ── A1: a trava de cada bin, da leitura à gravação ────────────────────────────

def test_a1_gestos_juntos_na_mesma_bin_nao_se_apagam(proj):
    b, _ = bins.nova(proj, "", "CENA")
    bins.abrir_para_editar(proj, b)
    oks = []

    def escreve(t):
        def f():
            for i in range(12):
                with bins.editar(proj, b) as ed:
                    ed.por(f"{t}-{i}.ref.json", {"id": f"{t}-{i}"})
                    time.sleep(0.001)
                oks.append(f"{t}-{i}")
        return f
    erros = _correr(*(escreve(t) for t in range(6)))
    assert set(oks) - _ids(b) == set(), "um gesto disse ok e sumiu"
    assert erros == [] and len(oks) == 72
    assert bins.estado(b)["estado"] == "meu"
    assert not list(Path(proj.raiz).rglob("*.parcial"))


def test_a1_mover_cruzado_com_o_ciclo_nao_perde_nem_trava(proj):
    a, _ = bins.nova(proj, "", "A")
    b, _ = bins.nova(proj, "", "B")
    la = [_midia(proj, "A", f"a{i}") for i in range(10)]
    lb = [_midia(proj, "B", f"b{i}") for i in range(10)]
    bins.abrir_para_editar(proj, a)
    bins.abrir_para_editar(proj, b)
    acabou = threading.Event()
    perdidas = []

    def ciclos():
        while not acabou.is_set():
            bins.renovar_todas()
            perdidas.extend(bins.ciclo())
            time.sleep(0.001)
    vigia = threading.Thread(target=ciclos, daemon=True)
    vigia.start()
    try:
        erros = _correr(lambda: [vitrine.mover(proj, [i], "B") for i in la],
                        lambda: [vitrine.mover(proj, [i], "A") for i in lb],
                        lambda: [_midia(proj, "A", f"n{i}") for i in range(10)])
    finally:
        acabou.set()
        vigia.join(10)
    assert erros == [] and perdidas == []
    assert set(la) <= _ids(b) and set(lb) <= _ids(a) and len(_ids(a)) == 20
    assert not set(la) & _ids(a) and not set(lb) & _ids(b)


def test_a1_a_entrada_que_falha_solta_a_trava_e_o_cadeado(proj, monkeypatch):
    # guarda da trava NOVA (antes não havia trava): presa por uma falha, a bin ficaria fechada até o app reabrir
    monkeypatch.setattr(bins, "PRAZO_DA_TRAVA_S", 5.0, raising=False)
    b, _ = bins.nova(proj, "", "CENA")
    bom = b.read_text(encoding="utf-8")
    b.write_text("estragada", encoding="utf-8")
    with pytest.raises(projeto.CartaErro):
        with bins.editar(proj, b):
            pass
    assert not cadeado.do_arquivo(b).exists()
    with pytest.raises(ValueError):
        b.write_text(bom, encoding="utf-8")
        with bins.editar(proj, b):
            raise ValueError("o gesto falhou no meio")

    def outra_thread():
        with bins.editar(proj, b) as ed:
            ed.por("x.ref.json", {"id": "x"})
    assert _correr(outra_thread) == [] and _ids(b) == {"x"}


# ── A2 e M2: mover leva o que o item usa, e é tudo ou nada ────────────────────

def test_a2_o_item_movido_sobrevive_a_remocao_da_origem(proj):
    bins.nova(proj, "", "ORIGEM")
    d, _ = bins.nova(proj, "", "DESTINO")
    i, s = _midia(proj, "ORIGEM", "A001"), _midia(proj, "ORIGEM", "T001", "audio")
    it = itens.criar(proj, "ORIGEM", "SYNC", _sync(i, s), {})[1]["id"]
    vitrine.mover(proj, [it], "DESTINO")
    assert _nomes(d) == [("A001", True), ("SYNC", False), ("T001", True)]
    vitrine.remover_pasta(proj, "ORIGEM.cartabin")
    assert {d["id"] for _, d in referencias.todas(proj)} == {i, s}


def test_m2_origem_de_outra_pessoa_nada_muda_no_destino(proj):
    bins.nova(proj, "", "MINHA")
    o, x = bins.nova(proj, "", "ORIGEM")
    d, _ = bins.nova(proj, "", "DESTINO")
    a, b = _midia(proj, "MINHA", "A000"), _midia(proj, "ORIGEM", "A001")
    cadeado.pegar(o, x["id"], "ana", "ANA-POSTO2")
    with pytest.raises(bins.BinDeOutro, match="ana"):
        vitrine.mover(proj, [a, b], "DESTINO")
    assert _nomes(d) == [] and _nomes(o) == [("A001", False)]
    assert _nomes(Path(proj.raiz) / "MINHA.cartabin") == [("A000", False)]
    assert not cadeado.do_arquivo(d).exists()


# ── A3, A4, A5: o cadeado ─────────────────────────────────────────────────────

def test_a3_o_pedido_de_edicao_e_arquivo_nosso():
    assert projeto.e_nosso(cadeado.do_pedido("CENA 07.cartabin"))


@pytest.mark.skipif(os.name == "nt", reason="o atalho no Windows pede permissão de administrador")
def test_a4_a_copia_de_quem_perdeu_com_a_carta_aberta_por_um_atalho(proj, tmp_path):
    atalho = tmp_path / "atalho"
    atalho.symlink_to(proj.raiz, target_is_directory=True)
    p = projeto.abrir(atalho)
    assert p.raiz == atalho
    b, _ = bins.nova(p, "", "CENA")
    bins.abrir_para_editar(p, b)
    cadeado.do_arquivo(b).unlink()
    with pytest.raises(bins.CadeadoPerdido, match="cópia"):
        with bins.editar(p, b) as ed:
            ed.por("x.ref.json", {"id": "x"})
    copia = [c for c in bins.todas(p) if "cópia de" in c.name]
    assert len(copia) == 1 and _ids(copia[0]) == {"x"}


def test_a5_uma_leitura_que_falha_no_ciclo_nao_tira_a_bin_de_ninguem(proj, monkeypatch):
    b, _ = bins.nova(proj, "", "CENA")
    bins.abrir_para_editar(proj, b)
    resta = _rede_pisca(monkeypatch, 1)
    bins.renovar_todas()
    assert resta[0] == 0
    with bins.editar(proj, b) as ed:
        ed.por("x.ref.json", {"id": "x"})
    assert _ids(b) == {"x"} and bins.estado(b)["estado"] == "meu"


def test_a5_ilegivel_nao_grava_nao_copia_e_volta_sozinho(proj, monkeypatch):
    b, _ = bins.nova(proj, "", "CENA")
    bins.abrir_para_editar(proj, b)
    resta = _rede_pisca(monkeypatch, 10 ** 6)
    assert bins.ciclo() == [] and bins.estado(b)["estado"] == "meu"
    for _ in range(2):
        with pytest.raises(projeto.CartaErro, match="tente de novo") as e:
            with bins.editar(proj, b) as ed:
                ed.por("x.ref.json", {"id": "x"})
        assert not isinstance(e.value, (bins.CadeadoPerdido, bins.BinDeOutro))
    with pytest.raises(projeto.CartaErro, match="tente de novo"):
        bins.fechar(proj, b)
    assert bins.todas(proj) == [b] and _ids(b) == set()
    resta[0] = 0
    with bins.editar(proj, b) as ed:
        ed.por("x.ref.json", {"id": "x"})
    assert _ids(b) == {"x"}
    bins.fechar(proj, b)
    assert not cadeado.do_arquivo(b).exists()


def test_a5_ilegivel_entre_ler_e_gravar(proj, monkeypatch):
    b, _ = bins.nova(proj, "", "CENA")
    bins.abrir_para_editar(proj, b)
    with pytest.raises(projeto.CartaErro, match="tente de novo"):
        with bins.editar(proj, b) as ed:
            ed.por("x.ref.json", {"id": "x"})
            resta = _rede_pisca(monkeypatch, 10 ** 6)
    resta[0] = 0
    assert _ids(b) == set() and bins.todas(proj) == [b] and bins.estado(b)["estado"] == "meu"


# ── M1, B1: montar dos brutos ─────────────────────────────────────────────────

def _com_extras(tmp_path):
    b, *_ = _brutos(tmp_path)
    for rel in (f"{MAKING}/x.mov", "Making of 2/y.mov", unicodedata.normalize("NFD", "Gravação extra") + "/z.mov"):
        _f(b, f"DIA01_20261005/Camera_Media/{rel}")
    return b


@pytest.mark.parametrize("pasta, sai", [("Making of", "x.mov"), ("Making of ", "x.mov"),
                                        (unicodedata.normalize("NFC", "Gravação extra"), "z.mov")])
def test_m1_fora_acha_a_pasta_apesar_do_acento_e_do_espaco(tmp_path, sonda_falsa, pasta, sai):
    b = _com_extras(tmp_path)
    fora = f"DIA01_20261005/Camera_Media/{pasta}"
    prop = dos_brutos.montar(tmp_path / "C", b, {}, "X", fora=[fora])["proposta"]
    ficou = {Path(a).name for v in prop["bins"].values() for a in v["arquivos"]}
    assert prop["fora_pedido"] == {fora: 1}
    assert {"x.mov", "y.mov", "z.mov"} - ficou == {sai}            # `Making of 2` nunca vai junto


def test_m1_confirmado_sem_achar_a_pasta_recusa_e_nao_cria(tmp_path, sonda_falsa):
    b = _com_extras(tmp_path)
    with pytest.raises(projeto.CartaErro, match="Makin of"):
        dos_brutos.montar(tmp_path / "C", b, {}, "X", confirmado=True, fora=["DIA01_20261005/Camera_Media/Makin of"])
    assert not (tmp_path / "C").exists()


def test_m1_a_pasta_de_um_dia_fora_da_rodada_nao_recusa(tmp_path, sonda_falsa):
    b = _com_extras(tmp_path)
    _f(b, "DIA02_20261006/01_CAMERA/A002/A002C001.mov")
    r = dos_brutos.montar(tmp_path / "C", b, {}, "X", confirmado=True, dias=["DIA02_20261006"],
                          fora=["DIA01_20261005/Camera_Media/Making of"])
    assert r["criado"]


def test_b1_os_soltos_na_raiz_vao_para_a_bin_do_projeto(tmp_path, sonda_falsa, monkeypatch):
    b = tmp_path / "BRUTO"
    solto = _f(b, "solto.mov")
    monkeypatch.setattr(dos_brutos.arvore_dos_brutos, "propor", lambda *a, **k: {
        "bins": {"": {"imagem": 1, "som": 0, "arquivos": [solto], "procedencia": {}}}, "atencao": []})
    monkeypatch.setattr(dos_brutos.arvore_dos_brutos, "texto", lambda p: "")
    criadas = [dos_brutos.montar(tmp_path / "C", b, {}, "PIO", confirmado=True)["montagem"]["bins_criadas"]
               for _ in range(3)]
    p = projeto.abrir(tmp_path / "C")
    assert [x.name for x in bins.todas(p)] == ["PIO.cartabin"] and criadas == [["PIO"], [], []]
    assert _nomes(bins.todas(p)[0]) == [("solto", False)]


# ── M3: a procedência não é identidade ────────────────────────────────────────

def test_m3_o_mesmo_casamento_medido_de_novo_nao_duplica(proj):
    b, _ = bins.nova(proj, "", "SYNC")
    outra, _ = bins.nova(proj, "", "OUTRA")
    i, s = _midia(proj, "SYNC", "A001"), _midia(proj, "SYNC", "T001", "audio")
    tc = {"fonte": "timecode", "confianca": "inferido", "medida": ""}
    onda = {"fonte": "forma de onda", "confianca": "confirmado", "medida": "2.5"}
    um = itens.criar_varios(proj, "SYNC", [("S1", _sync(i, s, procedencia=tc), {})])[0][0][1]["id"]
    bins.garantir(proj, outra, [um])
    (_, d, novo), = itens.criar_varios(proj, "SYNC", [("S1", _sync(i, s, procedencia=onda), {})])[0]
    assert d["id"] == um and not novo
    copias = [e["dados"] for x in (b, outra) for e in bins.ler(x)["entradas"] if e["dados"]["id"] == um]
    assert [c["procedencia"] for c in copias] == [onda, onda]
    assert itens.criar(proj, "SYNC", "S1", _sync(i, s), {})[2] is False      # sem procedência: não apaga a que há
    assert [d["procedencia"] for _, d in itens.todos(proj)] == [onda]


# ── M4, M5: a entrega ─────────────────────────────────────────────────────────

def test_m4_o_ffprobe_e_o_que_o_app_acha_e_nao_o_do_path(monkeypatch):
    chamados = []

    def run(cmd, **k):
        chamados.append(cmd[0])
        raise OSError("não é para rodar")
    monkeypatch.setattr("cicloassist.binarios.achar", lambda nome: f"/do/app/{nome}")
    monkeypatch.setattr(anexar.subprocess, "run", run)
    anexar._e_op_atom(Path("a.mxf"))
    entrega_premiere._rotulo_pela_sonda("a.mxf")
    entrega_premiere._dimensoes("a.mxf")
    assert chamados == ["/do/app/ffprobe"] * 3


def _timeline(proj, tmp_path, nome, tipo, canais, usados, video=False):
    arq = tmp_path / nome
    arq.write_bytes(b"x")
    m = _midia(proj, "D", arq.stem, tipo, duracao_s=100.0, **({"canais_de_som": canais} if canais is not None else {}))
    diario.acrescentar(proj, {"fato": "forma", "midia": m, "forma": "original", **referencias.onde(str(arq)),
                              "por": "t", "medida": None})
    clipe = {"midia": m, "inicio_q": 0, "entrada_q": 0, "fim_q": 50}
    trilhas = [{"tipo": "V", "k": 1, "clipes": [clipe]}] if video else []
    trilhas += [{"tipo": "A", "k": k, "clipes": [{**clipe, "canal": k}]} for k in usados]
    xml, rel = entrega_premiere.xml_da_timeline(proj, {"timeline": True, "fps": "24", "nome": "X", "trilhas": trilhas},
                                                "original")
    return (re.findall(r"<trackindex>(\d+)", xml), re.findall(r"<channelcount>(\d+)", xml), rel["avisos"], xml)


def test_m5_o_wav_de_varios_canais_leva_o_canal_certo(proj, tmp_path):
    bins.nova(proj, "", "D")
    assert _timeline(proj, tmp_path, "T001.wav", "audio", [8], (1, 2, 3))[:3] == (["1", "2", "3"], ["8"], [])
    _, _, avisos, _ = _timeline(proj, tmp_path, "T002.wav", "audio", [2], (5,))
    assert len(avisos) == 1 and "canal 5" in avisos[0]


def test_m5_a_camera_com_som_descreve_a_imagem_e_os_canais(proj, tmp_path):
    bins.nova(proj, "", "D")
    trilhas, canais, avisos, xml = _timeline(proj, tmp_path, "A001.mov", "video", [1, 1], (2,), video=True)
    assert (trilhas, canais, avisos) == (["2"], ["2"], [])
    arquivo = re.search(r'<file id="[^"]+">.*?</file>', xml).group(0)
    assert "<video>" in arquivo and "<audio>" in arquivo


def test_m5_sem_saber_os_canais_avisa_uma_vez(proj, tmp_path, monkeypatch):
    from cicloassist.midia import identidade

    def nao_le(a):
        raise identidade.IdentidadeErro("não se lê")
    monkeypatch.setattr(identidade, "sondar", nao_le)
    bins.nova(proj, "", "D")
    _, _, avisos, _ = _timeline(proj, tmp_path, "T001.wav", "audio", None, (1, 2))
    assert len(avisos) == 1 and "não sei quantos canais" in avisos[0]


# ── B2: vetores de dois modelos ───────────────────────────────────────────────

def _bloco(proj, midia, modelo, linhas):
    m = np.asarray(linhas, "<f2")
    pasta = vetores.pasta_dos_blocos(proj)
    pasta.mkdir(parents=True, exist_ok=True)
    m.tofile(pasta / f"{midia}-{modelo}.f16")
    analise.acrescentar(proj, [{"midia": midia, "camada": "vetores", "gerador": {"receita": {"modelo": modelo}},
                                "dados": {"dim": m.shape[1], "n": len(m), "dtype": "<f2", "tempos": list(range(len(m))),
                                          "bloco": f"vetores/{midia}-{modelo}.f16"}}])


def test_b2_a_frase_do_modelo_velho_nao_prende_a_busca(proj, monkeypatch):
    bins.nova(proj, "", "D")
    m = _midia(proj, "D", "A001")
    vetores._guardar_frase(proj, "praia", np.ones(4), {"modelo": "velho"}, "t")
    _bloco(proj, m, "novo", [[1, 0, 0, 0]])
    monkeypatch.setattr(texto_siglip, "disponivel", lambda: True)
    monkeypatch.setattr(texto_siglip, "vetor", lambda f: (np.ones(4, np.float32), {"modelo": "novo"}))
    r = vetores.procurar_frase(proj, "praia")
    assert r["estado"] == "ok" and r["como"] == "nesta máquina"
    assert vetores.procurar_frase(proj, "praia")["como"] == "guardada"


def test_b2_imagens_de_dois_modelos_a_busca_diz_o_que_ficou_de_fora(proj):
    bins.nova(proj, "", "D")
    a, b, c = (_midia(proj, "D", n) for n in ("A001", "A002", "A003"))
    _bloco(proj, a, "novo", [[1, 0, 0, 0], [0, 1, 0, 0]])
    _bloco(proj, b, "novo", [[1, 0, 0, 0]])
    _bloco(proj, c, "velho", [[1, 0]])
    r = vetores.procurar_frase(proj, "x", vetor=np.array([1, 0, 0, 0], np.float32), receita={"modelo": "novo"})
    assert r["estado"] == "ok" and {x["nome"] for x in r["resultados"]} == {"A001", "A002"}
    assert r["quadros"] == 3 and "1 clipe fora" in r["avisos"][-1]
    p = vetores.procurar_parecidos(proj, a)
    assert [x["nome"] for x in p["resultados"]] == ["A002"] and "1 clipe fora" in p["avisos"][-1]


# ── o trecho usado, na grade do sincronizado ──────────────────────────────────

def test_o_trecho_usado_segue_a_taxa_do_sincronizado(proj):
    bins.nova(proj, "", "D")
    i, s = _midia(proj, "D", "A001"), _midia(proj, "D", "T001", "audio")
    itens.criar(proj, "D", "S", {**_sync(i, s), "duracao_q": 300, "quadro_taxa": "30000/1001"}, {})
    assert relink._uso_da_midia(proj, i)["fim_s"] == pytest.approx(10.01)      # a Carta é 24: dava 12,5 s


@pytest.mark.skipif(os.name == "nt", reason="o atalho no Windows pede permissão de administrador")
def test_o_estado_da_carta_por_um_atalho(proj, tmp_path, monkeypatch):
    """`rota_carta_estado` usa a raiz como veio (as bins vêm dela): conferido, não tinha o defeito do A4."""
    from cicloassist.servico import rotas_carta
    from cicloassist.servico.http import Pedido
    bins.nova(proj, "", "D")
    _midia(proj, "D", "A001")
    atalho = tmp_path / "atalho"
    atalho.symlink_to(proj.raiz, target_is_directory=True)
    p = projeto.abrir(atalho)
    assert p.raiz == atalho
    monkeypatch.setattr(rotas_carta, "_projeto_do_pedido", lambda c: p)
    d = json.loads(rotas_carta.rota_carta_estado(Pedido("POST", "/carta/estado", {}, b"{}")).corpo)
    assert d["ok"] and [m["pasta"] for m in d["midias"]] == ["D.cartabin"]


# ── a volta 2: a taxa do sincronizado em quem o lê, e a mídia mandada duas vezes ao mesmo tempo ──────────────────────

def _sync_dos_brutos(proj, fps_da_camera, **mais):
    """A Carta é 24; o sincronizado, na grade 29,97 (o que `dos_brutos` grava): o som começa 300 quadros antes."""
    bins.nova(proj, "", "D")
    i = _midia(proj, "D", "A001", fps=fps_da_camera, quadros=6000, tc="01:00:00:00")
    s = _midia(proj, "D", "T001", "audio", duracao_s=100.0)
    item = {"tipo": "sincronizado", "duracao_q": 300, "quadro_taxa": "30000/1001",
            "imagem": {"midia": i, "inicio_q": 0}, "som": {"midia": s, "inicio_q": 300}, **mais}
    it = itens.criar(proj, "D", "S", item, {})[1]["id"]
    return i, s, it


def _transcrever(proj, som, ini):
    analise.acrescentar(proj, [{"midia": som, "camada": "transcricao", "gerador": {},
                                "dados": {"segmentos": [{"ini": ini, "fim": ini + 1, "texto": "bom dia praia"}]}}])


def test_taxa_a_fala_herdada_cai_no_instante_da_camera(proj):
    from cicloassist.carta import fala
    i, s, it = _sync_dos_brutos(proj, "30000/1001")
    _transcrever(proj, s, 12.01)                       # 2 s depois do começo da câmera (300 quadros = 10,01 s)
    for linha in (it, i):
        bloco, = fala.da_linha(proj, linha)["blocos"]
        assert [f["tc"] for f in bloco["frases"]] == ["01:00:02:00"]


def test_taxa_a_busca_da_fala_cai_no_instante_da_camera(proj):
    from cicloassist.carta import procura
    i, s, _it = _sync_dos_brutos(proj, "30000/1001")
    _transcrever(proj, s, 12.01)
    r, = procura.procurar(proj, "praia")["resultados"]
    assert r["id"] == i and r["achados"][0]["t"] == pytest.approx(2.0) and r["achados"][0]["tc"] == "01:00:02:00"


@pytest.mark.parametrize("quadro_taxa, dur, tc", [("30000/1001", "00:00:10:00", "01:00:01:00"),
                                                  (None, "00:00:05:00", "01:00:00:30")])
def test_taxa_a_lista_mostra_tc_e_duracao_nos_quadros_da_camera(proj, quadro_taxa, dur, tc):
    """A câmera a 59,94: 30 quadros da grade 29,97 são 60 dela. Sem `quadro_taxa` (o que veio de um NLE), nada muda."""
    from cicloassist.carta import vista
    i, s, it = _sync_dos_brutos(proj, "60000/1001")
    d = {"id": "x", "tipo": "sincronizado", "duracao_q": 300, "imagem": {"midia": i, "inicio_q": 30},
         "som": {"midia": s, "inicio_q": 0}, **({"quadro_taxa": quadro_taxa} if quadro_taxa else {})}
    refs = {r["id"]: (c, r) for c, r in referencias.todas(proj)}
    t = vista._tempos(vista._relogio(refs, {"x": (None, d)}, vista._taxa_do_projeto(proj)), "x", None)
    assert (t["duracao"], t["tc"]) == (dur, tc)


def test_taxa_a_miniatura_e_do_primeiro_quadro_do_sincronizado(proj, tmp_path):
    from cicloassist.carta import miniatura
    arq = tmp_path / "A001.mov"
    arq.write_bytes(b"x")
    i, _s, it = _sync_dos_brutos(proj, "60000/1001")
    diario.acrescentar(proj, {"fato": "forma", "midia": i, "forma": "original", **referencias.onde(str(arq)),
                              "por": "t", "medida": None})
    som = next(d["id"] for _, d in referencias.todas(proj) if d["nome"] == "T001")
    outro = itens.criar(proj, "D", "S2", {"tipo": "sincronizado", "duracao_q": 100, "quadro_taxa": "30000/1001",
                                          "imagem": {"midia": i, "inicio_q": 30}, "som": {"midia": som, "inicio_q": 0}},
                        {})[1]["id"]
    assert miniatura.alvo(proj, outro)[1] == 60 and miniatura.alvo(proj, it)[1] == 0


def test_a_mesma_referencia_criada_junto_e_uma_so(proj):
    b, _ = bins.nova(proj, "", "D")
    bins.abrir_para_editar(proj, b)
    for n in range(8):
        ids = []
        assert _correr(*[lambda n=n: ids.append(_midia(proj, "D", f"M{n}"))] * 4) == []
        assert len(ids) == 4 and len(set(ids)) == 1
    assert len(_ids(b)) == 8


@pytest.mark.parametrize("destinos", [["A", "A", "A", "A"], ["A", "B", "C", "D"]])
def test_o_mesmo_arquivo_mandado_junto_e_uma_midia_so(proj, tmp_path, sonda_falsa, destinos):
    """Com gestos de mover e o ciclo ao mesmo tempo, com prazo: a trava de quem cria não se cruza com as das bins."""
    for n in "ABCD":
        bins.abrir_para_editar(proj, bins.nova(proj, "", n)[0])
    vai = [_midia(proj, "A", f"v{i}") for i in range(6)]
    for n in range(6):
        arq = _f(tmp_path, f"M/X{n}.mov")
        contas = []
        erros = _correr(*[lambda d=d: contas.append(anexar.mandar_arquivos(proj, d, [arq], "original", "t"))
                          for d in destinos],
                        lambda: vitrine.mover(proj, vai, "ABCD"[(n + 1) % 4]), bins.ciclo)
        assert erros == [] and sum(len(c.novas) for c in contas) == 1
    nomes = [d["nome"] for _, d in referencias.todas(proj)]
    assert sorted(x for x in nomes if x.startswith("X")) == [f"X{n}" for n in range(6)]
    assert all(len(v) == 1 for v in diario.formas(proj).values())


def test_o_homonimo_mandado_junto_ainda_e_do_editor(proj, tmp_path, sonda_falsa, monkeypatch):
    """Dois arquivos de mesmo nome e OUTRO conteúdo, juntos: a trava não pode ligar os dois à mesma mídia."""
    bins.nova(proj, "", "A")
    monkeypatch.setattr(anexar._id, "_conferir", lambda *a, **k: (0.1, 0.9, "imagem"))
    um, outro = _f(tmp_path, "M1/X.mov"), _f(tmp_path, "M2/X.mov")
    contas = []
    assert _correr(*[lambda a=a: contas.append(anexar.mandar_arquivos(proj, "A", [a], "original", "t"))
                     for a in (um, outro)]) == []
    assert sum(len(c.novas) for c in contas) == 1 and sum(len(c.homonimos) for c in contas) == 1
    assert [len(v) for v in diario.formas(proj).values()] == [1]


@pytest.mark.parametrize("varios", [False, True])
@pytest.mark.parametrize("destinos", ["AAAA", "ABCD"])
def test_o_mesmo_item_criado_junto_e_um_so(proj, destinos, varios):
    """Quatro pedidos do mesmo sincronizado, com um mover e o ciclo ao lado, com prazo."""
    for n in "ABCD":
        bins.abrir_para_editar(proj, bins.nova(proj, "", n)[0])
    i, s = _midia(proj, "A", "A001"), _midia(proj, "A", "T001", "audio")
    vai = [_midia(proj, "A", f"v{k}") for k in range(4)]
    for n in range(6):
        item, feitos = {**_sync(i, s), "som": {"midia": s, "inicio_q": n}}, []

        def cria(d):
            if varios:
                (_, dados, novo), = itens.criar_varios(proj, d, [(f"S{n}", item, {})])[0]
            else:
                _, dados, novo = itens.criar(proj, d, f"S{n}", item, {})
            feitos.append((dados["id"], novo))
        erros = _correr(*[lambda d=d: cria(d) for d in destinos],
                        lambda: vitrine.mover(proj, vai, "ABCD"[(n + 1) % 4]), bins.ciclo)
        assert erros == []
        assert len({x for x, _ in feitos}) == 1 and [novo for _, novo in feitos].count(True) == 1
    assert len(itens.todos(proj)) == 6


def test_sincronizados_que_so_diferem_na_duracao_sao_o_mesmo_item(proj):
    """Decisão do autor (2026-12-24): a mesma câmera e o mesmo som, no mesmo ponto, com outra duração = um item só."""
    bins.nova(proj, "", "D")
    i, s = _midia(proj, "D", "A001"), _midia(proj, "D", "T001", "audio")
    _, a, _ = itens.criar(proj, "D", "S", _sync(i, s), {})
    _, b, novo = itens.criar(proj, "D", "S", {**_sync(i, s), "duracao_q": 80}, {})
    assert not novo and b["id"] == a["id"]
