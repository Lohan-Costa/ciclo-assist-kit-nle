"""Os achados da revisão de 2026-12-24 no servidor do Sincronizar: S5 (o motivo do sync) e S11 (a fila que não vencia).

Cada um foi provado falhando no código de `af60607f`."""
import json
import types

import servidor as S
import trabalhos as tb

FALHOU = {"name": "D01", "groups": [{"name": "D01", "error": "não consegui ler S01.wav"}]}


class _Relogio:
    def __init__(self, monkeypatch):
        self.t = 1000.0
        monkeypatch.setattr(tb, "time", types.SimpleNamespace(monotonic=lambda: self.t, time=lambda: self.t))


def test_s5_o_sync_que_falhou_diz_o_motivo_e_nao_vai_montar_no_mc(monkeypatch):
    chamadas = []

    def chamar(comando, params=None, *a, **k):
        chamadas.append(comando)
        return {"avid_selection": {"name": "x", "sources": [
                    {"label": "A", "kind": "video", "files": ["/a.mov"]},
                    {"label": "S", "kind": "sound", "files": ["/s.wav"]}]},
                "sync": FALHOU}.get(comando, {})
    monkeypatch.setattr(S, "media_composer_no_ar", lambda: True)
    monkeypatch.setattr(S.motor, "chamar", chamar)
    erros = []

    def na_hora(jid, trabalho):
        try:
            trabalho()
        except RuntimeError as e:
            erros.append(str(e))
    monkeypatch.setattr(tb, "rodar_no_fundo", na_hora)
    assert S.api_avid_sincronizar({"bins": ["/p/A.avb"]}).status == 200
    assert "sync" in chamadas and "export_avid" not in chamadas
    assert erros == ["não consegui ler S01.wav"]


def test_s5_o_sync_que_falhou_nao_entra_na_fila_do_premiere(monkeypatch):
    monkeypatch.setattr(tb, "ouvindo", lambda alvo: True)
    jid = tb.reservar("x")
    tb.terminou_bem(jid, FALHOU)
    r = S.api_enfileirar_montagem({"job_id": jid, "nle": "premiere"})
    assert r.status == 422 and "S01.wav" in json.loads(r.corpo)["error"]
    assert tb.pegar_job("premiere") is None


def test_s5_uma_diaria_boa_entre_as_ruins_segue(monkeypatch):
    assert S.motivo_do_sync({"groups": [{"error": "x"}, {"fps": 24}]}) == ""
    assert S.motivo_do_sync({"groups": []}) == "" and S.motivo_do_sync({"fps": 24}) == ""


def test_a_diaria_que_falhou_entre_as_boas_e_dita_pela_rota(monkeypatch):
    monkeypatch.setattr(tb, "ouvindo", lambda alvo: True)
    jid = tb.reservar("x")
    tb.terminou_bem(jid, {"groups": [{"name": "D01", "fps": 24}, {"name": "D02", "error": "S01.wav não abre"}]})
    r = S.api_enfileirar_montagem({"job_id": jid, "nle": "premiere"})
    assert r.status == 200
    assert json.loads(r.corpo)["diarias_que_faltaram"] == [{"nome": "D02", "motivo": "S01.wav não abre"}]
    assert tb.pegar_job("premiere") is not None


def test_s11_o_pedido_que_ninguem_buscou_vence_e_isso_e_dito(monkeypatch):
    r = _Relogio(monkeypatch)
    tb.registrar_montagem("m1", "premiere", "D01")
    tb.enfileirar_nle([{"id": "m1", "name": "D01"}], "premiere")
    r.t += 6 * 3600                                      # o Premiere foi aberto à tarde
    assert tb.pegar_job("premiere") is None, "montaria sozinho o que o editor já tinha largado"
    m = tb.montagem("m1")
    assert m["estado"] == "erro" and "30 minutos" in m["resumo"]


def test_s11_dentro_do_prazo_o_pedido_e_entregue_sem_campo_nosso(monkeypatch):
    r = _Relogio(monkeypatch)
    tb.enfileirar_nle([{"id": "m1"}], "premiere")
    r.t += 25 * 60                                       # esperando a montagem anterior acabar
    assert tb.pegar_job("premiere") == {"id": "m1", "nle": "premiere"}


def test_o_projeto_do_pedido_chega_a_montagem_no_media_composer():
    assert S.montar_avid_params({"result": {}, "projeto": "DIARIA"})["projeto"] == "DIARIA"
    assert "projeto" not in S.montar_avid_params({"result": {}})
