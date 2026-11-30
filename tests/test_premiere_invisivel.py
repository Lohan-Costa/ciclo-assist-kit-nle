"""O vigia do Premiere invisível (`nle/premiere/headless.py`): a fração da espera do `importSequences` e o fechar só
o processo da NOSSA chamada (decisão do autor, 2026-11-29). Sem Premiere: `pids`/`abertos`/`fechar` de mentira."""

import gzip
import time

import pytest

from cicloassist.nle.premiere import headless as hl


def _prproj(tmp_path, caminhos):
    xml = "<Project>" + "".join(f"<ActualMediaFilePath>{c}</ActualMediaFilePath>" for c in caminhos) + "</Project>"
    p = tmp_path / "x.prproj"
    p.write_bytes(gzip.compress(xml.encode("utf-8")))
    return str(p)


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(hl, "SUPORTADO", True)
    monkeypatch.setattr(hl, "PASSO_S", 0.01)
    estado = {"pids": {10, 11}, "abertos": {}, "fechados": []}
    monkeypatch.setattr(hl, "pids", lambda: set(estado["pids"]))
    monkeypatch.setattr(hl, "abertos", lambda pid: {hl._norm(x) for x in estado["abertos"].get(pid, set())})
    monkeypatch.setattr(hl, "fechar", lambda pid: estado["fechados"].append(pid) or True)
    return estado


def test_le_as_midias_do_prproj_normalizadas(tmp_path):
    p = _prproj(tmp_path, ["/Volumes/A/Ce\u0301na.mxf", "/Volumes/A/b&amp;c.wav", "/Volumes/A/Ce\u0301na.mxf"])
    assert hl.midias_do_prproj(p) == {hl._norm("/Volumes/A/Céna.mxf"), hl._norm("/Volumes/A/b&c.wav")}


def test_a_fracao_conta_so_as_midias_do_prproj_no_processo_novo(tmp_path, mac):
    p = _prproj(tmp_path, ["/V/a.mxf", "/V/b.mxf", "/V/c.mxf"])
    relatos = []
    with hl.Vigia(p, lambda f, feito, de: relatos.append((f, feito, de)), fechar_no_fim=True) as v:
        mac["abertos"][10] = {"/V/a.mxf", "/V/b.mxf", "/V/c.mxf"}     # um que já existia: não é o nosso
        mac["pids"].add(42)
        mac["abertos"][42] = {"/V/a.mxf", "/V/a_A01.mxf", "/lib/x.dylib"}
        time.sleep(0.1)
        mac["abertos"][42] |= {"/V/b.mxf", "/V/C.MXF"}                 # o nome no disco com outra caixa conta
        time.sleep(0.1)
    assert relatos[0] == ("abrindo", None, None)
    assert ("conferindo", 1, 3) in relatos and relatos[-1] == ("conferindo", 3, 3)
    assert v.pid == 42 and v.relato["conferidas"] == 3 and v.relato["midias"] == 3
    assert mac["fechados"] == [42]                                     # só o nosso; o 10 e o 11 ficam


def test_nao_fecha_quando_a_chamada_deu_erro(tmp_path, mac):
    p = _prproj(tmp_path, ["/V/a.mxf"])
    with pytest.raises(RuntimeError):
        with hl.Vigia(p, fechar_no_fim=True):
            mac["pids"].add(42)
            time.sleep(0.05)
            raise RuntimeError("o Premiere não respondeu")
    assert mac["fechados"] == []


def test_sem_processo_novo_nao_fecha_nada(tmp_path, mac):
    with hl.Vigia(_prproj(tmp_path, ["/V/a.mxf"])) as v:
        time.sleep(0.05)
    assert v.pid is None and mac["fechados"] == []


def test_fora_do_mac_nao_faz_nada(tmp_path, monkeypatch):
    monkeypatch.setattr(hl, "SUPORTADO", False)
    relatos = []
    with hl.Vigia(_prproj(tmp_path, ["/V/a.mxf"]), lambda *a: relatos.append(a)) as v:
        pass
    assert relatos == [] and v.pid is None and v.relato["suportado"] is False


def test_o_relato_quebrado_nao_derruba_a_importacao(tmp_path, mac):
    def ruim(*_):
        raise ValueError("barra")
    with hl.Vigia(_prproj(tmp_path, ["/V/a.mxf"]), ruim, fechar_no_fim=True):
        mac["pids"].add(42)
        mac["abertos"][42] = {"/V/a.mxf"}
        time.sleep(0.05)
    assert mac["fechados"] == [42]


def test_por_padrao_nao_fecha(tmp_path, mac):
    """Fechar o nosso faz o Dynamic Link abrir outro que RELÊ o projeto (medido, 2026-11-29): o padrão é não fechar."""
    with hl.Vigia(_prproj(tmp_path, ["/V/a.mxf"])) as v:
        mac["pids"].add(42)
        time.sleep(0.05)
    assert v.pid == 42 and mac["fechados"] == [] and "fechado" not in v.relato
