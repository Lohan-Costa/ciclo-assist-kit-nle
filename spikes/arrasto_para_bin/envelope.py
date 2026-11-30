"""Spike: o AAF como ENVELOPE do arrasto Carta → bin do MC (decisão do autor, 2026-11-27; medido no MC 25.12 Mac).

O arrasto entrega a BIN; a API entrega o CONTEÚDO. Três passos, cada um por linha de comando:

    python envelope.py escrever <arquivo.aaf> <nome-senha> [taxa]     # o AAF mínimo (sequência vazia com o nome-senha)
    (o editor — ou rodar.py — arrasta o AAF para a bin)
    python envelope.py completar <projeto/> <nome-senha> <bin origem da SEQ> <bin origem dos masters> <bin dos envelopes>

`completar`: acha a bin que recebeu o envelope (pelo NOME: o MC dá MobID novo ao importar), COPIA para ela a sequência
completa e os masters (`CopyBinItems`, mob_id em LISTA, caminhos ABSOLUTOS), MOVE o envelope para a bin do app, devolve o
nome à cópia ("…Copy.01" → o original, `SetMobInfo`) e esconde os masters (`CloseBin` → `user_placed=False` → `OpenBin`).
Banco: `plugins/avid-panel-sdk/arrastar.md` §"O AAF como ENVELOPE". ⚠️ Nesta prova todo master copiado está ONLINE; no
produto, só os online se escondem (o offline fica à vista — regra do autor).
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))


def escrever(arquivo: str, nome: str, taxa: str = "24000/1001") -> str:
    import aaf2
    with aaf2.open(arquivo, "w") as f:
        comp = f.create.CompositionMob(nome)
        comp.usage = "Usage_TopLevel"
        f.content.mobs.append(comp)
        slot = comp.create_timeline_slot(edit_rate=taxa)
        seq = f.create.Sequence(media_kind="picture")
        seq.components.append(f.create.Filler("picture", 24))
        slot.segment = seq
        return str(comp.mob_id)


def completar(projeto: str, senha: str, bin_seq: str, bin_midias: str, bin_envelopes: str) -> dict:
    import avb
    from cicloassist.avid.mcapi import MediaComposer
    projeto = projeto.rstrip("/") + "/"
    with MediaComposer() as m:
        destino = env = None
        for b in m.bins():          # ⚠️ o `GetListOfBinItems` quer o caminho RELATIVO (o absoluto = "Bin is not open")
            try:
                achado = [i for i in m.itens_da_bin(m.caminho_relativo_da_bin(b), ("sequences",)) if i.nome == senha]
            except Exception:  # noqa: BLE001 — bin fechada ou de outro projeto: a próxima
                continue
            if achado:
                destino, env = b, achado[0]
                break
        if not destino:
            raise SystemExit(f"o envelope '{senha}' não está em nenhuma bin aberta")
        rel = os.path.relpath(destino, projeto)
        for b in (bin_seq, bin_midias, bin_envelopes):
            m._chamar("OpenBin", _timeout=60, bin_path=b)
        seqs = m.itens_da_bin(bin_seq, ("sequences",))
        mids = m.itens_da_bin(bin_midias, ("masterClips",))
        m._chamar("CopyBinItems", _timeout=60, source_bin_path=projeto + bin_midias, destination_bin_path=destino,
                  mob_id=[i.mob_id for i in mids])
        m._chamar("CopyBinItems", _timeout=60, source_bin_path=projeto + bin_seq, destination_bin_path=destino,
                  mob_id=[i.mob_id for i in seqs])
        m._chamar("MoveBinItems", _timeout=60, source_bin_path=destino, destination_bin_path=projeto + bin_envelopes,
                  mob_id=[env.mob_id])
        nomes = {i.nome for i in seqs}
        for i in m.itens_da_bin(rel, ("sequences",)):
            base = i.nome.rsplit(".Copy.", 1)[0]
            if ".Copy." in i.nome and base in nomes:
                m._chamar("SetMobInfo", _timeout=60, mob_id=i.mob_id, column={"column_name": "Name", "column_value": base})
        m._chamar("CloseBin", _timeout=60, bin_path=rel)
    time.sleep(1.5)
    esconder = {i.nome for i in mids}
    ocultos = 0
    with avb.open(destino) as f:
        uid = f.content.uid
        for it in f.content.property_data.get("items") or []:
            mob = getattr(it, "mob", None)
            if mob is not None and getattr(mob, "mob_type", "") == "MasterMob" and mob.name in esconder:
                it.property_data["user_placed"] = False
                ocultos += 1
        f.content.uid = uid
        f.write(destino + ".carta.parcial")
    os.replace(destino + ".carta.parcial", destino)
    with MediaComposer() as m:
        m._chamar("OpenBin", _timeout=60, bin_path=rel)
    return {"bin": rel, "sequencias": len(seqs), "masters": len(mids), "ocultos": ocultos}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "escrever":
        print(escrever(sys.argv[2], sys.argv[3], *(sys.argv[4:5])))
    else:
        print(completar(*sys.argv[2:7]))
