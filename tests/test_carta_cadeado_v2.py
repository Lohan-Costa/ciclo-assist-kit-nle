"""O cadeado da Carta v2 (proposta `docs/plano/2026-11-29-cadeado-que-fica/`, aprovada pelo autor em 29/11).

A SOBRA desta máquina (o app fechado à força deixava a bin "aberta por" o próprio editor) é retomada na hora; o processo
vivo mantém a leitura; outra máquina segue com o prazo; o PEDIDO passa a bin sem disputa; gravar numa bin só vista a
deixa aberta; o serviço sai soltando os cadeados.
"""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from cicloassist.carta import bins, cadeado, projeto, referencias


@pytest.fixture
def proj(tmp_path):
    raiz = tmp_path / "O FILME"
    raiz.mkdir()
    p = projeto.novo(raiz, "O Filme", "24000/1001")
    yield p
    for k in list(bins._MEUS):
        bins._MEUS.pop(k, None)
    bins._PEDIDOS.clear()


def _pid_morto() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def _deixar(caminho, pid, maq=None):
    """Um cadeado como o app ANTERIOR desta máquina o deixaria (outro token, outro processo)."""
    d = {"carta_aberta": "cadeado/2", "bin": "b", "quem": "lohan", "maquina": maq or projeto.maquina(),
         "desde": "2026-11-28T20:32:00-03:00", "n": 7, "token": "velho"}
    if pid is not None:
        d["pid"] = pid
    cadeado.do_arquivo(caminho).write_text(json.dumps(d), encoding="utf-8")


def test_a_sobra_desta_maquina_e_retomada_na_hora_e_o_diario_conta(proj):
    caminho, _ = bins.nova(proj, "", "Montagem")
    _deixar(caminho, _pid_morto())
    assert bins.estado(caminho)["estado"] == "livre"                 # nas colunas, a sobra aparece livre
    e = bins.abrir_para_editar(proj, caminho)
    assert e["estado"] == "meu" and e["retomada"]["desde"].startswith("2026-11-28T20:32")
    assert cadeado.ler(caminho)["token"] != "velho"
    fatos = [json.loads(l) for f in proj.registro.rglob("*") if f.is_file() for l in f.read_text().splitlines()]
    assert any(f.get("fato") == "cadeado" and f.get("acao") == "retomou" for f in fatos)


def test_o_cadeado_antigo_sem_processo_desta_maquina_e_sobra(proj):
    caminho, _ = bins.nova(proj, "", "Montagem")
    _deixar(caminho, None)
    assert bins.abrir_para_editar(proj, caminho)["estado"] == "meu"


def test_processo_vivo_desta_maquina_nao_e_tomado(proj):
    """O motor do Conformar gravando na Carta: outro processo, vivo. Nada se toma de quem está gravando."""
    caminho, _ = bins.nova(proj, "", "Montagem")
    vivo = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        _deixar(caminho, vivo.pid)
        assert bins.abrir_para_editar(proj, caminho)["estado"] == "de_outro"
        assert cadeado.ler(caminho)["token"] == "velho"
    finally:
        vivo.kill()
        vivo.wait()


def test_outra_maquina_continua_com_o_prazo(proj):
    caminho, _ = bins.nova(proj, "", "Montagem")
    _deixar(caminho, _pid_morto(), maq="ANA-IMAC")
    assert bins.abrir_para_editar(proj, caminho)["estado"] == "de_outro"


def test_processo_vivo_responde_pelo_sistema():
    assert cadeado.processo_vivo(__import__("os").getpid())
    assert not cadeado.processo_vivo(_pid_morto())


def test_o_pedido_liberado_passa_a_bin_sem_disputa(proj, monkeypatch):
    caminho, _ = bins.nova(proj, "", "Montagem")
    dono = cadeado.pegar(caminho, "b", "usuario", "MAC-MINI")                  # o dono noutra máquina
    assert bins.estado(caminho)["estado"] == "de_outro"
    bins.pedir(proj, caminho)                                                       # eu peço
    p = cadeado.ler_pedido(caminho)
    assert p and p["resposta"] is None and p["quem"]
    assert cadeado.responder(dono, liberar=True)                                    # o dono libera
    assert not dono.conferir()
    r = bins.respostas_dos_meus_pedidos()
    assert r and r[0]["resposta"] == "liberou"
    assert bins.estado(caminho)["estado"] == "meu" and cadeado.ler_pedido(caminho) is None
    assert [a["nome"] for a in bins.abertas()] == ["Montagem"]


def test_o_pedido_mantido_fica_com_o_dono(proj):
    caminho, _ = bins.nova(proj, "", "Montagem")
    dono = cadeado.pegar(caminho, "b", "usuario", "MAC-MINI")
    bins.pedir(proj, caminho)
    assert cadeado.responder(dono, liberar=False)
    r = bins.respostas_dos_meus_pedidos()
    assert r[0]["resposta"] == "manteve" and dono.conferir()
    assert bins.estado(caminho)["estado"] == "de_outro" and cadeado.ler_pedido(caminho) is None


def test_o_dono_ve_o_pedido_e_responde_pela_bin(proj):
    caminho, _ = bins.nova(proj, "", "Montagem")
    bins.abrir_para_editar(proj, caminho)                                           # eu sou o dono
    reserva = cadeado.pedir(caminho, "b", "ana", "ANA-IMAC")                       # ana pede, de outra máquina
    ped = bins.pedidos_para_mim()
    assert ped and ped[0]["quem"] == "ana" and ped[0]["nome"] == "Montagem"
    bins.responder(proj, caminho, liberar=True)
    assert bins.estado(caminho)["estado"] == "de_outro" and cadeado.ler(caminho)["token"] == reserva.token
    assert bins.abertas() == []


def test_gravar_numa_bin_so_vista_a_deixa_aberta_no_servico(proj, monkeypatch):
    caminho, _ = bins.nova(proj, "", "Montagem")
    monkeypatch.setattr(bins, "MANTER_AO_GRAVAR", True)
    referencias.criar(proj, "Montagem.cartabin", "A001", {"tipo": "video"}, {"nle": "avid"})
    assert bins.estado(caminho)["estado"] == "meu"


def test_fora_do_servico_gravar_pega_e_solta(proj):
    caminho, _ = bins.nova(proj, "", "Montagem")
    referencias.criar(proj, "Montagem.cartabin", "A001", {"tipo": "video"}, {"nle": "avid"})
    assert bins.estado(caminho)["estado"] == "livre"


def test_o_servico_sai_soltando_os_cadeados(monkeypatch):
    import threading
    from cicloassist.servico import aplicativo, rotas  # noqa: F401
    from cicloassist.servico.http import ROTAS, Pedido
    ev = threading.Event()
    monkeypatch.setattr(aplicativo, "PARAR", ev)
    fn, exige = ROTAS[("POST", "/servico/sair")]
    assert exige, "quem age passa pelo porteiro"
    r = fn(Pedido("POST", "/servico/sair", {"sec-fetch-site": "same-origin"}, b"{}"))
    assert json.loads(r.corpo)["ok"] and ev.wait(2)
