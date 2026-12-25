"""O token só vai a quem acabou de provar quem é (S6 e S7 de `docs/seguranca/2026-12-24-vermelho-azul.md`).

- S6: quem respondia `/health` com algo que não é JSON, ou demorava, virava "não sei" (`None`), e o `sincronizar.pedir`
  seguia e mandava o `X-Ciclo-Token`. Bastava ocupar a porta.
- S7: a prova valia 30 s; o motor caía, outro programa assumia a porta e recebia o token sem provar nada."""
from __future__ import annotations

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

from cicloassist import sincronizar
from cicloassist.servico import nucleo
from tests.test_azul_2026_12_24_portas import CANAIS, RAIZ, _quem_confere

TOKEN = "token-de-teste"


class _Quem(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        s = self.server
        s.tokens.append(self.headers.get("X-Ciclo-Token"))
        desafio = (parse_qs(urlsplit(self.path).query).get("desafio") or [""])[0]
        if desafio:
            s.desafios.append(desafio)
        if desafio and s.modo == "demora":
            s.solta.wait(10)
        if desafio and s.modo == "torto":
            self.wfile.write(b"NADA\r\n\r\n")
            return
        prova = hashlib.sha256(f"{TOKEN}:{desafio}:{s.server_address[1]}".encode()).hexdigest()
        corpo = {"motor": json.dumps({"prova": prova}).encode(), "lista": b"[]"}.get(s.modo, b"oi")
        self.send_response(200)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    do_POST = do_GET


@pytest.fixture
def porta(monkeypatch):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Quem)
    srv.tokens, srv.desafios, srv.modo, srv.solta = [], [], "motor", threading.Event()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(sincronizar, "URL", f"http://127.0.0.1:{srv.server_address[1]}")
    monkeypatch.setattr(sincronizar, "token", lambda reler=False: TOKEN)
    yield srv
    srv.solta.set()
    srv.shutdown()
    srv.server_close()


@pytest.mark.parametrize("modo", ["lixo", "lista", "torto", "demora"])
def test_quem_responde_qualquer_coisa_nao_recebe_o_token(porta, modo, monkeypatch):
    if modo == "demora":
        monkeypatch.setattr(nucleo, "PRAZO_DA_PROVA_S", 0.3, raising=False)
    porta.modo = modo
    with pytest.raises(sincronizar.SincronizarIndisponivel):
        sincronizar.pedir("/syncmap", {"clips": []})
    assert porta.desafios and TOKEN not in porta.tokens


@pytest.mark.parametrize("modo", ["lixo", "lista", "torto"])
def test_resposta_que_nao_e_prova_e_recusa_e_nao_duvida(porta, modo):
    porta.modo = modo
    for quem, confere in _quem_confere():
        assert confere(TOKEN, porta.server_address[1], "/saude") is False, quem


def test_quem_toma_a_porta_logo_depois_da_prova_nao_recebe_o_token(porta):
    sincronizar.pedir("/health")
    assert TOKEN in porta.tokens
    porta.tokens.clear()
    porta.modo = "lixo"                 # o motor caiu e outro programa atende, dentro dos antigos 30 s
    with pytest.raises(sincronizar.SincronizarIndisponivel):
        sincronizar.pedir("/health")
    assert TOKEN not in porta.tokens


def test_cada_conferencia_manda_um_desafio_novo(porta):
    for quem, confere in _quem_confere():
        porta.desafios.clear()
        assert confere(TOKEN, porta.server_address[1], "/saude") is True, quem
        assert confere(TOKEN, porta.server_address[1], "/saude") is True, quem
        assert len(set(porta.desafios)) == 2, quem


def test_o_rust_tambem_nao_guarda_a_prova():
    assert "PROVADAS" not in (RAIZ / "app/src-tauri/src/lib.rs").read_text(encoding="utf-8")
    assert len(CANAIS) == 3
