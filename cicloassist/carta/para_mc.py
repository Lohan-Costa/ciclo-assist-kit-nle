"""A C4 — a timeline da Carta no MEDIA COMPOSER (plano `docs/plano/2026-11-27-carta-bilateral/`, etapa 1).

Não há escritor novo: a timeline da Carta vira a LEITURA que a rota Premiere → Avid do Conformar já monta
(`modulos/conformar/plugins/media-composer/servico/prproj_avid.montar` ← `motor/avb_export/do_prproj.planejar`), com os
planos no formato do leitor do `.prproj` (`motor/prproj/leitura.py`, `_segmento`). O MC LINKA cada arquivo ("linka o
primeiro, injeta os irmãos"); a mídia que não está nesta máquina entra OFFLINE, à vista.

Duas camadas: `segmentos_da_timeline` (pura: os clipes da Carta → os planos, com quem diz o arquivo e a taxa de cada
mídia injetados — testável sem MC) e `leitura_da_carta` (a ligação com a Carta).

⬜ v1 (2026-11-27): cortes, entrada, trilhas, o CANAL do som, o clipe desligado, a velocidade (os campos do leitor do
Conformar, devolvidos como foram lidos) e o reformat. Ficam de fora, DITOS (`fora`): os efeitos.
✅ v2 (2026-11-27): as transições (dissolve) e o ganho do clipe.
"""

from __future__ import annotations

import sys
from fractions import Fraction
from pathlib import Path
from typing import Callable

#: ⛔ APOSENTADA (2026-12-10): a ordem do MC vem de `preferencia.ordem("mc")` — a OP-Atom PRIMEIRO, importada pelo
#: master (desde `95333b70` ela não se linka mais); sem ela, a mídia preferida do editor, linkada. Fica para quem importa.
ORDEM_PARA_O_MC = ("avid", "trabalho", "original")


def _tc(q: int, base: int) -> str:
    """O `frames_para_tc` do leitor do `.prproj` (`motor/prproj/leitura.py`), aqui sem importar o motor: pôr o motor do
    Conformar no caminho troca o pacote `tools` do app pelo dele (quebrou 2 testes do app em 2026-11-27)."""
    f = max(0, int(q))
    s, quadro = divmod(f, base)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h:02d}:{m:02d}:{s:02d}:{quadro:02d}"


_TAXAS = (23.976023976023978, 24.0, 25.0, 29.97002997002997, 30.0, 47.952047952047955, 48.0, 50.0,
          59.94005994005994, 60.0)


def _taxa_do_conform(vel: dict, fps: float) -> float | None:
    """A taxa da MÍDIA dita pelo conform, quando a Carta não a tem (a mídia offline, que não está na máquina): só o
    conform (classe native/conform, velocidade relativa 1) é timeline ÷ mídia — 23,976 ÷ 0,999 = 24. Arredondada à
    taxa padrão mais perto; longe de todas, None (2026-11-28: os efeitos sonoros offline da PRODA eram tratados como 23,976
    e o master offline nascia na taxa errada)."""
    razao = float(vel.get("razao") or 1.0)
    if not vel or vel.get("classe") not in ("native", "conform") or abs(float(vel.get("relativa") or 1.0) - 1.0) > 1e-3 \
            or abs(razao - 1.0) < 1e-6 or razao <= 0:
        return None
    bruta = float(fps) / razao
    perto = min(_TAXAS, key=lambda x: abs(x - bruta))
    return perto if abs(perto - bruta) < 0.01 else None


def segmentos_da_timeline(item: dict, arquivo_de: Callable[[str, bool, int], str | None],
                          taxa_de: Callable[[str], float | None],
                          nome_de: Callable[[str], str | None] = lambda _m: None,
                          gerenciado_de: Callable[[str], dict | None] = lambda _m: None) -> tuple[list[dict], dict[str, int]]:
    """(os planos, {o que ficou de fora: quantos}). `arquivo_de(midia, e_som, canal)` = o arquivo NESTA máquina (ou None:
    o plano vai assim mesmo, com o nome, e entra offline); `taxa_de(midia)` = a taxa da mídia (None = a da timeline)."""
    taxa = Fraction(str(item.get("fps") or "25"))
    fps, base = float(taxa), round(float(taxa))
    segs: list[dict] = []
    fora: dict[str, int] = {}

    def conta(o_que: str, n: int = 1) -> None:
        fora[o_que] = fora.get(o_que, 0) + n

    for tr in item.get("trilhas", []):
        audio, k = tr["tipo"] == "A", int(tr["k"])
        trilha = 1000 + k - 1 if audio else k
        # ⭐ v2: a TRANSIÇÃO no modelo do Avid, que o escritor lê (`translate`: o plano A vai até o FIM dela, ela recua a
        # posição pela duração, o B começa no INÍCIO dela). A Carta de origem Avid já guarda os planos assim; a de origem
        # Premiere (planos encostados) o `do_prproj.sobrepor_transicoes` sobrepõe. O escritor faz DISSOLVE: outro desenho
        # vira dissolve, DITO.
        for t in tr.get("transicoes", []):
            ini, fim = int(t["inicio_q"]), int(t["fim_q"])
            if fim <= ini:
                continue
            efeito = str(t.get("efeito") or "")
            if efeito and "dissolve" not in efeito.lower():
                conta("transição que vira dissolve")
            segs.append({"timeline_tc_in": _tc(ini, base), "timeline_tc_out": _tc(fim, base),
                         "duration_frames": fim - ini, "source_start_frames": 0, "source_fps": None,
                         "clip_name": "(transition)", "track": trilha, "is_transition": True, "is_gap": False,
                         "is_audio": audio, "is_effect": False, "disabled": False, "mob_id": None, "media_ref": None,
                         "cutpoint": int(t.get("corte_q", ini)) - ini, "effects": [], "transicao": efeito})
        if tr.get("sem_clipe"):
            conta("título ou efeito sem mídia", len(tr["sem_clipe"]))
        for c in tr.get("clipes", []):
            a, b = int(c["inicio_q"]), int(c["fim_q"])
            if b <= a:
                continue
            midia = c.get("midia") or ""
            canal = int(c.get("canal") or 1)
            arq = arquivo_de(midia, audio, canal)
            # a velocidade volta CAMPO A CAMPO como o leitor do Conformar a leu (`timeline.trilhas_de_segmentos` a guardou
            # assim): nada reinterpretado aqui. ⚠️ v1: medir no MC as de origem Avid × Premiere (as convenções do mapa).
            vel = c.get("velocidade") or {}
            # ⭐ v2: o GANHO do clipe pelo campo do leitor do `.prproj` (`volume_db`; o `do_prproj.ganho_de_clipe` faz o
            # Audio Gain, teto +12 dB). O ganho de DENTRO do subclipe toca junto no Avid: somado.
            ganho = float(c.get("ganho_db") or 0) + float(c.get("ganho_no_item_db") or 0)
            # o ganho VAI (acima); o AudioSuite TIME SHIFT também, como a velocidade do som (`velocidade.time_shift`)
            outros = [e for e in c.get("efeitos") or [] if e.get("categoria") != "gain"
                      and not (vel.get("time_shift") and e.get("nome") == "EFF_AUDIO_AS_PLUG_IN")]
            # ⭐ o efeito que entrou do Avid volta IGUAL (`bruto`, a "cópia fiel", autor 2026-11-28): o escritor o recria em
            # volta do clipe (`translate`, `efeitos_brutos`, de fora para dentro). Sem o bruto (Carta antiga, outro NLE),
            # fica fora e é dito.
            brutos = [e["bruto"] for e in outros if e.get("bruto")]
            if len(outros) > len(brutos):
                conta("efeito", len(outros) - len(brutos))
            fps_m = taxa_de(midia) or (_taxa_do_conform(vel, float(fps)) if audio else None) or fps
            # ⛔ o offline leva o NOME da mídia (o da referência), nunca o id interno da Carta: na PRODA_CORTE 23 masters
            # offline entraram na bin como "03e1e3f5…" (2026-11-27)
            nome = (arq or c.get("via") or nome_de(midia) or midia).rsplit("/", 1)[-1]
            segs.append({
                # ⛔ RELATIVO ao início da sequência (o TC de início vai à parte, em `inicio`): com o TC absoluto
                # o escritor punha 1 h de vazio antes do 1º plano e o MC recusava carregar ("missingTrack", 2026-11-27)
                "timeline_tc_in": _tc(a, base), "timeline_tc_out": _tc(b, base), "duration_frames": b - a,
                "source_start_frames": int(c.get("entrada_q") or 0), "fonte_exata": None, "source_fps": fps_m,
                # ⛔ o som é 1000 + n (A1 = 1000), a convenção do leitor do `.prproj` e do escritor
                # (`translate.tracks_from_segments` agrupa pelo NÚMERO): com A1 = 1 o som caía na trilha do V1 e o MC
                # recusava a sequência ("Sequence refers to non-existent track in clip", 2026-11-27)
                "clip_name": nome, "track": trilha, "mob_id": None, "source_slot_id": None,
                # `nome_da_midia`: o nome do CLIPE, para o offline em que o arquivo achado cai quando o MC o recusa
                # (`do_prproj.sem_master`; sem ele a LOCACAO 01-02 001 entrava como "O CRUZAMENA01….mxf", 2026-11-27)
                "media_ref": {"mob_name": nome, "url": "", "local_path": arq or f"/__carta_offline__/{midia}/{nome}",
                              "nome_da_midia": nome_de(midia),
                              "descriptor_type": "carta", "source_duration_frames": None,
                              "source_duration_secs": None, "source_fps": fps_m},
                "efeitos_brutos": brutos,
                "is_gap": False, "is_transition": False, "is_effect": False, "is_audio": audio,
                "canal_arquivo": canal if audio else None, "cutpoint": 0,
                "has_motion_effect": bool(vel), "motion_effect_type": vel.get("tipo"),
                "source_offset_map": vel.get("mapa") or [], "velocidade_fonte": None, "source_start_exato": None,
                "speed_ratio": vel.get("razao") or 1.0, "phase_offset": vel.get("fase") or 0,
                "motion_class": vel.get("classe") or "native", "conform_ratio": vel.get("conform") or 1.0,
                "relative_speed": vel.get("relativa") or 1.0, "speed_curve": vel.get("curva") or [],
                "speed_keyframes": [], "effects": [], "has_reframe": True,
                "reframe_mode": c.get("enquadramento") or "pillarbox", "retime": vel.get("retime"),
                "has_graphic_overlay": False, "is_never_visible": False, "disabled": bool(c.get("desligado")),
                "visible_tc_in": None, "visible_tc_out": None, "is_group_clip": False, "group_clip_name": None,
                "selector_alternates": [], "carta": {"midia": midia, "item": c.get("item")},
                **({"volume_db": ganho, "volume_kf": None} if audio and abs(ganho) > 0.05 else {}),
                # a mídia GERENCIADA (a forma `avid`): o MobID do master, para o Conformar referenciá-lo sem linkar
                **(gerenciado_de(midia) or {})})
    # a transição ANTES do plano que começa com ela (a ordem do leitor do `.prproj`: o escritor posiciona em fila)
    segs.sort(key=lambda d: (d["is_audio"], d["track"], d["timeline_tc_in"], not d["is_transition"]))
    return segs, fora


def leitura_da_carta(proj, item_id: str) -> tuple[dict, dict]:
    """(a análise que o `prproj_avid.montar` recebe, o relatório). O arquivo de cada mídia é o da Carta NESTA máquina,
    na ordem do MC (`preferencia.ordem`); o som pelo CANAL (a forma `avid` tem um arquivo por trilha)."""
    from . import itens as _itens
    from . import referencias as _refs
    from . import preferencia as _pref
    from .entrega_premiere import _forma_aqui, trilhas_do_master
    from .projeto import CartaErro
    item = next((d for _, d in _itens.todos(proj) if d["id"] == item_id), None)
    if item is None or not item.get("timeline"):
        raise CartaErro("não achei esta timeline no projeto")
    refs = {d["id"]: d for _, d in _refs.todas(proj)}
    cache: dict[str, tuple[str, list[str]] | None] = {}

    def arquivo_de(midia: str, audio: bool, canal: int) -> str | None:
        if midia not in cache:
            # ⭐ a OP-Atom PRIMEIRO (entra importada, pelo master); sem ela, a forma preferida, linkada (autor, 2026-12-10)
            cache[midia] = _forma_aqui(proj, midia, _pref.ordem("mc"))
        achou = cache[midia]
        if achou is None:
            return None
        forma, arqs = achou
        if forma == "avid":
            t = trilhas_do_master(arqs)
            return t.get(f"A{canal}" if audio else "V1") or (arqs[0] if arqs else None)
        return arqs[0] if arqs else None

    def taxa_de(midia: str) -> float | None:
        t = ((refs.get(midia) or {}).get("identidade") or {}).get("taxa")
        try:
            return float(Fraction(str(t))) if t else None
        except (ValueError, ZeroDivisionError):
            return None

    def gerenciado_de(midia: str) -> dict | None:
        """A OP-Atom do Avid MediaFiles: o master pelo MobID que a Carta guardou (`entrou_por.master`). O Conformar
        confere no índice da pasta e pede ao MC o master de verdade (`prproj_avid.gerenciados`/`trazer_gerenciados`)."""
        achou = cache.get(midia)
        if not achou or achou[0] != "avid":
            return None
        ref = refs.get(midia) or {}
        urn = (ref.get("entrou_por") or {}).get("master") or (ref.get("identidade") or {}).get("umid")
        return {"master_gerenciado": urn} if urn else None

    segs, fora = segmentos_da_timeline(item, arquivo_de, taxa_de, lambda m: (refs.get(m) or {}).get("nome"),
                                       gerenciado_de)
    taxa = Fraction(str(item.get("fps") or "25"))
    planos = [s for s in segs if not s["is_transition"]]
    offline = sum(1 for s in planos if s["media_ref"]["local_path"].startswith("/__carta_offline__/"))
    casamento = {s["media_ref"]["local_path"]: {"estado": "proprio", "original": s["media_ref"]["local_path"]}
                 for s in planos if not s["is_audio"] and not s["media_ref"]["local_path"].startswith("/__carta_offline__/")}
    analise = {"leitura": {"segmentos": segs, "fps": float(taxa), "nome": item["nome"],
                           "inicio": int(item.get("tc_inicio_q") or 0)},          # em QUADROS (o `build_avb`)
               "casamento": casamento, "sons": {},
               # ⭐ o master linkado leva o NOME DA CARTA, não o que o MC daria (o WAV: CENA/TAKE do BWF) (autor, 2026-12-10)
               "nomes_dos_masters": {s["media_ref"]["local_path"]: s["media_ref"]["nome_da_midia"] for s in planos
                                     if s["media_ref"].get("nome_da_midia")
                                     and not s["media_ref"]["local_path"].startswith("/__carta_offline__/")}}
    return analise, {"nome": item["nome"], "planos": len(planos), "transicoes": len(segs) - len(planos),
                                "offline": offline, "fora": fora}


#: O filho que MONTA (roda num processo limpo, só com o Conformar no caminho). Recebe a análise em JSON e devolve o
#: resultado numa linha `##RESULTADO##`; o andamento vem em linhas `##ANDAMENTO##`.
_FILHO = r"""
import json, sys
raiz, entrada = sys.argv[1], sys.argv[2]
sys.path[:0] = [raiz + "/plugins/media-composer/servico", raiz + "/motor", raiz]
sys.stdout.reconfigure(encoding="utf-8")
import prproj_avid
from avid import MediaComposer
p = json.load(open(entrada, encoding="utf-8"))
if p.get("mc2021"):                      # o MC 2021 (sem a API gRPC): as mesmas chamadas pelo núcleo do Assist (ARO)
    from avid.mc2021 import MediaComposer2021 as MediaComposer
def andamento(*a):
    print("##ANDAMENTO##" + json.dumps([str(x) for x in a], ensure_ascii=False), flush=True)
with MediaComposer() as mc:
    r = prproj_avid.montar(mc, p["analise"], p["pasta_projeto"], p["trabalho"], p["nome_bin"], p["nome"], andamento)
print("##RESULTADO##" + json.dumps(r, ensure_ascii=False, default=str), flush=True)   # as listas também (offline, falhas)
"""


def _e_o_2021() -> bool:
    """O MC aberto é o 2021 (sem a API gRPC)? Aí o filho monta pelo `MediaComposer2021` do Conformar, que pede cada
    operação ao núcleo deste serviço (`/nucleo/avid/aro/fazer`)."""
    try:
        from ..avid import mc2021
        return mc2021.e_o_2021()
    except Exception:  # noqa: BLE001 — sem saber, o gRPC de sempre
        return False


def montar_no_mc(proj, item_id: str, pasta_projeto: str, nome_bin: str, progresso=None, prazo: float = 1800) -> dict:
    """Escreve a timeline numa PASTA DO APP no projeto aberto do MC (`<nome_bin>/<…>_SEQ` + `_MIDIAS`), pela montagem da
    rota Premiere → Avid do Conformar. Devolve {bin_seq, bin_midias, relatorio, montagem}.

    ⛔⛔ A montagem roda num PROCESSO FILHO, só com o Conformar no caminho (2026-11-27). No processo do serviço ela
    esbarrou em TRÊS nomes repetidos, um de cada vez: o pacote `tools` (o do app × o do Conformar), o protobuf `mcapi`
    ("duplicate symbol", o cliente do app já carregado) e o pacote `media` (o motor do Sincronizar já no caminho:
    "No module named 'media.indexer'", no arrasto real). Remendar um a um não fecha a porta; o filho, sim."""
    analise, rel = leitura_da_carta(proj, item_id)
    return montar_analise(analise, rel, pasta_projeto, nome_bin, progresso, prazo)


def montar_analise(analise: dict, rel: dict, pasta_projeto: str, nome_bin: str, progresso=None,
                   prazo: float = 1800) -> dict:
    """A montagem de uma análise já lida (`leitura_da_carta`), no processo filho. Ver `montar_no_mc`."""
    import collections
    import json
    import subprocess
    import tempfile
    import threading
    raiz = Path(__file__).resolve().parents[2] / "modulos" / "conformar"
    trabalho = tempfile.mkdtemp(prefix="carta_para_mc_")
    entrada = Path(trabalho) / "entrada.json"
    entrada.write_text(json.dumps({"analise": analise, "pasta_projeto": pasta_projeto, "trabalho": trabalho,
                                   "nome_bin": nome_bin, "nome": rel["nome"], "mc2021": _e_o_2021()},
                                  ensure_ascii=False), encoding="utf-8")
    proc = subprocess.Popen([sys.executable, "-c", _FILHO, str(raiz), str(entrada)], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", cwd=trabalho)
    # nenhuma espera sem prazo (o MC pode parar num diálogo); a PRODA_CORTE (866 planos) levou 234 s e 568 s
    relogio = threading.Timer(prazo, proc.kill)
    relogio.start()
    fim: collections.deque[str] = collections.deque(maxlen=40)
    r = None
    try:
        for linha in proc.stdout:                    # stderr junto do stdout: nada fica sem leitor
            linha = linha.rstrip("\n")
            if linha.startswith("##RESULTADO##"):
                r = json.loads(linha[len("##RESULTADO##"):])
            elif linha.startswith("##ANDAMENTO##"):
                if progresso:
                    try:
                        progresso(*json.loads(linha[len("##ANDAMENTO##"):]))
                    except Exception:  # noqa: BLE001 — o andamento nunca derruba a montagem
                        pass
            else:
                fim.append(linha)
        proc.wait()
    finally:
        relogio.cancel()
    if r is None:
        raise RuntimeError("a montagem para o MC falhou (código %s): %s" % (proc.returncode, "\n".join(fim)[-1500:]))
    return {"bin_seq": f"{r['pasta']}/{r['bin']}.avb", "bin_midias": f"{r['pasta']}/{r['bin_midias']}.avb",
            "relatorio": rel, "montagem": r}
