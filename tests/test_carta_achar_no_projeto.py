"""O master sem arquivo nesta máquina que o editor JÁ importou no Premiere (autor, 2026-11-30): achado entre os arquivos
do projeto pelo nome + quadros + TC, vira a forma `trabalho` — nunca um homônimo de outra duração, nunca no empate."""

import pytest

from cicloassist.carta import anexar, bins, diario, referencias
from cicloassist.carta import projeto as P

IDENT = {"nome_da_fonte": "a001_03170214_C001", "tipo": "video", "tc": "02:14:47:09", "quadros": 11620}


@pytest.fixture()
def caso(tmp_path, monkeypatch):
    (tmp_path / "carta").mkdir()
    proj = P.novo(tmp_path / "carta", "t", "24000/1001")
    bins.nova(proj, "", "Cenas")
    _, ref = referencias.criar(proj, "Cenas.cartabin", "a001_03170214_C001", IDENT, {"nle": "avid", "forma": "avid"})
    pasta = tmp_path / "editor"
    pasta.mkdir()
    medidas = {}
    monkeypatch.setattr(anexar, "_quadros_e_tc", lambda a: medidas.get(str(a), (None, "")))
    return proj, ref, pasta, medidas


def test_o_mesmo_nome_quadros_e_tc_vira_a_forma(caso):
    proj, ref, pasta, medidas = caso
    mp4 = pasta / "A001_03170214_C001.mp4"
    mp4.write_bytes(b"x")
    medidas[str(mp4)] = (11620, "02:14:47:09")
    achou = anexar.achar_no_projeto_do_nle(proj, [ref["id"]], [str(mp4), str(pasta / "outro.mov")])
    assert achou == {ref["id"]: str(mp4)}
    f = diario.formas(proj)[ref["id"]]
    assert [x["forma"] for x in f] == ["trabalho"] and f[0]["arquivo"].endswith("A001_03170214_C001.mp4")


def test_homonimo_de_outra_duracao_nao_entra(caso):
    proj, ref, pasta, medidas = caso
    mp4 = pasta / "a001_03170214_C001.mov"
    mp4.write_bytes(b"x")
    medidas[str(mp4)] = (500, "02:14:47:09")
    assert anexar.achar_no_projeto_do_nle(proj, [ref["id"]], [str(mp4)]) == {}
    assert ref["id"] not in diario.formas(proj)


def test_tc_diferente_nao_entra(caso):
    proj, ref, pasta, medidas = caso
    mp4 = pasta / "a001_03170214_C001.mov"
    mp4.write_bytes(b"x")
    medidas[str(mp4)] = (11620, "01:00:00:00")
    assert anexar.achar_no_projeto_do_nle(proj, [ref["id"]], [str(mp4)]) == {}


def test_empate_fica_offline(caso):
    proj, ref, pasta, medidas = caso
    a, b = pasta / "x" / "a001_03170214_C001.mp4", pasta / "y" / "a001_03170214_C001.mp4"
    for f in (a, b):
        f.parent.mkdir()
        f.write_bytes(b"x")
        medidas[str(f)] = (11620, "02:14:47:09")
    assert anexar.achar_no_projeto_do_nle(proj, [ref["id"]], [str(a), str(b)]) == {}


def test_arquivo_que_nao_existe_aqui_nao_conta(caso):
    proj, ref, pasta, medidas = caso
    medidas["/longe/a001_03170214_C001.mp4"] = (11620, "02:14:47:09")
    assert anexar.achar_no_projeto_do_nle(proj, [ref["id"]], ["/longe/a001_03170214_C001.mp4"]) == {}
