"""A C4: a timeline da Carta vira a leitura da rota Premiere → Avid (`carta/para_mc.py`). Sem MC: os planos."""
from __future__ import annotations

from cicloassist.carta import para_mc as P

ITEM = {"tipo": "sequencia", "timeline": True, "fps": "24000/1001", "tc_inicio_q": 86400, "nome": "CORTE",
        "trilhas": [
            {"tipo": "V", "k": 1, "clipes": [
                {"midia": "m1", "inicio_q": 0, "fim_q": 48, "entrada_q": 10},
                {"midia": "m2", "inicio_q": 60, "fim_q": 100, "entrada_q": 0,
                 "velocidade": {"razao": 2.0, "tipo": "constant", "classe": "creative", "relativa": 2.0, "mapa": [[0, 0], [40, 20]],
                                "curva": [[0, 0.5]], "fase": 0, "retime": None, "conform": 1.0},
                 "desligado": True}],
             "transicoes": [{"inicio_q": 40, "fim_q": 56}]},
            {"tipo": "A", "k": 2, "clipes": [
                {"midia": "m1", "inicio_q": 0, "fim_q": 48, "entrada_q": 10, "canal": 3, "ganho_db": -6.0}]}]}


def _arquivo(midia, audio, canal):
    return None if midia == "m2" else f"/m/{midia}{'_A%d' % canal if audio else ''}.mov"


def test_os_planos_da_carta_no_formato_do_leitor():
    segs, fora = P.segmentos_da_timeline(ITEM, _arquivo, lambda m: 25.0 if m == "m1" else None)
    v = [s for s in segs if not s["is_audio"] and not s["is_transition"]]
    a = [s for s in segs if s["is_audio"]]
    assert [s["timeline_tc_in"] for s in v] == ["00:00:00:00", "00:00:02:12"]       # relativo; o TC de início vai em `inicio`
    assert (v[0]["source_start_frames"], v[0]["duration_frames"], v[0]["source_fps"]) == (10, 48, 25.0)
    assert v[0]["media_ref"]["local_path"] == "/m/m1.mov"
    assert v[1]["media_ref"]["local_path"].startswith("/__carta_offline__/m2/")      # sem arquivo: OFFLINE, com o nome
    assert (v[1]["speed_ratio"], v[1]["motion_effect_type"], v[1]["source_offset_map"]) == (2.0, "constant", [[0, 0], [40, 20]])
    assert (v[1]["disabled"], v[1]["source_fps"], v[1]["has_motion_effect"]) == (True, 24000 / 1001, True)
    assert (a[0]["track"], a[0]["canal_arquivo"], a[0]["media_ref"]["local_path"]) == (1001, 3, "/m/m1_A3.mov")  # som = 1000 + n
    assert fora == {}                                                                 # v2: transição e ganho vão
    tr = [s for s in segs if s["is_transition"]]
    assert [(s["track"], s["timeline_tc_in"], s["duration_frames"], s["cutpoint"]) for s in tr] == [(1, "00:00:01:16", 16, 0)]
    assert segs.index(tr[0]) < segs.index(v[1]) and a[0]["volume_db"] == -6.0       # a transição antes; o ganho


def test_transicao_que_nao_e_dissolve_e_dita_e_o_ganho_do_subclipe_soma():
    item = {**ITEM, "trilhas": [
        {"tipo": "V", "k": 1, "clipes": [], "transicoes": [{"inicio_q": 10, "fim_q": 20, "corte_q": 14, "efeito": "Dip to Color"}]},
        {"tipo": "A", "k": 1, "clipes": [{"midia": "m1", "inicio_q": 0, "fim_q": 10, "entrada_q": 0, "ganho_db": 3.0,
                                          "ganho_no_item_db": 12.0}]}]}
    segs, fora = P.segmentos_da_timeline(item, _arquivo, lambda m: None)
    assert fora == {"transição que vira dissolve": 1}
    assert next(s for s in segs if s["is_transition"])["cutpoint"] == 4
    assert next(s for s in segs if s["is_audio"])["volume_db"] == 15.0


def test_sem_velocidade_e_tempo_real():
    item = {**ITEM, "trilhas": [{"tipo": "V", "k": 1, "clipes": [{"midia": "m1", "inicio_q": 0, "fim_q": 10, "entrada_q": 0}]}]}
    segs, fora = P.segmentos_da_timeline(item, _arquivo, lambda m: None)
    assert (segs[0]["speed_ratio"], segs[0]["has_motion_effect"], fora) == (1.0, False, {})


def test_o_offline_leva_o_nome_da_midia_nao_o_id():
    item = {**ITEM, "trilhas": [{"tipo": "V", "k": 1, "clipes": [{"midia": "m2", "inicio_q": 0, "fim_q": 10, "entrada_q": 0}]}]}
    segs, _ = P.segmentos_da_timeline(item, _arquivo, lambda m: None, lambda m: "68 Motorcycle Passing")
    assert segs[0]["media_ref"]["local_path"] == "/__carta_offline__/m2/68 Motorcycle Passing"


def test_o_time_shift_levado_pela_velocidade_nao_conta_como_fora():
    ts = {"midia": "m1", "inicio_q": 0, "fim_q": 10, "entrada_q": 0, "canal": 1,
          "velocidade": {"razao": 2.0, "tipo": "constant", "time_shift": True},
          "efeitos": [{"nome": "EFF_AUDIO_AS_PLUG_IN", "categoria": "other"}]}
    outro = {**ts, "velocidade": None, "efeitos": [{"nome": "EFF_AUDIO_AS_PLUG_IN", "categoria": "other"}]}
    item = {**ITEM, "trilhas": [{"tipo": "A", "k": 1, "clipes": [ts]}, {"tipo": "A", "k": 2, "clipes": [outro]}]}
    _, fora = P.segmentos_da_timeline(item, _arquivo, lambda m: None)
    assert fora == {"efeito": 1}                       # só o AudioSuite que NÃO é a velocidade fica de fora


def test_o_arquivo_que_o_mc_recusa_vira_offline_com_o_nome_do_clipe(tmp_path):
    """A LOCACAO 01-02 001 (PRODA, 2026-11-27): o arquivo achado que o MC não monta cai em offline — com o nome do CLIPE
    que a Carta conhece, não o do arquivo ("O CRUZAMENA01….mxf"). O Conformar roda num processo FILHO, como no produto
    (`para_mc._FILHO`): no mesmo processo o pacote `media` do Sincronizar quebra o dele."""
    import json
    import subprocess
    import sys
    from pathlib import Path

    mxf = tmp_path / "O CRUZAMENA01.mxf"
    mxf.write_bytes(b"")
    item = {**ITEM, "trilhas": [{"tipo": "V", "k": 1, "clipes": [{"midia": "m1", "inicio_q": 0, "fim_q": 10, "entrada_q": 0}]}]}
    segs, _ = P.segmentos_da_timeline(item, lambda *_a: str(mxf), lambda m: None, lambda m: "LOCACAO 01-02 001")
    (tmp_path / "segs.json").write_text(json.dumps(segs), encoding="utf-8")
    motor = Path(__file__).resolve().parent.parent / "modulos" / "conformar" / "motor"
    codigo = f"""
import json, sys
sys.path.insert(0, {str(motor)!r})
from avb_export import do_prproj as D
segs = json.load(open({str(tmp_path / "segs.json")!r}, encoding="utf-8"))
arq = {str(mxf)!r}
plano = D.planejar({{"leitura": {{"segmentos": segs, "fps": 24.0}}, "casamento": {{arq: {{"estado": "proprio", "original": arq}}}}}})
assert list(plano["video"]) == [arq], plano["video"]
D.sem_master(plano, [arq])
print(json.dumps([d["name"] for d in D.specs_offline(plano)[0].values()]))
"""
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout.strip().splitlines()[-1]) == ["LOCACAO 01-02 001"]


def test_o_efeito_que_entrou_do_avid_volta_igual_e_nao_conta_como_fora():
    """A cópia fiel (autor, 2026-11-28): o efeito com o nó guardado (`bruto`) vai ao escritor, de fora para dentro; sem
    ele (Carta antiga, outro NLE) continua fora e dito."""
    cor = {"nome": "EFF2_RGB_COLOR_CORRECTION", "categoria": "color", "params": {}, "bruto": {"__class__": "cor"}}
    verb = {"nome": "EFF_AUDIO_AS_PLUG_IN", "categoria": "other", "params": {}, "rotulo": "D-Verb", "bruto": {"__class__": "v"}}
    velho = {"nome": "EFF2_STABILIZE", "categoria": "other", "params": {}}
    item = {**ITEM, "trilhas": [
        {"tipo": "V", "k": 1, "clipes": [{"midia": "m1", "inicio_q": 0, "fim_q": 10, "entrada_q": 0, "efeitos": [cor, velho]}]},
        {"tipo": "A", "k": 1, "clipes": [{"midia": "m1", "inicio_q": 0, "fim_q": 10, "entrada_q": 0, "efeitos": [verb]}]}]}
    segs, fora = P.segmentos_da_timeline(item, _arquivo, lambda m: None)
    assert fora == {"efeito": 1}
    assert [s["efeitos_brutos"] for s in segs] == [[{"__class__": "cor"}], [{"__class__": "v"}]]


def test_a_taxa_da_midia_offline_sai_do_conform():
    """O efeito sonoro offline (a Carta não tem a taxa dele): só o conform diz — 23,976 ÷ 0,999 = 24 (2026-11-28)."""
    conform = {"razao": 1000 / 1001, "classe": "native", "relativa": 1.000001}
    assert P._taxa_do_conform(conform, 24000 / 1001) == 24.0
    assert P._taxa_do_conform({**conform, "classe": "creative", "relativa": 0.5}, 24000 / 1001) is None
    assert P._taxa_do_conform({**conform, "razao": 0.7}, 24000 / 1001) is None       # longe de toda taxa padrão
