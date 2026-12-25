"""Premiere → Avid pelo .prproj (organograma aprovado pelo autor em 2026-10-25,
https://claude.ai/artifact/CzvNCD3DH88HHXh5aa8SYj).

O Media Composer está aberto desde o início e só RECEBE um .prproj — o Premiere nem precisa existir na máquina; não há
troca de NLE no meio. A entrega é a mesma do relink (`relink_avb.aplicar`), organizada numa pasta do projeto:

    <nome>/
      <nome>_MIDIAS.avb   os masters: vídeo linkado pelo MC (um por assinatura) e irmãos injetados, áudio injetado,
                          e o que não foi achado como master OFFLINE (à vista: é o que o editor procura ou ignora)
      <nome>_SEQ.avb      a sequência traduzida e, OCULTOS, os masters que ela usa (sem eles a timeline sai offline —
                          banco, `protocolos/avb/escrita.md`)

A ordem (motor: `avb_export/do_prproj.py`): os masters ANTES da sequência — a posição de cada plano do .prproj está nos
quadros do arquivo, e só o master linkado tem a taxa de verdade.
"""

from __future__ import annotations

import logging
import os
import random
import tempfile
import time
from pathlib import Path

from avid.acoes import Acoes
from relink import Progresso

log = logging.getLogger("delapraca.prproj_avid")


def id_da_chave(chave: str) -> str:
    """Um MobID sintético (32 hex) por chave de master do plano — o relink indexa os masters por MobID
    (`aaf.masters.chave_mob`), e a chave é um caminho."""
    import hashlib

    return hashlib.sha1(str(chave).encode("utf-8")).hexdigest()[:32]


def masters_do_prproj(analise: dict) -> tuple[list, dict]:
    """O plano do .prproj como `aaf.masters.Master` — o LEITOR da rota `prproj` do relink, como `masters_da_carta`:
    um por arquivo da sequência. O achado pela análise entra com `caminho_conhecido` (o degrau "caminho" do matcher);
    o não achado é procurado pelo NOME nas pastas indicadas, como qualquer master. Devolve `(masters, {mob_id: chave})`
    — a chave volta no aplicar (`montar(decididos=…)`)."""
    from collections import Counter

    from aaf.masters import Master
    from avb_export import do_prproj

    plano = do_prproj.planejar(analise)
    usos: Counter = Counter()
    audio: dict[str, bool] = {}
    uso: dict[str, int] = {}
    origem: dict[str, str] = {}
    for s in plano["segmentos"]:
        k = s.get("mob_id")
        if not k or s.get("is_gap") or s.get("is_transition") or s.get("is_effect"):
            continue
        usos[k] += 1
        audio[k] = audio.get(k, True) and bool(s.get("is_audio"))
        uso[k] = max(uso.get(k, 0), int(s.get("source_start_frames") or 0) + int(s.get("duration_frames") or 0))
        origem.setdefault(k, (s.get("media_ref") or {}).get("local_path") or "")
    masters, ids = [], {}
    for k in usos:
        mid = id_da_chave(k)
        achado = not str(k).startswith(do_prproj.OFFLINE)
        arq = k if achado else str(k)[len(do_prproj.OFFLINE):]
        m = Master(nome=Path(arq.replace("\\", "/")).stem, mob_id=mid, mob_id_urn=mid, e_audio=audio[k],
                   segmentos=usos[k], uso_frames=uso[k], usa_imagem=not audio[k])
        m.origem = origem[k][:1024]
        if achado:
            m.caminho_conhecido = k
        masters.append(m)
        ids[mid] = k
    return masters, ids


def _marcar(mc, seq: str, marcas: list[dict]) -> int:
    """Os marcadores amarelos na sequência entregue; devolve quantos entraram. Polimento: o que falha se registra e a
    entrega segue (memória `o-trabalho-caro-nao-pode-morrer-no-acessorio`)."""
    from sessao_export import mob_id_da_api

    n = 0
    for m in marcas:
        try:
            mc.marcar(mob_id_da_api(seq), m["quadro"], m["nota"], "Yellow", m["trilha"])
            n += 1
        except Exception as e:  # noqa: BLE001
            log.warning("o marcador em %s (V%s) não entrou: %s", m["quadro"], m["trilha"], e)
            break
    return n


def _api_de(mob_ids) -> set[str]:
    """Os MobIDs do pyavb (`str(mob.mob_id)`) na forma da API do MC; o que não converte fica de fora."""
    from sessao_export import mob_id_da_api

    saida = set()
    for x in mob_ids or ():
        try:
            saida.add(mob_id_da_api(str(x)))
        except Exception:  # noqa: BLE001 — sem a forma da API, o `completar` pergunta ao MC como antes
            pass
    return saida


def _hex_da_urn(urn: str) -> str:
    return str(urn or "").lower().replace("urn:smpte:umid:", "").replace(".", "").replace("-", "")


def na_avid_mediafiles(arq: str) -> bool:
    """O arquivo está DENTRO de uma pasta `Avid MediaFiles` (de qualquer volume)."""
    return "avid mediafiles" in [x.lower() for x in Path(str(arq).replace("\\", "/")).parts]


def gerenciados(plano: dict) -> dict:
    """{arquivo: URN do master} dos planos de MÍDIA GERENCIADA: o segmento traz `master_gerenciado` (a URN que a Carta
    guardou da bin do Avid) E o índice da pasta (`msmFMID.pmr`) lista o arquivo sob ESSE master. Esses não se linkam:
    `trazer_gerenciados` pede ao MC o master de verdade (o MESMO MobID) a partir da pasta de mídia. ⛔ Por quê: o
    `LinkFile` RECUSA a OP-Atom que o próprio MC criou ("cannot be linked", `ErrorType` 66 — 8 arquivos da PRODA_CORTE
    pela Carta, 2026-11-27), e linkar 85 OP-Atom custava minutos. O que o índice não confirma segue pelo link."""
    from avb_export import do_prproj
    from media import pmr

    indices: dict[str, dict[str, str]] = {}
    achados: dict[str, str] = {}
    for s in plano["segmentos"]:
        urn, arq = s.get("master_gerenciado"), s.get("mob_id")
        # ⛔⛔ (autor, 2026-12-10) NADA de dentro de uma `Avid MediaFiles` vai ao `LinkFile`: o MC grava um `<arquivo>.aaf`
        #    ao lado de cada MXF que linka (o `MSP_MXF Plug-In`) — arquivo que não é OP-Atom DENTRO da pasta de mídia, e
        #    um deles caiu no V-001, que é só leitura. A OP-Atom de lá vem SEMPRE pelo master do índice (ou do arquivo),
        #    mesmo sem a URN da Carta (a timeline que veio do Premiere, C3)
        if not arq or arq in achados or str(arq).startswith(do_prproj.OFFLINE):
            continue
        if not urn and not na_avid_mediafiles(str(arq)):
            continue
        pasta = os.path.dirname(str(arq))
        if pasta not in indices:
            indices[pasta] = {n: _hex_da_urn(m) for n, _e, m in pmr.ler_registros(os.path.join(pasta, "msmFMID.pmr"))}
        nome = os.path.basename(str(arq))
        if nome not in indices[pasta]:
            # ⭐ O `.pmr` fica para trás (o da `98_SFX…` listava 30 de 84): o master lido do PRÓPRIO arquivo. MEDIDO
            #   (2026-11-30, MC 24.6 Windows): os 4 masters de som com acento no nome (Brühe, Doppler…, SALÃO
            #   DRONE) não estavam no índice, iam ao `LinkFile` — que recusa caminho com acento — e o `CreateClips`
            #   os traz com o MobID certo. PRODA_CORTE: 7 → 0 offline.
            m, _essencia = pmr._ler_do_arquivo(Path(str(arq)))
            indices[pasta][nome] = _hex_da_urn(m) if m else ""
        if urn and indices[pasta].get(nome) == _hex_da_urn(urn):
            achados[str(arq)] = urn
        elif not urn and indices[pasta].get(nome):
            achados[str(arq)] = indices[pasta][nome]
    return achados


def _criar_clipes(mc, destino: str, pasta: str, arqs: list[str]) -> None:
    """Os masters dos arquivos `arqs` (OP-Atom de `pasta`, já no `Avid MediaFiles`) na bin `destino` (relativa, ABERTA).

    Nos MCs com a API: `CreateClipsFromAvidMediaFilesFolder`. ⭐ No MC 2021 (sem ela, 2026-12-01): um AAF de MASTERS
    (`pyaaf2 link_external_mxf`: o master ganha o UMID de material do MXF, os canais do mesmo clipe num master só — a
    operação 5 do ensaio, `cicloassist/avid/importar_opatom.py`) importado por dentro (`aro.importar`). Diferente do
    `CreateClips`, só entra o master de cada arquivo — nenhum "que sobra"."""
    if mc.tem("CreateClipsFromAvidMediaFilesFolder") or not hasattr(mc, "importar"):
        mc._chamar("CreateClipsFromAvidMediaFilesFolder", _timeout=120, bin_path=destino, media_folder_path=pasta,
                   media_file_path=[os.path.basename(a) for a in arqs])
        return
    # ⛔ a trava 1 da operação 5 (31/10, um crash do MC): MXF mais novo que o `msmMMOB.mdb` da pasta (ou pasta sem ele)
    #    ainda não foi indexado, e o master nasceria apontando para um mob de arquivo sem `data_offset` — vão pelo link
    mdb = os.path.join(pasta, "msmMMOB.mdb")
    if not os.path.isfile(mdb) or any(os.path.getmtime(a) > os.path.getmtime(mdb) for a in arqs):
        raise RuntimeError(f"a pasta {pasta} ainda não foi indexada pelo Media Composer")
    import aaf2

    aaf = Path(tempfile.mkdtemp(prefix="ciclo_masters_")) / "masters.aaf"
    with aaf2.open(str(aaf), "w") as f:
        for a in arqs:
            f.content.link_external_mxf(str(a))
    mc.importar([str(aaf)], destino, prazo=180.0)


def trazer_gerenciados(mc, achados: dict, destino: str, p) -> tuple[dict, list, set]:
    """Os masters da mídia gerenciada na `_MIDIAS` (`destino`, relativa, ABERTA) pelo `CreateClipsFromAvidMediaFilesFolder`
    — uma chamada por pasta, com a pasta em caminho ABSOLUTO e os arquivos só pelo NOME (medido no MC 25.12 Mac,
    2026-11-27: a pasta relativa ao volume dá "Media file folder doesn't exist"; os 5 canais do C11 P1-T002 viraram UM
    master com o MobID da bin de origem, em 1 s). ⛔ Ele traz TODO master do banco de mídia que usa os arquivos pedidos,
    não só o da Carta: um arquivo deu 2 masters, e a PRODA_CORTE deu 931 (17 versões do mesmo clipe sobre os mesmos
    arquivos) — o terceiro valor são os que SOBRAM, que `_so_os_pedidos` tira da `_MIDIAS`. Devolve ({arquivo: MobID},
    [arquivos que não vieram: vão pelo link], {hex dos masters que sobram})."""
    from avb.mobid import MobID

    por_pasta: dict[str, list[str]] = {}
    for arq in achados:
        por_pasta.setdefault(os.path.dirname(arq), []).append(arq)
    for k, (pasta, arqs) in enumerate(sorted(por_pasta.items())):
        p("trazendo a mídia do Avid", k, len(por_pasta), os.path.basename(pasta))
        try:
            _criar_clipes(mc, destino, pasta, arqs)
        except Exception as e:  # noqa: BLE001 — a pasta que falha vai pelo link
            log.warning("o MC não trouxe os clipes de %s (%s): vão pelo link", pasta, e)
    na_bin = set()
    for _ in range(10):                                    # o MC cria os masters logo depois de responder
        na_bin = {_hex_da_urn(i.mob_id) for i in mc.itens_da_bin(destino, ("masterClips",))}
        if all(_hex_da_urn(u) in na_bin for u in achados.values()):
            break
        time.sleep(0.5)
    faltam = {arq: urn for arq, urn in achados.items() if _hex_da_urn(urn) not in na_bin}
    if faltam:
        na_bin |= _pelas_outras_copias(mc, faltam, destino, p)
    mapa, voltam = {}, []
    pedidos = {_hex_da_urn(u) for u in achados.values()}
    for arq, urn in achados.items():
        h = _hex_da_urn(urn)
        if h in na_bin:
            mapa[arq] = MobID("urn:smpte:umid:" + ".".join(h[i:i + 8] for i in range(0, 64, 8)))
        else:
            voltam.append(arq)
    return mapa, voltam, na_bin - pedidos


def _pelas_outras_copias(mc, faltam: dict, destino: str, p) -> set:
    """Os masters que o `CreateClips` NÃO trouxe pelos arquivos pedidos, tentados pelas OUTRAS CÓPIAS do mesmo master no
    `Avid MediaFiles` (o índice de todas as pastas e volumes, `pmr.indice_de`). Devolve os hex na bin depois.

    ⛔⛔ MEDIDO (2026-11-30, MC 24.6 Windows, PRODA_CORTE pela Carta): três masters de som (LOCACAO 01-02/001, 47 SFX-LAB,
    29 SFX-AMBIENTE) têm DOIS conjuntos de arquivos com o MESMO MobID (`0100000001` e `MXF/1`; dois em `MXF/2`). Pela cópia
    que a Carta guardou o `CreateClips` respondia Completed e não criava nada — o banco de mídia do MC associa o master à
    OUTRA cópia —, o arquivo caía no `LinkFile`, que recusa OP-Atom ("cannot be linked"): 6 offline à vista. Pela outra
    cópia o master veio, com o MobID certo, nos três."""
    from media import pmr

    try:
        leitura = pmr.indice_de(pmr.raizes_de_midia())
    except Exception as e:  # noqa: BLE001 — sem o índice, segue como antes (pelo link)
        log.warning("sem o índice das mídias do Avid para as outras cópias (%s)", e)
        return set()
    por_hex = {_hex_da_urn(u): arqs for u, arqs in leitura.por_master.items()}
    na_bin: set = set()
    for k, (arq, urn) in enumerate(sorted(faltam.items())):
        h = _hex_da_urn(urn)
        # ⚠️ só os ARQUIVOS já pedidos ficam de fora, não a pasta: a outra cópia do 29 SFX-AMBIENTE está na MESMA `MXF/2`
        ja = {os.path.normcase(os.path.normpath(x)) for x in faltam}
        por_pasta: dict[str, list[str]] = {}
        for outro in por_hex.get(h) or []:
            if os.path.normcase(os.path.normpath(outro)) not in ja and os.path.isfile(outro):
                por_pasta.setdefault(os.path.dirname(outro), []).append(outro)
        for pasta, arqs in sorted(por_pasta.items()):
            p("trazendo a mídia do Avid por outra cópia", k, len(faltam), os.path.basename(arq))
            try:
                _criar_clipes(mc, destino, pasta, arqs)
            except Exception as e:  # noqa: BLE001
                log.warning("o MC não trouxe %s pela cópia em %s (%s)", os.path.basename(arq), pasta, e)
                continue
            for _ in range(6):
                na_bin = {_hex_da_urn(i.mob_id) for i in mc.itens_da_bin(destino, ("masterClips",))}
                if h in na_bin:
                    break
                time.sleep(0.5)
            if h in na_bin:
                log.info("master %s trazido pela outra cópia em %s", h[-12:], pasta)
                break
    return na_bin


def _so_os_pedidos(fm, sobram: set) -> int:
    """Tira da `_MIDIAS` aberta (`fm`) os masters que o `CreateClips` trouxe sem ser pedidos (`sobram`, hex) e o que só
    eles usam. Devolve quantos masters saíram."""
    from relink_avb import _alcancaveis

    if not sobram:
        return 0
    itens = fm.content.property_data.get("items") or []
    fora = [it.mob for it in itens if getattr(it, "mob", None) is not None
            and getattr(it.mob, "mob_type", "") == "MasterMob" and _hex_da_urn(str(it.mob.mob_id)) in sobram]
    if not fora:
        return 0
    lixo = set().union(*(_alcancaveis(fm, m) for m in fora))
    ficam = [it.mob for it in itens if getattr(it, "mob", None) is not None and it.mob not in fora]
    usados = set().union(*(_alcancaveis(fm, m) for m in ficam)) if ficam else set()
    lixo -= usados
    fm.content.property_data["items"] = [it for it in itens
                                         if str(getattr(getattr(it, "mob", None), "mob_id", "")) not in lixo]
    if getattr(fm.content, "_mob_dict", None):
        fm.content._mob_dict = {k: x for k, x in fm.content._mob_dict.items() if str(k) not in lixo}
    return len(fora)


def montar(mc, analise: dict, pasta_projeto: str, pasta_trabalho: str, nome_bin: str, nome_seq: str,
           progresso: Progresso | None = None, decididos: dict | None = None, ids: dict | None = None,
           reescalar: dict | None = None) -> dict:
    """A análise do .prproj (`tools.prproj_para_drt.analisar`) → as duas bins no projeto aberto, a `_SEQ` aberta e a
    timeline no Record. Devolve o resumo.

    `decididos` (`{mob_id: arquivo}` do relink, `Trabalho.decididos()`) + `ids` (`{mob_id: chave}`,
    `masters_do_prproj`): a lista de mídias manda — o arquivo escolhido vira o master; o master que não está nos
    decididos (ignorado, não achado) entra OFFLINE no lugar. Sem eles, vale a análise como está.

    `reescalar` (`{caminho do projeto: fator}`, o que o editor aceitou na oferta da escala de outra mídia): como no
    Resolve — a escala × fator, e todo suspeito com um marcador amarelo (`do_prproj.ajustar_escalas`)."""
    from avb.mobid import MobID
    from avb_bin import audio as avb_audio
    from avb_bin import percurso as avb_percurso
    from avb_bin import visibilidade as avb_vis
    from avb_export import do_prproj, media_bin
    from avb_export.merge import materialize, serialize
    from avb_export.reader import topen
    from relink_avb import (_alcancaveis, _record_pela_api, esperar_bin_estabilizar, juntar_na_midias,
                            trazer_video)

    p = progresso or Progresso()
    acoes = Acoes(mc)
    plano = do_prproj.planejar(analise)
    if ids is not None:
        do_prproj.redirecionar(plano, {ids[mid]: (decididos or {}).get(mid) for mid in ids})
    # a mídia GERENCIADA indexada pelo MC não se linka: o MC traz o master dela (`gerenciados`, `trazer_gerenciados`)
    externos = gerenciados(plano)
    devolver = {arq: (plano["video"].pop(arq, None), plano["audio"].pop(arq, None)) for arq in externos}
    marcas = do_prproj.ajustar_escalas(plano, analise, reescalar)
    marcas += do_prproj.marcas_de_duvida(plano, analise)
    fps = plano["fps"]
    pedidos = {"video": len(plano["video"]), "audio": len(plano["audio"]), "ausentes": len(plano["ausentes"]),
               # o mesmo arquivo como imagem e som é UM master (a lista de mídias conta assim)
               "arquivos": len(set(plano["video"]) | set(plano["audio"]) | set(plano["ausentes"])),
               "gerenciados": len(set(externos.values()))}
    if not (plano["video"] or plano["audio"] or plano["ausentes"] or externos):
        raise ValueError("a sequência não tem plano com mídia — nada a montar")

    raiz = Path(pasta_projeto)
    projeto = Path((mc.projeto() or {}).get("path") or raiz)
    pasta = raiz / nome_bin
    pasta.mkdir(parents=True, exist_ok=True)
    try:
        sub = os.path.relpath(pasta, projeto)
    except ValueError:
        sub = nome_bin
    sub = "" if sub in (".", "") else sub.replace("\\", "/")
    nome_midias, nome_seq_bin = f"{nome_bin}_MIDIAS", f"{nome_bin}_SEQ"
    midias, seq = pasta / f"{nome_midias}.avb", pasta / f"{nome_seq_bin}.avb"

    # ── 1) a _MIDIAS, criada PELO MC (ele precisa conhecê-la para o LinkFile), e o VÍDEO nela ──────────────────
    p("preparando a bin", 0, 1, nome_midias)
    acoes.criar_bin(nome_midias, sub)
    destino = f"{sub}/{midias.name}" if sub else midias.name    # ⛔ relativo ao projeto (relink_avb.aplicar)
    mapa_gerenciado, voltam, sobram = trazer_gerenciados(mc, externos, destino, p) if externos else ({}, [], set())
    for arq in voltam:                                         # o que o MC não trouxe: volta ao plano…
        v0, a0 = devolver[arq]
        if v0 is not None:
            plano["video"][arq] = v0
        if a0 is not None:
            plano["audio"][arq] = a0
    # …mas o de dentro de uma `Avid MediaFiles` NUNCA vai ao link nem ao áudio injetado: fica OFFLINE, dito (autor)
    proibidos = {a for a in list(plano["video"]) + list(plano["audio"]) if na_avid_mediafiles(a)}
    v = trazer_video(mc, acoes, {a: a for a in plano["video"] if a not in proibidos}, destino, midias, projeto,
                     (str(midias),), pasta_trabalho, nome_bin, fps, p)
    falhas = list(v["falhas"]) + [
        {"arquivo": a, "erro": "OP-Atom da Avid MediaFiles que o MC não trouxe pelo master: fica OFFLINE "
                               "(arquivo de dentro da Avid MediaFiles nunca se linka)"} for a in sorted(proibidos)]

    # ── 2) o ÁUDIO injetado (o LinkFile do BWF abre o modal "Audio Start-Time Options") ─────────────────────────
    bin_audio = Path(pasta_trabalho) / f"{nome_bin} (audio).avb"
    r_audio = {"clipes": 0, "mapa": {}, "pulados": [], "sem_template": [], "esticados": [], "curtos_demais": []}
    audio_livre = {a: x for a, x in plano["audio"].items() if a not in proibidos}
    if audio_livre:
        r_audio = avb_audio.autorar_masters(sorted(audio_livre), str(bin_audio), fps=fps, minimos=audio_livre,
                                            progresso=lambda feito, tot, n: p("preparando o áudio", feito, tot, n))
        for nome, erro in r_audio["pulados"]:
            falhas.append({"arquivo": nome, "erro": erro})

    # ── 3) o que não virou master fica OFFLINE no lugar (nunca vazio) ─────────────────────────────────────────
    mapa = {**v["mapa"], **{a: m for a, m in r_audio["mapa"].items() if m}, **mapa_gerenciado}
    sem = [a for a in list(plano["video"]) + list(plano["audio"]) if a not in mapa]
    do_prproj.sem_master(plano, sem)
    specs, _handle = do_prproj.specs_offline(plano)
    om = media_bin.build_offline_masters(specs, tempfile.mkdtemp(prefix="offline_", dir=pasta_trabalho), fps=fps) \
        if specs else {}

    # ── 4) a _MIDIAS completa (a do MC + o injetado + o offline) ──────────────────────────────────────────────
    p("montando as bins", 0, 1, nome_bin)
    uid_midias, uid_seq = random.getrandbits(63), random.getrandbits(63)
    midias_novo = midias.with_name(midias.name + ".novo")
    with topen(str(midias)) as fm:
        juntar_na_midias(fm, str(bin_audio) if r_audio["clipes"] else None, v["r_video"], v["reaproveitar"],
                         uid_midias, nome_midias)
        tem = {str(m.mob_id) for m in fm.content.mobs}
        for cbin, _nome, _hex in om.values():
            with topen(cbin) as fo:
                for m in fo.content.mobs:
                    if str(m.mob_id) not in tem:
                        # o som só com o conform: o offline na taxa da MÍDIA (`media_bin.spec_do_offline`)
                        fm.content.add_mob(materialize(fm, media_bin.spec_do_offline(cbin, m)))
                        tem.add(str(m.mob_id))
        sobraram = _so_os_pedidos(fm, sobram)
        from relink_avb import _bin_ref

        for m in fm.content.mastermobs():
            if m.attributes is not None:
                m.attributes["_ORG_BIN"] = _bin_ref(fm, uid_midias, nome_midias)
        por_texto = {str(m.mob_id): m for m in fm.content.mobs}
        mob_hex = {}
        for chave, novo in mapa.items():
            m = por_texto.get(str(novo))
            if m is not None:
                mob_hex[chave] = m.mob_id.bytes_le.hex()
        online = {str(por_texto[str(n)].mob_id) for n in mapa.values() if str(n) in por_texto}
        # ⭐ o master LINKADO/AUTORADO leva o nome que a origem deu à mídia (`analise["nomes_dos_masters"]`, {arquivo:
        #   nome}; a Carta manda, autor 2026-12-10): sem isso o WAV entrava como CENA/TAKE do BWF (`PRODUCAO-A -
        #   05-04/001`) e não como na Carta. Nunca o gerenciado (o master do MC, trazido pelo MobID); sem a chave, nada muda
        nomes = analise.get("nomes_dos_masters") or {}
        renomeados, nomes_pyavb = 0, {}
        for arq, novo in {**v["mapa"], **{a: m for a, m in r_audio["mapa"].items() if m}}.items():
            m, nome = por_texto.get(str(novo)), nomes.get(arq)
            if m is not None and nome and m.name != nome:
                m.name = nome
                renomeados += 1
            if m is not None and nome:
                # ⚠️ o master que o MC CRIOU no LinkFile ele guarda na memória com o nome dele: o arquivo renomeado não
                #   basta (medido 2026-12-10, o MP4 da cena 04 voltou "A001_…"). Quem copia para a bin do editor
                #   renomeia pela API (`SetMobInfo`, `arrasto_saida.completar`)
                nomes_pyavb[str(m.mob_id)] = nome
        # a _MIDIAS mostra os masters (o offline é o que o editor procura)
        for it in fm.content.property_data.get("items") or []:
            it.property_data["user_placed"] = avb_percurso.e_master(getattr(it, "mob", None))
        fm.content.uid = uid_midias
        fm.write(str(midias_novo))
    os.replace(midias_novo, midias)
    offline_hex = {k: h for k, (_c, _n, h) in om.items() if h}

    # ── 5) a sequência, sobre a _MIDIAS; a _SEQ fica só com ela e o que ela usa (oculto) ───────────────────────
    p("traduzindo a sequência", 0, 1, nome_seq)
    bruta = Path(pasta_trabalho) / f"{nome_seq_bin} (bruta).avb"
    r_seq = do_prproj.montar_sequencia(plano, str(midias), str(bruta), nome_seq, mob_hex, offline_hex)
    if r_seq.get("leaks_filled"):   # B009: o plano sem master vira vazio — o painel avisa; o log guarda
        log.warning("%d plano(s) sem master na bin viraram vazio na timeline", r_seq["leaks_filled"])
    seq_novo = seq.with_name(seq.name + ".novo")
    with topen(str(bruta)) as f:
        alvo = next(m for m in f.content.mobs if m.property_data.get("mob_type_id") == 1 and m.name == nome_seq)
        manter = _alcancaveis(f, alvo)
        itens = f.content.property_data.get("items") or []
        f.content.property_data["items"] = [it for it in itens
                                             if str(getattr(getattr(it, "mob", None), "mob_id", "")) in manter]
        if getattr(f.content, "_mob_dict", None):
            f.content._mob_dict = {k: x for k, x in f.content._mob_dict.items() if str(k) in manter}
        alvo.mob_id = MobID.new()
        seq_entregue = str(alvo.mob_id)
        try:
            r_vis = avb_vis.ajustar(f, alvo, online)
            avb_vis.garantir_monitor(f, alvo)
            for it in f.content.property_data.get("items") or []:     # na _SEQ, master online nenhum à vista
                if avb_percurso.e_master(getattr(it, "mob", None)) and str(it.mob.mob_id) in online:
                    it.property_data["user_placed"] = False
        except Exception as e:  # noqa: BLE001 — polimento nunca custa a entrega
            log.warning("não consegui ajustar a visibilidade (%s)", e, exc_info=True)
            r_vis = {"visiveis": 0, "ocultos": 0, "erro": str(e)}
        f.content.uid = uid_seq
        f.write(str(seq_novo))
    os.replace(seq_novo, seq)
    esperar_bin_estabilizar(seq, quietos=2, limite_s=10)

    # ── 6) entregar: a _SEQ aberta, a timeline no Record ───────────────────────────────────────────────────────
    p("abrindo no Media Composer", 0, 1, nome_seq_bin)
    aberta = no_record = no_source = False
    try:
        mc.abrir_bin(str(seq))
        aberta = True
    except Exception as e:  # noqa: BLE001
        log.warning("a bin foi gravada mas não abriu sozinha (%s): %s", e, seq)
    if aberta:
        try:
            from sessao_export import mob_id_da_api

            time.sleep(3)
            monitor = "Record" if _record_pela_api(mc) else "Source"
            mc.carregar_no_monitor([mob_id_da_api(seq_entregue)], monitor)
            no_record, no_source = monitor == "Record", monitor == "Source"
        except Exception as e:  # noqa: BLE001
            log.warning("a timeline entregue não foi para o Record (%s)", e)
    marcados = _marcar(mc, seq_entregue, marcas) if aberta else 0

    resultado = {
        "bin": nome_seq_bin, "bin_midias": nome_midias, "pasta": nome_bin, "avb": str(seq),
        "aberta_no_mc": aberta, "no_record": no_record, "no_source": no_source,
        "pedidos": pedidos,
        # os números que o cartão do relink já mostra
        "masters_pedidos": pedidos["arquivos"],
        "masters_online": len(mapa),
        # os masters ONLINE da _MIDIAS, no MobID da API: quem copia para a bin do editor (a Carta, `completar`) esconde
        # estes sem perguntar ao MC master por master (`GetMobInfo`: ~0,7 s cada, ~75 s na PRODA, 2026-11-28)
        "online_api": sorted(_api_de(online)),
        # a mídia GERENCIADA trazida pelo MC (o master com o MobID da origem, sem LinkFile)
        "pelo_mobid": len({str(m) for m in mapa_gerenciado.values()}), "sobraram": sobraram,
        # os planos da timeline que apontam para um master online (o "N clipes na timeline" do cartão)
        "segmentos_cobertos": sum(1 for x in plano["segmentos"] if x.get("mob_id") in mob_hex
                                  and not (x.get("is_gap") or x.get("is_transition") or x.get("is_effect"))),
        "video_pelo_link": len(v["linkado"]), "video_injetado": len(v["r_video"]["mapa"]),
        "video_reaproveitado": len(v["reaproveitar"]), "audio_autorado": r_audio["clipes"],
        "audio_sem_template": r_audio["sem_template"], "offline": len(om), "offline_planos": sorted(specs),
        "falhas": falhas, "clipes_visiveis": r_vis["visiveis"], "clipes_ocultos": r_vis["ocultos"],
        "sequencia": {k: r_seq.get(k) for k in ("name", "length", "tracks", "leaks_filled")},
        # B009: o que o Premiere tinha e o .avb não leva (o resumo da análise fala do Resolve)
        "efeitos_fora": do_prproj.efeitos_fora_do_avid(plano),
        # B109: escala digitada para outra mídia / proporção de outro arquivo — a tela pede para conferir
        "de_outra_midia": do_prproj.de_outra_midia(plano, analise),
        "reescalados": sum(1 for m in marcas if "ajustada" in m["nota"]), "marcadores": marcados,
        "masters_renomeados": renomeados,
        "nomes_api": {a: n for x, n in nomes_pyavb.items() for a in _api_de([x])},
    }
    if resultado["efeitos_fora"]:
        log.warning("efeitos do Premiere que não foram para o Avid: %s", resultado["efeitos_fora"])
    p("pronto", 1, 1, "")
    log.info("prproj → Avid montado: %s", resultado)
    return resultado
