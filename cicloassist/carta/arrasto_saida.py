"""ARRASTAR da janela da Carta para uma bin do Media Composer — o AAF como ENVELOPE (decisão do autor, 2026-11-27;
plano `docs/plano/2026-11-27-carta-bilateral/`; banco `plugins/avid-panel-sdk/arrastar.md`).

O arrasto entrega a BIN; a API entrega o CONTEÚDO:

1. `armar` — o editor apertou o botão sobre uma timeline: escreve um AAF MÍNIMO (uma sequência vazia com um NOME-SENHA)
   e devolve o caminho. A página o guarda em `window.cartaArrastoSaida`; a janela nativa (`arrasto_saida_mac.rs`) o lê
   no primeiro movimento e inicia o arrasto do ARQUIVO (o MC importa AAF solto na bin; `.avb` e o MobID do arrasto
   interno do MC, não — medido).
2. `soltou` — o MC importou o envelope: acha a bin pelo NOME (o MC dá MobID NOVO ao importar), COPIA para ela a
   sequência e os masters (`CopyBinItems`, mob_id em LISTA, caminhos ABSOLUTOS — senão "Completed" sem fazer nada),
   MOVE o envelope para a bin do app, devolve o nome à cópia ("…Copy.01") e ESCONDE os masters online (regra do autor:
   à vista só o offline). Roda numa thread; a página pergunta o `estado`.

⬜ O CONTEÚDO vem de `fonte(...)`: o escritor Carta → bin do MC (a C4) ainda não existe. Até lá só a FONTE DE TESTE
(`<dados>/carta/fonte_de_teste.json` = {"bin_seq", "bin_midias"}, relativos ao projeto aberto) completa — sem ela o
envelope é tirado da bin e o editor é avisado. Nunca fica um envelope vazio na bin do editor.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import threading
import time
import uuid
from pathlib import Path

log = logging.getLogger(__name__)

BIN_DOS_ENVELOPES = "CARTA ABERTA ENVELOPES"
#: a pasta de cada montagem no projeto do MC (+ HHMMSS) — só ASCII (ver `montar`)
PREFIXO_DE_TRABALHO = "CARTA ABERTA - "
VALIDADE_S = 30.0              # o armado vale enquanto o editor arrasta; depois disso não sai arrasto nenhum
PRAZO_DA_BIN_S = 30.0          # o MC importa o AAF depois do soltar: espera-se o envelope aparecer numa bin

_trava = threading.Lock()
_armado: dict = {}
_estado: dict = {"fase": "parado"}


class NaoPronto(Exception):
    """O conteúdo desta timeline ainda não pode ir ao MC (a C4)."""


def _pasta() -> Path:
    from ..servico import config
    p = Path(config.pasta()) / "carta" / "envelopes"
    p.mkdir(parents=True, exist_ok=True)
    return p


def escrever_envelope(arquivo: str | Path, senha: str, taxa: str = "24000/1001") -> None:
    """O AAF mínimo: uma `CompositionMob` com o nome-senha e 24 quadros de filler (medido: entra na bin, sem modal)."""
    import aaf2
    with aaf2.open(str(arquivo), "w") as f:
        comp = f.create.CompositionMob(senha)
        comp.usage = "Usage_TopLevel"
        f.content.mobs.append(comp)
        slot = comp.create_timeline_slot(edit_rate=taxa)
        seq = f.create.Sequence(media_kind="picture")
        seq.components.append(f.create.Filler("picture", 24))
        slot.segment = seq


#: o envelope armado para a MESMA timeline há menos que isto é devolvido de novo (a página o guarda 20 s)
REUSO_S = 20.0
_armando = threading.Lock()


def armar(raiz: str, ids: list[str], nome: str, taxa: str = "24000/1001") -> dict:
    """Escreve o envelope e o deixa ARMADO por `VALIDADE_S`. Devolve {arquivo, senha}.

    ⛔⛔ UM envelope por timeline (pilotado no Windows, 2026-11-30): a página arma ao PASSAR o mouse e de novo ao
    APERTAR; com o 1º pedido ainda a caminho, o 2º escrevia OUTRO envelope e trocava a senha procurada — o arrasto
    levou o `804F52` para a bin do MC, o serviço procurou o `6C03B8` e disse "nenhum NLE importou". Em fila, e o
    pedido repetido recebe o MESMO envelope."""
    with _armando:
        with _trava:
            if (_armado and _armado.get("raiz") == raiz and _armado.get("ids") == list(ids)
                    and _armado.get("nome") == nome and time.monotonic() - _armado["quando"] <= REUSO_S
                    and Path(_armado["arquivo"]).is_file()):
                return {"arquivo": _armado["arquivo"], "senha": _armado["senha"]}
        token = secrets.token_hex(3).upper()
        senha = f"{(nome or 'timeline')[:40]} · CARTA {token}"
        arq = _pasta() / f"envelope-{token}.aaf"
        escrever_envelope(arq, senha, taxa)
        with _trava:
            _armado.clear()
            _armado.update(arquivo=str(arq), senha=senha, raiz=raiz, ids=list(ids), nome=nome, quando=time.monotonic())
            _estado.clear()
            _estado.update(fase="armado", senha=senha)
        return {"arquivo": str(arq), "senha": senha}


def armado() -> dict:
    with _trava:
        if _armado and time.monotonic() - _armado["quando"] <= VALIDADE_S:
            return dict(_armado)
    return {}


def estado() -> dict:
    with _trava:
        return dict(_estado)


def _relatar(**k) -> None:
    with _trava:
        _estado.clear()
        _estado.update(k)
    # ⭐ o ERRO também por cima do NLE (2026-12-09): o editor soltou a timeline no Premiere/MC e está olhando para ELE; a
    #   faixa da Carta fica atrás (no Premiere 2026 a mídia entrou, a timeline não, e nada foi dito na frente dele)
    if k.get("fase") == "erro":
        from ..servico import andamento
        andamento.avisar_erro("A timeline não entrou" + (" no Premiere" if k.get("nle") == "premiere" else ""),
                              str(k.get("motivo") or "erro sem motivo"))


def _relatar_da_vigia(**k) -> None:
    """O relato da VIGIA (thread dela): nunca por cima de um estado FINAL. ⛔ (2026-12-10) a vigia que dizia um aviso logo
    depois do fim trocava o "feito" (ou o "erro") por "completando" — a página ficava esperando para sempre."""
    with _trava:
        if _estado.get("fase") in ("feito", "erro"):
            return
    _relatar(**k)


def fonte(raiz: str, ids: list[str], projeto_mc: str = "", progresso=None) -> dict:
    """De onde vem o CONTEÚDO: {"bin_seq", "bin_midias"} relativos ao projeto aberto do MC. A timeline da Carta escrita
    numa pasta do app pela montagem do Conformar (`para_mc.montar_no_mc`, a C4). A fonte de teste (o arquivo
    `<dados>/carta/fonte_de_teste.json`) ainda vale, para medir o arrasto sem montar."""
    from ..servico import config
    teste = Path(config.pasta()) / "carta" / "fonte_de_teste.json"
    if teste.is_file():
        return json.loads(teste.read_text(encoding="utf-8"))
    if not ids or not projeto_mc:
        raise NaoPronto("nada para levar (sem timeline ou sem o projeto do MC)")
    from . import para_mc, projeto
    proj = projeto.abrir(raiz)
    # ⛔⛔ Nome só ASCII (2026-11-30, MC 24.6 Windows): com o "·" o MC lê o caminho da bin como MacRoman e TODO `LinkFile`
    #    para a `_MIDIAS` falha com "Bin not found" — 30 mídias offline à vista com o arquivo no disco. A bin foi achada
    #    com o mesmo caminho sem o ponto médio. (No Mac 25.12 o "·" passava.)
    r = para_mc.montar_no_mc(proj, ids[0], projeto_mc, PREFIXO_DE_TRABALHO + time.strftime("%H%M%S"), progresso)
    return {**r}


def _bins_na_ordem(m) -> list[str]:
    """As bins ABERTAS (relativas ao projeto), na ordem em que vale procurar o envelope: primeiro as MODIFICADAS (a janela
    da bin ganha "* " no nome — a que acabou de receber o AAF), depois da mais nova para a mais velha (`Bin-N`).
    ⚠️ Medido (2026-11-27, MC 25.12): cada `GetListOfBinItems` custa ~0,75 s; varrer as 42 abertas levava 32 s, e com o
    caminho ABSOLUTO toda bin respondia "Bin is not open". Pelo asterisco, a primeira pergunta acha."""
    flags = [m._enum("GetBins", "request_flag", "BinType"), m._enum("GetBins", "request_flag", "OnlyOpen")]
    abertas = [m.caminho_relativo_da_bin(r.body.absolute_path) for r in m._fluxo("GetBins", request_flag=flags)
               if r.body.absolute_path]
    por_nome = {os.path.splitext(os.path.basename(b))[0]: b for b in abertas}
    modificadas, recentes = [], []
    try:
        janelas = [w for w in m._chamar("GetListOfWindows").body.windows if w.type == "Bins"]
        janelas.sort(key=lambda w: -int(str(w.id).rsplit("-", 1)[-1]) if str(w.id).rsplit("-", 1)[-1].isdigit() else 0)
        for w in janelas:
            nome = w.name[2:] if w.name.startswith("* ") else w.name
            if nome in por_nome:
                (modificadas if w.name.startswith("* ") else recentes).append(por_nome[nome])
    except Exception:  # noqa: BLE001 — sem a lista de janelas: todas, na ordem do MC
        pass
    vistas = set(modificadas + recentes)
    return modificadas + recentes + [b for b in abertas if b not in vistas]


def _achar_envelope(m, senha: str, prazo: float = PRAZO_DA_BIN_S):
    """(bin relativa, item) do envelope, ou (None, None) no prazo."""
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        for b in _bins_na_ordem(m):
            try:
                achado = [i for i in m.itens_da_bin(b, ("sequences",)) if i.nome == senha]
            except Exception:  # noqa: BLE001 — bin que o MC não lista agora: a próxima
                continue
            if achado:
                return b, achado[0]
            if time.monotonic() > fim:
                break
        time.sleep(0.5)
    return None, None


def _achar_envelope_2021(m, senha: str, desde: float, prazo: float = PRAZO_DA_BIN_S):
    """O `_achar_envelope` do MC 2021 (sem `GetBins`/`GetListOfWindows`): "Save All Bins" pelo canal interno e a senha
    procurada nas `.avb` gravadas DEPOIS do soltar (`desde`, relógio do sistema) — só a bin que recebeu o AAF muda, então
    a busca custa poucas leituras, por maior que seja o projeto. (bin relativa, item) ou (None, None) no prazo."""
    import avb
    from ..avid import aro
    from ..avid.mc2021 import para_api
    from ..avid.mcapi import ItemDeBin
    raiz = Path(m.projeto()["caminho"])
    fim = time.monotonic() + prazo
    vistas: dict[str, float] = {}
    while time.monotonic() < fim:
        try:
            aro.salvar()
        except Exception:  # noqa: BLE001 — o MC ocupado importando: a próxima volta salva
            pass
        for arq in raiz.rglob("*.avb"):
            if arq.name.startswith("._"):          # o AppleDouble do macOS no exFAT, não é bin
                continue
            try:
                quando = arq.stat().st_mtime
            except OSError:
                continue
            if quando < desde - 2 or vistas.get(str(arq)) == quando:
                continue
            vistas[str(arq)] = quando
            try:
                with avb.open(str(arq)) as f:
                    achado = next((str(x.mob_id) for x in f.content.mobs
                                   if x.mob_type == "CompositionMob" and x.name == senha), None)
            except Exception:  # noqa: BLE001 — bin no meio da gravação: a próxima volta relê
                vistas.pop(str(arq), None)
                continue
            if achado:
                rel = os.path.relpath(arq, raiz).replace(os.sep, "/")
                return rel, ItemDeBin(nome=senha, mob_id=para_api(achado), selecionado=False)
        time.sleep(1.0)
    return None, None


def volumes_montados(m) -> set[str]:
    """Os volumes de mídia que o MC vê nesta máquina (`GetMediaVolumeList`). ⛔ "Drive preenchido" NÃO é online: o master
    OFFLINE que a montagem cria mostra o Drive "AVB-MEDIA", um volume que não existe (medido 2026-11-27, MC 25.12 Mac —
    os 21 offline da PRODA_CORTE contavam como online e saíam OCULTOS da bin do editor)."""
    if getattr(m, "_volumes_montados", None) is None:
        try:
            m._volumes_montados = {v.name for r in m._fluxo("GetMediaVolumeList") for v in r.body.volumes}
        except Exception:  # noqa: BLE001 — sem a lista: ninguém conta como online (o offline à vista nunca se esconde)
            m._volumes_montados = set()
    return m._volumes_montados


def online_da_montagem(m, mids, f: dict) -> set[str]:
    """Os masters ONLINE da `_MIDIAS`. A montagem já sabe quais deixou online (`montagem.online_api`: o linkado, o
    autorado e o gerenciado trazido pelo MobID) — o offline é o que ELA escreveu. Perguntar ao MC custava um `GetMobInfo`
    por master (~0,7 s cada: ~75 s nos 106 da PRODA, 2026-11-28). Sem a lista (a fonte de teste), pergunta como antes:
    online = o Drive num volume montado (o offline do pyavb tem Drive "AVB-MEDIA")."""
    lista = (f.get("montagem") or {}).get("online_api")
    if lista is not None:
        return {i.mob_id for i in mids if i.mob_id in set(lista)}
    return {i.mob_id for i in mids if (m.colunas_do_mob(i.mob_id).get("Drive") or "").strip() in volumes_montados(m)}


def renomear_pela_carta(m, mids: list, f: dict) -> list:
    """⭐ O master linkado leva o NOME DA CARTA (autor, 2026-12-10): o que o MC criou no `LinkFile` fica com o nome dele
    na memória (o MP4 "A001_…" no lugar de "a001_…") mesmo com a bin regravada; renomeado pela API (`SetMobInfo`) ANTES
    da cópia — o master é o mesmo mob nas duas bins. `f["montagem"]["nomes_api"]` = {MobID da API: nome}. Devolve
    `mids` com os nomes novos."""
    import dataclasses
    nomes_api = (f.get("montagem") or {}).get("nomes_api") or {}
    out = []
    for i in mids:
        novo = nomes_api.get(i.mob_id)
        if novo and i.nome != novo:
            # ⛔ o nome é cosmético: um erro do MC aqui não pode derrubar a importação inteira (revisão de 10/12) —
            #   o master fica com o nome que tinha e o relatório diz
            try:
                m._chamar("SetMobInfo", _timeout=60, mob_id=i.mob_id,
                          column={"column_name": "Name", "column_value": novo})
            except Exception as e:  # noqa: BLE001 — qualquer falha da API vale o mesmo: não renomear
                f.setdefault("nomes_nao_trocados", []).append({"nome": i.nome, "carta": novo, "erro": str(e)[:200]})
                out.append(i)
                continue
            i = dataclasses.replace(i, nome=novo)
        out.append(i)
    return out


def completar(m, projeto: str, destino_abs: str, envelope, f: dict) -> dict:
    """Com o MC (`m`, `cicloassist.avid.mcapi.MediaComposer`) e a bin que recebeu o envelope. Sem envelope (`None`): o
    botão "Importar para o Media Composer" (`importar_avid`), que escreve na bin escolhida sem gesto nenhum."""
    import avb
    from ..avid.mc2021 import MediaComposer2021
    if isinstance(m, MediaComposer2021):
        return _completar_2021(m, projeto, destino_abs, envelope, f)
    projeto = projeto.rstrip("/") + "/"
    rel = os.path.relpath(destino_abs, projeto)
    for b in (f["bin_seq"], f["bin_midias"]):
        m._chamar("OpenBin", _timeout=60, bin_path=b)
    seqs = m.itens_da_bin(f["bin_seq"], ("sequences",))
    mids = m.itens_da_bin(f["bin_midias"], ("masterClips",))
    online = online_da_montagem(m, mids, f)
    mids = renomear_pela_carta(m, mids, f)
    m._chamar("CopyBinItems", _timeout=60, source_bin_path=projeto + f["bin_midias"], destination_bin_path=destino_abs,
              mob_id=[i.mob_id for i in mids])
    m._chamar("CopyBinItems", _timeout=60, source_bin_path=projeto + f["bin_seq"], destination_bin_path=destino_abs,
              mob_id=[i.mob_id for i in seqs])
    if envelope is not None:
        envelopes = projeto + BIN_DOS_ENVELOPES + ".avb"
        if not os.path.exists(envelopes):
            m._chamar("CreateBin", _timeout=60, folder_path="", bin_name=BIN_DOS_ENVELOPES)
        m._chamar("OpenBin", _timeout=60, bin_path=BIN_DOS_ENVELOPES + ".avb")
        m._chamar("MoveBinItems", _timeout=60, source_bin_path=destino_abs, destination_bin_path=envelopes,
                  mob_id=[envelope.mob_id])
    nomes = {i.nome for i in seqs}
    for i in m.itens_da_bin(rel, ("sequences",)):
        base = i.nome.rsplit(".Copy.", 1)[0]
        if ".Copy." in i.nome and base in nomes:
            m._chamar("SetMobInfo", _timeout=60, mob_id=i.mob_id, column={"column_name": "Name", "column_value": base})
    nomes_online = {i.nome for i in mids if i.mob_id in online}
    m._chamar("CloseBin", _timeout=60, bin_path=rel)
    time.sleep(1.5)
    ocultos = 0
    with avb.open(destino_abs) as fa:
        uid = fa.content.uid
        for it in fa.content.property_data.get("items") or []:
            mob = getattr(it, "mob", None)
            if mob is not None and getattr(mob, "mob_type", "") == "MasterMob" and mob.name in nomes_online:
                it.property_data["user_placed"] = False
                ocultos += 1
        fa.content.uid = uid
        fa.write(destino_abs + ".carta.parcial")
    os.replace(destino_abs + ".carta.parcial", destino_abs)
    m._chamar("OpenBin", _timeout=60, bin_path=rel)
    return {"bin": rel, "sequencias": len(seqs), "masters": len(mids), "ocultos": ocultos,
            "offline_a_vista": len(mids) - len(nomes_online), "nomes_nao_trocados": f.get("nomes_nao_trocados") or []}


def _hex(mob_id: str) -> str:
    return "".join(c for c in str(mob_id or "").lower().replace("urn:smpte:umid:", "") if c in "0123456789abcdef")[-64:]


def _completar_2021(m, projeto: str, destino_abs: str, envelope, f: dict) -> dict:
    """O `completar` no MC 2021 (sem a API gRPC, 2026-12-01): o MC MOVE (`aro.mover_clipes` = `BinWindow.MoveMob`) a
    sequência da `_SEQ` para a bin do editor, e ela leva junto, ESCONDIDOS, os masters de que depende (medido no 21.12.10)
    — no lugar do `CopyBinItems`: sem cópia, não há `.Copy.01` a renomear (o `SetMobInfo` que o 2021 não tem). Depois,
    com a bin FECHADA, o `.avb` diz o que o editor vê: o master OFFLINE à vista, o online escondido (a regra do autor).
    ⛔ Não se movem os masters à parte: o que já foi como dependência (escondido) sairia DUPLICADO (banco, aro-windows)."""
    import avb
    from ..avid import aro
    projeto = projeto.rstrip("/") + "/"
    rel = os.path.relpath(destino_abs, projeto).replace(os.sep, "/")
    destino = Path(destino_abs).stem
    seq_bin, mid_bin = projeto + f["bin_seq"], projeto + f["bin_midias"]
    with avb.open(seq_bin) as fs:
        achadas = [(it.mob.name, str(it.mob.mob_id)) for it in fs.content.property_data.get("items") or []
                   if getattr(it, "mob", None) is not None and getattr(it.mob, "mob_type", "") == "CompositionMob"
                   and it.property_data.get("user_placed", True)]
    seqs = [n for n, _u in achadas]
    with avb.open(mid_bin) as fm:
        mids = {_hex(str(x.mob_id)): x.name for x in fm.content.mastermobs()}
    if not seqs:
        raise RuntimeError(f"a montagem não deixou sequência na {f['bin_seq']}")
    lista = (f.get("montagem") or {}).get("online_api")
    online = {_hex(x) for x in lista} if lista is not None else set()
    r = aro.mover_clipes(seqs, Path(seq_bin).stem, destino)
    if not r.get("ok"):
        raise RuntimeError("o Media Composer não levou a timeline para a bin: "
                           + (r.get("erro") or "; ".join(x["erro"] for x in r.get("falhas") or []) or "sem motivo"))
    if envelope is not None:
        e = aro.mover_clipes([envelope.nome], destino, BIN_DOS_ENVELOPES)
        if not e.get("ok"):
            log.warning("o envelope ficou na bin %s: %s", destino, e)
    # a `_SEQ` de trabalho ficou VAZIA (a sequência saiu dela): fechada, não sobra janela de bin à toa na tela do editor
    try:
        m._chamar("CloseBin", _timeout=60, bin_path=f["bin_seq"])
    except Exception as e:  # noqa: BLE001 — cortesia: a timeline já está na bin do editor
        log.info("a _SEQ de trabalho ficou aberta: %s", e)
    m._chamar("CloseBin", _timeout=60, bin_path=rel)
    time.sleep(1.5)
    ocultos = visiveis = 0
    with avb.open(destino_abs) as fa:
        uid = fa.content.uid
        for it in fa.content.property_data.get("items") or []:
            mob = getattr(it, "mob", None)
            if mob is None or getattr(mob, "mob_type", "") != "MasterMob" or _hex(str(mob.mob_id)) not in mids:
                continue
            a_vista = _hex(str(mob.mob_id)) not in online
            it.property_data["user_placed"] = a_vista
            visiveis += a_vista
            ocultos += not a_vista
        fa.content.uid = uid
        fa.write(destino_abs + ".carta.parcial")
    os.replace(destino_abs + ".carta.parcial", destino_abs)
    m._chamar("OpenBin", _timeout=60, bin_path=rel)
    # ⭐ a timeline de volta ao Record: sair da `_SEQ` a tirou do monitor (medido no 21.12.10: o Record vazio)
    no_record = False
    try:
        no_record = bool(aro.carregar_no_record(achadas[0][1], destino))
    except Exception as e:  # noqa: BLE001 — a timeline está na bin; o monitor é cortesia
        log.warning("a timeline importada não voltou ao Record: %s", e)
    return {"bin": rel, "sequencias": len(seqs), "masters": len(mids), "ocultos": ocultos,
            "offline_a_vista": visiveis, "no_record": no_record}


def _tirar_envelope(m, projeto: str, destino_abs: str, envelope) -> None:
    from ..avid.mc2021 import MediaComposer2021
    if isinstance(m, MediaComposer2021):
        from ..avid import aro
        r = aro.mover_clipes([envelope.nome], Path(destino_abs).stem, BIN_DOS_ENVELOPES)
        if not r.get("ok"):
            log.warning("o envelope ficou na bin %s: %s", Path(destino_abs).stem, r)
        return
    envelopes = projeto.rstrip("/") + "/" + BIN_DOS_ENVELOPES + ".avb"
    if not os.path.exists(envelopes):
        m._chamar("CreateBin", _timeout=60, folder_path="", bin_name=BIN_DOS_ENVELOPES)
    m._chamar("OpenBin", _timeout=60, bin_path=BIN_DOS_ENVELOPES + ".avb")
    m._chamar("MoveBinItems", _timeout=60, source_bin_path=destino_abs, destination_bin_path=envelopes,
              mob_id=[envelope.mob_id])


def _envelope_no_premiere(senha: str):
    """(id da sequência-envelope, {caminho, nodeId, raiz} da bin onde ela caiu) se o PREMIERE importou o envelope, ou
    None (Premiere fechado, a ponte fora, ainda não chegou). O Premiere importa o AAF como uma sequência com o
    nome-senha (medido 2026-11-29, 23.6: "C07 · CARTA 8DF901", vazia)."""
    try:
        from ..nle.premiere import ponte
        seqs = (ponte.chamar("cicloSequencias", "", prazo=10.0) or {}).get("sequencias") or []
        alvo = next((x for x in seqs if x.get("nome") == senha), None)
        if alvo is None:
            return None
        itens = (ponte.chamar("cicloArvore", prazo=60.0) or {}).get("itens") or []
    except Exception:  # noqa: BLE001 — o Premiere fechado ou ocupado: o MC pode ser o destino
        return None
    env = next((x for x in itens if x.get("nome") == senha and x.get("especie") == "sequencia"), None)
    caminho = (env or {}).get("bin") or ""
    if not caminho:
        return alvo["id"], {"caminho": "", "nodeId": "", "raiz": True}
    pasta = next((x for x in itens if x.get("especie") == "bin"
                  and ((x.get("bin") + "/" + x["nome"]) if x.get("bin") else x["nome"]) == caminho), None)
    return alvo["id"], {"caminho": caminho, "nodeId": (pasta or {}).get("id") or "", "raiz": False}


def _trabalhar(a: dict) -> None:
    """Depois da soltura: o envelope é procurado nos DOIS NLEs (a janela nativa só sabe que o alvo aceitou) — o
    Premiere (decisão do autor, 2026-11-29: o arrasto para o Premiere entregava a sequência VAZIA) ou o Media Composer."""
    t0 = time.monotonic()
    soltou_em = time.time()
    fim = t0 + PRAZO_DA_BIN_S
    _relatar(fase="procurando", senha=a["senha"])
    m = None
    try:
        from ..avid.mcapi import MediaComposer
        m = MediaComposer().__enter__()
    except Exception:  # noqa: BLE001 — o MC fechado: só o Premiere pode ser o destino
        m = None
    # ⛔⛔ MEDIDO (2026-11-30, MC 24.6 Windows, Premiere FECHADO, 56 bins abertas): o envelope estava na bin e o serviço
    #    disse "nenhum NLE importou". (1) A ponte do Premiere fechado espera o prazo dela (10 s) a cada volta; (2) a busca
    #    no MC, com 3 s por volta, RECOMEÇAVA da primeira bin — com ~0,8 s por bin, nunca passava das primeiras; (3) o 24.6
    #    não tem `GetListOfWindows` (a bin com "*" primeiro): a do arrasto era a 40ª+ (achada em 49 s). Agora o Premiere só
    #    é perguntado se o processo está vivo; sem ele, a busca no MC corre a lista INTEIRA; e o prazo cresce com as bins.
    try:
        from .. import premiere_app as _premiere_app
        premiere_vivo = _premiere_app.processo_vivo()
    except Exception:  # noqa: BLE001
        premiere_vivo = True
    from ..avid.mc2021 import MediaComposer2021
    e_2021 = isinstance(m, MediaComposer2021)
    if m is not None and not e_2021:
        try:
            fim = max(fim, t0 + 20.0 + 1.0 * len(_bins_na_ordem(m)))
        except Exception:  # noqa: BLE001 — sem a lista, o prazo de sempre
            pass
    try:
        while time.monotonic() < fim:
            if premiere_vivo:
                pr = _envelope_no_premiere(a["senha"])
                if pr is not None:
                    _trabalhar_premiere(a, pr[0], pr[1], t0)
                    return
            if m is not None:
                try:
                    prazo = 3.0 if premiere_vivo else max(3.0, fim - time.monotonic())
                    rel, env = (_achar_envelope_2021(m, a["senha"], soltou_em, prazo) if e_2021
                                else _achar_envelope(m, a["senha"], prazo=prazo))
                except Exception:  # noqa: BLE001 — a próxima volta tenta de novo; o motivo vai ao log (calado escondia)
                    log.warning("a busca do envelope no Media Composer falhou", exc_info=True)
                    rel, env = None, None
                if rel:
                    _trabalhar_mc(a, m, rel, env, t0)
                    return
            time.sleep(0.7)
        _relatar(fase="erro", motivo=f"nenhum NLE importou a timeline arrastada em {int(time.monotonic() - t0)} s "
                                     "(nem o Media Composer nem o Premiere)")
    except Exception as e:  # noqa: BLE001 — a frase vai ao editor
        log.exception("o arrasto para fora falhou")
        _relatar(fase="erro", motivo=str(e))
    finally:
        if m is not None:
            try:
                m.__exit__(None, None, None)
            except Exception:  # noqa: BLE001
                pass


def _trabalhar_premiere(a: dict, seq_id: str, destino: dict, t0: float) -> None:
    from ..nle.premiere import avisos as _avisos_pr
    bin_ = destino.get("caminho") or "raiz do projeto"
    with _avisos_pr.vigiando("importar", lambda frase, fracao=None, *_: fracao is None and _relatar_da_vigia(
            fase="completando", nle="premiere", etapa=frase, bin=bin_)):
        _trabalhar_premiere_vigiado(a, seq_id, destino, t0)


def _trabalhar_premiere_vigiado(a: dict, seq_id: str, destino: dict, t0: float) -> None:
    """O envelope caiu no PREMIERE: ele sai (nunca fica sequência vazia no projeto do editor) e a timeline entra NA BIN
    onde ele caiu, pelo mesmo caminho do botão "Importar para o Premiere" (`importar_premiere.importar_timeline`)."""
    from . import importar_premiere, itens, diario
    from .projeto import abrir
    from ..nle.premiere import ponte
    try:
        ponte.chamar("cicloApagarSequencia", seq_id, "", prazo=60.0)
    except Exception:  # noqa: BLE001 — o envelope fica; a timeline ainda entra, e é dito
        log.warning("não consegui tirar o envelope do Premiere")
    proj = abrir(a["raiz"])
    item = next((d for _, d in itens.todos(proj) if d["id"] in a["ids"] and d.get("timeline")), None)
    if item is None:
        _relatar(fase="erro", nle="premiere", motivo="a timeline arrastada não está mais na Carta")
        return
    _relatar(fase="montando", nle="premiere", bin=destino.get("caminho") or "raiz do projeto")
    # ⭐ como TAREFA (2026-11-29): a janela de espera por cima do Premiere e a fração do `importSequences` valem aqui
    from ..servico import andamento
    with andamento.rodando("arrasto" + uuid.uuid4().hex[:12], "Trazendo a timeline para o Premiere"):
        rel = importar_premiere.importar_timeline(
            proj, item, ponte.chamar, destino=destino,
            relatar=lambda etapa: _relatar(fase="completando", nle="premiere",
                                           etapa=importar_premiere.ROTULOS_DOS_PASSOS.get(etapa, etapa),
                                           bin=destino.get("caminho") or "raiz do projeto"))
    esc = rel.get("escrita") or {}
    diario.acrescentar(proj, {"fato": "importado", "item": item["id"], "nle": "premiere", "por": "arrasto",
                              "projeto_nle": rel.get("editor"), "bin": rel.get("bin"), "clipes": esc.get("clipes"),
                              "merged": esc.get("merged"), "subclipes": esc.get("subclipes"),
                              "offline": esc.get("offline"), "offline_no_lugar": esc.get("itens_offline") or [],
                              "fora": esc.get("fora"), "premiere": rel.get("premiere"),
                              "quadro": rel.get("quadro")})
    _relatar(fase="feito", nle="premiere", segundos=round(time.monotonic() - t0, 1),
             bin=destino.get("caminho") or "raiz do projeto", clipes=esc.get("clipes"), merged=esc.get("merged"),
             subclipes=esc.get("subclipes"), sequencias=1)


def _trabalhar_mc(a: dict, m, rel: str, env, t0: float) -> None:
    from ..avid import avisos as _avisos
    with _avisos.vigiando("importar", lambda frase, *_: _relatar_da_vigia(fase="montando", bin=rel, etapa=frase)):
        _trabalhar_mc_vigiado(a, m, rel, env, t0)


def _trabalhar_mc_vigiado(a: dict, m, rel: str, env, t0: float) -> None:
    projeto = m.projeto()["caminho"]
    destino = projeto.rstrip("/") + "/" + rel
    try:
        _relatar(fase="montando", bin=rel)
        f = fonte(a["raiz"], a["ids"], projeto)
    except Exception as e:  # noqa: BLE001 — ⛔ nunca fica envelope vazio na bin do editor
        _tirar_envelope(m, projeto, destino, env)
        _relatar(fase="erro", motivo=str(e), bin=os.path.relpath(destino, projeto))
        if not isinstance(e, NaoPronto):
            log.exception("a montagem para o MC falhou")
        return
    _relatar(fase="completando", bin=os.path.relpath(destino, projeto))
    r = completar(m, projeto, destino, env, f)
    _relatar(fase="feito", segundos=round(time.monotonic() - t0, 1), fora=(f.get("relatorio") or {}).get("fora"),
             offline=(f.get("relatorio") or {}).get("offline"), **r)
    log.info("arrasto para a bin: %s", r)


def soltou() -> dict:
    """O arrasto terminou SOBRE um alvo que aceitou (a janela nativa avisa a página, que chama aqui)."""
    a = armado() or {}
    with _trava:
        _armado.clear()
    if not a:
        return {"ok": False, "motivo": "nada armado (o arrasto passou do prazo)"}
    threading.Thread(target=_trabalhar, args=(a,), name="carta-arrasto-bin", daemon=True).start()
    return {"ok": True, "senha": a["senha"]}
