"""Regressões da revisão de 2026-12-24, área `servico`: um teste (ou mais) por achado, S1 a S12, o IF-09 e o IF-10.

Cada um falha sem o conserto (conferido contra o código anterior). Nada aqui chama o `claude` de verdade: os dublês são
scripts de shell ou de Python que respondem como o CLI responde.
"""

from __future__ import annotations

import http.server
import importlib.util
import json
import socket
import sys
import threading
import time
import types
from pathlib import Path

import pytest

from cicloassist import nle
from cicloassist.mcp import registro as R
from cicloassist.motor import claude as M
from cicloassist.motor import decupador as D
from cicloassist.motor import sessao as S
from cicloassist.motor import turno_magro as TM
from cicloassist.servico import config, fluxo as F, historico, pendencias as P, rotas, tarefas as T, turno, vigia
from cicloassist.servico.http import PACIENTES, Pedido, Resposta

LOGIN = "Your login reached its time limit. Sign in again."
LIMITE = "You've hit your 5-hour limit · resets 6:30pm (America/Sao_Paulo)"


@pytest.fixture(autouse=True)
def limpo(monkeypatch):
    F._ferramentas()                    # importa as de verdade ANTES da cópia, senão a volta as apagaria
    antes = dict(R.FERRAMENTAS)
    P.esquecer_tudo(); F.esquecer(); T.esquecer(); nle.definir("avid")
    monkeypatch.setattr(turno, "_atual", None)
    monkeypatch.setattr(S, "_sessoes", {})
    monkeypatch.setattr(nle, "quem_esta_aberto", lambda: None)      # a máquina de quem roda não decide teste
    yield
    R.FERRAMENTAS.clear(); R.FERRAMENTAS.update(antes)
    P.esquecer_tudo(); F.esquecer(); T.esquecer(); nle.definir("avid")


def _ferramenta(nome, fn, aceita=(), **k):
    R.FERRAMENTAS[nome] = R.Ferramenta(nome, "", {"type": "object", "properties": {a: {} for a in aceita}}, fn, True,
                                       nles=("avid", "premiere"), **k)


def _reiniciar_o_servico():
    P._tudo.clear()
    P._carregado = False


def _esperar(condicao, prazo=8.0):
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if condicao():
            return
        time.sleep(0.02)
    pytest.fail("não aconteceu no prazo")


def _parado():
    return not T.ha_tarefa_viva()


def _cli(tmp_path, monkeypatch, *linhas, falha_no_resume=False, antes=""):
    """Um `claude -p` de mentira: lê a pergunta, cospe os eventos e fica vivo até o stdin fechar."""
    eventos = tmp_path / "eventos.jsonl"
    eventos.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in linhas), encoding="utf-8")
    programa = tmp_path / "claude.py"
    programa.write_text(
        "import sys\n"
        + ("if '--resume' in sys.argv:\n    sys.stderr.write('No conversation found with session ID: x\\n'); sys.exit(1)\n"
           if falha_no_resume else "")
        + ("sys.stdin.readline()\n" if antes != "magro" else "")
        + f"sys.stdout.buffer.write(open({str(eventos)!r}, 'rb').read()); sys.stdout.flush()\n"
        + ("sys.stdin.read()\n" if antes != "magro" else ""), encoding="utf-8")
    if sys.platform == "win32":
        exe = tmp_path / "claude.cmd"
        exe.write_text(f'@"{sys.executable}" "{programa}" %*\r\n', encoding="utf-8")
        # ⛔ o cmd.exe corta os argumentos na 1ª quebra de linha: a persona inteira engolia o `--resume`
        monkeypatch.setattr(S, "persona", lambda *a: "persona")
    else:
        exe = tmp_path / "claude"
        exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{programa}" "$@"\n', encoding="utf-8")
        exe.chmod(0o755)
    for modulo in (S, TM, D):
        monkeypatch.setattr(modulo, "achar_o_cli", lambda: str(exe))
    return str(exe)


def _result(texto, erro=False):
    return {"type": "result", "subtype": "success", "is_error": erro, "result": texto}


def _pedaco(texto):
    return {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": texto}}}


def _pedido(caminho, **corpo):
    return Pedido("POST", caminho, {}, json.dumps(corpo).encode("utf-8"))


# ── S1: a pendência em execução ──────────────────────────────────────────────


def test_s1_dois_cliques_ao_mesmo_tempo_executam_uma_vez():
    vezes, solta = [], threading.Event()
    _ferramenta("lenta", lambda: (vezes.append(1), solta.wait(5), {"ok": True})[2])
    p = P.abrir("lenta", "escrever", {})
    respostas = []
    t = threading.Thread(target=lambda: respostas.append(P.decidir(p.id, True)))
    t.start()
    _esperar(lambda: vezes)
    segundo = threading.Thread(target=lambda: respostas.append(P.decidir(p.id, True)))
    segundo.start(); segundo.join(1)
    recusa = P.decidir(p.id, False)
    solta.set(); t.join(5); segundo.join(5)
    assert vezes == [1]
    assert recusa["ok"] is False and P.buscar(p.id).estado == "feita"
    assert sorted(r["ok"] for r in respostas) == [False, True]


def test_s1_executando_vai_ao_disco_antes_e_volta_interrompida_sem_rodar_de_novo():
    vezes, no_disco = [], []

    def cai_no_meio():
        vezes.append(1)
        no_disco.append(json.loads(P.arquivo().read_text(encoding="utf-8"))["pendencias"][0]["estado"])
        return {"ok": True}

    _ferramenta("cai", cai_no_meio)
    p = P.abrir("cai", "montar o corte", {})
    P.decidir(p.id, True)
    assert no_disco == ["executando"]

    # O serviço caiu com ela no meio: o disco ficou como estava naquele instante.
    P.arquivo().write_text(json.dumps({"pendencias": [
        {"id": "x1", "ferramenta": "cai", "rotulo": "montar o corte", "entrada": {}, "criada_em": 1.0,
         "estado": "executando", "campo_do_futuro": 1}]}), encoding="utf-8")
    _reiniciar_o_servico()
    tela = json.loads(rotas.rota_pendencias(None).corpo)["pendencias"]
    assert [(c["id"], c["estado"]) for c in tela] == [("x1", "interrompida")]
    assert P.decidir("x1", True)["ok"] is False and vezes == [1]
    assert "confira" in P.buscar("x1").recado
    assert P.decidir("x1", False)["ok"] is True                      # o "Entendi"
    assert json.loads(rotas.rota_pendencias(None).corpo)["pendencias"] == []


def test_s1_o_cartao_volta_em_andamento_num_reload_e_o_pedido_igual_e_o_mesmo():
    solta, comecou = threading.Event(), threading.Event()
    _ferramenta("lenta", lambda: (comecou.set(), solta.wait(5), {"ok": True})[2])
    p = P.abrir("lenta", "escrever", {})
    t = threading.Thread(target=P.decidir, args=(p.id, True))
    t.start(); comecou.wait(5)
    try:
        assert [c["estado"] for c in json.loads(rotas.rota_pendencias(None).corpo)["pendencias"]] == ["executando"]
        assert P.abrir("lenta", "escrever", {}).id == p.id
    finally:
        solta.set(); t.join(5)


def test_s1_json_antigo_sem_os_campos_novos_abre():
    vistos = []
    _ferramenta("qual", lambda: (vistos.append(nle.atual()), {"ok": True})[1])
    P.arquivo().parent.mkdir(parents=True, exist_ok=True)
    P.arquivo().write_text(json.dumps({"pendencias": [
        {"id": "velha", "ferramenta": "qual", "rotulo": "x", "entrada": {}, "criada_em": 1.0, "estado": "aberta",
         "resultado": {}, "recado": "", "conversa": "chat"}]}), encoding="utf-8")
    _reiniciar_o_servico()
    nle.definir("premiere")
    assert P.decidir("velha", True)["ok"] is True
    assert vistos == ["premiere"]        # sem o NLE gravado, vale o do momento, como era


# ── S2: o NLE de quem pediu ──────────────────────────────────────────────────


def test_s2_a_pendencia_roda_no_programa_em_que_nasceu():
    vistos = []
    _ferramenta("qual", lambda: (vistos.append(nle.atual()), {"ok": True})[1])
    nle.definir("premiere")
    p = P.abrir("qual", "x", {})
    nle.definir("avid")                  # outro turno, ou o serviço reiniciado
    _reiniciar_o_servico()
    P.decidir(p.id, True)
    assert vistos == ["premiere"] and nle.atual() == "avid"


def test_s2_o_passo_depois_de_abrir_o_premiere_roda_no_premiere():
    """A receita "preparar a diária no Premiere": o sync ia pelo caminho do Media Composer."""
    vistos = {}
    _ferramenta("abrir_programa", lambda **k: {"programa": "Premiere Pro"}, aceita=("programa", "projeto"))
    _ferramenta("antes", lambda: (vistos.__setitem__("antes", nle.atual()), {"ok": True})[1])
    _ferramenta("sincroniza", lambda: (vistos.__setitem__("roda", nle.atual()), {"ok": True})[1],
                conferir=lambda: vistos.__setitem__("confere", nle.atual()) or "")
    f = F.criar({"nome": "f", "parametros": {"nle": "premiere"}, "passos": [
        {"id": "a", "op": "antes", "args": {}},
        {"id": "b", "op": "abrir_programa", "args": {"programa": "{nle}", "projeto": "/x.prproj"}},
        {"id": "c", "op": "sincroniza", "args": {}}]})
    F.iniciar(f.id); _esperar(_parado)
    assert f.estado == "pronto", F.resumo(f)
    assert vistos == {"antes": "avid", "confere": "premiere", "roda": "premiere"}


def test_s2_o_fluxo_guarda_o_programa_e_o_retomar_o_usa():
    vistos, falha = [], [True]
    _ferramenta("qual", lambda: (vistos.append(nle.atual()), {"erro": "x"} if falha[0] else {"ok": True})[1])
    nle.definir("premiere")
    f = F.criar({"nome": "f", "passos": [{"id": "a", "op": "qual", "args": {}}]})
    F.iniciar(f.id); _esperar(_parado)
    nle.definir("avid"); falha[0] = False
    F.esquecer()                          # o serviço reiniciou
    F.decidir("tentar_de_novo"); _esperar(_parado)
    assert vistos == ["premiere", "premiere"]


def test_s2_o_botao_da_receita_sem_turno_usa_o_programa_aberto(monkeypatch):
    monkeypatch.setattr(nle, "quem_esta_aberto", lambda: "premiere")
    receita = types.SimpleNamespace(nome="r", problemas=[], plano=lambda v: {
        "nome": "f", "passos": [{"id": "a", "op": "qual", "args": {}}]})
    _ferramenta("qual", lambda: {"ok": True})
    monkeypatch.setattr(rotas._receitas, "buscar", lambda n: receita)
    r = json.loads(rotas.rota_receitas_preparar(_pedido("/receitas/preparar", nome="r")).corpo)
    assert P.buscar(r["pendencia"]["id"]).nle == "premiere"
    r = json.loads(rotas.rota_oficina_executar(_pedido("/oficina/executar", nome="r")).corpo)
    _esperar(_parado)
    assert r["ok"] and r["fluxo"]["nle"] == "premiere"


# ── S3: sem conta e no limite, o chat diz ────────────────────────────────────


@pytest.mark.parametrize("nova", [True, False], ids=["conversa nova", "retomada"])
@pytest.mark.parametrize("marcado", [True, False], ids=["is_error", "sem is_error"])
@pytest.mark.parametrize("frase, espera", [(LOGIN, M.SEM_CONTA), (LIMITE, "limite de uso")], ids=["login", "limite"])
def test_s3_o_turno_diz_que_falta_conta_ou_que_deu_o_limite(tmp_path, monkeypatch, nova, marcado, frase, espera):
    _cli(tmp_path, monkeypatch, _result(frase, marcado), falha_no_resume=nova)
    s = S.Sessao("id", "http://x", [])
    eventos = list(s.perguntar("oi")); s.encerrar()
    assert [t for t, _ in eventos if t in ("erro", "fim")] == ["erro"]
    assert espera in eventos[-1][1]["mensagem"] and "fila" not in eventos[-1][1]["mensagem"]


@pytest.mark.parametrize("nova", [True, False], ids=["conversa nova", "retomada"])
def test_s3_erro_depois_de_ja_haver_texto_nao_vira_pronto(tmp_path, monkeypatch, nova):
    _cli(tmp_path, monkeypatch, _pedaco("Vou montar"), _result(LIMITE, True), falha_no_resume=nova)
    s = S.Sessao("id", "http://x", [])
    eventos = list(s.perguntar("oi")); s.encerrar()
    assert [t for t, _ in eventos if t in ("texto", "erro", "fim")] == ["texto", "erro"]


def test_s3_resposta_do_modelo_que_FALA_de_limite_continua_resposta(tmp_path, monkeypatch):
    _cli(tmp_path, monkeypatch, _pedaco("O rate limit é outro assunto."), _result("O rate limit é outro assunto."))
    s = S.Sessao("id", "http://x", [])
    eventos = list(s.perguntar("oi")); s.encerrar()
    assert eventos[-1][0] == "fim"


# ── S4: a ponte stdio ────────────────────────────────────────────────────────


@pytest.fixture
def ponte(monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "ponte_da_revisao", Path(__file__).resolve().parent.parent / "tools" / "ponte_mcp_stdio.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.saidas = []
    monkeypatch.setattr(m, "_escrever", m.saidas.append)
    return m


def _call(nome, id_=1, **args):
    return {"jsonrpc": "2.0", "id": id_, "method": "tools/call", "params": {"name": nome, "arguments": args}}


def test_s4_conexao_que_cai_depois_de_entregue_nunca_reenvia(ponte, monkeypatch):
    recebidos = []

    class Cai(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            recebidos.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.connection.shutdown(socket.SHUT_RDWR)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Cai)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(ponte, "_url", lambda: f"http://127.0.0.1:{srv.server_port}/mcp/x")
    monkeypatch.setattr(ponte, "_no_ar", lambda: False)
    monkeypatch.setattr(ponte, "_subir_o_servico", lambda: True)
    try:
        ponte._atender(_call("montar_corte"), None)
    finally:
        srv.shutdown(); srv.server_close()
    r = ponte.saidas[-1]["result"]
    assert len(recebidos) == 1
    assert r["isError"] and "pode ter rodado" in r["content"][0]["text"]


def test_s4_conexao_recusada_religa_e_reenvia(ponte, monkeypatch):
    """Este já valia, e tem de continuar valendo: o que não foi entregue pode ir de novo."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); porta = s.getsockname()[1]
    subiu = []
    monkeypatch.setattr(ponte, "_url", lambda: f"http://127.0.0.1:{porta}/mcp/x")
    monkeypatch.setattr(ponte, "_no_ar", lambda: False)
    monkeypatch.setattr(ponte, "_subir_o_servico", lambda: subiu.append(1) or True)
    ponte._atender(_call("montar_corte"), None)
    assert subiu == [1] and "não está no ar" in ponte.saidas[-1]["result"]["content"][0]["text"]


def test_s4_ferramenta_nao_tem_prazo(ponte, monkeypatch):
    prazos = []

    def abrir(req, timeout=0):
        prazos.append(timeout)
        raise ConnectionResetError("x")
    monkeypatch.setattr(ponte, "_url", lambda: "http://127.0.0.1:9/mcp/x")
    monkeypatch.setattr(ponte, "_no_ar", lambda: True)
    monkeypatch.setattr(ponte.urllib.request, "urlopen", abrir)
    ponte._atender(_call("sincronizar"), None)
    assert prazos == [None]


def test_s4_o_resultado_entregue_fica_guardado_com_teto(ponte, monkeypatch):
    monkeypatch.setattr(ponte, "LIMITE_S", 0.05)
    solta = threading.Event()
    monkeypatch.setattr(ponte, "_post", lambda msg: (solta.wait(5), {"jsonrpc": "2.0", "id": msg["id"], "result": {
        "content": [{"type": "text", "text": f"resultado {msg['id']}"}], "isError": False}})[1])
    monkeypatch.setattr(ponte, "GUARDA_MAX", 2, raising=False)
    ops = []
    for i in range(4):
        ponte._atender(_call("sincronizar", id_=i), None)
        ops.append(ponte.saidas[-1]["result"]["content"][0]["text"].split('operacao="')[1].split('"')[0])
    assert len(set(ops)) == 4
    solta.set()
    monkeypatch.setattr(ponte, "LIMITE_S", 5)
    texto = lambda op: ponte._aguardar(9, {"operacao": op})["result"]["content"][0]["text"]
    assert [texto(op) for op in ops] == [f"resultado {i}" for i in range(4)]
    assert texto(ops[3]) == "resultado 3" and texto(ops[2]) == "resultado 2"      # o cliente perdeu a resposta e repete
    assert len(ponte._operacoes) == 2


# ── S5: cancelar com o passo falhando ────────────────────────────────────────


def test_s5_cancelar_vale_mesmo_quando_o_passo_falha():
    comecou, solta = threading.Event(), threading.Event()
    _ferramenta("ruim", lambda: (comecou.set(), solta.wait(5), {"erro": "prazo"})[2])
    f = F.criar({"nome": "f", "passos": [{"id": "a", "op": "ruim", "args": {}}]})
    F.iniciar(f.id); comecou.wait(5)
    F.pedir("cancelar"); solta.set(); _esperar(_parado)
    assert (f.estado, f.pedido) == ("cancelado", "")
    assert f.passos[0].motivo == "prazo" and F.em_aberto() is None


# ── S6: o turno magro ────────────────────────────────────────────────────────


@pytest.mark.parametrize("marcado", [True, False])
@pytest.mark.parametrize("frase, espera", [(LOGIN, M.SEM_CONTA), (LIMITE, "limite de uso")], ids=["login", "limite"])
def test_s6_o_turno_magro_diz_o_motivo(tmp_path, monkeypatch, frase, espera, marcado):
    _cli(tmp_path, monkeypatch, _result(frase, marcado), antes="magro")
    with pytest.raises(TM.TurnoFalhou) as e:
        TM.chamar("i", "p", "claude-sonnet-5")
    assert espera in str(e.value)


# ── S7: o recado sobrevive ao turno que falhou ───────────────────────────────


def _conversar(monkeypatch, pergunta="e agora?"):
    monkeypatch.setattr(rotas, "_conversa_desta_visita", lambda *a: False)
    fluxo = rotas.rota_conversar(_pedido("/conversar", pergunta=pergunta))
    return list(fluxo.eventos)


def test_s7_o_recado_so_conta_quando_o_turno_termina(tmp_path, monkeypatch):
    _ferramenta("montar_x", lambda: {"ok": True})
    p = P.abrir("montar_x", "montar o corte", {})
    P.decidir(p.id, True)

    def sem_cli():
        raise M.MotorIndisponivel("sem CLI")
    monkeypatch.setattr(S, "achar_o_cli", sem_cli)
    assert _conversar(monkeypatch)[-1][0] == "erro"
    assert "montar o corte" in P.buscar(p.id).recado

    _cli(tmp_path, monkeypatch, _pedaco("Certo."), _result("Certo."))
    assert _conversar(monkeypatch)[-1][0] == "fim"
    S.encerrar_todas()
    assert P.buscar(p.id).recado == ""


# ── S8: o conselho atrasado ──────────────────────────────────────────────────


def test_s8_conselho_que_chega_depois_de_o_fluxo_andar_nao_vale(monkeypatch):
    from cicloassist.motor import conselho
    rodou = []
    _ferramenta("ruim", lambda: {"erro": "não deu"})
    _ferramenta("boa", lambda: (rodou.append(1), {"ok": True})[1])
    f = F.criar({"nome": "f", "passos": [{"id": "a", "op": "ruim", "args": {}}, {"id": "b", "op": "ruim", "args": {}},
                                         {"id": "c", "op": "boa", "args": {}}]})
    F.iniciar(f.id); _esperar(_parado)
    config.gravar({"auto": True})

    def lento(*a):
        F.decidir("pular"); _esperar(_parado)          # o editor clicou enquanto o modelo pensava
        return {"acao": "pular", "args": None, "explicacao": ""}
    monkeypatch.setattr(conselho, "aconselhar", lento)
    r = json.loads(rotas.rota_fluxo_conselho(None).corpo); _esperar(_parado)
    assert r["ok"] is False
    assert [p.estado for p in f.passos] == ["pulado", "falhou", "a_fazer"] and rodou == []


# ── S9: Parar enquanto o processo sobe ───────────────────────────────────────


@pytest.mark.parametrize("nova", [True, False], ids=["conversa nova", "retomada"])
def test_s9_parar_enquanto_o_claude_sobe(tmp_path, monkeypatch, nova):
    exe = _cli(tmp_path, monkeypatch, _pedaco("não devia"), _result("não devia"), falha_no_resume=nova)
    subindo, solta, vezes = threading.Event(), threading.Event(), []

    def lento():
        vezes.append(1)
        if len(vezes) == (2 if nova else 1):           # na nova, é a segunda subida (`--session-id`) que demora
            subindo.set(); solta.wait(5)
        return exe
    monkeypatch.setattr(S, "achar_o_cli", lento)
    s = S.do_projeto("p", "http://x", [])
    eventos = []
    t = threading.Thread(target=lambda: eventos.extend(s.perguntar("oi")))
    t.start(); subindo.wait(5)
    parou = S.cancelar("p")
    solta.set(); t.join(10)
    try:
        assert parou is True
        assert [x for x, _ in eventos] == ["cancelado"]
        assert s.cancelar() is False                   # sem turno, Parar continua sem mentir
    finally:
        s.encerrar()


def test_s9_parar_antes_de_a_sessao_existir(tmp_path, monkeypatch):
    """Perguntar o projeto ao programa leva segundos, e nesse tempo não havia a quem mandar parar."""
    _cli(tmp_path, monkeypatch, _pedaco("não devia"), _result("não devia"))
    pergunta, solta = threading.Event(), threading.Event()
    monkeypatch.setattr(rotas, "_projeto_aberto", lambda *a: (pergunta.set(), solta.wait(5), "")[2])
    monkeypatch.setattr(rotas, "_conversa_desta_visita", lambda *a: False)
    fluxo = rotas.rota_conversar(_pedido("/conversar", pergunta="oi"))
    pergunta.wait(5)
    r = json.loads(rotas.rota_parar_a_conversa(_pedido("/conversar/parar")).corpo)
    solta.set()
    tipos = [t for t, _ in fluxo.eventos]
    S.encerrar_todas()
    assert r["havia_turno"] is True
    assert tipos[-1] == "cancelado" and "texto" not in tipos


# ── S10: a decupagem que cita a frase ────────────────────────────────────────


def test_s10_a_nota_que_cita_session_expired_e_uma_nota(tmp_path, monkeypatch):
    chave = "a" * 64
    nota = {chave: {"descricao": "Close no notebook com o aviso session expired; a mulher digita /login e fecha a tampa."}}
    _cli(tmp_path, monkeypatch, _result(json.dumps(nota)))
    r = D.decupar([(chave, "A001_C003")], "http://127.0.0.1:1/mcp/x", timeout_s=30)
    assert "session expired" in json.dumps(r["notas"], ensure_ascii=False)


# ── S11: a vigia que perdeu a vez ────────────────────────────────────────────


def test_s11_o_409_nao_conta_como_tentativa(monkeypatch):
    vigia.esquecer()
    vigia._v.pendentes = {"/a.mov": "a"}
    premiere = types.SimpleNamespace(clipes_do_projeto=lambda **k: (
        "p", {"k": {"arquivo_premiere": "/a.mov", "provisoria": True}}, ""))
    monkeypatch.setattr(vigia._inventario, "pode_analisar", lambda c, e: True)
    status, pedidos = [409], []
    monkeypatch.setattr(rotas, "analisar",
                        lambda c, n: (pedidos.append(c["estagio"]), Resposta.de_json({}, status[0]))[1])
    try:
        for _ in range(4):
            vigia._despachar(premiere)
        assert vigia._v.pendentes == {"/a.mov": "a"} and not vigia._v.tentados
        status[0] = 200
        vigia._despachar(premiere)
        assert pedidos[-1] == pedidos[0] and vigia._v.processadas == 1      # retoma do primeiro estágio
    finally:
        vigia.esquecer()


# ── S12: a ação longa não perde a resposta ───────────────────────────────────


def test_s12_o_responder_e_paciente_e_a_ferramenta_tem_as_marcas_da_thread(monkeypatch):
    assert ("POST", "/responder") in PACIENTES and ("POST", "/fluxo/conselho") in PACIENTES
    visto = {}

    def ferramenta():
        P.relatar("no meio")
        visto.update(nle=nle.atual(), etapa=P.andamento().get("etapa"))
        return {"ok": True}
    _ferramenta("marca", ferramenta)
    nle.definir("premiere")
    p = P.abrir("marca", "x", {})
    nle.definir("avid")
    caixa = []
    t = threading.Thread(target=lambda: caixa.append(rotas.rota_responder(_pedido("/responder", id=p.id, permitido=True))))
    t.start(); t.join(5)
    assert json.loads(caixa[0].corpo)["estado"] == "feita"
    assert visto == {"nle": "premiere", "etapa": "no meio"}


# ── IF-09: Limpar no meio da resposta ────────────────────────────────────────


def test_if09_registro_esquecido_nao_grava_mais():
    r = historico.Registro("t1", "monte a cena 4")
    r.evento("texto", {"texto": "estou montando"})
    historico.esquecer()
    r.evento("ferramenta", {"nome": "x"}); r.terminar()
    assert historico.ler() == []
    historico.Registro("t2", "outra").terminar()
    assert [t["id"] for t in historico.ler()] == ["t2"]


def test_if09_limpar_no_meio_nao_traz_o_turno_nem_o_medidor_de_volta(monkeypatch):
    comecou, solta = threading.Event(), threading.Event()

    class Conversa:
        id, turnos, modelo = "velha", 7, ""

        def perguntar(self, texto):
            yield "uso", {"contexto": 580000}
            comecou.set(); solta.wait(5)
            yield "cancelado", {"duracao_s": 1, "houve_texto": True}

        def cancelar(self):
            return True
    monkeypatch.setattr(rotas, "_conversa_desta_visita", lambda *a: False)
    monkeypatch.setattr(S, "do_projeto", lambda *a, **k: Conversa())
    fluxo = rotas.rota_conversar(_pedido("/conversar", pergunta="velha"))
    comecou.wait(5)
    rotas.rota_limpar(_pedido("/limpar"))
    solta.set(); list(fluxo.eventos)
    assert historico.ler() == []
    assert config.ler_estado()["fio"] == {"turnos": 0, "novo": True}


# ── IF-10: os recados da janela de espera, na ordem ──────────────────────────


@pytest.fixture
def app_falso(tmp_path, monkeypatch):
    """Um executável que ANOTA o recado ao entregar, e em que o `--espera` demora: o caso que os trocava."""
    from cicloassist.servico import aplicativo
    if sys.platform == "win32":
        pytest.skip("o dublê é um script de shell")
    anotados = tmp_path / "recados.txt"
    exe = tmp_path / "app"
    exe.write_text(f'#!/bin/sh\n[ "$1" = "--espera" ] && sleep "${{DEMORA:-0.4}}"\necho "$1" >> "{anotados}"\n', encoding="utf-8")
    exe.chmod(0o755)
    monkeypatch.setattr(aplicativo, "_exe", str(exe))
    monkeypatch.setattr(aplicativo, "_ultimo_em_ordem", None, raising=False)
    yield lambda: anotados.read_text(encoding="utf-8").split() if anotados.exists() else []
    _esperar(lambda: not getattr(aplicativo, "_ordenando", False))


def test_if10_a_janela_de_espera_abre_antes_de_fechar_e_ninguem_espera_por_isso(app_falso):
    from cicloassist.servico import andamento
    comeco = time.monotonic()
    for i in range(2):
        with andamento.rodando(f"tarefa-{i}", "importar") as t, andamento.espera(t, "o Premiere importa"):
            pass
    segurou = time.monotonic() - comeco
    _esperar(lambda: len(app_falso()) == 4)
    assert app_falso() == ["--espera", "--espera-fim"] * 2
    assert segurou < 0.4                 # o pedido do editor não paga a demora do executável


def test_if10_executavel_preso_nao_prende_o_recado_seguinte(app_falso, monkeypatch):
    from cicloassist.servico import aplicativo
    monkeypatch.setenv("DEMORA", "3")
    monkeypatch.setattr(aplicativo, "PRAZO_DA_VEZ_S", 0.2)
    aplicativo.chamar("--espera"); aplicativo.chamar("--espera-fim")
    _esperar(lambda: app_falso() == ["--espera-fim"], prazo=2)
    aplicativo._ultimo_em_ordem.wait(5)
