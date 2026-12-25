"""Os achados da revisão de 2026-12-24 no motor do sync (S1 a S10 e o cofre do som), um teste por achado.

Cada um foi provado falhando no código de `af60607f`. Sem mídia real: PCM sintético com semente fixa, e o que roda de
verdade é a correlação, o adapter, o writer e a página (no node, que pula onde não existir).
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

MODULO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MODULO / "motor"))

import avb
import main as M
import sync.engine as engine
from avid.adapter import daily_to_avb_segments
from avid.masters import resolver
from avid.mcapi import Master
from avid.writer import write_avb
from media import audio, inspector, probecache, safepath
from media.audio import PCM_RATE
from sync import daycycle
from sync.model import CameraAngle, CameraGroup, Daily, SoundClip, Take
from sync.serialize import daily_to_dict

FPS = 24.0
DEZ_H = 36000.0
precisa_de_node = pytest.mark.skipif(shutil.which("node") is None, reason="sem node nesta máquina")


def _fala(semente: int, dur_s: float) -> np.ndarray:
    """Ruído com volume que muda, como fala: é o envelope que a correlação compara."""
    r = np.random.default_rng(semente)
    n = int(dur_s * PCM_RATE)
    volume = np.repeat(r.random(int(dur_s * 4) + 2) ** 3, PCM_RATE // 4)[:n]
    return (r.standard_normal(n) * volume).astype(np.float32)


def _tc(seg: float) -> str:
    s = int(seg) % 86400
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}:00"


class Diaria:
    """Os arquivos de mentira de uma diária; `lidos` é quantas vezes o áudio de cada um saiu do disco."""

    def __init__(self, monkeypatch):
        self.meta, self.pcm, self.entradas, self.lidos = {}, {}, [], {}
        monkeypatch.setattr(engine, "probe", self._probe)
        monkeypatch.setattr(engine, "extract_pcm", self._pcm)

    def _probe(self, p):
        m = self.meta[str(p)]
        if isinstance(m, Exception):
            raise m
        return dict(m)

    def _pcm(self, p, channel=0):
        p = str(p)
        self.lidos[p] = self.lidos.get(p, 0) + 1
        x = self.pcm[p]
        if isinstance(x, Exception):
            raise x
        return x.copy()

    def _por(self, nome, meta, pcm, grupo, tipo):
        p = str(Path("/m") / nome)
        self.meta[p], self.pcm[p] = meta, pcm
        self.entradas.append({"path": p, "group_id": grupo, "kind": tipo})
        return p

    def camera(self, nome, pcm, tc_s, grupo="A", dur=None, tipo="video", **mais):
        dur = len(pcm) / PCM_RATE if dur is None else dur
        return self._por(nome, {"fps": FPS, "has_audio": True, "duration_ms": dur * 1000, "tc_start": _tc(tc_s),
                                "tc_drop_frame": False, "size_bytes": 1000, "channels": 2, "sample_rate": 48000,
                                "total_audio_channels": 2, **mais}, pcm, grupo, tipo)

    def som(self, nome, pcm, tc_s=None, grupo="S", dur=None):
        dur = len(pcm) / PCM_RATE if dur is None else dur
        return self._por(nome, {"fps": None, "has_audio": True, "duration_ms": dur * 1000, "tc_start_sec": tc_s,
                                "size_bytes": 1000, "channels": 1, "sample_rate": 48000}, pcm, grupo, "sound")

    def sync(self, **k):
        return engine.run([dict(e) for e in self.entradas], fps=FPS, **k)


@pytest.fixture
def diaria(monkeypatch):
    return Diaria(monkeypatch)


def _clipe(d: Daily, nome: str) -> CameraAngle:
    return next(c for g in d.camera_groups for c in g.cameras if c.path.name == nome)


def _som_de(d: Daily, nome: str) -> str | None:
    return next((t.sound.path.name for t in d.takes for c in t.cameras if t.sound and c.path.name == nome), None)


def _corte(x: np.ndarray, ini: float, dur: float) -> np.ndarray:
    return x[int(ini * PCM_RATE):int((ini + dur) * PCM_RATE)].copy()


# ── S1 · confiança que não confirma nada ─────────────────────────────────────

def test_s1_canal_mudo_vai_para_o_timecode_e_sai_marcado(diaria):
    som = _fala(1, 300)
    diaria.som("S.wav", som, DEZ_H)
    diaria.camera("BOA.mov", _corte(som, 60, 40), DEZ_H + 60, "A")
    diaria.camera("MUDA.mov", np.zeros(20 * PCM_RATE, np.float32), DEZ_H + 200, "B")
    c = _clipe(diaria.sync(), "MUDA.mov")
    assert (c.sync_offset_frames, c.flagged, c.flag_reason) == (200 * 24, True, "tc_only")


def test_s1_par_fraco_sem_ancora_que_confirme_sai_marcado(diaria):
    diaria.som("S.wav", _fala(1, 300), DEZ_H)
    diaria.camera("OUTRO.mov", _fala(99, 40), DEZ_H + 60)          # a câmera não ouviu este som
    c = _clipe(diaria.sync(), "OUTRO.mov")
    assert c.confidence < engine.TRUST_RATIO and c.flagged


# ── S2 · a dúvida chega ao editor ────────────────────────────────────────────

def _mapa_com_duvidas() -> dict:
    def cam(nome, motivo, ini):
        return {"path": f"/m/{nome}", "name": nome, "timeline_start_frames": ini, "duration_frames": 100,
                "audio_channels": 2, "flagged": motivo is not None, "flag_reason": motivo, "confidence": 1.0}
    return {"groups": [{"fps": 24, "name": "D01", "takes": [], "orphan_paths": [], "orphan_sounds": [],
                        "camera_groups": [{"name": "CAM A", "cameras": [
                            cam("BOA.mov", None, 0), cam("DUVIDA.mov", "unverified", 200),
                            cam("SOTC.mov", "tc_only", 400), cam("CURTO.mov", "weak_match", 600),
                            cam("SEMSOM.mov", "no_sound", 800)]}],
                        "problem_files": [{"path": "/m/RUIM.wav", "name": "RUIM.wav", "reason": "unreadable"}]}]}


@precisa_de_node
def test_s2_a_pagina_marca_e_diz_os_nomes():
    html = (MODULO / "pagina" / "painel.html").read_text(encoding="utf-8")
    ini = min(i for i in (html.find("function taxaExata("), html.find("function planoDoPremiere(")) if i >= 0)
    trecho = html[ini:html.index("function camposDoResultado(")]
    mapa = json.dumps(_mapa_com_duvidas())
    p = subprocess.run(["node", "-e", f"""
        const t = (c, v) => c + JSON.stringify(v || {{}});
        {trecho}
        const m = {mapa};
        console.log(JSON.stringify({{revisar: planoDoPremiere(m, {{}}).revisar,
                                     avisos: typeof avisosDoSync === "function" ? avisosDoSync(m) : []}}));"""],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    r = json.loads(p.stdout)
    assert [x["nome"] for x in r["revisar"]] == ["DUVIDA.mov", "SOTC.mov", "CURTO.mov"]
    dito = " ".join(r["avisos"])
    assert "DUVIDA.mov" in dito and "RUIM.wav" in dito and "SEMSOM" not in dito
    # todo motivo que vira marcador tem o texto dele, nos dois idiomas
    motivos = re.findall(r'"(\w+)"', re.search(r"var DUVIDAS = \[(.*?)\]", html, re.S).group(1))
    for idioma in ("pt-BR", "en"):
        app = json.loads((MODULO / "pagina" / "i18n" / f"{idioma}.json").read_text(encoding="utf-8"))["app"]
        assert all("{{name}}" in app[f"doubt_{m}"] for m in motivos)
        assert all("{{names}}" in app[k] for k in ("doubtCount", "unreadCount"))


def test_s2_o_resumo_que_o_chat_le_diz_os_nomes():
    raiz = str(MODULO.parents[1])
    if raiz not in sys.path:
        sys.path.append(raiz)
    if importlib.util.find_spec("cicloassist") is None:
        pytest.skip("o módulo está fora do repo do Ciclo Assist")
    from cicloassist.sincronizar import resumo_do_mapa
    dito = json.dumps(resumo_do_mapa(_mapa_com_duvidas()), ensure_ascii=False)
    assert "DUVIDA.mov" in dito and "SOTC.mov" in dito and "RUIM.wav" in dito
    assert "unverified" not in dito, "em linguagem de editor, não o código do motivo"


# ── S3 · dois clipes com o mesmo nome ────────────────────────────────────────

def _mob(n: int) -> str:
    return f"060a2b340101010501010f1013-000000-1a8edcf31260a306-7860d011e5e7-{n:04x}"


def _cam(caminho: str, ini: int, dur: int = 240) -> CameraAngle:
    return CameraAngle(path=Path(caminho), fps=FPS, duration_frames=dur, timeline_start_frames=ini, audio_channels=2)


def _duas_com_o_mesmo_nome() -> Daily:
    return Daily(camera_groups=[CameraGroup([_cam("/CAMA/C0001.MP4", 0)], "CAM A", "a"),
                                CameraGroup([_cam("/CAMB/C0001.MP4", 0)], "CAM B", "b")], fps=FPS, name="D")


def _trilhas(caminho) -> dict:
    with avb.open(str(caminho)) as f:
        comp = next(m for m in f.content.mobs if m.property_data.get("mob_type_id") == 1)
        return {(t.media_kind, t.index): [(str(c.mob_id), c.length) for c in t.component.components
                                          if type(c).__name__ == "SourceClip"]
                for t in comp.tracks if hasattr(getattr(t, "component", None), "components")}


def test_s3_homonimos_apontam_cada_um_para_o_seu_master(tmp_path):
    a, b = (str(Path(p)) for p in ("/CAMA/C0001.MP4", "/CAMB/C0001.MP4"))
    ids, duracoes, faltam = resolver([a, b], None, {a: _mob(1), b: _mob(2)}, {a: 240, b: 240})
    assert not faltam
    segs, _ = daily_to_avb_segments(_duas_com_o_mesmo_nome())
    write_avb(segs, FPS, str(tmp_path / "t.avb"), "T", ids, master_lengths=duracoes)
    t = _trilhas(tmp_path / "t.avb")
    assert t[("picture", 1)][0][0] != t[("picture", 2)][0][0], "a V1 mostrava a imagem da câmera B"


def test_s3_homonimo_sem_identidade_e_recusado_pelo_nome():
    class Mc:                                            # a busca por nome acha UM master, e serviria aos dois
        def bins(self):
            return ["/p/CAM.avb"]

        def bins_abertas(self):
            return []

        def masters(self, caminhos, com_duracao=True):
            return [Master(name="C0001.new.01", mob_id="abc", length_frames=240)]
    with pytest.raises(ValueError, match="C0001.MP4"):
        resolver(["/CAMA/C0001.MP4", "/CAMB/C0001.MP4"], Mc())


# ── S4 · dois clipes da mesma câmera, ou dois gravadores, ao mesmo tempo ─────

def test_s4_sobreposicao_abre_faixa_e_nada_e_cortado(tmp_path):
    cams = [_cam("/m/a1.mov", 0), _cam("/m/a2.mov", 100), _cam("/m/a3.mov", 400)]
    outra = _cam("/m/b1.mov", 0)
    sons = [SoundClip(path=Path(f"/m/{n}.wav"), sample_rate=48000, duration_ms=10000, channels=2,
                      timeline_start_frames=i) for n, i in (("s1", 0), ("s2", 48))]
    d = Daily(camera_groups=[CameraGroup(cams, "CAM A", "a"), CameraGroup([outra], "CAM B", "b")],
              takes=[Take(sound=s, cameras=[]) for s in sons], fps=FPS, name="D")
    segs, _ = daily_to_avb_segments(d, include_camera_audio=True)
    nomes = sorted({s["clip_name"] for s in segs})
    ids = {n: f"060a2b340101010501010f1013000000{i + 1:032x}" for i, n in enumerate(nomes)}
    write_avb(segs, FPS, str(tmp_path / "t.avb"), "T", ids)          # recusava a bin inteira
    t = _trilhas(tmp_path / "t.avb")
    assert [len(t[("picture", i)]) for i in (1, 2, 3)] == [2, 1, 1]
    video = {s["clip_name"]: s for s in segs if not s["is_audio"]}
    assert [video[n]["track"] for n in ("a1.mov", "a2.mov", "a3.mov", "b1.mov")] == [1, 2, 1, 3]
    assert [(video[n]["timeline_start_frames"], video[n]["duration_frames"]) for n in ("a1.mov", "a2.mov")] == [
        (0, 240), (100, 240)]


# ── S5 · um arquivo ilegível não leva a diária ───────────────────────────────

@pytest.mark.parametrize("quem", ["camera", "som"])
def test_s5_um_audio_ilegivel_nao_derruba_a_diaria(diaria, quem):
    som = _fala(1, 300)
    ruim = RuntimeError("falhou: Invalid data found")
    if hasattr(audio, "AudioIlegivel"):
        ruim = audio.AudioIlegivel(str(ruim))
    diaria.som("S.wav", som, DEZ_H)
    diaria.camera("A1.mov", _corte(som, 60, 40), DEZ_H + 60, "A")
    if quem == "camera":
        diaria.camera("RUIM.mov", ruim, DEZ_H + 200, "B", dur=30)
    else:
        diaria.som("RUIM.wav", ruim, DEZ_H + 1000, dur=60)
        diaria.camera("B1.mov", _fala(7, 30), DEZ_H + 1010, "B")          # quem só casaria com ele
    d = diaria.sync()
    assert _som_de(d, "A1.mov") == "S.wav" and _clipe(d, "A1.mov").sync_offset_frames == 60 * 24
    ditos = daily_to_dict(d)["problem_files"]
    assert [(p["name"][:4], p["reason"]) for p in ditos] == [("RUIM", "unreadable")]


def test_s5_o_ffmpeg_que_estoura_o_prazo_tambem_e_ilegivel(monkeypatch):
    def estoura(*a, **k):
        raise subprocess.TimeoutExpired("ffmpeg", 300)
    monkeypatch.setattr(audio.subprocess, "run", estoura)
    with pytest.raises(RuntimeError):
        audio._run(["ffmpeg"], "/m/S.wav")


def test_s5_a_montagem_no_media_composer_diz_o_motivo_da_diaria(monkeypatch):
    linhas: list[dict] = []
    monkeypatch.setattr(M, "_write_line", lambda s: linhas.append(json.loads(s)))
    M.handle_command({"id": "1", "command": "export_avid", "params": {
        "result": {"name": "x", "groups": [{"name": "D01", "error": "não consegui ler S01.wav"}]}}})
    assert "não consegui ler S01.wav" in json.dumps(linhas, ensure_ascii=False)


# ── S6 · o que ficou de fora é dito ──────────────────────────────────────────

def test_s6_o_arquivo_sem_nada_dentro_e_o_que_sumiu_sao_ditos(diaria):
    som = _fala(1, 300)
    diaria.som("S.wav", som, DEZ_H)
    diaria.camera("A1.mov", _corte(som, 60, 40), DEZ_H + 60)
    diaria.camera("TRUNCADA.mov", None, 0, dur=0, fps=None, has_audio=False)
    p = diaria.camera("SUMIU.mov", None, 0, dur=0)
    diaria.meta[p] = safepath.CaminhoInvalido("não existe")
    vazio = diaria.som("VAZIO.wav", None, dur=0)
    recados = []
    d = diaria.sync(progress=lambda msg, *a: recados.append(msg))
    assert {x["name"]: x["reason"] for x in daily_to_dict(d)["problem_files"]} == {
        "TRUNCADA.mov": "no_media", "SUMIU.mov": "missing", Path(vazio).name: "empty_sound"}
    assert any("TRUNCADA.mov" in r for r in recados)


# ── S7 · o gravador sem data que atravessou a meia-noite ─────────────────────

def test_s7_o_som_dos_dois_lados_da_meia_noite_fica_ao_lado(diaria):
    antes, depois = 86400 - 600.0, 0.0
    a, b = _fala(1, 590), _fala(2, 590)
    diaria.som("S_a.wav", a, antes)
    diaria.som("S_b.wav", b, depois)
    diaria.camera("M1.mov", _corte(a, 100, 30), antes + 100)
    diaria.camera("M2.mov", _corte(b, 100, 30), depois + 100)
    d = diaria.sync(sync_method="timecode")
    assert (_som_de(d, "M1.mov"), _som_de(d, "M2.mov")) == ("S_a.wav", "S_b.wav")
    assert _clipe(d, "M2.mov").timeline_start_frames - _clipe(d, "M1.mov").timeline_start_frames == 600 * 24


def test_s7_o_gravador_que_nao_atravessou_continua_inteiro():
    h = 3600.0
    # de dia, com um buraco de 13 h; e o relógio 15 h fora do das câmeras (o caso dos 36 WAVs)
    assert daycycle.virada_no_bloco([8 * h, 21.5 * h], 8 * h, 22 * h) is None
    assert daycycle.virada_no_bloco([(19 + i * 0.1) * h for i in range(36)], 4 * h, 12 * h) is None
    assert daycycle.virada_no_bloco([23.9 * h, 0.0], 23.8 * h, 24.5 * h) == [0, 1]


# ── S8 · "não respondeu" não é "não tem timecode" ────────────────────────────

@pytest.fixture
def wav_no_disco(tmp_path, monkeypatch):
    p = tmp_path / "S.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(48000), w.writeframes(b"\0\0" * 4800)
    monkeypatch.setattr(probecache, "_cache_root", lambda: tmp_path / "cache")
    monkeypatch.setattr(inspector.fftools, "ffprobe", lambda: "ffprobe")
    respostas: list = []
    chamadas: list = []

    def run(cmd, **k):
        chamadas.append(cmd)
        r = respostas[0] if len(respostas) == 1 else respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return subprocess.CompletedProcess(cmd, 0, r, "")
    monkeypatch.setattr(inspector.subprocess, "run", run)
    return p, respostas, chamadas


def test_s8_o_ffprobe_que_nao_respondeu_e_perguntado_de_novo(wav_no_disco):
    p, respostas, chamadas = wav_no_disco
    respostas.append(subprocess.TimeoutExpired("ffprobe", 30))
    assert inspector.probe(str(p))["tc_start_sec"] is None
    respostas[:] = [f"TAG:time_reference={48000 * 36000}\n"]
    assert inspector.probe(str(p))["tc_start_sec"] == 36000.0, "o 'sem timecode' da falha tinha ficado gravado"
    antes = len(chamadas)
    inspector.probe(str(p))
    assert len(chamadas) == antes, "respondido, vale o cache"


def test_s8_a_entrada_antiga_so_e_relida_se_nao_tem_timecode(wav_no_disco):
    p, respostas, chamadas = wav_no_disco
    respostas.append("")
    antiga = {"path": str(p), "tc_start": None, "tc_start_sec": 12.0}
    probecache.store(str(p), antiga)
    assert inspector.probe(str(p)) == antiga and not chamadas, "a que tem TC não custa nada"
    probecache.store(str(p), {**antiga, "tc_start_sec": None})
    inspector.probe(str(p))
    lidas = len(chamadas)
    assert lidas > 0
    inspector.probe(str(p))
    assert len(chamadas) == lidas, "uma vez só: um WAV sem TC não é relido a cada sync"


# ── S9 · "sem concorrente" não é certeza ─────────────────────────────────────

def test_s9_o_som_curtinho_que_ganha_sai_marcado(diaria):
    """⚠️ Só a marca: preferir o som medido trocou um par CERTO na régua real (D04, A009_C014)."""
    certo = _fala(1, 300)
    diaria.som("CURTO.wav", _fala(2, 8))
    diaria.som("CERTO.wav", certo)
    diaria.camera("A1.mov", _corte(certo, 60, 12), DEZ_H)
    c = _clipe(diaria.sync(sync_method="waveform"), "A1.mov")
    assert (c.confidence, c.flagged, c.flag_reason) == (99.0, True, "weak_match")


def test_s9_com_um_som_so_nao_ha_duvida_a_marcar(diaria):
    certo = _fala(2, 8)
    diaria.som("UNICO.wav", certo)
    diaria.camera("A1.mov", _corte(certo, 0, 8), DEZ_H)
    c = _clipe(diaria.sync(sync_method="waveform"), "A1.mov")
    assert c.confidence == 99.0 and not c.flagged


# ── S10 · a câmera que o editor marcou como som ──────────────────────────────

def test_s10_o_video_usado_como_som_tem_o_relogio_e_os_canais_dele(diaria):
    som = _fala(1, 120)
    diaria.camera("CAM_SOM.mov", som, DEZ_H, "S", tipo="sound", channels=1, total_audio_channels=4)
    diaria.camera("A1.mov", _corte(som, 60, 30), DEZ_H + 60)
    d = diaria.sync(sync_method="timecode")
    assert _som_de(d, "A1.mov") == "CAM_SOM.mov" and _clipe(d, "A1.mov").sync_offset_frames == 60 * 24
    assert d.takes[0].sound.channels == 4


# ── o cofre do som: um WAV lido uma vez, com o mesmo resultado ───────────────

def _tres_cameras(diaria):
    for i in range(2):
        som = _fala(10 + i, 200)
        diaria.som(f"S{i}.wav", som, DEZ_H + 1000 * i)
        for g in "ABC":
            diaria.camera(f"{g}{i}.mov", _corte(som, 40 + 10 * ord(g) % 60, 40), DEZ_H + 1000 * i + 40 + 10 * ord(g) % 60,
                          g)


def test_cofre_le_cada_som_uma_vez_e_o_resultado_e_identico(diaria, monkeypatch):
    _tres_cameras(diaria)
    com = json.dumps(daily_to_dict(diaria.sync()), default=str, sort_keys=True)
    assert [diaria.lidos[str(Path(f"/m/S{i}.wav"))] for i in range(2)] == [1, 1]
    monkeypatch.setattr(engine, "PCM_CACHE_BYTES", 0)
    diaria.lidos.clear()
    sem = json.dumps(daily_to_dict(diaria.sync()), default=str, sort_keys=True)
    assert diaria.lidos[str(Path("/m/S0.wav"))] > 1, "sem teto não havia o que comparar"
    assert com == sem


def test_cofre_respeita_o_teto_e_se_esvazia_ate_no_erro(diaria, monkeypatch):
    _tres_cameras(diaria)
    cofres, picos = [], []
    original = engine._CofreDePcm

    class Espia(original):
        def __init__(self, *a):
            super().__init__(*a)
            cofres.append(self)

        def guardar(self, snd):
            super().guardar(snd)
            picos.append(sum(s.pcm.nbytes for s in self._sons.values()))
    monkeypatch.setattr(engine, "_CofreDePcm", Espia)
    teto = 200 * PCM_RATE * 4 + 1000                    # cabe um som, não dois
    monkeypatch.setattr(engine, "PCM_CACHE_BYTES", teto)
    diaria.sync()
    assert picos and 0 < max(picos) <= teto and not cofres[-1]._sons

    def quebra(*a, **k):
        assert cofres[-1]._sons, "o teste quer o erro com som guardado"
        raise KeyError("no meio")
    monkeypatch.setattr(engine, "_travar_cronologia", quebra)
    with pytest.raises(KeyError):
        diaria.sync()
    assert not cofres[-1]._sons
