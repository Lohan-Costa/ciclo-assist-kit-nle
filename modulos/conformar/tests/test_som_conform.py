"""O som de TAXA MISTA volta ao MC como o Avid o tem, e o fade de som na borda do vazio volta (autor, 2026-11-28).

Rodar:

    .venv/bin/python tests/test_som_conform.py        (Windows: .venv-win/Scripts/python)

- som só com o conform (a fonte a 24 numa timeline de 23,976, nenhuma velocidade do editor): o ADAPTADOR do MC
  (`EFF_TIMEWARP.AUDIO_TIME_WARP` 1000/1001), nunca um AudioSuite Time Shift (58 a mais na PRODA_CORTE pela Carta);
- o clipe de dentro com o comprimento que o MC grava: ⌈(S + duração) / razão⌉ − início, com S o ponto em quadros da
  timeline (os 30 adaptadores da PRODA_CORTE, 30/30);
- master na taxa da timeline (o autorado, o offline): o clipe simples; velocidade de verdade: o caminho de antes;
- o fade para o vazio e a partir do vazio sem segmento de vazio na lista (a Carta): reconhecido pelo TEMPO.
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "motor"), str(RAIZ)]

from avb_export import translate as T  # noqa: E402

casos, falhas = 0, []


def ok(nome, obtido, esperado):
    global casos
    casos += 1
    passou = obtido == esperado
    print(f"  {'✓' if passou else '✗'} {nome}" + ("" if passou else f": {obtido!r} ≠ {esperado!r}"))
    if not passou:
        falhas.append(nome)


def som(inicio, dur, entrada, S=None, rel=1.0, classe="native"):
    return {"has_motion_effect": True, "motion_class": classe, "relative_speed": rel, "speed_ratio": 1000 / 1001,
            "speed_curve": [[-(entrada if S is None else S), 0.0]], "duration_frames": dur, "source_start_frames": entrada}


def main() -> int:
    T.set_origem("premiere", 24000 / 1001)
    T.set_master_er({"M24": 24.0, "M23": 24000 / 1001})
    e = T._som_conform(som(0, 285, 1870, S=1869), "M24", 1870, 285, 1)
    ok("o adaptador do MC (1000/1001), não um Time Shift", (e[0], e[1]), ("awarp", [1000, 1001]))
    ok("o de dentro na taxa do master, com o comprimento do MC (285 → 287)", (e[2][2], e[2][3]), (("clip", "M24", 1870, 287, 1), 24.0))
    ok("…e o caso comum (370 → 371)", T._som_conform(som(0, 370, 37), "M24", 37, 370, 1)[2][2][3], 371)
    ok("sem o S, ⌈duração / razão⌉", T._som_conform({**som(0, 1114, 81), "speed_curve": []}, "M24", 81, 1114, 1)[2][2][3], 1116)
    ok("master na taxa da timeline: o clipe simples", T._som_conform(som(0, 117, 77), "M23", 77, 117, 1),
       ("clip", "M23", 77, 117, 1))
    ok("velocidade do editor (50 %): não é conform", T._som_conform(som(0, 100, 0, rel=0.5, classe="creative"), "M24", 0, 100, 1),
       None)

    T.set_master_er({})
    tc = lambda q: "00:%02d:%02d:%02d" % (q // (24 * 60), q // 24 % 60, q % 24)
    clipe = lambda q, d: {"timeline_tc_in": tc(q), "duration_frames": d, "is_transition": False, "is_gap": False,
                          "is_effect": False, "disabled": False, "mob_id": "A", "clip_name": "a", "source_start_frames": 0,
                          "source_slot_id": 1, "source_fps": 24000 / 1001, "is_audio": True}
    trans = lambda q, d: {"timeline_tc_in": tc(q), "duration_frames": d, "is_transition": True, "cutpoint": 0,
                          "is_gap": False, "is_audio": True}
    # fade-out do 1º (termina em 100, a transição em 96), vazio, fade-in do 2º (começa em 200)
    linha = T._position_row([clipe(0, 100), trans(96, 4), trans(200, 10), clipe(200, 50)], {"A": "A"}, {}, "sound", 24000 / 1001)
    tipos = [x[0] for x in linha]
    ok("o fade para o vazio e o fade a partir do vazio voltam", tipos.count("trans"), 2)
    ok("…com o vazio entre eles", tipos, ["clip", "trans", "gap", "trans", "clip"])
    pos = 0
    for x in linha:
        if x[0] == "trans":
            pos -= x[3]
        else:
            if x[0] == "clip" and x[3] == 50:
                ok("o 2º som cai no quadro dele (200)", pos, 200)
            pos += x[3]
    # o OFFLINE do som só com o conform nasce na taxa da MÍDIA (2026-11-28)
    import tempfile
    import avb
    from avb_export import do_prproj, media_bin
    from avb_export.merge import materialize
    from avb_export.reader import topen
    seg = {**clipe(0, 285), **som(0, 285, 1870, S=1869), "mob_id": "offline:/x/SFX", "source_fps": 24.0,
           "source_start_frames": 1870}
    plano = {"segmentos": [seg], "fps": 24000 / 1001, "ausentes": {"offline:/x/SFX": "SFX"}, "video": {}, "audio": {}}
    specs, h = do_prproj.specs_offline(plano)
    d = specs["offline:/x/SFX"]
    ok("o offline do som só com conform nasce a 24", d.get("fps"), 24.0)
    ok("…com o comprimento em quadros da mídia (+1 de guarda)", d["master_len"], 1870 + 286 + 1)
    om = media_bin.build_offline_masters(specs, tempfile.mkdtemp(), fps=24000 / 1001)
    cbin = om["offline:/x/SFX"][0]
    novo = avb.open()
    with topen(cbin) as fo:
        for m in fo.content.mobs:
            novo.content.add_mob(materialize(novo, media_bin.spec_do_offline(cbin, m)))
    taxas = {round(float(t_.component.edit_rate), 3) for m in novo.content.mobs for t_ in m.tracks}
    ok("na bin de mídia: master, arquivo e fita a 24 (como o MC grava um som a 24)", taxas, {24.0})
    seg2 = dict(seg, has_motion_effect=False)
    specs2, _h = do_prproj.specs_offline({**plano, "segmentos": [seg2]})
    ok("sem o conform: na taxa da timeline, como sempre", specs2["offline:/x/SFX"].get("fps"), None)
    print(f"{casos - len(falhas)}/{casos} casos")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
