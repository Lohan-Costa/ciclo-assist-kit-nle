"""O "Importar para o Media Composer" da Carta (plano `docs/plano/2026-11-27-carta-bilateral/`, a C4): a GARANTIA do
arrasto (autor: o ideal é arrastar para a bin; o botão com o pop-up é o caminho que sempre funciona).

O pop-up pergunta ONDE: uma bin do projeto aberto (a sugerida é a que o editor mexeu por último) ou uma bin NOVA. O
conteúdo é o mesmo do arrasto — a montagem do Conformar numa pasta do app (`arrasto_saida.fonte`) copiada para a bin
escolhida, com os masters online ocultos e os offline à vista (`arrasto_saida.completar`, sem envelope).
"""

from __future__ import annotations

import os
import re
import threading
import time
import uuid

from . import arrasto_saida as _saida

#: As bins que são do APP, não do editor: a pasta de cada montagem e a bin dos envelopes ficam fora da lista
_DO_APP = re.compile(r"^(CARTA ABERTA [·-] \d{6}/|" + re.escape(_saida.BIN_DOS_ENVELOPES) + r"\.avb$)")   # "·" = as antigas


def _relativa(projeto: str, absoluto: str) -> str:
    return os.path.relpath(absoluto, projeto).replace(os.sep, "/")


def bins() -> dict:
    """{projeto, bins: [relativas, em ordem alfabética], sugerida: a aberta que o editor mexeu por último (ou "")}."""
    from ..avid.mcapi import MediaComposer
    with MediaComposer() as m:
        projeto = m.projeto()["caminho"]
        todas = sorted((_relativa(projeto, b) for b in m.bins()), key=str.casefold)
        todas = [b for b in todas if not _DO_APP.match(b)]
        try:
            ordem = [b for b in _saida._bins_na_ordem(m) if not _DO_APP.match(b)]
        except Exception:  # noqa: BLE001 — sem a ordem das janelas (o MC 2021): a gravada por último no disco
            ordem = sorted(todas, key=lambda b: -_gravada_em(projeto, b))[:1]
    return {"projeto": projeto, "bins": todas, "sugerida": ordem[0] if ordem else ""}


def _gravada_em(projeto: str, rel: str) -> float:
    try:
        return os.path.getmtime(os.path.join(projeto, rel))
    except OSError:
        return 0.0


def nome_de_bin_nova(nome: str) -> str:
    """O nome que o editor digitou, sem o que o sistema de arquivos ou o MC recusam."""
    limpo = re.sub(r'[\\/:*?"<>|]+', " ", str(nome or "")).strip().strip(".")
    return re.sub(r"\s+", " ", limpo)[:80]


def importar(raiz: str, item_id: str, bin_rel: str = "", nova: str = "", progresso=None) -> dict:
    """Leva a timeline `item_id` da Carta `raiz` à bin `bin_rel` (relativa ao projeto aberto do MC) ou a uma bin `nova`
    na raiz do projeto. Devolve o que o `completar` diz + a montagem (planos, offline, o que ficou de fora)."""
    from ..avid import avisos as _avisos
    from ..avid.mcapi import MediaComposer

    def relatar(frase, _fracao=None, _detalhe=""):
        if progresso:
            progresso(frase)

    # ⭐ a VIGIA dos avisos do MC durante a operação inteira (autor, 2026-11-30): o conhecido é respondido, o desconhecido
    #    é dito no andamento — antes a API ficava calada até um prazo estourar
    with _avisos.vigiando("importar", relatar) as vigia, MediaComposer() as m:
        r = _importar(m, raiz, item_id, bin_rel, nova, progresso)
    if vigia.feitos:
        r["avisos_respondidos"] = vigia.feitos
    if vigia.desconhecido:
        r["aviso_desconhecido"] = vigia.desconhecido
    return r


def _importar(m, raiz: str, item_id: str, bin_rel: str, nova: str, progresso) -> dict:
    """O corpo do `importar` (com o MC aberto e a vigia dos avisos ligada)."""
    projeto = m.projeto()["caminho"].rstrip("/") + "/"
    if nova:
        nome = nome_de_bin_nova(nova)
        if not nome:
            raise ValueError("dê um nome à bin nova")
        if os.path.exists(projeto + nome + ".avb"):
            raise ValueError(f"já existe uma bin “{nome}” no projeto: escolha-a na lista ou dê outro nome")
        m._chamar("CreateBin", _timeout=60, folder_path="", bin_name=nome)
        bin_rel = nome + ".avb"
    if not bin_rel:
        raise ValueError("escolha a bin")
    if _DO_APP.match(bin_rel):
        raise ValueError("essa bin é do Ciclo Assist; escolha uma do projeto")
    destino_abs = projeto + bin_rel
    if not os.path.exists(destino_abs):
        raise ValueError(f"a bin “{bin_rel}” não está mais no projeto")
    m._chamar("OpenBin", _timeout=60, bin_path=bin_rel)
    f = _saida.fonte(raiz, [item_id], projeto, progresso)
    if progresso:
        progresso("guardando na bin")
    r = _saida.completar(m, projeto, destino_abs, None, f)
    return {**r, "relatorio": f.get("relatorio") or {}, "montagem": f.get("montagem") or {}}


#: Os trabalhos do Importar, por id: {fase, etapa, desde, resultado | motivo}. Os de mais de 1 h saem.
_trabalhos: dict[str, dict] = {}
_trava = threading.Lock()


def comecar(raiz: str, item_id: str, bin_rel: str = "", nova: str = "", depois=None) -> str:
    """Começa o `importar` numa thread e devolve o id do trabalho. `depois(resultado)` → o que a página recebe (o diário
    do projeto é gravado ali)."""
    tid = uuid.uuid4().hex[:12]
    with _trava:
        for k in [k for k, v in _trabalhos.items() if time.monotonic() - v["desde"] > 3600]:
            del _trabalhos[k]
        _trabalhos[tid] = {"fase": "trabalhando", "etapa": "montando a timeline", "desde": time.monotonic()}

    def etapa(nome, *_a) -> None:
        with _trava:
            _trabalhos[tid]["etapa"] = str(nome)

    def correr() -> None:
        try:
            r = importar(raiz, item_id, bin_rel=bin_rel, nova=nova, progresso=etapa)
            r = depois(r) if depois else r
            novo = {"fase": "feito", "resultado": r}
        except Exception as e:  # noqa: BLE001 — a frase vai ao editor
            novo = {"fase": "erro", "motivo": str(e)}
        with _trava:
            _trabalhos[tid].update(novo)

    threading.Thread(target=correr, name="carta-importar-avid", daemon=True).start()
    return tid


def andamento(tid: str) -> dict:
    with _trava:
        t = _trabalhos.get(tid)
        if t is None:
            return {"fase": "erro", "motivo": "não achei esse trabalho (o serviço foi reiniciado?)"}
        return {k: v for k, v in t.items() if k != "desde"} | {"segundos": round(time.monotonic() - t["desde"])}
