"""C3 — a TIMELINE do Premiere entra na Carta (decisões do autor, 2026-12-10: o merged vira o `sincronizado`, guarda tudo o
que o leitor do Conformar lê, o merged que falta entra oculto). Plano `docs/plano/2026-12-10-c3-timeline-do-premiere/`.

O caso real ("cena 04", Premiere 26.0) está no kit `MIDIAS DE TESTES/3 CONJUNTOS DOS APPS/_CICLO ASSIST/carta_aberta/
c3-timeline-do-premiere/`; a mídia dele é a OP-Atom da `Avid MediaFiles` do SSD. Sem o kit ou sem a mídia, o teste PULA
(dito no motivo)."""

import gzip
import os
from pathlib import Path

import pytest

from cicloassist.carta import entrega_premiere as EP
from cicloassist.carta import itens as I

KIT = "c3-timeline-do-premiere/cena 04 - teste import carta.prproj"
MIDIA = Path("/Volumes/SSD/Avid MediaFiles/MXF/0200230405/a001_03170256_C002.mxf")


def _kit() -> Path | None:
    for d in Path(__file__).resolve().parents:
        f = d / "MIDIAS DE TESTES" / "3 CONJUNTOS DOS APPS" / "_CICLO ASSIST" / "carta_aberta" / KIT
        if f.is_file():
            return f
    return None


# ── as regras, sem mídia ──────────────────────────────────────────────────────────────────────────────────────────────

def test_o_motion_neutro_sai_e_o_que_muda_fica():
    assert I._motion_neutro({"name": "Motion", "params": {"scale_x": 1.0, "scale_y": 1.0, "pos_x": 0.0, "pos_y": -0.0,
                                                           "rot_z": -0.0}})
    assert not I._motion_neutro({"name": "Motion", "params": {"scale_x": 1.2, "scale_y": 1.2}})
    assert not I._motion_neutro({"name": "Motion", "params": {"scale_x": 1.0, "crop": 0.1}})   # campo que não conheço
    assert not I._motion_neutro({"name": "Lumetri", "params": {}})


def test_o_tc_do_leitor_vira_quadro():
    assert I._q_do_tc("00:08:04:04", 24) == (8 * 60 + 4) * 24 + 4
    assert I._q_do_tc("01:00:00;00", 30) == 108000


def test_opatom_e_o_mxf_da_avid_mediafiles_e_nao_o_da_camera():
    assert EP.e_opatom("trabalho", ["/Volumes/X/Avid MediaFiles/MXF/1/a.mxf"])
    assert EP.e_opatom("trabalho", ["D:\\Avid MediaFiles\\MXF\\1\\a.mxf"])
    assert not EP.e_opatom("trabalho", ["/Volumes/CARD/XDROOT/Clip/C0001.MXF"])     # OP1a de câmera: som embutido
    assert EP.e_opatom("avid", ["/qualquer/a.mxf"])


def test_o_pacote_opatom_acha_os_canais_irmaos(tmp_path, monkeypatch):
    pasta = tmp_path / "Avid MediaFiles" / "MXF" / "1"
    pasta.mkdir(parents=True)
    for n in ("CAM_C001.mxf", "CAM_C001_A01.mxf", "CAM_C001_A02.mxf", "OUTRO_A01.mxf"):
        (pasta / n).write_bytes(b"")
    monkeypatch.setattr(EP, "_rotulo_da_trilha", lambda a: None)
    monkeypatch.setattr(EP, "_rotulo_pela_sonda", lambda a: None)
    m = EP.mapa_da_forma(("trabalho", [str(pasta / "CAM_C001.mxf")]))
    assert m == {"V1": str(pasta / "CAM_C001.mxf"), "A1": str(pasta / "CAM_C001_A01.mxf"),
                 "A2": str(pasta / "CAM_C001_A02.mxf")}
    # sem irmão: o arquivo inteiro, como antes
    (pasta / "SO_V.mxf").write_bytes(b"")
    assert EP.mapa_da_forma(("trabalho", [str(pasta / "SO_V.mxf")]))["*"] == str(pasta / "SO_V.mxf")
    # fora da OP-Atom: nada muda
    mov = tmp_path / "a.mov"
    mov.write_bytes(b"")
    assert EP.mapa_da_forma(("trabalho", [str(mov)])) == {"V1": str(mov), "*": str(mov)}


# ── o caso real ───────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def cena04(tmp_path_factory):
    k = _kit()
    if k is None:
        pytest.skip("sem o kit da C3 (MIDIAS DE TESTES/…/carta_aberta/c3-timeline-do-premiere)")
    if not MIDIA.is_file():
        pytest.skip(f"sem a mídia OP-Atom da cena 04 nesta máquina ({MIDIA.parent})")
    # ⚠️ O projeto do kit aponta um take para o V-001, que nem sempre está ligado (2026-12-24: falhava sem ele). Os mesmos
    #   MXF estão no SSD: o teste usa uma CÓPIA com o volume trocado, para o resultado não depender do HD montado.
    xml = gzip.decompress(k.read_bytes()).replace(b"/Volumes/V-001/Avid MediaFiles/",
                                                 b"/Volumes/SSD/Avid MediaFiles/")
    copia = tmp_path_factory.mktemp("cena04") / k.name
    copia.write_bytes(gzip.compress(xml))
    return copia


def test_o_leitor_marca_o_merged_de_cada_peca(cena04):
    _p, le, _int = I._leitor_do_prproj(cena04)
    r = le.ler("cena 04")
    com = [s for s in r["segmentos"] if (s.get("merged") or {}).get("nome")]
    sem = [s for s in r["segmentos"] if not s.get("is_gap") and not s.get("merged")]
    assert len(com) == 24                                      # 4 planos merged × (imagem + 5 canais)
    assert {s["merged"]["nome"] for s in com} == {"04-01-01", "04-01-02", "04-02-01", "04-02-02"}
    assert len(sem) == 3                                       # o plano solto C001: imagem + 2 canais


def test_a_cena_04_entra_na_carta_como_a_timeline_do_mc(cena04, tmp_path):
    from cicloassist.carta import anexar, bins, projeto as P
    proj = P.novo(tmp_path, "c3", "24000/1001")
    pasta = str(bins.padrao(proj))
    anexar.mandar_arquivos(proj, pasta, I.arquivos_dos_itens(cena04, {"cena 04"}), "trabalho", "premiere",
                           visivel=False)
    c = I.do_premiere(proj, pasta, cena04, {"cena 04"})
    assert c.novos == ["cena 04"] and not c.recusados and not c.sem_referencia
    todos = {d["id"]: d for _, d in I.todos(proj)}
    tl = next(d for d in todos.values() if d.get("timeline"))
    assert tl["fps"] == "24000/1001" and tl["tc_inicio_q"] == 86400
    trilhas = {f"{t['tipo']}{t['k']}": t for t in tl["trilhas"]}
    assert sorted(trilhas) == ["A1", "A2", "A3", "A4", "A5", "V1"]
    clipes = [c for t in tl["trilhas"] for c in t["clipes"]]
    assert len(clipes) == 27
    assert not any(c.get("efeitos") for c in clipes)            # o Motion neutro saiu
    assert not any(c.get("enquadramento") for c in clipes)      # o "pillarbox" do leitor também
    # o canal de cada MXF vem do nome (A1 = 1 … A5 = 5), nunca o 1 de todos
    for k in range(3, 6):
        assert {c["canal"] for c in trilhas[f"A{k}"]["clipes"]} == {k}
    # os 4 merged viram o `sincronizado` (o que faltava entrou OCULTO, com a duração), com a entrada no tempo dele
    via = [c for c in clipes if c.get("item")]
    assert len(via) == 24
    sinc = {todos[c["item"]]["nome"] for c in via}
    assert sinc == {"04-01-01", "04-01-02", "04-02-01", "04-02-02"}
    for c in via:
        it = todos[c["item"]]
        assert it["tipo"] == "sincronizado" and it.get("duracao_q")
        lado = it["som"] if c.get("canal") and c in trilhas["A1"]["clipes"] + trilhas["A2"]["clipes"] \
            + trilhas["A3"]["clipes"] + trilhas["A4"]["clipes"] + trilhas["A5"]["clipes"] else it["imagem"]
        assert c["entrada_no_item_q"] == c["entrada_q"] - int(lado["inicio_q"])
    # mandar de novo, igual: nada novo
    c2 = I.do_premiere(proj, pasta, cena04, {"cena 04"})
    assert not c2.novos and not c2.a_decidir


def test_timeline_sem_nome_pedido_nao_entra(cena04, tmp_path):
    """'Mandar tudo' (sem nomes) não arrasta cada sequência do projeto do editor."""
    from cicloassist.carta import bins, projeto as P
    proj = P.novo(tmp_path, "c3", "24000/1001")
    c = I.do_premiere(proj, str(bins.padrao(proj)), cena04, None)
    assert "cena 04" not in c.novos


# ── a regra do autor (2026-12-10): NADA de dentro de uma `Avid MediaFiles` vai ao LinkFile ────────────────────────────

def test_a_opatom_da_avid_mediafiles_vem_pelo_master_mesmo_sem_a_urn_da_carta():
    """Num PROCESSO À PARTE, como a montagem roda (`para_mc.montar_analise`): o pacote `media` do Conformar e o do
    Sincronizar têm o mesmo nome e não convivem no mesmo processo."""
    import subprocess
    import sys
    raiz = Path(__file__).resolve().parents[1] / "modulos" / "conformar"
    codigo = """
import sys
sys.path[:0] = [sys.argv[1] + "/motor", sys.argv[1] + "/plugins/media-composer/servico"]
import prproj_avid as P
from media import pmr
M = "/Volumes/X/Avid MediaFiles/MXF/1/"
pmr.ler_registros = lambda f: [("C001.mxf", None, "aa" * 32), ("C001_A01.mxf", None, "aa" * 32)]
plano = {"segmentos": [{"mob_id": M + "C001.mxf"}, {"mob_id": M + "C001_A01.mxf"},
                       {"mob_id": "/Volumes/X/CARD/C0001.MXF"}]}
assert sorted(P.gerenciados(plano)) == [M + "C001.mxf", M + "C001_A01.mxf"], P.gerenciados(plano)
assert P.na_avid_mediafiles("D:\\\\Avid MediaFiles\\\\MXF\\\\1\\\\a.mxf")
assert not P.na_avid_mediafiles("/Volumes/X/CARD/a.mxf")
print("ok")
"""
    r = subprocess.run([sys.executable, "-I", "-c", codigo, str(raiz)], capture_output=True, text=True, timeout=120)
    assert r.stdout.strip().endswith("ok"), r.stderr[-1500:]


# ── a mídia preferida (autor, 2026-12-10): "preferir convertidos / originais" ───────────────────────────────────────

def test_a_preferencia_da_a_ordem_de_cada_programa(monkeypatch, tmp_path):
    from cicloassist.carta import preferencia as PF
    from cicloassist.servico import config
    monkeypatch.setattr(config, "pasta", lambda: tmp_path)
    assert PF.atual() == "convertidos"                                     # o padrão
    assert PF.ordem("premiere") == ("trabalho", "original", "avid")        # a OP-Atom por ÚLTIMO no Premiere
    assert PF.ordem("mc") == ("avid", "trabalho", "original")              # e PRIMEIRO no MC (importada)
    PF.gravar("originais")
    assert config.ler()["carta_preferir"] == "originais"
    assert PF.ordem("premiere") == ("original", "trabalho", "avid") and PF.forma_do_premiere() == "original"
    assert PF.ordem("mc") == ("avid", "original", "trabalho")
    with pytest.raises(ValueError):
        PF.gravar("op-atom")


def test_a_forma_do_premiere_bate_com_a_ordem_da_entrega():
    from cicloassist.carta import preferencia as PF
    for pref in PF.PREFERIR:
        assert EP.ORDEM_DAS_FORMAS[PF.forma_do_premiere(pref)] == PF.ordem("premiere", pref)
