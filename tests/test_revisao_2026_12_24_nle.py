"""A revisão de 2026-12-24 na área dos NLEs: um teste por achado (N1 a N17), todos falhando no código de antes.

Nada aqui fala com programa nenhum: o Premiere, o Media Composer e o Sincronizar são de mentira. Os que conferem o
JavaScript/ExtendScript rodam no node, e pulam onde ele não existir (não é pré-requisito do produto).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest

from cicloassist import nle as N
from cicloassist import sincronizar as X
from cicloassist.avid import mcapi, organizar, salvar, som_direto, som_gerenciado
from cicloassist.mcp.ferramentas import edicao as FE
from cicloassist.mcp.ferramentas import merged as FM
from cicloassist.mcp.ferramentas import organizar_mc as FO
from cicloassist.mcp.ferramentas import sincronizar as FS
from cicloassist.mcp.ferramentas import som_direto as FSom
from cicloassist.nle import premiere
from cicloassist.nle.premiere import edicao as E
from cicloassist.nle.premiere import mcp_nativo as M
from cicloassist.nle.premiere import ponte
from cicloassist.servico import pendencias

RAIZ = Path(__file__).resolve().parents[1]
PAGINA = RAIZ / "modulos" / "sincronizar" / "pagina"
HOST = RAIZ / "cicloassist" / "nle" / "premiere" / "host.jsx"

precisa_de_node = pytest.mark.skipif(shutil.which("node") is None, reason="sem node nesta máquina")


def _node(programa: str) -> str:
    p = subprocess.run(["node", "-"], input=programa, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr[-1500:]
    return p.stdout


# ── N1: ponto no nome da bin ─────────────────────────────────────────────────

def test_n1_bin_com_ponto_no_nome_e_achada_e_renomeada_inteira(tmp_path):
    (tmp_path / "CENA 1.2.avb").write_bytes(b"certa")
    (tmp_path / "CENA 1.avb").write_bytes(b"outra")
    fechadas = []
    organizar.executar(tmp_path, [{"acao": "renomear", "item": "CENA 1.2", "nome": "CENA 1.3"}],
                       fechar_bin=fechadas.append)
    assert [p.name for p in fechadas] == ["CENA 1.2.avb"]
    assert (tmp_path / "CENA 1.3.avb").read_bytes() == b"certa"
    assert (tmp_path / "CENA 1.avb").read_bytes() == b"outra"


# ── N2: dois sons com o mesmo nome ───────────────────────────────────────────

def _dois_gravadores(tmp_path, a="T001.WAV", b="T001.WAV"):
    for pasta, nome, dado in (("GRAVADOR A", a, b"aaaa"), ("GRAVADOR B", b, b"bbbb")):
        (tmp_path / pasta).mkdir()
        (tmp_path / pasta / nome).write_bytes(dado)
    return tmp_path


def test_n2_sons_homonimos_sao_recusados_antes_do_cartao_com_os_caminhos(tmp_path, monkeypatch):
    pasta = _dois_gravadores(tmp_path)
    monkeypatch.setattr(FSom._arrastados, "autorizado", lambda p: True)

    def sem_mc():
        raise mcapi.McApiErro("o teste não fala com o Media Composer")
    monkeypatch.setattr(FSom, "MediaComposer", sem_mc)
    monkeypatch.setattr(FSom, "_mxf_de", lambda p: tmp_path / "MXF")
    for conferir in (FSom._conferir, FSom._conferir_gerenciado):
        recusa = conferir(pasta=str(pasta), bin="SOM")
        assert str(Path("GRAVADOR A") / "T001.WAV") in recusa and str(Path("GRAVADOR B") / "T001.WAV") in recusa


def test_n2_o_motor_tambem_recusa_e_nao_copia_nada(tmp_path):
    pasta = _dois_gravadores(tmp_path)
    with pytest.raises(som_direto.SomDiretoFalhou, match="mesmo nome"):
        som_direto.montar(None, pasta, "SOM")
    assert not (pasta / som_direto.PASTA_DAS_COPIAS).exists()


def test_n2_no_gerenciado_a_extensao_nao_separa(tmp_path):
    pasta = _dois_gravadores(tmp_path, "T001.wav", "t001.aif")
    with pytest.raises(som_gerenciado.SomGerenciadoFalhou, match="mesmo nome"):
        som_gerenciado.montar(None, pasta, "SOM", tmp_path / "MXF")
    assert som_direto.homonimos(som_direto.audios_da_pasta(pasta)) == ""        # nas cópias os nomes não colidem


# ── N3, N4, N10: a espera ────────────────────────────────────────────────────

class Relogio:
    """O `time` do módulo, andando só quando alguém dorme."""

    def __init__(self):
        self.agora = 0.0

    def monotonic(self):
        return self.agora

    def sleep(self, s):
        self.agora += s


@pytest.fixture
def relogio(monkeypatch):
    r = Relogio()
    monkeypatch.setattr(X, "time", r)
    monkeypatch.setattr(X, "INTERVALO_S", 10.0)
    return r


def test_n3_sync_de_duas_horas_que_avanca_chega_ao_fim(relogio, monkeypatch):
    def andamento(_job):
        if relogio.agora >= 7200:
            return {"state": "done", "stage": "pronto", "fraction": 1, "result": {"name": "D02"}}
        return {"state": "running", "stage": "ouvindo", "fraction": round(relogio.agora / 7200, 4)}
    monkeypatch.setattr(X, "andamento", andamento)
    assert X.esperar("j1") == {"name": "D02"}


def test_n3_sync_parado_vinte_minutos_e_dito_com_o_job(relogio, monkeypatch):
    monkeypatch.setattr(X, "andamento", lambda _j: {"state": "running", "stage": "ouvindo", "fraction": 0.4,
                                                    "elapsed_ms": relogio.agora * 1000})
    with pytest.raises(X.SincronizarIndisponivel, match="sem avançar") as e:
        X.esperar("j1")
    assert 1200 < relogio.agora < 1300 and e.value.job_id == "j1"


def test_n4_falhas_seguidas_por_menos_de_um_minuto_nao_derrubam(relogio, monkeypatch):
    def andamento(_job):
        if 20 <= relogio.agora < 70:
            raise X.SincronizarIndisponivel("timed out")
        return {"state": "done", "result": {"ok": 1}} if relogio.agora >= 100 else {"state": "running", "stage": "a"}
    monkeypatch.setattr(X, "andamento", andamento)
    assert X.esperar("j1") == {"ok": 1}


def test_n4_mudo_de_vez_para_em_cerca_de_um_minuto_e_leva_o_job(relogio, monkeypatch):
    def andamento(_job):
        raise X.SincronizarIndisponivel("fora do ar")
    monkeypatch.setattr(X, "andamento", andamento)
    with pytest.raises(X.SincronizarIndisponivel) as e:
        X.esperar("j1")
    assert 60 <= relogio.agora <= 80 and e.value.job_id == "j1"


def test_n4_cancelar_vale_tambem_enquanto_ele_esta_mudo(relogio, monkeypatch):
    def andamento(_job):
        raise X.SincronizarIndisponivel("fora do ar")
    monkeypatch.setattr(X, "andamento", andamento)
    voltas = []

    def conferir():
        voltas.append(1)
        if len(voltas) == 3:
            raise pendencias.PassoCancelado("o sync")
    with pytest.raises(pendencias.PassoCancelado):
        X.esperar("j1", conferir=conferir)


def test_n10_montagem_de_dez_minutos_chega_ao_fim(relogio, monkeypatch):
    monkeypatch.setattr(X, "pedir", lambda *_a, **_k: {"estado": "feito" if relogio.agora >= 600 else "montando"})
    assert X.esperar_montagem("m1")["estado"] == "feito"


# ── as ferramentas, com um Sincronizar de mentira por baixo ──────────────────

FONTES = [{"tipo": "camera", "nome": "CAM A", "bins": ["CAM A"]}, {"tipo": "som", "bins": ["SOM"]}]
MAPA = {"groups": [{"name": "D02", "fps": 25, "camera_groups": [{"cameras": [{"path": "/d/A001.mov"}]}],
                    "takes": [{}]}]}


@pytest.fixture
def ferramenta(monkeypatch, relogio):
    """Devolve uma função que liga o Sincronizar de mentira com o fim da montagem pedido."""
    arvore = [{"bin": "CAM A", "arquivo": "/d/A001.mov"}, {"bin": "SOM", "arquivo": "/d/T001.wav"}]
    monkeypatch.setattr(N, "_atual", N.PREMIERE)
    monkeypatch.setattr(premiere, "arvore", lambda *a, **k: list(arvore))
    monkeypatch.setattr(premiere, "projeto_aberto", lambda *a, **k: "/p/DIARIA.prproj")
    monkeypatch.setattr(premiere, "estado", lambda: {"versao": "26.0"})
    monkeypatch.setattr(FS, "_existe", lambda a: True)
    monkeypatch.setattr(FM, "pares_de_proxy", lambda *a: ({}, []))
    pedidos = []

    def ligar(montagem=None, andamento=None):
        def pedir(caminho, corpo=None, *_a, **_k):
            pedidos.append(caminho.split("?")[0])
            if caminho == "/syncmap":
                return {"job_id": "j9"}
            if caminho.startswith("/prproj/status"):
                return andamento() if andamento else {"state": "done", "result": MAPA}
            if caminho == "/api/v1/nlejob":
                return {"montagem_id": "m1"}
            if caminho == "/api/v1/merge":
                return {"montagem_id": "m1", "merged": 12, "bins": {"04": 12}}
            if caminho.startswith("/api/v1/montagem"):
                return montagem() if callable(montagem) else montagem
            raise AssertionError(caminho)
        monkeypatch.setattr(X, "pedir", pedir)
        return pedidos
    ligar.arvore = arvore
    return ligar


@pytest.mark.parametrize("montagem", ["na_fila", "montando", "mudo", "esqueceu"])
def test_n10_sem_noticia_da_montagem_e_nao_sei_e_nunca_nao_foi_montada(ferramenta, montagem):
    def responder():
        if montagem == "mudo":
            raise X.SincronizarIndisponivel("timed out")
        if montagem == "esqueceu":
            raise X.SincronizarFalhou("HTTP 404", codigo=404)
        return {"estado": montagem}
    ferramenta(responder)
    r = FS.sincronizar(fontes=FONTES)
    assert "ainda não sei" in r["feito"] and "não foi montada" not in json.dumps(r, ensure_ascii=False)
    assert "confira" in r["agora"] and r["job_id"] == "j9" and r["quantas"] == 1
    m = FM.criar_merged(fontes=FONTES)
    assert "ainda não sei" in m["feito"] and m["job_id"] == "j9"


def test_n3_o_job_vai_na_resposta_do_que_deu_certo_e_do_que_falhou(ferramenta):
    ferramenta({"estado": "feito", "resumo": "ok|placed=1|audio=1|missing=0|failed=0|warn=0"})
    assert FS.sincronizar(fontes=FONTES)["job_id"] == "j9"
    ferramenta(None, andamento=lambda: {"state": "error", "error": "sem timecode"})
    assert FS.sincronizar(fontes=FONTES) == {"erro": "sem timecode", "job_id": "j9"}


def test_n5_montagem_parcial_e_dita_com_os_numeros(ferramenta):
    ferramenta({"estado": "feito", "resumo": "ok|placed=40|audio=11|missing=3|failed=2|warn=1|cleaned=1|escala=0"})
    r = FS.sincronizar(fontes=FONTES)
    assert "3 clipe(s)" in r["montagem_parcial"] and "2 clipe(s)" in r["montagem_parcial"]
    assert r["montagem"] == {"clipes_de_camera": 40, "clipes_de_som": 11, "nao_achados": 3, "recusados": 2}
    assert "NÃO está confirmada" in r["agora"]


def test_n5_merged_diz_quantos_entraram_e_nao_quantos_pediu(ferramenta):
    ferramenta({"estado": "feito", "resumo": "ok|merged=5|novos=6|bins=CENAS"})
    r = FM.criar_merged(fontes=FONTES)
    assert r["feito"].startswith("5 de 12 merged") and "7" in r["importacao_parcial"]


def test_n13_o_aviso_das_trilhas_chega_a_resposta_com_o_numero(ferramenta):
    ferramenta({"estado": "feito", "resumo": "ok|placed=40|audio=11|missing=0|failed=0|trilhas=105"})
    assert "105 trilhas" in FS.sincronizar(fontes=FONTES)["montagem_parcial"]


def test_n15_trocar_de_projeto_durante_o_sync_recusa_montar(ferramenta, monkeypatch):
    pedidos = ferramenta({"estado": "feito", "resumo": "ok|placed=1"})
    projetos = iter(["/p/DIARIA.prproj", "/p/OUTRO.prproj"] * 2)
    monkeypatch.setattr(premiere, "projeto_aberto", lambda *a, **k: next(projetos))
    r = FS.sincronizar(fontes=FONTES)
    assert "OUTRO.prproj" in r["falta_montar"] and "/api/v1/nlejob" not in pedidos and r["quantas"] == 1
    assert "OUTRO.prproj" in FM.criar_merged(fontes=FONTES)["falta"] and "/api/v1/merge" not in pedidos


# ── N9: fonte vazia ──────────────────────────────────────────────────────────

def test_n9_bin_sem_midia_e_erro_com_o_nome_dela(ferramenta):
    r = FS.fontes_do_pedido([*FONTES, {"tipo": "camera", "nome": "CAM B", "bins": ["CAM B "]}])
    assert "CAM B" in r["erro"]


def test_n9_fonte_inteira_offline_e_erro(ferramenta, monkeypatch):
    ferramenta.arvore.append({"bin": "CAM B", "arquivo": "/d/B001.mov"})
    monkeypatch.setattr(FS, "_existe", lambda a: "B001" not in a)
    r = FS.fontes_do_pedido([*FONTES, {"tipo": "camera", "nome": "CAM B", "bins": ["CAM B"]}])
    assert "CAM B" in r["erro"] and "OFFLINE" in r["erro"]


def test_n9_som_em_aif_entra(ferramenta):
    ferramenta.arvore[1]["arquivo"] = "/d/T001.aif"
    r = FS.fontes_do_pedido(FONTES)
    assert [f["files"] for f in r.get("fontes", [])] == [["/d/A001.mov"], ["/d/T001.aif"]], r


# ── N6, N7, N17: editar a timeline no Premiere ───────────────────────────────

class PremiereFalso:
    """O mínimo do MCP nativo, a 25 fps."""

    def __init__(self):
        self.n, self.itens, self.seqs, self.apagados = 0, {}, {}, []
        self.recusa_copia = self.nao_cria = False
        self.duracao = {}

    def no(self):
        self.n += 1
        return f"n{self.n}"

    def nova(self, nome, pecas):
        i = f"seq{len(self.itens) + len(self.apagados) + 1}"
        self.itens[i] = {"itemId": i, "type": "sequence", "name": nome, "path": nome}
        self.seqs[i] = [dict(x, no=self.no()) for x in pecas]
        return i

    def chamar(self, acao, a=None, prazo=0):
        q = self.seqs.get((a or {}).get("sequenceId"))
        if acao == "getSequenceStructure":
            return {"videoFrameRate": 25, "duration": {"seconds": max([x["ini"] + x["dur"] for x in q] or [0]) / 25},
                    "tracks": [{"mediaType": t} for t in ("video", "video", "audio", "audio")],
                    "items": [] if a.get("limit") == 0 else [
                        {"mediaType": "video", "trackIndex": x["k"], "clipName": x["c"], "nodeId": x["no"],
                         "startTime": {"seconds": x["ini"] / 25}, "duration": {"seconds": x["dur"] / 25},
                         "sourceInPoint": {"seconds": x["src"] / 25}} for x in q]}
        if acao == "getProjectItems":
            return {"items": list(self.itens.values())}
        if acao == "moveOrCopyProjectItems":
            for x in [] if self.nao_cria else a["items"]:
                self.nova(x["name"], self.seqs[x["itemId"]])
        elif acao == "razorTrackItems":
            for t in a["times"]:
                c, saida = int(t["time"]["seconds"] * 25 + 1e-9), []
                for x in self.seqs[a["sequenceId"]]:
                    k = c - x["ini"]
                    saida += ([dict(x, dur=k), dict(x, ini=c, src=x["src"] + k, dur=x["dur"] - k, no=self.no())]
                              if 0 < k < x["dur"] else [x])
                self.seqs[a["sequenceId"]] = saida
        elif acao == "deleteTrackItems":
            fora = {x["nodeId"] for x in a["items"]}
            self.seqs[a["sequenceId"]] = [x for x in q if x["no"] not in fora]
        elif acao == "moveOrCopyTrackItems":
            for i in a["items"]:
                x, d = next(x for x in q if x["no"] == i["nodeId"]), i["destinations"][0]
                if "timeOffset" in d:
                    x["ini"] += round(d["timeOffset"]["seconds"] * 25)
                elif self.recusa_copia:
                    return {"errorCount": 1, "errors": ["track locked"]}
                else:
                    self.seqs[d["sequenceId"]].append(dict(x, k=d["targetVideoTrack"], no=self.no(),
                                                           ini=int(d["targetStartTime"]["seconds"] * 25)))
        elif acao == "createSequences":
            p = a["sequences"][0]
            c = p["clipIds"][0]
            return {"createdSequenceIds": [self.nova(p["name"], [
                dict(k=0, c=self.itens[c]["name"], ini=0, src=0, dur=self.duracao[c])])]}
        elif acao == "deleteProjectItems":
            for i in a["itemIds"]:
                self.apagados.append(self.itens.pop(i)["name"])
                self.seqs.pop(i, None)
        else:
            raise AssertionError(acao)
        return {}


@pytest.fixture
def pr(monkeypatch):
    p = PremiereFalso()
    monkeypatch.setattr(M, "chamar", p.chamar)
    monkeypatch.setattr(M, "via", lambda _o: "mcp")
    monkeypatch.setattr(M, "projeto_ativo", lambda: {"agentProjectId": "P"})
    p.original = p.nova("CORTE", [dict(k=0, c=c, ini=i * 100, src=0, dur=100) for i, c in enumerate("ABC")])
    p.itens["clip1"] = {"itemId": "clip1", "type": "clip", "name": "COB", "path": "COB"}
    p.duracao["clip1"] = 500
    return p


EXTRAIR = [{"tipo": "extrair", "de": "00:00:04:00", "ate": "00:00:08:00"}]
INSERIR = [{"tipo": "inserir", "em": "00:00:04:00", "duracao_frames": 50, "clipe": "COB", "in_no_clipe": 10,
            "imagem_em": "V1"}]


def test_n6_a_segunda_edicao_nao_toca_na_copia_anterior(pr):
    primeira = E.editar("CORTE", EXTRAIR)["id"]
    pr.seqs[primeira].append(dict(k=1, c="TRABALHO DO EDITOR", ini=0, src=0, dur=50, no="zz"))
    guardado = [dict(x) for x in pr.seqs[primeira]]
    segunda = E.editar("CORTE", EXTRAIR)["id"]
    assert segunda != primeira and pr.seqs[primeira] == guardado and "CORTE - editada" not in pr.apagados


def test_n6_sem_copia_nova_recusa_e_nao_apaga_nada(pr):
    primeira = E.editar("CORTE", EXTRAIR)["id"]
    pr.nao_cria = True
    with pytest.raises(E.EdicaoRecusada, match="não criou a cópia"):
        E.editar("CORTE", EXTRAIR)
    assert primeira in pr.seqs and pr.apagados == []


def test_n7_inserir_que_deu_certo_passa_na_prova(pr):
    r = E.editar("CORTE", INSERIR)
    assert r["ok"] and dict(k=0, c="COB", ini=100, src=10, dur=50).items() <= next(
        x for x in pr.seqs[r["id"]] if x["c"] == "COB").items()


def test_n7_o_premiere_recusou_por_o_clipe_e_isso_e_dito(pr):
    pr.recusa_copia = True
    with pytest.raises(E.EdicaoRecusada, match="track locked"):
        E.editar("CORTE", INSERIR)
    assert [i["name"] for i in pr.itens.values()] == ["CORTE", "COB"]


def test_n7_clipe_que_acaba_antes_reprova_a_copia(pr):
    pr.duracao["clip1"] = 40                                   # 30 quadros a partir do 10, e pediram 50
    with pytest.raises(E.EdicaoRecusada, match="veio com 30"):
        E.editar("CORTE", INSERIR)


def test_n7_a_prova_conta_o_deslocamento_das_outras_operacoes():
    def peca(ini, dur, src=0):
        return {"tipo": "video", "trilha": 0, "clipe": "X", "ini": ini, "dur": dur, "src": src}
    def ins(n, pos, src):
        return {"tipo": "inserir", "n": n, "pos": pos, "dur": 10, "clipe": "X", "in_no_clipe": src,
                "imagem_em": "V1", "som_em": []}
    # tira 0–20 e insere dois no quadro 100: o 2º da lista é posto depois e empurra o 1º
    ops = [{"tipo": "extrair", "n": 1, "pos": 0, "dur": 20}, ins(2, 100, 5), ins(3, 100, 7)]
    assert E._provar([], [peca(80, 10, 7), peca(90, 10, 5)], ops) == ([], 2)
    assert len(E._provar([], [peca(80, 10, 7)], ops)[0]) == 1


@pytest.mark.parametrize("trecho", [{"de": "1:00"}, {"ate": "00:00:01"}])
def test_n17_timecode_torto_e_recusado_com_o_formato(trecho):
    with pytest.raises(E.EdicaoRecusada, match="HH:MM:SS:FF"):
        E.leitura("S", "s", Fraction(25), 300, [], **trecho)


# ── N8: o CloseBin que não respondeu ─────────────────────────────────────────

class _ErroGrpc(Exception):
    def __init__(self, codigo):
        self.codigo = codigo

    def code(self):
        return self.codigo

    def details(self):
        return "x"


def _mc_que_nao_fecha(codigo, chamadas):
    class MC:
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            pass

        def caminho_relativo_da_bin(self, c):
            return Path(c).name

        def _enum(self, *_a):
            return 1

        def _chamar(self, metodo, **_k):
            chamadas.append(metodo)
            if metodo == "CloseBin":
                raise mcapi.MediaComposer._traduzir(_ErroGrpc(codigo), metodo)
    return MC


PARAM = [mcapi.grpc.StatusCode.DEADLINE_EXCEEDED, mcapi.grpc.StatusCode.UNAVAILABLE]


@pytest.mark.parametrize("dialogo", [False, True])
@pytest.mark.parametrize("codigo", PARAM)
def test_n8_sem_saber_se_a_bin_fechou_ninguem_mexe_no_arquivo(codigo, dialogo, tmp_path, monkeypatch):
    monkeypatch.setattr(mcapi, "_dialogo_na_tela", lambda: dialogo)
    chamadas, gravou = [], []
    MC = _mc_que_nao_fecha(codigo, chamadas)
    b = tmp_path / "CORTE.avb"
    b.write_bytes(b"x")
    (tmp_path / "D").mkdir()

    monkeypatch.setattr(N, "_atual", N.AVID)
    monkeypatch.setattr(FE, "MediaComposer", MC)
    monkeypatch.setattr(FE, "_onde", lambda *a: b)
    monkeypatch.setattr(FE, "_bin_do_clipe", lambda *a: None)
    monkeypatch.setattr(FE.TE, "aplicar", lambda *a, gravar=False, **k: gravou.append(gravar) or {"mob_id_novo": "m"})
    monkeypatch.setattr(FE, "mob_id_da_api", lambda x: x)
    r = FE.editar_timeline("S", [{}])
    assert "não editei nada" in r["erro"] and True not in gravou

    monkeypatch.setattr(FO, "MediaComposer", MC)
    monkeypatch.setattr(FO, "_projeto", lambda: str(tmp_path))
    r = FO.organizar_bins([{"acao": "criar_pasta", "nome": "NOVA"}, {"acao": "mover", "item": "CORTE", "para": "D"}])
    assert "não mexi nela" in r["erro"] and "NOVA" in r["erro"] and b.is_file()

    monkeypatch.setattr(salvar.time, "sleep", lambda _s: None)
    with pytest.raises(mcapi.McApiErro, match="não respondeu|não atendeu"):
        salvar.sujar(MC(), b)
    assert b.read_bytes() == b"x" and "OpenBin" not in chamadas


def test_n8_outro_erro_do_closebin_segue_como_antes(tmp_path, monkeypatch):
    MC = _mc_que_nao_fecha(mcapi.grpc.StatusCode.UNKNOWN, [])
    (tmp_path / "CORTE.avb").write_bytes(b"x")
    (tmp_path / "D").mkdir()
    monkeypatch.setattr(FO, "MediaComposer", MC)
    monkeypatch.setattr(FO, "_projeto", lambda: str(tmp_path))
    monkeypatch.setattr(FO._painel, "atualizar", lambda *a, **k: {"atualizado": True})
    assert FO.organizar_bins([{"acao": "mover", "item": "CORTE", "para": "D"}])["quantas"] == 1


# ── N11: o MCP cai no meio do plano ──────────────────────────────────────────

def _organizar_com_queda(monkeypatch, cai_na):
    criadas, cep = [], []

    def chamar(acao, a=None, prazo=0):
        if acao == "getProjectItems":
            return {"items": []}
        criadas.append(a["names"][0])
        if len(criadas) == cai_na:
            raise M.McpIndisponivel("timed out")
        return {}

    def pela_cep(_f, plano, prazo=0):
        cep.append(plano)
        return {"feitos": [{"acao": "criar_bin"} for _ in plano.split("\n")]}
    monkeypatch.setattr(M, "chamar", chamar)
    monkeypatch.setattr(M, "via", lambda _o: "mcp")
    monkeypatch.setattr(M, "projeto_ativo", lambda: {"agentProjectId": "P"})
    monkeypatch.setattr(ponte, "chamar", pela_cep)
    return premiere.organizar([{"acao": "criar_bin", "nome": n} for n in ("CAM A", "CAM B", "SOM")]), criadas, cep


def test_n11_queda_depois_de_escrever_nao_refaz_o_plano_pela_cep(monkeypatch):
    r, criadas, cep = _organizar_com_queda(monkeypatch, cai_na=2)
    assert cep == [] and criadas == ["CAM A", "CAM B"] and r["feitas"] == 1
    assert "não sei" in r["falharam"][0]["erro"] and "não foi tentada" in r["falharam"][1]["erro"]


def test_n11_queda_antes_de_escrever_ainda_vai_pela_cep(monkeypatch):
    monkeypatch.setattr(M, "via", lambda _o: "mcp")

    def fora():
        raise M.McpIndisponivel("fora do ar")
    monkeypatch.setattr(M, "projeto_ativo", fora)
    monkeypatch.setattr(ponte, "chamar", lambda *a, **k: {"feitos": [{"acao": "criar_bin"}]})
    assert premiere.organizar([{"acao": "criar_bin", "nome": "X"}])["feitas"] == 1


# ── N12: `cicloMontar` que falha ─────────────────────────────────────────────

@precisa_de_node
@pytest.mark.parametrize("defeito", ["trilha", "excecao"])
def test_n12_montar_que_falha_devolve_as_marcas_e_apaga_a_sequencia(defeito):
    programa = """
const fs=require("fs"),vm=require("vm"), src=fs.readFileSync(%s,"utf8"), defeito=%s;
let marca={i:5,o:9}, seqs=["DO EDITOR"], reaberta=null;
const it={name:"TAKE",nodeId:"t1",type:1,children:{numItems:0},getMediaPath:()=>"/m/t.mov",isSequence:()=>false,
 isMergedClip:()=>false,isAdjustmentLayer:()=>false,isMulticamClip:()=>false,
 getInPoint:()=>({seconds:marca.i}),getOutPoint:()=>({seconds:marca.o}),
 setInPoint:s=>{marca.i=+s},setOutPoint:s=>{marca.o=+s}};
const trilha=()=>({numTracks:1,0:{clips:{numItems:0},overwriteClip(){ if(defeito==="excecao") throw new Error("travada"); }}});
const project={rootItem:{type:3,nodeId:"r",name:"",children:{numItems:1,0:it}},activeSequence:{sequenceID:"ed"},
 createNewSequenceFromClips:n=>{seqs.push(n);return {name:n,sequenceID:"s",videoTracks:trilha(),audioTracks:trilha()}},
 deleteSequence:s=>{seqs=seqs.filter(x=>x!==s.name);return true},openSequence:i=>{reaberta=i;return true}};
const ctx={ProjectItemType:{CLIP:1,BIN:2,ROOT:3,FILE:4},app:{enableQE(){},project},Time:function(){},$:{}};
vm.createContext(ctx);vm.runInContext(src,ctx);
const r=String(ctx.cicloMontar("seq\\tCORTE\\t\\np\\tt1\\t100\\t110\\t0\\t0\\t"+(defeito==="trilha"?3:0)+"\\t"));
console.log(JSON.stringify({r,marca,seqs,reaberta}));
""" % (json.dumps(str(HOST)), json.dumps(defeito))
    r = json.loads(_node(programa))
    assert ("trilha 4" if defeito == "trilha" else "travada") in r["r"]
    assert r["marca"] == {"i": 5, "o": 9} and r["seqs"] == ["DO EDITOR"] and r["reaberta"] == "ed"


# ── N13, N14, N16: o plano da página ─────────────────────────────────────────

def _plano(mapa: dict, rotulos: dict) -> dict:
    texto = (PAGINA / "painel.html").read_text(encoding="utf-8")
    fim = texto.index("  function camposDoResultado(")
    inicio = texto.find("  function taxaExata(")
    trecho = texto[inicio if inicio >= 0 else texto.index("  function planoDoPremiere("):fim]
    return json.loads(_node(trecho + f"\nconsole.log(JSON.stringify(planoDoPremiere({json.dumps(mapa)}, "
                                     f"{json.dumps(rotulos)})));"))


@precisa_de_node
@pytest.mark.parametrize("motor, exata", [(23.976, Fraction(24000, 1001)), (29.97, Fraction(30000, 1001)),
                                          (25, Fraction(25))])
def test_n14_todo_inicio_cai_dentro_do_seu_quadro(motor, exata):
    # os primeiros quadros, e os de um TC de 23 h (o motor manda 23.976 redondo: 1 ppm vira um quadro)
    quadros = [*range(0, 3000), *range(2_000_000, 2_001_500)]
    sons = [{"path": f"/{n}.wav", "timeline_start_frames": n, "duration_ms": 10, "channels": 1} for n in quadros]
    p = _plano({"groups": [{"fps": motor, "orphan_sounds": sons}]}, {})
    errados = []
    for linha in p["registros"].split("\n"):
        _a, caminho, segundos, _t = linha.split("\t")
        n = int(caminho[1:-4])
        # o quadro que contém o instante, na grade exata — e nunca em cima da borda dele
        if not n < Fraction(segundos) * exata < n + Fraction(1, 2):
            errados.append(n)
    assert errados == [], f"{len(errados)} de {len(quadros)}, ex.: {errados[:5]}"


@precisa_de_node
def test_n13_mais_de_99_trilhas_vira_aviso_com_o_numero():
    def mapa(quantos):
        return {"groups": [{"fps": 25, "camera_groups": [{"cameras": [
            {"path": f"/{i}.mov", "timeline_start_frames": i, "duration_frames": 1000, "audio_channels": 4}
            for i in range(quantos)]}]}]}
    p = _plano(mapa(26), {f"/{i}.mov": "CAM A" for i in range(26)})
    assert p["totalAudio"] == 105 and p["trilhasDemais"] == 105
    assert _plano(mapa(2), {})["trilhasDemais"] == 0


def test_n16_o_texto_da_sobreposicao_nao_diz_que_cortou():
    for idioma, em_cima in (("pt-BR", "trilha de cima"), ("en", "track above")):
        app = json.loads((PAGINA / "i18n" / f"{idioma}.json").read_text(encoding="utf-8"))["app"]
        assert em_cima in app["reviewComment"] and em_cima in app["reviewCount"]
        assert app["reviewMarker"] in app["reviewCount"] and "{{n}}" in app["manyTracks"]


# ── as sobras: N15 inteiro, N8 em corte/falas, .aif na seleção da página ─────

def test_n15_o_projeto_vai_no_pedido_do_assist(ferramenta, monkeypatch):
    ferramenta({"estado": "feito", "resumo": "ok|placed=1"})
    corpos = {}
    original = X.pedir
    monkeypatch.setattr(X, "pedir", lambda c, corpo=None, *a, **k: corpos.update({c: corpo}) or original(c, corpo))
    FS.sincronizar(fontes=FONTES)
    FM.criar_merged(fontes=FONTES)
    assert corpos["/api/v1/nlejob"].get("projeto") == corpos["/api/v1/merge"].get("projeto") == "/p/DIARIA.prproj"
    monkeypatch.setattr(premiere, "projeto_aberto", lambda *a, **k: "sem-projeto")
    FS.sincronizar(fontes=FONTES)
    assert "projeto" not in corpos["/api/v1/nlejob"]


@precisa_de_node
@pytest.mark.parametrize("merged", [False, True])
@pytest.mark.parametrize("pedido, ativos, monta", [
    ("/p/DIARIA.prproj", ["/p/OUTRO.prproj"], False),
    ("/p/DIARIA.prproj", [""], False),                                  # nenhum projeto aberto
    ("/p/DIARIA.prproj", ["/p/DIARIA.prproj"], True),
    ("D:\\P\\Diária.prproj", ["\\\\?\\d:\\p\\DIA\u0301RIA.prproj"], True),   # o mesmo, escrito de outro jeito
    (None, ["/p/OUTRO.prproj"], True),                                  # pedido antigo: como era
])
def test_n15_a_pagina_recusa_montar_em_outro_projeto(merged, pedido, ativos, monta):
    chamadas, fim = _executar_na_pagina(merged, pedido, ativos)
    escreveu = {"sincImportMissing", "sincBuildSequence", "sincImportMerged"} & set(chamadas)
    assert bool(escreveu) is monta and fim["ok"] is monta
    if not monta:
        assert "otherProject" in fim["summary"] and "DIARIA" in fim["summary"]
    if pedido is None:
        assert "sincEstado" not in chamadas


@precisa_de_node
def test_n15_trocar_de_projeto_durante_o_import_nao_monta_a_sequencia():
    chamadas, fim = _executar_na_pagina(False, "/p/DIARIA.prproj", ["/p/DIARIA.prproj", "/p/OUTRO.prproj"])
    assert "sincImportMissing" in chamadas and "sincBuildSequence" not in chamadas and fim["ok"] is False


def _executar_na_pagina(merged, pedido, ativos):
    """O `executarTrabalho` da página de verdade, com a ponte de mentira. `ativos`: o projeto a cada pergunta."""
    texto = (PAGINA / "painel.html").read_text(encoding="utf-8")
    inicio = texto.find("  function taxaExata(")
    plano = texto[inicio if inicio >= 0 else texto.index("  function planoDoPremiere("):
                  texto.index("  function montarNoPremiere(")]
    fila = texto[texto.index("  function devolverTrabalho("):texto.index("  // ── O ARRASTO pelo alvo NATIVO")]
    a = texto.index("  function nomeDoArquivoDeProjeto(")
    nome = texto[a:texto.index("\n  }\n", a) + 5]
    job = {"id": "m1", "name": "D02", "arquivo": "/m.prproj", "labels": {}, "map": {"groups": [
        {"fps": 25, "camera_groups": [{"cameras": [{"path": "/a.mov", "timeline_start_frames": 0,
                                                    "duration_frames": 10, "audio_channels": 1}]}]}]}}
    if merged:
        job["tipo"] = "merged"
    if pedido is not None:
        job["projeto"] = pedido
    saida = _node("""
const chamadas=[], ativos=%s; let fim=null, montando=false, vez=0;
const AJUSTES=false, modoNle="premiere"; let estadoPremiere="";
const t=(k,v)=>k+" "+JSON.stringify(v||{}), dizer=()=>{}, progresso=()=>{}; var avisosDoSync=()=>[];
const fetch=(u,o)=>{ fim=JSON.parse(o.body); return Promise.resolve(); };
const premiere=(f)=>{ chamadas.push(f); return Promise.resolve(
  f==="sincEstado" ? "26.0\\t"+ativos[Math.min(vez++,ativos.length-1)] :
  f==="sincImportMerged" ? "merged\\t1\\nnovos\\t1" : "ok|placed=1|audio=0"); };
""" % json.dumps(ativos) + nome + plano + fila + f"""
executarTrabalho({json.dumps(job)});
setTimeout(() => console.log(JSON.stringify([chamadas, fim])), 50);""")
    return json.loads(saida)


@pytest.mark.parametrize("codigo", PARAM)
def test_n8_corte_e_falas_tambem_param_sem_tocar_na_bin(codigo, tmp_path, monkeypatch):
    from types import SimpleNamespace as NS

    from cicloassist.mcp.ferramentas import corte, falas
    monkeypatch.setattr(mcapi, "_dialogo_na_tela", lambda: False)
    chamadas, escritas = [], []
    MC = _mc_que_nao_fecha(codigo, chamadas)
    MC.projeto = lambda self, **k: {"caminho": str(tmp_path), "fps_aprox": 25.0, "drop_frame": False}
    b = tmp_path / "VERSOES.avb"
    b.write_bytes(b"x")
    for modulo in (corte, falas):
        monkeypatch.setattr(modulo, "MediaComposer", MC)
        monkeypatch.setattr(modulo, "_abrir", lambda *a, **k: (True, ""))
        monkeypatch.setattr(modulo, "copiar_bin", lambda *a, **k: None)
    monkeypatch.setattr(corte._timeline, "acrescentar_timeline", lambda *a, **k: escritas.append(1))
    monkeypatch.setattr(falas._timeline, "acrescentar_timelines", lambda *a, **k: escritas.append(1))
    monkeypatch.setattr(N, "_atual", N.AVID)
    monkeypatch.setattr(corte._plano, "validar", lambda p: NS(cortes=[], coberturas=[], nome="V1", duracao_frames=0))

    r = corte.montar_corte("TAKES", "V1", [], bin_da_sequencia="VERSOES")
    onde, _acrescentou, aviso = falas._acrescentar(b, [], 25.0, "", False, tmp_path, "C01")
    assert escritas == [] and b.read_bytes() == b"x"
    assert "não escrevi nada" in r["erro"] and onde is None and "não escrevi nada" in aviso


@precisa_de_node
def test_sobra_a_selecao_da_pagina_aceita_aif_e_aiff():
    saida = _node("""
const vm=require("vm"), ctx={app:{},$:{}}; vm.createContext(ctx);
vm.runInContext(require("fs").readFileSync(%s,"utf8"), ctx);
console.log(JSON.stringify(["/a.aif","/a.AIFF","/a.wav","/a.psd"].map(p=>ctx.sincMediaPath({getMediaPath:()=>p}))));
""" % json.dumps(str(PAGINA / "host.jsx")))
    assert json.loads(saida) == ["/a.aif", "/a.AIFF", "/a.wav", ""]


# ── Sobras do N1: extensão tirada (ou posta) num NOME que tem ponto ──────────────────────────────────────────────

@pytest.mark.parametrize("escolhida", ["CENA 1.2", "CENA 1.2.avb"])
def test_n1_montar_corte_escreve_na_bin_com_ponto_e_nao_na_vizinha(escolhida, tmp_path, monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace as NS

    from cicloassist.mcp.ferramentas import corte
    fechadas, escritas = [], []
    mc = NS(projeto=lambda **k: {"caminho": str(tmp_path), "fps_aprox": 25.0, "drop_frame": False},
            _chamar=lambda metodo, **k: fechadas.append((metodo, k.get("bin_path"))))
    for nome in ("CENA 1.avb", "CENA 1.2.avb"):
        (tmp_path / nome).write_bytes(b"x")
    monkeypatch.setattr(corte, "MediaComposer", lambda *a, **k: nullcontext(mc))
    monkeypatch.setattr(corte, "_abrir", lambda *a, **k: (True, ""))
    monkeypatch.setattr(corte, "copiar_bin", lambda *a, **k: None)
    monkeypatch.setattr(corte._timeline, "acrescentar_timeline",
                        lambda *a, **k: escritas.extend(Path(x).name for x in [*a, *k.values()]
                                                        if str(x).endswith(".avb") and "CENA" in str(x)))
    monkeypatch.setattr(N, "_atual", N.AVID)
    monkeypatch.setattr(corte._plano, "validar", lambda p: NS(cortes=[], coberturas=[], nome="V1", duracao_frames=0))

    corte.montar_corte("TAKES", "V1", [], bin_da_sequencia=escolhida)
    assert ("CloseBin", "CENA 1.2.avb") in fechadas
    assert escritas and set(escritas) == {"CENA 1.2.avb"}


def test_n1_a_receita_nao_corta_o_nome_da_pasta_com_ponto():
    from cicloassist.servico import receitas

    r = receitas.Receita(nome="x", descricao="", passos=[],
                         parametros={"pasta": {"tipo": "pasta"}, "tl": {"tipo": "arquivo"}, "v": {"tipo": "pasta", "opcional": True}})
    params = r.plano({"pasta": "/m/EP 1.2", "tl": "/m/CENA 1.2.prproj"})["parametros"]
    assert (params["pasta_nome"], params["tl_nome"], params["v_nome"]) == ("EP 1.2", "CENA 1.2", "")


@pytest.mark.parametrize("destino, dito", [("CENAS/C07 v1.2", "C07 v1.2"), ("CENAS/C07 v1.2.avb", "C07 v1.2"), ("C07.AVB", "C07")])
def test_n1_o_cartao_das_falas_diz_a_bin_inteira(destino, dito):
    from cicloassist.servico import vocabulario

    assert vocabulario.resumir("separar_falas", {"cena": "C07", "acrescentar_em": destino}).endswith(f", em {dito}")
