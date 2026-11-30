"""A rota PACIENTE: a que espera o editor no seletor do sistema não pode ficar ociosa.

⛔⛔ MEDIDO (2026-11-29, macOS 15.6, a janela Tauri/WKWebView, "Indicar arquivo…" da Carta): o seletor aberto 7 s
funcionou; aberto 65 s, a janela disse "Não consegui falar com o serviço do Ciclo Assist" e a escolha do editor se
perdeu. O `fetch` do WKWebView desiste com o pedido OCIOSO há 60 s. A rota paciente manda o cabeçalho e um espaço a cada
`RESPIRO_S` até o JSON (`http._com_paciencia`).
"""

from __future__ import annotations

import inspect
import json
import time
import urllib.error
import urllib.request
import threading

import pytest

from cicloassist.servico import http as _http
from cicloassist.servico import rotas, rotas_carta  # noqa: F401  (registram as rotas)
from cicloassist.servico.http import PACIENTES, ROTAS, Resposta, rota

_ABRE_O_SELETOR = ("_seletor.escolher", "_escolher_pasta(", "_pasta_escolhida(")


def test_toda_rota_que_abre_o_seletor_e_paciente():
    """Sem o `paciente=True`, a rota volta a perder a escolha do editor que navegou mais de 60 s."""
    faltam = []
    for (metodo, caminho), (fn, _) in ROTAS.items():
        fonte = inspect.getsource(fn)
        if any(s in fonte for s in _ABRE_O_SELETOR) and (metodo, caminho) not in PACIENTES:
            faltam.append(f"{metodo} {caminho}")
    assert not faltam, f"abrem o seletor sem ser pacientes: {faltam}"
    assert ("POST", "/carta/referencia/indicar") in PACIENTES


@pytest.fixture
def servidor(monkeypatch):
    monkeypatch.setattr(_http, "RESPIRO_S", 0.2)
    criadas = []

    def registrar(caminho, fn):
        rota("POST", caminho, paciente=True)(fn)
        criadas.append(("POST", caminho))

    s = _http._Servidor(("127.0.0.1", 0), _http.Handler)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        yield s.server_address[1], registrar
    finally:
        s.shutdown()
        s.server_close()
        for c in criadas:
            ROTAS.pop(c, None)
            PACIENTES.discard(c)


def _post(porta, caminho):
    req = urllib.request.Request(f"http://127.0.0.1:{porta}{caminho}", data=b"{}", method="POST",
                                 headers={"Content-Type": "application/json", "Sec-Fetch-Site": "same-origin"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_a_espera_longa_respira_e_o_json_continua_valido(servidor):
    porta, registrar = servidor

    def demora(_):
        time.sleep(0.9)                                    # ~4 respiros de 0,2 s
        return Resposta.de_json({"ok": True, "arquivos": ["/x/ü.wav"]})
    registrar("/_teste/paciente/demora", demora)
    status, corpo = _post(porta, "/_teste/paciente/demora")
    assert status == 200
    assert corpo.startswith(b"  "), "sem o respiro, o pedido fica ocioso"
    assert json.loads(corpo) == {"ok": True, "arquivos": ["/x/ü.wav"]}


def test_depois_do_respiro_o_erro_vai_no_corpo(servidor):
    porta, registrar = servidor

    def falha(_):
        time.sleep(0.5)
        raise RuntimeError("quebrou")
    registrar("/_teste/paciente/falha", falha)
    status, corpo = _post(porta, "/_teste/paciente/falha")
    assert status == 200                                    # o cabeçalho já tinha ido
    assert json.loads(corpo) == {"erro": "falha interna"}


def test_a_resposta_rapida_sai_como_qualquer_outra(servidor):
    porta, registrar = servidor
    registrar("/_teste/paciente/rapida", lambda _: Resposta.de_json({"ok": False, "erro": "x"}, 500))
    status, corpo = _post(porta, "/_teste/paciente/rapida")
    assert status == 500 and not corpo.startswith(b" ")
    assert json.loads(corpo) == {"ok": False, "erro": "x"}


def test_as_rotas_longas_da_carta_sao_pacientes():
    """O "Importar para o Premiere" da C07 no 23.6 passou 59,8 s no `importSequences` e a janela disse "não consegui
    falar com o serviço" com a timeline entregue (autor, 2026-11-29): rota que espera o NLE também é paciente."""
    from cicloassist.servico import http, rotas_carta  # noqa: F401
    longas = {"/carta/mandar", "/carta/entregar", "/carta/premiere/importar", "/carta/baselight/importar",
              "/carta/premiere/importar_sequencias"}
    assert longas <= {c for _m, c in http.PACIENTES}
