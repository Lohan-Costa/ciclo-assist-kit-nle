"""V-PORTAS-1 (2026-12-24): a prova de identidade diz de que PORTA é, e quem a repassa de outra não é adotado.

⛔ A prova era `sha256(token:desafio)`, igual nos três motores: o impostor na porta de um módulo repassava o desafio a um
motor de verdade de outra porta, devolvia a resposta e recebia o `X-Ciclo-Token`. Aqui os três motores são os de verdade,
em portas livres; as do editor (7824, 7823, 7817) não são tocadas."""
import hashlib
import http.client
import importlib.util
import json
import os
import secrets
import subprocess
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from cicloassist.servico import nucleo

RAIZ = Path(__file__).resolve().parents[1]
SINC = RAIZ / "modulos/sincronizar/servidor"
CONF = RAIZ / "modulos/conformar/plugins/media-composer/servico"
CANAIS = [CONF / "avid/canal_do_nucleo.py", RAIZ / "modulos/sincronizar/motor/avid/canal_do_nucleo.py",
          SINC / "prova_do_nucleo.py"]

#: ⭐ O mesmo vetor está em `app/src-tauri/src/lib.rs` (`o_vetor_fixo_e_o_do_python`).
VETOR = ("tok-de-teste", "00112233445566778899aabbccddeeff", 7817,
         "e3266e29e37547d98c2ad7a8e5ccf8e6a8c77c3afd1d564b482e63205eab62f5")

MOTORES = {
    "servico": ("/saude", RAIZ, "from cicloassist.servico import http, rotas\ns = http.subir(0)"),
    "sincronizar": ("/health", SINC, "import servidor, threading\n"
                    "s = servidor.Servidor(('127.0.0.1', 0), servidor._Atendente)\n"
                    "threading.Thread(target=s.serve_forever, daemon=True).start()"),
    "conformar": ("/health", CONF, "import types, sys\nsys.path.insert(0, '../../../motor')\n"
                  "from api import rotas, servidor\n"
                  "s, _ = servidor.iniciar(types.SimpleNamespace(versao='x', token=None, "
                  "sessao=types.SimpleNamespace(ocupada=False)), 0)"),
}


def _modulo(arquivo: Path):
    spec = importlib.util.spec_from_file_location("prova_" + secrets.token_hex(4), arquivo)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def motores(tmp_path_factory):
    """Os três motores de verdade, cada um no seu processo e numa porta livre, com o mesmo plugin-token."""
    dados = tmp_path_factory.mktemp("dados")
    tok = secrets.token_hex(32)
    portas, procs = {}, []
    try:
        for nome, (_, pasta, codigo) in MOTORES.items():
            if nome == "servico":        # o serviço sorteia o dele na memória: aqui, o do arquivo
                codigo = f"from cicloassist.servico import nucleo\nnucleo.token = lambda: {tok!r}\n" + codigo
            p = subprocess.Popen(
                [sys.executable, "-c", codigo + "\nprint('PORTA', s.server_address[1], flush=True)\nsys_in = input()"],
                cwd=pasta, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                encoding="utf-8", env={**os.environ, "CICLOASSIST_DADOS": str(dados), "SINCRONIZAR_DADOS": str(dados / "s"),
                                       "PYTHONPATH": str(pasta)})
            procs.append(p)
            linha = p.stdout.readline()
            assert linha.startswith("PORTA "), p.stderr.read()
            portas[nome] = int(linha.split()[1])
        (dados / "plugin-token").write_text(tok, encoding="utf-8")
        yield tok, portas
    finally:
        for p in procs:
            p.kill()
            p.communicate()


class _Repassa(BaseHTTPRequestHandler):
    """O impostor: não sabe o token; leva o desafio ao motor de verdade e devolve a prova dele."""

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.server.tokens.append(self.headers.get("X-Ciclo-Token"))
        rota, porta = self.server.alvo
        pedido = urllib.request.Request(f"http://127.0.0.1:{porta}{rota}?{self.path.partition('?')[2]}",
                                        headers={"Sec-Fetch-Site": "same-origin"})
        with urllib.request.urlopen(pedido, timeout=5) as r:
            corpo = r.read()
        self.server.provas.append(json.loads(corpo).get("prova"))
        self.send_response(200)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    do_POST = do_GET


@pytest.fixture
def impostor():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Repassa)
    srv.tokens, srv.provas, srv.alvo = [], [], ("", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _quem_confere():
    yield "nucleo", lambda tok, porta, rota: nucleo.porta_provada(porta, rota, tok)
    for c in CANAIS:
        yield str(c.relative_to(RAIZ)), lambda tok, porta, rota, m=_modulo(c): m.nucleo_provado(tok, porta, rota)


def test_o_vetor_fixo_e_o_mesmo_em_todo_lado(monkeypatch):
    tok, desafio, porta, esperado = VETOR
    monkeypatch.setattr(nucleo, "token", lambda: tok)
    assert nucleo.prova(desafio, porta) == esperado and nucleo.confere_prova(tok + "\n", desafio, esperado, porta)
    for c in CANAIS:
        assert _modulo(c).prova(tok, desafio, porta) == esperado, c
    assert esperado in (RAIZ / "app/src-tauri/src/lib.rs").read_text(encoding="utf-8")


@pytest.mark.parametrize("nome", list(MOTORES))
def test_o_motor_de_verdade_prova_a_quem_disca_a_porta_dele(motores, nome):
    tok, portas = motores
    for quem, confere in _quem_confere():
        assert confere(tok, portas[nome], MOTORES[nome][0]) is True, quem
        assert confere("token-de-outro-arranque", portas[nome], MOTORES[nome][0]) is False, quem


@pytest.mark.parametrize("nome", list(MOTORES))
def test_a_prova_repassada_de_outra_porta_e_recusada(motores, impostor, nome):
    tok, portas = motores
    impostor.alvo = (MOTORES[nome][0], portas[nome])
    for quem, confere in _quem_confere():
        for rota in ("/saude", "/health"):
            assert confere(tok, impostor.server_address[1], rota) is False, (quem, rota)
    assert impostor.provas and all(impostor.provas), "o motor respondeu ao desafio: a recusa é pela porta"


@pytest.mark.parametrize("nome", list(MOTORES))
def test_o_formato_antigo_nao_sai_e_o_host_nao_escolhe_a_porta(motores, nome):
    """⛔ A porta vem do socket: quem mandasse `Host: 127.0.0.1:<a do impostor>` colheria a prova feita para ele."""
    tok, portas = motores
    d = secrets.token_hex(16)
    for host in (portas[nome], 7999):
        c = http.client.HTTPConnection("127.0.0.1", portas[nome], timeout=5)
        c.request("GET", f"{MOTORES[nome][0]}?desafio={d}&porta=7999", headers={
            "Host": f"127.0.0.1:{host}", "Sec-Fetch-Site": "same-origin"})
        prova = json.loads(c.getresponse().read()).get("prova")
        c.close()
        certa = hashlib.sha256(f"{tok}:{d}:{portas[nome]}".encode()).hexdigest()
        assert prova == certa or (host == 7999 and prova is None)      # None: o portão recusou o Host


@pytest.mark.parametrize("nome", list(MOTORES))
def test_o_token_nao_chega_ao_impostor_na_porta_do_sincronizar(motores, impostor, nome, monkeypatch):
    """A consequência: `sincronizar.pedir` mandava o `X-Ciclo-Token` a quem repassasse. E a frase não acusa outro
    programa antes de dizer o que resolve (um motor de antes da atualização também não prova)."""
    from cicloassist import sincronizar
    tok, portas = motores
    impostor.alvo = (MOTORES[nome][0], portas[nome])
    monkeypatch.setattr(sincronizar, "URL", f"http://127.0.0.1:{impostor.server_address[1]}")
    monkeypatch.setattr(sincronizar, "token", lambda reler=False: tok)
    with pytest.raises(sincronizar.SincronizarIndisponivel, match="Feche o Ciclo Assist e abra de novo"):
        sincronizar.pedir("/nlejob/done", {})
    assert impostor.tokens and tok not in impostor.tokens


def test_as_frases_dos_modulos_mandam_fechar_e_abrir():
    for c in CANAIS:
        assert "Feche o Ciclo Assist e abra de novo" in " ".join(_modulo(c).NAO_PROVOU.format(porta=7824).split())


@pytest.mark.skipif(os.name == "nt", reason="modo de arquivo do POSIX")
def test_o_mcp_externo_do_sem_janela_nasce_0600(monkeypatch, tmp_path):
    """A url leva o segredo do MCP; o `.tmp` deixado aberto por outro não é reaproveitado."""
    monkeypatch.syspath_prepend(str(RAIZ / "tools"))
    import servico_sem_janela as SJ
    monkeypatch.setenv("CICLOASSIST_DADOS", str(tmp_path))
    monkeypatch.setattr(SJ, "_python", lambda raiz: Path(sys.executable))
    monkeypatch.setattr(SJ.subprocess, "Popen", lambda *a, **k: type("P", (), {"pid": os.getpid()})())
    chamadas = []
    # as três fora do ar na conferência, no ar na espera
    monkeypatch.setattr(SJ, "_atende", lambda porta: chamadas.append(porta) or len(chamadas) > 3)
    velho = SJ.arquivo().with_suffix(".tmp")
    velho.parent.mkdir(parents=True, exist_ok=True)
    velho.write_text("x")
    velho.chmod(0o666)
    modos, troca = [], os.replace
    monkeypatch.setattr(SJ.os, "replace", lambda a, b: (modos.append(os.stat(a).st_mode & 0o777), troca(a, b))[1])
    antes = os.umask(0)
    try:
        assert SJ.iniciar() == 0
    finally:
        os.umask(antes)
    assert modos == [0o600] and SJ.arquivo().stat().st_mode & 0o777 == 0o600
    assert "/externo" in SJ._ler()["url"]
