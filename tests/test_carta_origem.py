"""A cópia de ORIGEM (decisão do autor, 2026-11-29): o master em dois discos fica com o disco que o NLE usa; as
outras cópias ficam de reserva para quem não tiver o de origem."""

import pytest

from cicloassist.carta import anexar, diario, entrega_premiere
from cicloassist.carta import projeto as P
from cicloassist.midia.acervo import Clipe
from cicloassist.servico import rotas_carta as R


@pytest.fixture(autouse=True)
def _volume_pelo_caminho_do_mac(monkeypatch):
    """Os caminhos do teste são `/Volumes/<rótulo>/…`; no Windows o `onde` só lê letra de unidade e TODOS caíam no
    mesmo volume (2026-11-30, a suíte no Windows). A lógica de escolha é a mesma nas duas plataformas: o volume vem
    do caminho do teste, como o Mac o leria."""
    import re

    from cicloassist.carta import referencias
    real = referencias.onde

    def onde(a):
        m = re.match(r"^/Volumes/([^/]+)/(.*)$", str(a))
        return {"arquivo": str(a), "volume": m.group(1), "relativo": m.group(2)} if m else real(a)
    monkeypatch.setattr(referencias, "onde", onde)


def _clipe(chave, vol):
    c = Clipe(chave, chave[:4])
    c.arquivos = [f"/Volumes/{vol}/Avid MediaFiles/MXF/1/{chave[:4]}.mxf"]
    c.por_tipo = {"video": list(c.arquivos)}
    return c


def test_o_drive_do_mc_decide():
    r = R._origens({"aa": [_clipe("aa", "SSD"), _clipe("aa", "HD")]}, {"aa": "HD"})
    assert r[0].arquivos[0].startswith("/Volumes/HD/") and r[0].origem_por == "o Drive do Media Composer"
    assert [o.arquivos[0].split("/")[2] for o in r[0].outras] == ["SSD"]


def test_o_drive_dos_outros_do_envio_vale_para_quem_nao_tem():
    r = R._origens({"aa": [_clipe("aa", "SSD"), _clipe("aa", "HD")], "bb": [_clipe("bb", "SSD"), _clipe("bb", "HD")]},
                   {"aa": "HD"})
    assert {c.chave: c.arquivos[0].split("/")[2] for c in r} == {"aa": "HD", "bb": "HD"}


def test_a_vizinhanca_sem_o_mc():
    # 3 masters só no HD e 1 em dois discos: a timeline mora no HD
    copias = {k: [_clipe(k, "HD")] for k in ("b1", "b2", "b3")}
    copias["aa"] = [_clipe("aa", "SSD"), _clipe("aa", "HD")]
    r = {c.chave: c for c in R._origens(copias, {})}
    assert r["aa"].arquivos[0].split("/")[2] == "HD" and r["aa"].origem_por.startswith("a vizinhança")
    assert r["b1"].origem_por == "a única cópia" and r["b1"].outras == []


def test_a_origem_vem_primeiro_para_quem_tem_o_disco(tmp_path, monkeypatch):
    proj = P.novo(tmp_path, "t", "24")
    ssd, hd = tmp_path / "SSD.mxf", tmp_path / "HD.mxf"
    for a in (hd, ssd):
        a.write_bytes(b"x")
    conta = anexar.Conta()
    anexar._vincular(proj, "m1", "avid", hd, "outra cópia (o mesmo UMID noutro disco)", conta, impressao=False)
    anexar._vincular(proj, "m1", "avid", ssd, "entrou por aqui", conta, origem="o Drive do Media Composer")
    fs = diario.formas(proj)["m1"]
    assert [bool(f.get("origem")) for f in fs] == [False, True] and "impressao" not in fs[0]
    assert entrega_premiere._forma_aqui(proj, "m1", ("avid",))[1] == [str(ssd)]
    ssd.unlink()                                    # quem não tem o disco de origem: a reserva
    assert entrega_premiere._forma_aqui(proj, "m1", ("avid",))[1] == [str(hd)]


def test_a_mesma_copia_vira_origem_quando_o_nle_a_usa(tmp_path):
    proj = P.novo(tmp_path, "t", "24")
    a = tmp_path / "A.mxf"
    a.write_bytes(b"x")
    conta = anexar.Conta()
    anexar._vincular(proj, "m1", "avid", a, "outra cópia (o mesmo UMID noutro disco)", conta, impressao=False)
    anexar._vincular(proj, "m1", "avid", a, "entrou por aqui", conta, origem="o Drive do Media Composer")
    anexar._vincular(proj, "m1", "avid", a, "entrou por aqui", conta, origem="o Drive do Media Composer")
    assert [bool(f.get("origem")) for f in diario.formas(proj)["m1"]] == [False, True]


def test_empate_na_vizinhanca_fica_com_a_ordem_dos_volumes():
    """O master sozinho no envio, em dois discos: a vizinhança empata e não decide (medido 2026-11-29: o desempate
    saía da ordem de um `set`, e o a001 foi para o V-001)."""
    for _ in range(20):
        r = R._origens({"aa": [_clipe("aa", "SSD"), _clipe("aa", "V-001")]}, {})
        assert r[0].arquivos[0].split("/")[2] == "SSD" and r[0].origem_por.startswith("a primeira cópia")
