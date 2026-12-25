"""A revisão de 2026-12-24 do Conformar: os nove casos em que o plano saía de outro quadro (ou do arquivo errado), calado.

Rodar:

    .venv/bin/python tests/test_revisao_2026_12_24.py        (Windows: .venv-win/Scripts/python)

Sem mídia real nem NLE: os .mov, o .prproj e as bins são feitos aqui, e o Media Composer é fingido. `CONFORMAR_RAIZ`
aponta para outra cópia do módulo (foi assim que se provou que cada caso FALHA no código de antes).

- C1 o arquivo da montagem é um TRECHO do original (o render da cor): o In anda igual no Resolve, no Avid, no Premiere e
  no relink do Media Composer, com e sem velocidade; a duração e o lugar na timeline não mudam; na dúvida, não troca.
- C2 o rótulo drop-frame e a contagem contínua dão o mesmo deslocamento.
- C3 candidato cujo quadro não se lê não perde o empate: vai ao editor.
- C4 o arquivo regravado no mesmo caminho é medido de novo, sem um `stat` por pergunta.
- C5 o som é autorado na taxa da SEQUÊNCIA.
- C6 original de outra taxa não entra sozinho no Media Composer.
- C7 sequência drop-frame no Baselight: os planos encostam. - C8 plano desligado não vai nem cobre.
- C9 o trecho sem o daily no disco, em 23,976.
"""

from __future__ import annotations

import copy
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

RAIZ = Path(os.environ.get("CONFORMAR_RAIZ") or Path(__file__).resolve().parent.parent)
sys.path[:0] = [str(RAIZ / "motor"), str(RAIZ / "plugins" / "media-composer" / "servico")]
logging.disable(logging.CRITICAL)

from media import fftools  # noqa: E402
from media import matcher_masters as MM  # noqa: E402
from media import sonda  # noqa: E402
from prproj import copia as C  # noqa: E402
from prproj import originais as O  # noqa: E402
from prproj.leitura import Leitor  # noqa: E402
from prproj.projeto import TPS, Projeto  # noqa: E402
from tools import prproj_para_drt as P  # noqa: E402

F24, F30, F60 = 24000 / 1001, 30000 / 1001, 60000 / 1001
casos, falhas = 0, []


def ok(nome, obtido, esperado) -> None:
    global casos
    casos += 1
    if obtido == esperado:
        print(f"  ✓ {nome}")
    else:
        falhas.append(nome)
        print(f"  ✗ {nome}: veio {obtido!r}, esperava {esperado!r}")


def caso(f) -> None:
    """Um caso que quebra conta como falha e não derruba os outros."""
    print(f"── {f.__doc__}")
    try:
        with tempfile.TemporaryDirectory(prefix="dlpc_rev_") as d:
            f(os.path.realpath(d))
    except Exception as e:  # noqa: BLE001
        ok(f"{f.__name__} rodou até o fim", f"{type(e).__name__}: {e}", "")


def mov(caminho: str, tc: str, quadros: int, taxa: str = "24000/1001", tam: str = "320x180") -> str:
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    subprocess.run([fftools.ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={tam}:r={taxa}",
                    "-frames:v", str(quadros), "-c:v", "prores_ks", "-profile:v", "0", "-timecode", tc, caminho],
                   check=True)
    return caminho


# ── o .prproj mínimo ────────────────────────────────────────────────────────────────────────────────────────────────
def prproj(caminho: str, midia: str, planos: list[dict], fps_midia: float = F24, dur_midia: int = 240,
           fps_tl: float = F24, extra_clip: str = "") -> str:
    """Um projeto com UMA sequência; `planos` = `{ini, dur, entra, vel, clip, fonte, comp}` em quadros."""
    tl, tm = round(TPS / fps_tl), round(TPS / fps_midia)
    ob, n = [], [100]

    def novo(tag: str, corpo: str, uid: str = "") -> str:
        n[0] += 1
        ident = f'ObjectUID="{uid}"' if uid else f'ObjectID="{n[0]}"'
        ob.append(f'\t<{tag} {ident} ClassID="c" Version="1">\n\t\t{corpo}\n\t</{tag}>\n')
        return uid or str(n[0])

    vs = novo("VideoStream", f"<FrameRate>{tm}</FrameRate><FrameRect>0,0,320,180</FrameRect>"
                             f"<Duration>{dur_midia * tm}</Duration>")
    novo("Media", f'<FilePath>{midia}</FilePath><ActualMediaFilePath>{midia}</ActualMediaFilePath>'
                  f'<Title>{os.path.basename(midia)}</Title><VideoStream ObjectRef="{vs}"/>', "midia-1")
    itens = {"Video": [], "Audio": []}
    for p in planos:
        for tipo in ("Video", "Audio"):
            if p.get("so") and p["so"] != tipo:
                continue
            fonte = novo(f"{tipo}MediaSource", f'<Media ObjectURef="midia-1"/>{p.get("fonte", "")}'
                                               f"<OriginalDuration>{dur_midia * tm}</OriginalDuration>")
            entra = p["entra"] * tm
            sai = entra + round(p["dur"] * tl * p.get("vel", 1.0))
            clip = novo(f"{tipo}Clip", f'<Source ObjectRef="{fonte}"/><InPoint>{entra}</InPoint><OutPoint>{sai}</OutPoint>'
                                       f'<PlaybackSpeed>{p.get("vel", 1.0)}</PlaybackSpeed>{p.get("clip", "")}')
            sub = novo("SubClip", f'<Clip ObjectRef="{clip}"/>')
            comp = f'<Components ObjectRef="{novo(*p["comp"])}"/>' if p.get("comp") and tipo == "Video" else ""
            itens[tipo].append(novo(f"{tipo}ClipTrackItem", f'<Start>{p["ini"] * tl}</Start><End>{(p["ini"] + p["dur"]) * tl}'
                                                            f'</End><SubClip ObjectRef="{sub}"/>{comp}'))
    grupos = ""
    for tipo in ("Video", "Audio"):
        t = novo(f"{tipo}ClipTrack", "".join(f'<TrackItem Index="{i}" ObjectRef="{x}"/>' for i, x in enumerate(itens[tipo])))
        g = novo(f"{tipo}TrackGroup", f'<Track Index="0" ObjectRef="{t}"/><FrameRect>0,0,320,180</FrameRect>'
                                      f"<FrameRate>{tl}</FrameRate>")
        grupos += f'<Second ObjectRef="{g}"/>'
    ob.append(f'\t<Sequence ObjectUID="seq-1" ClassID="c" Version="1">\n\t\t<Name>CORTE</Name>\n\t\t{grupos}\n\t</Sequence>\n')
    C.gravar_xml(caminho, "<PremiereData>\n" + "".join(ob).replace("\t<", "\t<", 1) + "</PremiereData>\n")
    return caminho


def _dos_planos(segs, som=False) -> list[tuple]:
    from tools.prproj_para_drt import _tc_frames
    return [(_tc_frames(s["timeline_tc_in"], 24), s["duration_frames"], s["source_start_frames"]) for s in segs
            if s.get("media_ref") and bool(s.get("is_audio")) == som]


def _copia_premiere(proj: str, analise: dict) -> dict:
    import sessao_receber as SR
    se, ch = SR.SessaoReceber(), "0" * 8
    se._analise, se._progresso = (ch, "seq-1", (), analise), {"ativo": True}
    pasta = Path(proj).parent / "recebidos"
    with mock.patch.object(SR, "_recebidos", lambda: pasta), mock.patch.object(SR, "lembrar_pastas", lambda *a: None), \
            mock.patch.object(SR, "ignorados_do_projeto", lambda *a: []), \
            mock.patch.object(SR, "lembrar_ignorados", lambda *a: None):
        r = se._copia_para_premiere(ch, proj, "seq-1", {})
    return se._relinks[r["premiere_copia"]["id"]]


def _resolve(proj: str, analise: dict, saida: str) -> list[dict]:
    pego, real = {}, P.build_drt

    def espiar(segs, *a, **k):
        pego["s"] = copy.deepcopy(segs)
        return real(segs, *a, **k)
    with mock.patch.object(P, "build_drt", espiar):
        P.montar(proj, "seq-1", saida, [], analise=analise)
    return pego["s"]


def c1_os_tres_destinos(d: str) -> None:
    """C1 · o trecho do original: Resolve = Avid = Premiere, com e sem velocidade"""
    from avb_export import do_prproj as D
    orig, render = mov(d + "/orig/PLANO.mov", "17:00:00:00", 480), mov(d + "/render/PLANO.mov", "17:00:05:00", 240)
    orig = os.path.join(d + "/orig", "PLANO.mov")              # como a varredura da pasta o devolve (no Windows, com "\\")
    planos = [{"ini": 0, "dur": 24, "entra": 10}, {"ini": 24, "dur": 24, "entra": 40, "vel": 2.0},
              {"ini": 48, "dur": 24, "entra": 100, "vel": 0.5}, {"ini": 72, "dur": 24, "entra": 200}]
    proj = prproj(d + "/P.prproj", render, planos)
    a = P.analisar(proj, "seq-1", [d + "/orig"])
    c = a["casamento"][render]
    ok("o casador diz: trecho, 120 quadros adiante", (c["estado"], c["original"], c["trecho"]["desloc_quadros"]),
       ("original", orig, 120))
    antes = copy.deepcopy(a["leitura"]["segmentos"])
    certo = [(0, 24, 130), (24, 24, 160), (48, 24, 220), (72, 24, 320)]
    res = _dos_planos(_resolve(proj, a, d + "/x.drt"))
    ok("Resolve: o In no original (a referência dos outros)", res, certo)
    pl = D.planejar(a)
    ok("⭐ Avid = Resolve, sem mexer no corte", _dos_planos(pl["segmentos"]), res)
    ok("Avid: o som de câmera anda junto", _dos_planos(pl["segmentos"], True), [(0, 24, 130), (24, 24, 160),
                                                                             (48, 24, 220), (72, 24, 320)])
    ok("Avid: um marcador por plano, com o motivo",
       [m["quadro"] for m in D.marcas_de_duvida(pl, a) if "render da cor" in m["nota"]], [0, 24, 48, 72])
    ok("a análise não é tocada", a["leitura"]["segmentos"] == antes, True)
    cp = _copia_premiere(proj, a)
    p2 = Projeto(cp["copia"])
    ler = Leitor(p2).ler("seq-1")
    ok("⭐ Premiere = Resolve, sem mexer no corte", _dos_planos(ler["segmentos"]), res)
    ok("Premiere: aponta o original", {s["media_ref"]["local_path"] for s in ler["segmentos"] if s.get("media_ref")}, {orig})
    tm = round(TPS / F24)
    io = [(int(p2.campo(o, "InPoint")) // tm, int(p2.campo(o, "OutPoint")) // tm) for o in p2.de_tipo("VideoClip")]
    ok("Premiere: o In e o Out andam juntos", io, [(130, 154), (160, 208), (220, 232), (320, 344)])
    ok("Premiere: a duração declarada é a do original", int(p2.campo(p2.de_tipo("VideoStream")[0], "Duration")) // tm, 480)
    ok("Premiere: marcador de conferir", [m["nome"] for m in cp["marcas"]], ["Trecho do original"])
    # o editor troca o arquivo na lista: o deslocamento era do original, e sai com ele
    outro = mov(d + "/outro/QUALQUER.mov", "17:00:05:00", 240)
    D.redirecionar(pl, {orig: outro})
    ok("Avid: escolhido outro arquivo (não um original do trecho), o In volta", _dos_planos(pl["segmentos"]),
       [(p["ini"], p["dur"], p["entra"]) for p in planos])
    D.redirecionar(pl, {outro: orig})
    ok("Avid: escolhido o original à mão, o In anda", _dos_planos(pl["segmentos"]), res)


def c1_na_duvida(d: str) -> None:
    """C1 · Premiere: onde o ponto não é certo, o arquivo não troca e o editor é avisado"""
    mov(d + "/orig/PLANO.mov", "17:00:00:00", 480)
    render = mov(d + "/render/PLANO.mov", "17:00:05:00", 240)
    base = {"ini": 0, "dur": 24, "entra": 10}
    for nome, plano in (("reverso", {**base, "clip": "<PlayBackwards>true</PlayBackwards>"}),
                        ("subclipe com limites", {**base, "fonte": "<StartBoundary>0</StartBoundary>"}),
                        ("animação", {**base, "comp": ("VideoComponentChain", "<Keyframes>100,1,0;200,2,0;</Keyframes>")}),
                        ("velocidade que não divide o deslocamento", {**base, "vel": 0.7})):
        proj = prproj(f"{d}/{nome[:4]}.prproj", render, [plano, {"ini": 24, "dur": 24, "entra": 60}])
        cp = _copia_premiere(proj, P.analisar(proj, "seq-1", [d + "/orig"]))
        p2 = Projeto(cp["copia"])
        tm = round(TPS / F24)
        ok(f"{nome}: fica o arquivo do projeto, no mesmo ponto",
           ([p2.campo(m, "FilePath") for m in p2.de_tipo("Media")],
            [int(p2.campo(o, "InPoint")) // tm for o in p2.de_tipo("VideoClip")],
            [m["nome"] for m in cp["marcas"]], "trocar à mão" in cp["marcas"][0]["nota"]),
           ([render], [10, 60], ["Trecho do original"], True))


def c1_o_que_anda_junto(d: str) -> None:
    """C1 · a posição exata, a animação, o volume e o contorno da máscara andam com o In"""
    s = {"source_start_frames": 10, "source_fps": F24, "speed_ratio": 0.5, "fonte_exata": 10.4, "source_start_exato": 10.4,
         "volume_kf": [(5, 0.0), (9, -6.0)],
         "effects": [{"params": {"kf": {"zoom": [(5, 1.0), (9, 2.0)]}}},
                     {"params": {"mascaras": [{"quadros": [{"quadro": 10, "vertices": []}]}]}}]}
    analise = copy.deepcopy(s)
    novo = dict(s)
    P._deslocar_trecho(novo, {"desloc_s": 120 / F24})
    ok("In e posição exata, em quadros da fonte", (novo["source_start_frames"], novo["fonte_exata"],
                                                   novo["source_start_exato"]), (130, 130.4, 130.4))
    ok("animação e volume, no domínio do In (÷ velocidade)", (novo["effects"][0]["params"]["kf"]["zoom"],
                                                              novo["volume_kf"]), ([(65, 1.0), (69, 2.0)], [(65, 0.0), (69, -6.0)]))
    ok("contorno, em quadros da fonte", novo["effects"][1]["params"]["mascaras"][0]["quadros"][0]["quadro"], 130)
    ok("os efeitos da análise ficam como estavam", s["effects"] == analise["effects"], True)
    r = {"source_start_frames": 10, "source_fps": F24, "motion_effect_type": "ramp",
         "effects": [{"params": {"kf": {"zoom": [(0, 1.0), (9, 2.0)]}}}]}
    P._deslocar_trecho(r, {"desloc_s": 120 / F24})
    ok("rampa: a animação conta do plano e não anda", r["effects"][0]["params"]["kf"]["zoom"], [(0, 1.0), (9, 2.0)])


# ── a bin e o Media Composer fingido ────────────────────────────────────────────────────────────────────────────────
def bin_avb(d: str, nome: str, fps_seq: float, masters: dict[str, tuple[float, int]], planos: list[tuple]) -> tuple[str, dict]:
    """Uma bin com masters OFFLINE (`{nome: (taxa, quadros)}`) e a sequência `T` (`(nome, ini, dur, entra)`); `planos`
    vazio = só os masters. Devolve (caminho, {nome: MobID})."""
    import avb
    from avb_export import media_bin
    from avb_export import translate as T
    from avb_export.merge import materialize, serialize
    from avb_export.reader import topen

    clones = media_bin.build_offline_masters({n: {"name": n, "master_len": q, "kind": "video"} for n, (_t, q) in masters.items()},
                                             tempfile.mkdtemp(dir=d), fps=fps_seq)
    hexa = {n: x[2] for n, x in clones.items()}
    saida = f"{d}/{nome}.avb"
    T.ER = fps_seq
    T.set_remap(None)
    T.set_master_len({})
    T.set_origem("premiere", fps_seq)
    try:
        tpl = T.capture_templates()
        segs = [{"track": 1, "timeline_tc_in": T._frames_tc(i, fps_seq), "duration_frames": n, "clip_name": m, "mob_id": m,
                 "source_start_frames": e, "source_fps": fps_seq, "is_gap": False, "is_transition": False, "is_audio": False,
                 "is_effect": False, "disabled": False, "effects": []} for m, i, n, e in planos]
        with avb.file.AVBFile() as f:
            if segs:
                pic, snd = T.tracks_from_segments(segs, fps_seq, hexa, {})
                T.build(f, "T", pic + snd, tpl, round(fps_seq), 9, "HD 1080p/23.976")
            tem, ids = {str(m.mob_id) for m in f.content.mobs}, {}
            for n, (cbin, _n, _h) in clones.items():
                with topen(str(cbin)) as g:
                    for m in g.content.mobs:
                        if str(m.mob_id) not in tem:
                            f.content.add_mob(materialize(f, serialize(m)))
                            tem.add(str(m.mob_id))
                        if str(m.mob_type) == "MasterMob":
                            ids[n] = str(m.mob_id)
            for m in f.content.mobs:
                for n, i in ids.items():
                    if str(m.mob_id) == i:
                        for t in m.tracks:
                            t.component.edit_rate = masters[n][0]
            f.write(saida)
    finally:
        T.set_origem(None, None)
    return saida, ids


def _planos_da_bin(avb_: str) -> list[tuple]:
    from avb_bin import percurso
    from avb_export.reader import topen
    with topen(avb_) as f:
        por = percurso.por_mob_id(f)
        return [(por[str(s.mob_id)].name, s.start_time, s.length) for s in percurso.source_clips(percurso.timeline(f))
                if str(s.mob_id) in por]


def relinkar(d: str, bin_: str, masters: list, casamentos: list, novos: tuple[str, dict], escolhas=None, som=None):
    """`relink_avb.aplicar` com o Media Composer fingido: `trazer_video` entrega a bin `novos`. Devolve (r, visto)."""
    import relink_avb as RA
    from relink import Trabalho
    visto = {}

    class MC:
        def projeto(self):
            return {"path": d}

        def __getattr__(self, _n):
            return lambda *a, **k: None

    class Acoes(MC):
        def __init__(self, _mc):
            pass

    def trazer(_mc, _ac, video, _destino, midias, _proj, _ign, _trab, _nome, fps, _p):
        visto["fps_video"] = fps
        shutil.copy(novos[0], midias)
        return {"mapa": {k: next(iter(novos[1].values())) for k in video}, "falhas": [], "tempos": [], "reaproveitar": {},
                "a_linkar": {}, "linkado": {}, "r_video": {"saida": None, "mapa": {}, "falhas": [], "motores": {}}}

    def autorar(arquivos, _saida, fps=None, **_k):
        visto["fps_som"] = fps
        return {"clipes": 0, "mapa": {}, "pulados": [], "sem_template": [], "esticados": [], "curtos_demais": []}
    from avb_bin import audio
    t = Trabalho(rota="avb", bin_origem=bin_)
    t.masters, t.casamentos, t.escolhas = masters, casamentos, dict(escolhas or {})
    with mock.patch.object(RA, "trazer_video", trazer), mock.patch.object(RA, "Acoes", Acoes), \
            mock.patch.object(RA.time, "sleep", lambda _s: None), mock.patch.object(audio, "autorar_masters", autorar):
        try:
            r = RA.aplicar(MC(), t, bin_, d + "/trab", "ENT", pasta_saida=d)
        except RuntimeError as e:
            r = {"recusou": str(e)}
    return r, visto


def _masters(bin_: str) -> dict:
    from avb_bin.masters import masters_de_arquivo
    return {m.nome: m for m in masters_de_arquivo(bin_)}


def c1_no_media_composer(d: str) -> None:
    """C1 · o relink do Media Composer desloca o trecho; sem certeza, não troca e diz"""
    planos = [("PLANO", 0, 24, 10), ("PLANO", 24, 24, 60)]
    velha, _ = bin_avb(d, "velha", F24, {"PLANO": (F24, 240)}, planos)
    trecho = {"desloc_quadros": 120, "desloc_s": 120 / F24, "motivo": "um trecho do original"}
    for nome, taxa, quadros, quer in (("mesma taxa", F24, 480, [("NOVO", 130, 24), ("NOVO", 180, 24)]),
                                      ("⛔ o original em outra taxa", F60, 1200, None),
                                      ("⛔ não cabe no original", F24, 190, None)):
        novos = bin_avb(d, "novos", F24, {"NOVO": (taxa, quadros)}, [])
        m = _masters(velha)["PLANO"]
        r, _v = relinkar(d, velha, [m], [MM.Casamento(master=m, arquivo="/o/PLANO.mov", metodo="reel", confianca=0.85,
                                                     trecho=trecho)], novos)
        if quer:
            ok(f"{nome}: o start anda 120, a duração não", _planos_da_bin(r["avb"]) if "avb" in r else r, quer)
        else:
            ok(f"{nome}: não troca, com o motivo", "é um trecho do original" in r.get("recusou", ""), True)
        shutil.rmtree(d + "/ENT", ignore_errors=True)


def c2_drop_frame(d: str) -> None:
    """C2 · drop-frame: o rótulo e a contagem contínua dão o mesmo quadro"""
    s = {"ok": True, "fps": F30, "dur_s": 1200.0, "tc": "01:00:00;00"}
    for nome, px in (("os dois pelo rótulo", {"tc": "01:05:00;10"}), ("a contagem do projeto", {"tc_quadros": 107892 + 9000}),
                     ("a contagem e o rótulo", {"tc": "01:05:00;10", "tc_quadros": 107892 + 9000})):
        ok(nome, O._trecho({"ok": True, "fps": F30, "dur_s": 10.0, **px}, s)["desloc_quadros"], 9000)
    ok("59,94", O._trecho({"ok": True, "fps": F60, "dur_s": 10.0, "tc": "01:05:00;20"}, {**s, "fps": F60})["desloc_quadros"],
       18000)
    # a origem do `tc_quadros` do projeto é o tempo real em ticks: 01:00:59;15 = 109677 quadros contínuos
    ok("o rótulo do arquivo = a contagem do projeto", MM._tc_em_quadros("01:00:59;15", F30),
       round(int(109677 * round(TPS / F30)) / TPS * F30))
    reais = {d + "/A.mov": {"ok": True, "w": 1920, "h": 1080, "codec": "prores", "fps": F30, "dur_s": 20.0, "tc": "01:00:59;15"},
             d + "/B.mov": {"ok": True, "w": 1920, "h": 1080, "codec": "prores", "fps": F30, "dur_s": 20.0, "tc": "01:40:59;15"}}
    for p in reais:
        Path(p).write_bytes(b"x" * 100)
    projeto = {"dur_s": 20.0, "tc_quadros": 109677, "fps": F30, "w": 1920, "h": 1080, "fourcc": "avc1"}
    with mock.patch.object(O, "sondar", lambda c: reais.get(c, {"ok": False})):
        for nome, arq, quer in (("o original certo casa sem o proxy no disco", "A", "original"),
                                ("o de outro TC continua recusado", "B", "sem_original")):
            r = O.casar_um(f"/nao/existe/{arq}.mp4", {arq.lower(): [f"{d}/{arq}.mov"]}, projeto, [d])
            ok(nome, r["estado"] if r["estado"] == "original" else "sem_original", quer)


def c3_imagem_ilegivel(_d: str) -> None:
    """C3 · empate com um candidato que não se lê (BRAW): do editor, nunca do legível"""
    from media.confirmacao import confirmar_pela_imagem
    q = {"daily": b"\x40" * 6912, "convertido": b"\x40" * 6912, "outro": b"\xf0" * 6912, "braw": None}
    quadro = lambda c, _t: q[c]  # noqa: E731
    ok("ilegível no empate: ninguém é escolhido", confirmar_pela_imagem("daily", ["braw", "convertido"], 10.0, quadro),
       (None, {"braw": None, "convertido": 1.0}))
    ok("os dois legíveis: segue confirmando", confirmar_pela_imagem("daily", ["outro", "convertido"], 10.0, quadro)[0],
       "convertido")


def c4_arquivo_regravado(d: str) -> None:
    """C4 · o arquivo que mudou no mesmo caminho é medido de novo"""
    from drp import writer as W
    arq = mov(d + "/A.mov", "01:00:00:00", 24)
    ok("1ª leitura", (O.sondar(arq)["tc"], W._media_meta(arq)[0]), ("01:00:00:00", 24))
    mov(arq, "05:00:00:00", 96)
    getattr(sonda, "_VISTOS", {}).clear()                      # passou a validade
    ok("⭐ regravado: a duração e o TC novos", (O.sondar(arq)["tc"], W._media_meta(arq)[0], W._media_meta(arq)[2]),
       ("05:00:00:00", 96, "05:00:00:00"))
    getattr(sonda, "_VISTOS", {}).clear()
    with mock.patch.object(sonda.os, "stat", wraps=os.stat) as st:
        for _ in range(20):
            O.sondar(arq), W._media_meta(arq), W._formato_meta(arq), W._audio_meta(arq), sonda.ler(arq)
        n = sum(1 for c in st.call_args_list if c.args and c.args[0] == arq)
    ok("um `stat` por arquivo no pedido, não um por pergunta", n, 1)
    W._semear_offline({"/nao/existe/B.mov": {"fps": 24.0, "nb": 77, "tc": "02:00:00:00"}})
    ok("os metadados do Avid (mídia offline) ficam", W._media_meta("/nao/existe/B.mov"), (77, 24.0, "02:00:00:00"))


def c5_taxa_da_sequencia(d: str) -> None:
    """C5 · o som é autorado na taxa da sequência, não na do 1º master"""
    velha, _ = bin_avb(d, "velha", 24.0, {"PLANO": (F24, 480), "SOM": (24.0, 480)}, [("PLANO", 0, 24, 10), ("SOM", 24, 24, 0)])
    novos = bin_avb(d, "novos", 24.0, {"NOVO": (F24, 480)}, [])
    ms = _masters(velha)
    ordem = [ms["PLANO"], ms["SOM"]]
    _r, v = relinkar(d, velha, ordem, [MM.Casamento(master=ordem[0], arquivo="/o/PLANO.mov", metodo="nome_exato"),
                                      MM.Casamento(master=ordem[1], arquivo="/o/SOM.wav", metodo="nome_exato")], novos)
    ok("a premissa: o 1º master tem outra taxa", round(ordem[0].edit_rate, 3), 23.976)
    ok("som e vídeo recebem a da sequência", (v.get("fps_som"), v.get("fps_video")), (24.0, 24.0))


def c6_outra_taxa(d: str) -> None:
    """C6 · original de outra taxa não entra sozinho no Media Composer"""
    import relink as R
    velha, _ = bin_avb(d, "velha", F24, {"PLANO": (F24, 240)}, [("PLANO", 0, 24, 120)])
    m = _masters(velha)["PLANO"]
    m.tc_quadros = m.tc_fps = None                             # o TC é o do molde offline, não o de um plano
    org = os.path.normpath(mov(d + "/orig/PLANO.mov", "01:00:00:00", 600, "60000/1001"))

    def preparar(rota):
        t = R.Trabalho(rota=rota, bin_origem=velha, pastas=[d + "/orig"])
        with mock.patch.dict(sys.modules, {"ja_online": mock.Mock(classificar=lambda *a: {}),
                                           "sessao_receber": mock.Mock(masters_da_carta=lambda *a: [copy.copy(m)])}), \
                mock.patch("avb_bin.masters.masters_de_arquivo", lambda *a, **k: [copy.copy(m)]), \
                mock.patch("mapa_da_carta.consultar", lambda _m: {"achados": {}, "alertas": [], "cartas": 0}):
            R.preparar(t)
        return t.casamentos[0], t
    c, t = preparar("avb")
    ok("fica como sugestão, com as duas taxas no motivo",
       (c.arquivo, c.sugestao, "59,940" in c.motivo and "23,976" in c.motivo, t.decididos()), (None, org, True, {}))
    ok("a rota do Resolve (Carta) não muda", preparar("carta")[0].arquivo, org)
    # pelo caminho (banco, mapa) o índice não tem a taxa: a bin a tem
    novos = bin_avb(d, "novos", F24, {"NOVO": (F60, 600)}, [])
    cas = MM.Casamento(master=m, arquivo=org, metodo="caminho", confianca=1.0)
    ok("na bin: não reponta", "taxa diferente" in relinkar(d, velha, [m], [cas], novos)[0].get("recusou", ""), True)
    shutil.rmtree(d + "/ENT", ignore_errors=True)
    r = relinkar(d, velha, [m], [cas], novos, escolhas={m.mob_id: org})[0]
    ok("confirmado pelo editor: reponta, como sempre", _planos_da_bin(r["avb"]) if "avb" in r else r, [("NOVO", 120, 24)])


def _xmeml(d: str, leitura: dict) -> list[tuple]:
    from baselight import do_aaf
    saida = d + "/x.xml"
    do_aaf.escrever(leitura, saida, lambda _p: {"fps": 30.0, "dur_s": 1000, "tc": "01:00:00:00", "w": 1920, "h": 1080},
                    lambda s: f"/x/{s['clip_name']}.mov")
    return [(c.get("id"), c.findtext("name"), int(c.findtext("start")), int(c.findtext("end")))
            for c in ET.parse(saida).getroot().iter("clipitem")]


def _seg(nome, ini, dur, track=1, fps=30, **kw) -> dict:
    from aaf.parser import frames_to_tc
    return {"timeline_tc_in": frames_to_tc(ini, fps), "duration_frames": dur, "source_start_frames": 0, "track": track,
            "clip_name": nome, "disabled": False, "effects": [], **kw}


def c7_sequencia_drop_frame(d: str) -> None:
    """C7 · sequência drop-frame no Baselight: os planos no quadro certo, encostados"""
    from baselight import do_aaf, efeitos, mascaras
    import baselight_conform as BC
    tit = {"effects": [{"params": {"titulo": {"caixas": [{"texto": "FIM"}]}}}], "is_effect": True}
    segs = [_seg(f"P{i}", i * 1000, 1000, _premiere=True) for i in range(5)]
    leitura = {"timeline_fps": F30, "timeline_drop_frame": True, "timeline_start_tc": "01:00:00;00",
               "timeline_start_frames": 107892, "segments": segs + [_seg("T", 4000, 100, 2, **tit)]}
    ok("o xmeml", [x[2:] for x in _xmeml(d, leitura)], [(i * 1000, i * 1000 + 1000) for i in range(5)])
    xml = ET.parse(d + "/x.xml").getroot().find("sequence/timecode")
    ok("o TC inicial segue DF", (xml.findtext("displayformat"), xml.findtext("string"), xml.findtext("frame")),
       ("DF", "01:00:00;00", "107892"))
    ok("os títulos e os markers no mesmo quadro", (efeitos.titulos(leitura)[0]["inicio"], BC._inicio_na_timeline(segs[4], leitura),
                                                   efeitos._tc_ini(segs[4], leitura)), (4000, 4000, 4000))
    dec = {f"/x/P{i}.mov": {"caminho": f"/o/P{i}.mov", "fps": F30} for i in range(5)}
    ok("as máscaras", [v["ini"] for v in mascaras.planejar(leitura, dec, lambda s: f"/x/{s['clip_name']}.mov")["vid"]],
       [0, 1000, 2000, 3000, 4000])
    est = [_seg("E", 4000, 10, effects=[{"name": "Stabilize", "params": {}}])]
    ok("a estabilização", [x["inicio"] for x in do_aaf.estabilizacao_fora({**leitura, "segments": est})], [4000])


def c8_plano_desligado(d: str) -> None:
    """C8 · plano desligado: não vai ao Baselight, não cobre ninguém, não corta o vizinho no Resolve"""
    from baselight import do_aaf, efeitos, entrega
    from drp import writer as W
    segs = [_seg("V1", 0, 100), _seg("V2_MUDO", 0, 100, 2, disabled=True, effects=[{"name": "Stabilize", "params": {}}]),
            _seg("FIM", 100, 50)]
    leitura = {"timeline_fps": 30.0, "segments": segs}
    ok("o xmeml só com os ligados, com o índice de sempre", [x[:2] for x in _xmeml(d, leitura)],
       [("clipitem-0", "V1"), ("clipitem-2", "FIM")])
    ok("a conferência espera o visível", [os.path.basename(p["arquivo"]) for p in entrega.esperado(d + "/x.xml")],
       ["V1.mov", "FIM.mov"])
    ok("não esconde o de baixo", efeitos.escondidos(leitura, lambda s: s["clip_name"]), set())
    ok("nem gera aviso de estabilização", do_aaf.estabilizacao_fora(leitura), [])
    # Resolve: o dissolve entre um plano visível e um desligado é um fade; o visível não encolhe
    W.set_timeline_fps(24.0) if hasattr(W, "set_timeline_fps") else None
    trans = {"timeline_tc_in": "00:00:03:08", "duration_frames": 20, "cutpoint": 10, "is_transition": True, "track": 1}
    lig = _seg("A", 0, 100, fps=24)
    dur, ini, _i, depois, _fb, fade = W._transition_overrides(
        [lig, trans, _seg("B", 80, 100, fps=24, disabled=True)], {0: "/a", 2: "/b"})
    ok("Resolve: o vizinho desligado é vazio", (dur, ini, depois, list(fade)), ({}, {}, {}, [0]))
    dur, _s, _i, depois, _fb, fade = W._transition_overrides([lig, trans, _seg("B", 80, 100, fps=24)], {0: "/a", 2: "/b"})
    ok("Resolve: entre dois ligados segue o dissolve", (dur, list(depois), fade), ({0: 90, 2: 90}, [0], {}))


def c9_reserva_sem_daily(d: str) -> None:
    """C9 · o trecho sem o daily no disco, em 23,976 (a base do TC é nominal)"""
    from aaf.masters import Master
    org = mov(d + "/PLANO.mov", "01:00:00:00", 480)
    m = Master(nome="PLANO", mob_id="0" * 64, mob_id_urn="", duracao_frames=240, edit_rate=F24, tc_quadros=86400 + 120, tc_fps=24)
    t = MM._trecho_do_master(m, {"path": org})
    ok("acha o deslocamento", t and t["desloc_quadros"], 120)
    m.tc_fps = 30
    ok("outra base de TC: não prova nada", MM._trecho_do_master(m, {"path": org}), None)


def main() -> int:
    for f in (c1_os_tres_destinos, c1_na_duvida, c1_o_que_anda_junto, c1_no_media_composer, c2_drop_frame, c3_imagem_ilegivel,
              c4_arquivo_regravado, c5_taxa_da_sequencia, c6_outra_taxa, c7_sequencia_drop_frame, c8_plano_desligado,
              c9_reserva_sem_daily):
        caso(f)
    print(f"\n{casos - len(falhas)}/{casos} casos")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
