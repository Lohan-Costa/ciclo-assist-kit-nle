"""`acervo.achar`: o master pedido sai do ÍNDICE da sondagem, sem varrer as `Avid MediaFiles` inteiras (2026-11-29:
~20 s por soltura no Mac, 15 s só na NAS; 0,02 s pelo índice)."""

from pathlib import Path

from cicloassist.midia import acervo

UM = "060a2b340101010501010d431300000064cecb640d0c0000060e2b347f7f2a80"
DOIS = "060a2b340101010501010d431300000064cecb640d0c0000060e2b347f7f2a81"


def _mxf(pasta: Path, nome: str) -> Path:
    p = pasta / "MXF" / "1" / nome
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * 10)
    return p


def _sonda(chave: str, tipo: str) -> dict:
    return {"chave": chave, "nome": "a001", "tipos": {tipo: 1}, "fps": "24000/1001" if tipo == "video" else None,
            "duracao_s": 1.0}


def _montar(tmp_path):
    a, b = tmp_path / "A" / "Avid MediaFiles", tmp_path / "B" / "Avid MediaFiles"
    s = acervo.Sondagem(tmp_path / "cache")
    for pasta in (a, b):
        s.guardar(_mxf(pasta, "a001.mxf"), _sonda(UM, "video"))
        s.guardar(_mxf(pasta, "a001_A01.mxf"), _sonda(UM, "audio"))
    return a, b, s


def test_acha_pelo_indice_sem_varrer(tmp_path, monkeypatch):
    a, b, s = _montar(tmp_path)
    monkeypatch.setattr(acervo, "varrer", lambda *x, **k: (_ for _ in ()).throw(AssertionError("varreu")))
    r = acervo.achar([UM], [a, b], s)
    assert list(r) == [UM]
    # ⭐ o PRIMEIRO volume vence, e as cópias do outro não somam trilhas
    assert all(f.startswith(str(a)) for f in r[UM].arquivos) and len(r[UM].arquivos) == 2
    assert r[UM].tracks == {"video": 1, "audio": 1}


def test_arquivo_que_sumiu_nao_conta(tmp_path, monkeypatch):
    a, b, s = _montar(tmp_path)
    for f in (a / "MXF" / "1").iterdir():
        f.unlink()
    monkeypatch.setattr(acervo, "varrer", lambda *x, **k: [])
    r = acervo.achar([UM], [a, b], s)
    assert all(f.startswith(str(b)) for f in r[UM].arquivos)


def test_o_desconhecido_cai_na_varredura_e_ela_para_ao_achar(tmp_path, monkeypatch):
    a, b, s = _montar(tmp_path)
    varridas = []

    def varrer(pasta, sondagem=None, **k):
        varridas.append(Path(pasta))
        c = acervo.Clipe(DOIS, "novo")
        c.arquivos.append(str(Path(pasta) / "novo.mxf"))
        return [c]

    monkeypatch.setattr(acervo, "varrer", varrer)
    r = acervo.achar([UM, DOIS], [a, b], s)
    assert set(r) == {UM, DOIS}
    assert varridas == [a]                       # achou na 1ª pasta: a 2ª não é varrida
    assert r[UM].arquivos[0].startswith(str(a))  # e o conhecido continua vindo do índice


def test_sombra_e_pasta_oculta_ficam_de_fora(tmp_path):
    a, b, s = _montar(tmp_path)
    s.guardar(_mxf(a, "._a001.mxf"), _sonda(UM, "video"))
    oculta = a / ".sync" / "a001.mxf"
    oculta.parent.mkdir(parents=True)
    oculta.write_bytes(b"x")
    s.guardar(oculta, _sonda(UM, "video"))
    r = acervo.achar([UM], [a, b], s)
    assert len(r[UM].arquivos) == 2 and not any("/." in f for f in r[UM].arquivos)


def test_so_mxf_e_ume_numa_avid_mediafiles(tmp_path):
    """`MXF-<algo>` é mídia tirada do ar pelo editor (banco `msm/pmr-fmid.md`): nem a varredura nem o índice a veem."""
    base = tmp_path / "V" / "Avid MediaFiles"
    for sub in ("MXF/1", "MXF-guardado/1", "UME/2", "Outros"):
        (base / sub).mkdir(parents=True)
        (base / sub / "a.mxf").write_bytes(b"x")
    assert [p.relative_to(base).parts[0] for p in acervo.arquivos_de(base)] == ["MXF", "UME"]
    # a pasta escolhida pelo editor continua inteira
    assert len(acervo.arquivos_de(base / "MXF-guardado")) == 1
    s = acervo.Sondagem(tmp_path / "cache")
    for sub in ("MXF/1", "MXF-guardado/1"):
        s.guardar(base / sub / "a.mxf", _sonda(UM, "video"))
    r = acervo.achar([UM], [base], s)
    assert r[UM].arquivos == [str(base / "MXF/1/a.mxf")]
