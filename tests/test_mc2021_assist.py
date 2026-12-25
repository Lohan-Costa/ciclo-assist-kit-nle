"""O MC 2021 com a cara do `MediaComposer` (`avid/mc2021.py`) — sem Media Composer.

Medido de ponta a ponta no 21.12.10 em 2026-12-01: a receita "Preparar a diária no Media Composer" (Resolve → OP-Atom →
MC → câmera → som → sincronizar → subclipes → salvar) rodou 8 de 8 no 2021 com estas peças.
"""
from __future__ import annotations

import pytest

from cicloassist.avid import aro, mc2021
from cicloassist.avid import salvar as _salvar
from cicloassist.avid.mcapi import McApiNaoImplementado, MediaComposer

URN = "urn:smpte:umid:060a2b34.01010105.01010f10.13000000.07b30e5e.13758306.b21a04bf.1b65d319"


def test_para_api_agrupa_os_mesmos_digitos():
    assert mc2021.para_api(URN) == "060a2b340101010501010f1013-000000-07b30e5e13758306-b21a04bf1b65-d319"


def test_o_mediacomposer_vira_o_do_2021_so_quando_e_o_2021(monkeypatch):
    monkeypatch.setattr(mc2021, "e_o_2021", lambda: True)
    assert type(MediaComposer()) is mc2021.MediaComposer2021
    monkeypatch.setattr(mc2021, "e_o_2021", lambda: False)
    assert type(MediaComposer()) is MediaComposer


def _projeto(monkeypatch, tmp_path, attrs):
    avp = tmp_path / "LAB.avp"
    avp.write_bytes(b"x")
    monkeypatch.setattr(aro, "garantir", lambda: True)
    monkeypatch.setattr(aro, "caminho_do_projeto", lambda: avp)
    monkeypatch.setattr(mc2021, "atributos_do_projeto", lambda p: attrs)
    return mc2021.MediaComposer2021()


def test_projeto_pela_tabela_do_tipo(monkeypatch, tmp_path):
    """`PRJ_PROJ_TYPE` = 16 num projeto 1080p/25 criado no 21.12.10 — a tabela do `SEQUERNCE_FORMAT_TYPE`."""
    p = _projeto(monkeypatch, tmp_path, {"PRJ_PROJ_TYPE": 16, "PRJ_HDRASTER_WIDTH": 1920}).projeto()
    assert p["fps"] == {"num": 25, "den": 1} and p["caminho"] == str(tmp_path) and p["altura"] == 1080


def test_tipo_de_projeto_nao_medido_recusa(monkeypatch, tmp_path):
    with pytest.raises(McApiNaoImplementado):
        _projeto(monkeypatch, tmp_path, {"PRJ_PROJ_TYPE": 99}).projeto()


def test_rpc_fora_da_lista_levanta_com_o_nome(monkeypatch, tmp_path):
    m = _projeto(monkeypatch, tmp_path, {"PRJ_PROJ_TYPE": 16})
    with pytest.raises(McApiNaoImplementado, match="SetMobInfo"):
        m._chamar("SetMobInfo", mob_id="x")


def test_salvar_tudo_no_2021_cinza_nao_e_falha(monkeypatch, tmp_path):
    """Depois do sync o "Save All Bins" vem CINZA (`enabled = 0`): nada modificado — o passo 8 caiu assim."""
    avp = tmp_path / "LAB.avp"
    avp.write_bytes(b"x")
    monkeypatch.setattr(_salvar, "arquivo_do_projeto", lambda c: avp)
    monkeypatch.setattr(aro, "garantir", lambda: True)
    monkeypatch.setattr(aro, "item_de_menu", lambda *a: False)
    r = _salvar._salvar_pelo_aro(str(tmp_path))
    assert r["salvou"] is False and "cinza" in r["nota"]
    monkeypatch.setattr(aro, "item_de_menu", lambda *a: None)
    with pytest.raises(_salvar.SalvarFalhou):
        _salvar._salvar_pelo_aro(str(tmp_path))


def _avp_sintetico(pasta, tipo=16):
    """Um `.avp` de mentira: uma bin do pyavb com um `Attributes` de projeto e o tipo `ATpj` no lugar do `ATob`."""
    import avb
    f = avb.open()
    a = f.create.Attributes()
    a["PRJ_PROJ_TYPE"] = tipo
    a["PRJ_HDRASTER_WIDTH"] = 1920
    f.content.attributes = a
    f.write(str(pasta / "x.avb"))
    f.close()
    avp = pasta / "LAB.avp"
    avp.write_bytes((pasta / "x.avb").read_bytes().replace(b"boTA", b"jpTA", 1))
    return avp


def test_ler_o_avp_nao_mexe_no_pyavb_global_e_aguenta_leituras_juntas(tmp_path):
    """⛔ Medido em 2026-12-01: a leitura trocava o `read_object` GLOBAL do pyavb, e duas juntas (a vigia dos avisos + a
    operação, no começo de todo Importar) davam "Não importei PRODA_CORTE.00.2: b'Bins'". Agora uma subclasse e uma trava."""
    import threading

    import avb.file as _af

    avp = _avp_sintetico(tmp_path)
    original = _af.AVBFile.read_object
    tipos, erros = [], []

    def ler():
        try:
            tipos.append(mc2021.atributos_do_projeto(avp).get("PRJ_PROJ_TYPE"))
            assert _af.AVBFile.read_object is original
        except Exception as e:  # noqa: BLE001
            erros.append(repr(e))

    mc2021._ATRIBUTOS.clear()
    ts = [threading.Thread(target=ler) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert erros == [] and tipos == [16] * 6
    assert _af.AVBFile.read_object is original


def test_o_avp_regravado_e_lido_de_novo(tmp_path):
    """O cache é pelo (caminho, data, tamanho): o MC regrava o `.avp` (e muda a ordem dos objetos) — vale o novo."""
    import os
    avp = _avp_sintetico(tmp_path, 16)
    mc2021._ATRIBUTOS.clear()
    assert mc2021.atributos_do_projeto(avp)["PRJ_PROJ_TYPE"] == 16
    novo = _avp_sintetico(tmp_path / ".." / tmp_path.name, 9)
    os.utime(novo, ns=(os.stat(novo).st_atime_ns, os.stat(novo).st_mtime_ns + 10_000_000))
    assert mc2021.atributos_do_projeto(novo)["PRJ_PROJ_TYPE"] == 9
