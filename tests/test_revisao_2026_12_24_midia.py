"""A revisão de 2026-12-24 na mídia: um teste por achado, com o número dele (M2–M15).

M1 (a mesma chave nos dois bancos) ficou como desenho, e M16 só se prova no Windows com o
Resolve: não estão aqui.
"""

from __future__ import annotations

import json
import re
import sys
import struct
import subprocess
import threading
import time
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from cicloassist import nle as N
from cicloassist.mcp.ferramentas import anexos as X
from cicloassist.mcp.ferramentas import corte as K
from cicloassist.mcp.ferramentas import metodo as MT
from cicloassist.mcp.ferramentas import midia as M
from cicloassist.mcp.ferramentas import roteiro as RT
from cicloassist.midia import acervo as A
from cicloassist.midia import analise as AN
from cicloassist.midia import audio as AU
from cicloassist.midia import bwf as BW
from cicloassist.midia import cache as C
from cicloassist.midia import cortes as CO
from cicloassist.midia import decupagem as D
from cicloassist.midia import falantes as FA
from cicloassist.midia import frames as F
from cicloassist.midia import identidade as I
from cicloassist.midia import inventario as IN
from cicloassist.midia import timecode as T
from cicloassist.midia import vetores as V
from cicloassist.midia import voz as VO

JPEG = b"\xff\xd8corpo\xff\xd9"
CHAVE = "c" * 64


@pytest.fixture(autouse=True)
def isolado(tmp_path, monkeypatch):
    monkeypatch.setenv("CICLOASSIST_CACHE", str(tmp_path / "cache"))
    C._indices.clear()
    I.esquecer()
    T.esquecer()
    yield
    C._indices.clear()
    I.esquecer()
    T.esquecer()


def _vence(cmd, *a, **k):
    raise subprocess.TimeoutExpired(cmd[0], k.get("timeout") or 1)


def _nascer(chave=CHAVE, origem="", **rotulo) -> C.Midia:
    m = C.Midia(chave, origem=origem, rotulo=rotulo)
    m.pasta  # noqa: B018 — nascer é escrever
    return m


def _programa(onde: Path, corpo: str) -> str:
    if sys.platform == "win32":                 # sem /bin/sh: o mesmo comportamento (N bytes, pausa, código) em Python
        n, pausa = re.search(r"head -c (\d+)", corpo), re.search(r"sleep (\d+)", corpo)
        py = onde.with_suffix(".py")
        py.write_text(f"import sys, time\nsys.stdout.buffer.write(bytes({n.group(1)})); sys.stdout.flush()\n"
                      f"time.sleep({pausa.group(1) if pausa else 0})\nsys.exit({1 if 'exit 1' in corpo else 0})\n", encoding="utf-8")
        cmd = onde.with_suffix(".cmd")
        cmd.write_text(f'@"{sys.executable}" "{py}"\n', encoding="utf-8")
        return str(cmd)
    onde.write_text("#!/bin/sh\n" + corpo, encoding="utf-8")
    onde.chmod(0o755)
    return str(onde)


# ── M2: a taxa pela metade ───────────────────────────────────────────────────

@pytest.mark.parametrize("r, avg, certa", [
    ("12000/1001", "24000/1001", "24000/1001"),     # MPEG-2 do transcode do Avid
    ("24000/1001", "0/0", "24000/1001"),            # DNxHD e ProRes em OP-Atom
    ("120/1", "14400/481", "14400/481"),            # taxa variável: a média é a que conta quadros
    ("25/1", None, "25/1"),
])
def test_m2_a_taxa_do_acervo(monkeypatch, tmp_path, r, avg, certa):
    fluxo = {"codec_type": "video", "r_frame_rate": r}
    if avg is not None:
        fluxo["avg_frame_rate"] = avg
    dados = {"format": {"duration": "10", "tags": {"material_package_umid": "0x" + "a" * 64}},
             "streams": [fluxo]}
    monkeypatch.setattr(A.subprocess, "run", lambda c, **k: subprocess.CompletedProcess(
        c, 0, json.dumps(dados).encode(), b""))
    assert A._sondar(tmp_path / "x.mxf")["fps"] == certa


def _analisada(tmp_path, monkeypatch, quadros: int) -> C.Midia:
    """100 s a 24 fps, vetorizada e decupada como se tivesse `quadros` quadros."""
    video = tmp_path / "v.mxf"
    video.write_bytes(b"x")
    monkeypatch.setattr(I, "sondar", lambda a: {"tipo": "video", "fps": "24", "duracao_s": 100.0,
                                                "quadros": 2400, "busca_suspeita": True})
    m = _nascer(nome="MPEG2", arquivos=[str(video)])
    posicoes = F.distribuir(0, quadros, V.QUANTOS)
    V.guardar(m, np.ones((len(posicoes), 4)), posicoes)
    for p in posicoes:
        m.guardar_quadro(p, JPEG)
    m.anotar({"trecho": "MPEG2", "escopo": "midia", "descricao": "x"})
    taxa = 24 * quadros / 2400
    m.anotar({"trecho": "t", "escopo": "trecho", "inicio_frames": 240, "duracao_frames": 240,
              "inicio_s": 240 / taxa, "fim_s": 480 / taxa})
    return m


def test_m2_diz_quais_foram_analisadas_pela_metade_sem_mexer(tmp_path, monkeypatch):
    m = _analisada(tmp_path, monkeypatch, 1200)
    antes = {p: p.read_bytes() for p in m.pasta.rglob("*") if p.is_file()}
    (achada,) = IN.pela_metade()
    assert achada["nome"] == "MPEG2"
    assert achada["estagios"] == ["vetores", "decupagem", "micro"]
    assert {p: p.read_bytes() for p in m.pasta.rglob("*") if p.is_file()} == antes


def test_m2_a_inteira_nao_entra_na_lista(tmp_path, monkeypatch):
    _analisada(tmp_path, monkeypatch, 2400)
    assert IN.pela_metade() == []


def _opatom_sem_taxa(monkeypatch):
    """O ffprobe de um ProRes em OP-Atom: `avg_frame_rate` = `0/0`."""
    completo = {"format": {"duration": "10.01", "tags": {"material_package_name": "B02_25"}},
                "streams": [{"codec_type": "video", "avg_frame_rate": "0/0",
                             "r_frame_rate": "24000/1001"}]}

    def rodar(cmd, **k):
        saida = json.dumps(completo) if "-show_streams" in cmd else "24000/1001\n"
        return subprocess.CompletedProcess(cmd, 0, saida.encode(), b"")

    monkeypatch.setattr(I.subprocess, "run", rodar)


def test_opatom_sem_taxa_declarada_e_reconhecido_pelo_conteudo(tmp_path, monkeypatch):
    _opatom_sem_taxa(monkeypatch)
    dele, meu = tmp_path / "V01.mxf", tmp_path / "copia" / "B02_25.mxf"
    meu.parent.mkdir()
    dele.write_bytes(b"do avid")
    meu.write_bytes(b"do premiere, rewrap")
    par = _nascer(nome="B02_25", tipo="video", arquivos=[str(dele)])
    pedidos = []
    monkeypatch.setattr(I, "mesma_imagem", lambda a, b, q: (pedidos.append(q), 0.999)[1])
    achado = I.achar(meu, origem="premiere")
    assert achado.como == "outro_banco" and achado.midia.chave == par.chave
    assert pedidos == [240]


def test_reenviar_a_mesma_midia_a_carta_nao_cria_outra_referencia(tmp_path, monkeypatch):
    from cicloassist.carta import bins, projeto, referencias

    _opatom_sem_taxa(monkeypatch)
    arq = tmp_path / "V01.mxf"
    arq.write_bytes(b"x")
    (tmp_path / "carta").mkdir()
    proj = projeto.novo(tmp_path / "carta", "T", "24000/1001")
    # A referência que uma Carta de antes desta revisão guardou, sem taxa nem quadros.
    antiga = {"nome_da_fonte": "B02_25", "tipo": "video", "quadros": 0, "duracao_s": 10.01}

    def enviar(identidade):
        return referencias.criar(proj, bins.padrao(proj), "clipe", identidade, {"nle": "avid"})[1]["id"]

    primeira = enviar(antiga)
    I._para_comparar(arq)                # a comparação já passou por este arquivo
    assert enviar(referencias.identidade_da_sonda(I.sondar(arq))) == primeira
    I.esquecer()                         # e depois de reiniciar o serviço
    assert enviar(referencias.identidade_da_sonda(I.sondar(arq))) == primeira
    assert len(referencias.todas(proj)) == 1


# ── M3: o prazo do ffmpeg não para a fila ────────────────────────────────────

def test_m3_prazo_vencido_vira_a_falha_que_todos_tratam(monkeypatch, tmp_path):
    monkeypatch.setattr(AU, "achar_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(F, "achar_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(F, "busca_confiavel", lambda v: True)
    monkeypatch.setattr(subprocess, "run", _vence)
    with pytest.raises(AU.ExtracaoFalhou):
        AU.mixar(["a.mxf", "b.mxf"], tmp_path / "a.wav")
    with pytest.raises(F.ExtracaoFalhou):
        F.extrair("v.mxf", 10, Fraction(24))
    with pytest.raises(F.ExtracaoFalhou):
        F._em_ordem("v.mxf", [1, 2], 768, 3)
    with pytest.raises(V.ModeloIndisponivel):
        V._rgb_do_jpeg(JPEG)
    # Na conferência de conteúdo é "não comparei", e a mídia é processada do zero.
    assert I.mesma_imagem("a", "b", 100) == -1.0


def _esperar():
    from cicloassist.servico import tarefas as TA
    fim = time.monotonic() + 20
    while TA.ha_tarefa_viva() and time.monotonic() < fim:
        time.sleep(0.02)
    return TA.atual()


def test_m3_a_fila_segue_depois_de_uma_midia_que_vence_o_prazo(monkeypatch):
    from cicloassist.servico import rotas as R
    from cicloassist.servico.http import Pedido

    for k, nome in (("a", "1"), ("b", "2"), ("c", "3")):
        A.guardar("/m/" + nome, [A.Clipe(k * 64, nome, [nome + ".mxf"], {"audio": 1},
                                         duracao_s=5, por_tipo={"audio": [nome + ".mxf"]})])
    feitas = []

    def transcrever(midia, arquivos, *a, **k):
        if arquivos == ["1.mxf"]:
            raise subprocess.TimeoutExpired("ffmpeg", 900)
        feitas.append(arquivos[0])

    monkeypatch.setattr(AN, "transcrever_master", transcrever)
    monkeypatch.setattr(AN, "trilhas_do_som", lambda *a, **k: ([], ""))
    R.rota_analisar(Pedido("POST", "/vetores/analisar", {}, json.dumps(
        {"chaves": [k * 64 for k in "abc"]}).encode()))
    tarefa = _esperar()
    assert tarefa.estado == "pronta" and sorted(feitas) == ["2.mxf", "3.mxf"]
    assert tarefa.resumo["feitas"] == 2 and tarefa.resumo["falharam"] == 1


def test_m3_preparar_do_premiere_tambem_segue(monkeypatch):
    from cicloassist.nle import premiere as P
    from cicloassist.servico import rotas as R
    from cicloassist.servico.http import Pedido

    clipes = {k * 64: {"nome": k, "bins": ["/"], "arquivo_premiere": f"/m/{k}.wav",
                       "arquivos": [f"/m/{k}.wav"], "tracks": {"audio": 1}, "duracao_s": 5,
                       "por_tipo": {"audio": [f"/m/{k}.wav"]}, "provisoria": True}
              for k in "ab"}
    monkeypatch.setattr(P, "clipes_do_projeto", lambda *a, **k: ("X.prproj", clipes, ""))
    monkeypatch.setattr(P, "sincronizar_descricoes", lambda *a, **k: {})
    olhadas = []

    def aproveitar(arquivo, *a, **k):
        olhadas.append(arquivo)
        raise subprocess.TimeoutExpired("ffmpeg", 600)

    monkeypatch.setattr(I, "aproveitar", aproveitar)
    r = R.rota_analisar(Pedido("POST", "/vetores/analisar", {}, json.dumps(
        {"chaves": list(clipes), "nle": "premiere"}).encode()))
    tarefa = _esperar()
    assert r.status == 200 and len(olhadas) == 2
    assert tarefa.estado == "pronta" and tarefa.resumo["falharam"] == 2


# ── M4 e M5: os quadros que o modelo olha ────────────────────────────────────

def test_m4_a_midia_do_premiere_se_ve_pelo_manifesto(tmp_path, monkeypatch):
    video = tmp_path / "meu.mp4"
    video.write_bytes(b"x")
    monkeypatch.setattr(I, "sondar", lambda a: {"tipo": "video", "fps": "24", "duracao_s": 10.0})
    monkeypatch.setattr(F, "extrair_varios", lambda arq, pos, taxa, **k: {p: JPEG for p in pos})
    _nascer(origem="premiere", nome="meu.mp4", arquivos=[str(video)])
    jpegs, posicoes, clipe = M.quadros_de(CHAVE, 3)
    assert len(jpegs) == 3 and posicoes == [60, 120, 180] and clipe["nome"] == "meu.mp4"


def test_m5_quadros_de_um_pedaco_nao_representam_a_midia(tmp_path, monkeypatch):
    video = tmp_path / "longo.mxf"
    video.write_bytes(b"x")
    A.guardar("/m", [A.Clipe(CHAVE, "LONGO", [str(video)], {"video": 1}, fps="24",
                             duracao_s=600.0, por_tipo={"video": [str(video)]})])
    monkeypatch.setattr(F, "extrair_varios", lambda arq, pos, taxa, **k: {p: JPEG for p in pos})
    m = C.Midia(CHAVE)
    for p in F.distribuir(0, 240, 6):
        m.guardar_quadro(p, JPEG)
    _, posicoes, _ = M.quadros_de(CHAVE, 6)
    assert posicoes == F.distribuir(0, 14400, 6)


def test_m5_o_que_cobre_a_midia_ou_nao_da_para_extrair_vem_do_cache(tmp_path, monkeypatch):
    def nao(*a, **k):
        pytest.fail("não era para extrair")

    monkeypatch.setattr(F, "extrair_varios", nao)
    A.guardar("/m", [A.Clipe(CHAVE, "LONGO", ["/fora/do/ar.mxf"], {"video": 1}, fps="24",
                             duracao_s=600.0, por_tipo={"video": ["/fora/do/ar.mxf"]})])
    m = C.Midia(CHAVE)
    for p in F.distribuir(0, 240, 6):
        m.guardar_quadro(p, JPEG)
    assert max(M.quadros_de(CHAVE, 6)[1]) < 240          # offline: o que há, como antes
    for p in F.distribuir(0, 14400, 12):
        m.guardar_quadro(p, JPEG)
    assert max(M.quadros_de(CHAVE, 6)[1]) > 10000


# ── M6: o timecode do volume que voltou ──────────────────────────────────────

def _ffprobe(monkeypatch, saida: str, rc: int = 0) -> list:
    chamadas = []

    def rodar(cmd, **k):
        chamadas.append(cmd[-1])
        return subprocess.CompletedProcess(cmd, rc, saida, "")

    monkeypatch.setattr(T._binarios, "achar", lambda n: n)
    monkeypatch.setattr(T.subprocess, "run", rodar)
    return chamadas


def test_m6_volume_desligado_nao_vira_sem_timecode_para_sempre(tmp_path, monkeypatch):
    arq = tmp_path / "a.mov"
    m = _nascer(nome="T", arquivos=[str(arq)])
    chamadas = _ffprobe(monkeypatch, "15:02:29:00\n")
    # O `""` que a versão anterior deixou guardado, com o arquivo ainda fora do ar.
    C.escrever_atomico(C.raiz() / T.ARQUIVO, json.dumps({CHAVE: "", "e" * 64: "01:00:00:00"}).encode())
    T.esquecer()
    assert T.do_master(m) == "" and chamadas == []
    arq.write_bytes(b"x")
    assert T.do_master(m) == "15:02:29:00"
    guardado = json.loads((C.raiz() / T.ARQUIVO).read_text())
    assert guardado == {CHAVE: "15:02:29:00", "e" * 64: "01:00:00:00"}


def test_m6_sem_timecode_de_verdade_so_pergunta_uma_vez(tmp_path, monkeypatch):
    arq = tmp_path / "a.mov"
    arq.write_bytes(b"x")
    m = _nascer(nome="T", arquivos=[str(arq)])
    C.escrever_atomico(C.raiz() / T.ARQUIVO, json.dumps({CHAVE: ""}).encode())
    T.esquecer()
    chamadas = _ffprobe(monkeypatch, "")
    for _ in range(3):
        assert T.do_master(m) == ""
        T.esquecer()                     # como se o serviço reiniciasse
    assert len(chamadas) == 1


# ── M7: duas anotações ao mesmo tempo ────────────────────────────────────────

def test_m7_notas_simultaneas_ficam_todas():
    m = _nascer()
    fios = [threading.Thread(target=m.anotar, args=({"trecho": f"t{i}", "descricao": "x"},))
            for i in range(30)]
    for f in fios:
        f.start()
    for f in fios:
        f.join()
    assert len(m.ler_notas()) == 30


def test_m7_a_claquete_que_sobe_nao_apaga_a_nota_da_conversa(monkeypatch):
    from cicloassist.motor import micro as MI

    m = _nascer()
    m.anotar({"trecho": "X", "escopo": "midia", "descricao": "macro"})
    escrever = C.escrever_atomico
    fios = []

    def no_meio(*a, **k):
        if not fios:                     # a conversa anota entre a leitura e a escrita da micro
            fios.append(threading.Thread(target=m.anotar, args=({"trecho": "conversa"},)))
            fios[0].start()
            fios[0].join(0.5)
        escrever(*a, **k)

    monkeypatch.setattr(C, "escrever_atomico", no_meio)
    MI._subir_claquete(m, {"legivel": True, "cena": "7"})
    fios[0].join()
    notas = {n["trecho"]: n for n in m.ler_notas()}
    assert set(notas) == {"X", "conversa"} and notas["X"]["cena"] == "7"


# ── M8 e M9: o ffmpeg que para no meio ───────────────────────────────────────

@pytest.mark.parametrize("sonda", [{"quadros": 240}, {"quadros": 0, "duracao_s": 10.0}],
                         ids=["contados", "opatom-dnxhd"])
@pytest.mark.parametrize("entregues, passa", [(100, False), (235, True)])
def test_m8_corte_de_meia_midia_nao_e_gravado(tmp_path, monkeypatch, entregues, passa, sonda):
    w, h = CO.LADO
    falso = _programa(tmp_path / "ffmpeg",
                      f"head -c {w * h * 3 * entregues} /dev/zero\necho erro >&2\nexit 1\n")
    monkeypatch.setattr(F, "achar_ffmpeg", lambda: falso)
    monkeypatch.setattr(I, "sondar", lambda a: sonda)
    if passa:
        assert CO.detectar(tmp_path / "v.mov", Fraction(24))[1]["n"] == entregues
    else:
        with pytest.raises(CO.DeteccaoFalhou, match="100 de 240"):
            CO.detectar(tmp_path / "v.mov", Fraction(24))


@pytest.mark.parametrize("segundos, passa", [(5, False), (9.5, True)])
def test_m9_envelope_de_meio_som_nao_e_aceito(tmp_path, monkeypatch, segundos, passa):
    falso = _programa(tmp_path / "ffmpeg",
                      f"head -c {int(segundos * 32000)} /dev/zero\nexit 1\n")
    monkeypatch.setattr(I, "sondar", lambda a: {"duracao_s": 10.0})
    if passa:
        assert len(FA._envelope_do_stream(falso, "x.wav", 0, 1)[0]) == 190
    else:
        with pytest.raises(FA.MedicaoFalhou, match="5 s de 10 s"):
            FA._envelope_do_stream(falso, "x.wav", 0, 1)


def test_m9_ffmpeg_que_para_de_entregar_e_morto(tmp_path, monkeypatch):
    monkeypatch.setattr(FA, "PRAZO_SEM_SOM_S", 0.5, raising=False)
    falso = _programa(tmp_path / "ffmpeg", "head -c 32000 /dev/zero\nexec sleep 8\n")
    if sys.platform == "win32":                 # matar o .cmd não mata o filho dele; o ffmpeg de verdade é um .exe só
        popen, py = FA.subprocess.Popen, str(Path(falso).with_suffix(".py"))
        monkeypatch.setattr(FA.subprocess, "Popen", lambda cmd, **k: popen([sys.executable, py], **k))
    comeco = time.monotonic()
    with pytest.raises(FA.MedicaoFalhou, match="travou"):
        FA._envelope_do_stream(falso, "x.wav", 0, 1)
    assert time.monotonic() - comeco < 5


# ── M10: a bin do editor volta ───────────────────────────────────────────────

@pytest.mark.parametrize("erro", [ValueError("fora da bin"), KeyError("track")])
def test_m10_falha_na_escrita_devolve_e_reabre_a_bin(tmp_path, monkeypatch, erro):
    class MC:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def projeto(self):
            return {"caminho": str(tmp_path), "fps_aprox": 24, "drop_frame": False}

        def _chamar(self, nome, **k):
            chamadas.append(nome)

    class Take:
        especie, mob_id, nome = "subclipe", "m", "T1"

    chamadas, abertas = [], []
    bin_ = tmp_path / "C07.avb"
    bin_.write_bytes(b"a bin do editor")

    def falha(alvo, *a, **k):
        Path(alvo).write_bytes(b"pela metade")
        raise erro

    monkeypatch.setattr(K, "MediaComposer", MC)
    monkeypatch.setattr(K, "resolver", lambda b, t: Take())
    monkeypatch.setattr(K, "_abrir", lambda r: (abertas.append(r), (True, ""))[1])
    monkeypatch.setattr(K._nle, "qual", lambda *a: "avid")
    monkeypatch.setattr(K._timeline, "trilhas_do_take", lambda t: [])
    monkeypatch.setattr(K._timeline, "acrescentar_timeline", falha)
    r = K.montar_corte("C07.avb", "CORTE", [
        {"take": "T1", "duracao_frames": 48, "confianca": "inferido",
         "fonte": "transcricao", "porque": "x"}], "C07.avb")
    assert "está como estava" in r["erro"]
    assert chamadas == ["CloseBin"] and abertas == ["C07.avb"]
    assert bin_.read_bytes() == b"a bin do editor"


# ── M11: o mesmo arquivo duas vezes no acervo ────────────────────────────────

def _som(chave, *arquivos):
    return A.Clipe(chave, "SOM", list(arquivos), {"audio": len(arquivos)}, duracao_s=1,
                   por_tipo={"audio": list(arquivos)}, bytes=10 * len(arquivos))


def test_m11_pasta_e_subpasta_nao_dobram_os_canais():
    canais = ["/m/MXF/1/A01.mxf", "/m/MXF/1/A02.mxf"]
    A.guardar("/m", [_som(CHAVE, *canais)])
    A.guardar("/m/MXF/1", [_som(CHAVE, *canais)])
    clipe = A.ler()["clipes"][CHAVE]
    assert clipe["por_tipo"]["audio"] == clipe["arquivos"] == canais
    assert clipe["tracks"] == {"audio": 2} and clipe["bytes"] == 20


def test_m11_entre_copias_fica_a_que_existe_e_canal_espalhado_soma(tmp_path):
    aqui = [str(tmp_path / n) for n in ("A01.mxf", "A02.mxf")]
    for a in aqui:
        Path(a).write_bytes(b"x")
    A.guardar("/Volumes/DESLIGADO", [_som(CHAVE, "/Volumes/DESLIGADO/A01.mxf")])
    A.guardar(str(tmp_path), [_som(CHAVE, *aqui)])
    A.guardar("/outro", [_som(CHAVE, "/outro/A03.mxf")])
    clipe = A.ler()["clipes"][CHAVE]
    assert sorted(clipe["por_tipo"]["audio"]) == sorted([*aqui, "/outro/A03.mxf"])
    assert clipe["tracks"] == {"audio": 3}


# ── M12: o iXML depois de um `data` grande ───────────────────────────────────

def _bwf_do_conformar():
    import importlib.util
    onde = Path(__file__).resolve().parent.parent / "modulos/conformar/motor/media/bwf.py"
    spec = importlib.util.spec_from_file_location("bwf_do_conformar", onde)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.mark.parametrize("modulo", [lambda: BW, _bwf_do_conformar], ids=["assist", "conformar"])
def test_m12_ixml_depois_de_64_mb_de_som(tmp_path, modulo):
    ixml = b"<BWFXML><SCENE>12A</SCENE></BWFXML>"
    ixml += b" " * (len(ixml) % 2)
    tam = 72_000_000
    arq = tmp_path / "longo.wav"
    with open(arq, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", tam + 100) + b"WAVE" + struct.pack("<4sI", b"data", tam))
        f.seek(tam, 1)                   # esparso: não ocupa 72 MB
        f.write(struct.pack("<4sI", b"iXML", len(ixml)) + ixml)
    assert modulo()._blocos(str(arq))["iXML"] == ixml


# ── M13: duas janelas com os mesmos arquivos ─────────────────────────────────

def test_m13_duas_janelas_empatadas_perguntam(tmp_path, monkeypatch):
    diaria, copia = tmp_path / "DIARIA 01", tmp_path / "LAB" / "ANTIGO" / "M06"
    for p in (diaria, copia):
        p.mkdir(parents=True)
        (p / "T001.wav").write_bytes(b"x")
    monkeypatch.setattr(X, "_selecao_e_janelas", lambda: ([], [str(diaria), str(copia)]))
    r = X.onde(["T001.wav"])
    assert r.get("candidatas") == sorted([str(diaria), str(copia)]) and "pasta" not in r

    # Uma dentro da outra não é empate: vale a de dentro, como sempre.
    monkeypatch.setattr(X, "_selecao_e_janelas", lambda: ([], [str(copia.parent), str(copia)]))
    assert X.onde(["T001.wav"])["pasta"] == str(copia)


# ── M14: refazer os vetores de uma peça montada ──────────────────────────────

def test_m14_refazer_nao_perde_os_vetores_por_plano(monkeypatch):
    monkeypatch.setattr(V, "de_jpeg", lambda j: np.ones(4, "float32"))
    monkeypatch.setattr(F, "extrair_varios", lambda arq, pos, taxa, **k: {p: JPEG for p in pos})
    m = _nascer(nome="PECA")
    trechos = [{"inicio": i * 60, "fim": i * 60 + 60} for i in range(40)]
    m.arquivo("cortes.json").write_text(json.dumps({"bruto": False, "trechos": trechos}))
    m.registrar_gerador("cortes", CO.ASSINATURA)
    V.vetorizar_master(m, "v", Fraction(24), 2400, "PECA")
    V.vetorizar_planos(m, "v", Fraction(24), trechos, "PECA")
    antes = V.ler(m)[1]
    V.vetorizar_master(m, "v", Fraction(24), 2400, "PECA", forcar=True)
    assert len(antes) > V.QUANTOS and V.ler(m)[1] == antes


# ── M15: canal mudo, nota vazia e a ferramenta que o Premiere não tem ────────

def test_m15a_canal_mudo_nao_esconde_as_lapelas():
    n = 3000
    sorte = np.random.default_rng(1)
    fala = (np.arange(n) // 150) % 2 == 0
    a = np.where(fala, 1e-2, 1e-6) * sorte.uniform(.5, 1.5, n)
    b = np.where(fala, 1e-6, 1e-2) * sorte.uniform(.5, 1.5, n)
    assert VO.lapelas_por_correlacao({1: a, 2: b, 3: np.zeros(n)}) == [1, 2]
    assert VO.lapelas_por_correlacao({1: a, 3: np.zeros(n)}) == []


def test_m15b_notas_vazias_nao_contam_como_decupada():
    m = _nascer()
    (m.pasta / "notas.json").write_text('{"notas": []}')
    assert D.quantas_decupadas() == (0, 1)
    m.anotar({"trecho": "x", "descricao": "y"})
    assert D.quantas_decupadas() == (1, 1)


@pytest.mark.parametrize("nle", ["premiere", "avid"])
def test_m15c_conferir_o_mapa_so_e_pedido_onde_existe(monkeypatch, nle):
    from cicloassist.mcp import registro
    from cicloassist.plano.mapa import Fala

    existe = "conferir_o_mapa" in {f.nome for f in registro.do_nle(nle)}
    assert existe == (nle == "avid")
    monkeypatch.setattr(N, "qual", lambda *a: nle)
    monkeypatch.setattr(RT, "_roteiro_do_arquivo", lambda a: ([Fala(1, "ANA", "oi")], ""))
    assert ("conferir_o_mapa" in RT.estruturar_o_roteiro("r.txt")["como_usar"]) == existe
    assert "conferir_o_mapa" not in registro.FERRAMENTAS["estruturar_o_roteiro"].descricao
    metodo = MT.consultar_o_metodo("montar-por-roteiro")["metodo"]
    assert "**`conferir_o_mapa` antes de `montar_corte`. Sempre" not in metodo
    assert "Se não está, não a chame" in metodo
