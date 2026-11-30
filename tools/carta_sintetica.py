"""Uma Carta SINTÉTICA grande, para medir a escala do navegador (etapa 5.1, 2026-11-28).

    python tools/carta_sintetica.py <pasta nova> [--midias 5000]

Grava, no formato da Carta (`ref/1`, `item/1`, levados a `bin/1` pelo conversor): a bin "Diarias" com N mídias de VÍDEO à vista e N de SOM ocultas; N/2
subclipes sincronizados (vídeo + som) ocultos; a bin "Montagem" com UMA timeline que usa todos os subclipes. Nenhum
arquivo de mídia (a forma não existe: tudo "offline", sem sondar codec) — mede só o peso da Carta.
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cicloassist.carta import projeto as _projeto  # noqa: E402


def _gravar(p: Path, d: dict) -> None:
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def gerar(raiz: Path, n: int) -> dict:
    raiz.mkdir(parents=True, exist_ok=False)
    proj = _projeto.novo(raiz, "Carta sintética", "24000/1001")
    diarias, montagem, ocultas = raiz / "Diarias", raiz / "Montagem", proj.ocultas
    for p in (diarias, montagem, ocultas):
        p.mkdir(parents=True, exist_ok=True)
    videos, sons = [], []
    for i in range(n):
        for tipo, pasta, lista in (("video", diarias, videos), ("audio", ocultas, sons)):
            mid = uuid.uuid4().hex
            nome = f"A{i // 100:03d}_C{i % 100:03d}" + ("" if tipo == "video" else "_SOM")
            _gravar(pasta / f"{nome}.ref.json", {
                "carta_aberta": "ref/1", "id": mid, "nome": nome, "tipo": tipo,
                "identidade": {"nome_da_fonte": nome, "tipo": tipo, "tc": f"{10 + i // 3600 % 10:02d}:00:00:00",
                               "fps": "24000/1001", "quadros": 2400, "duracao_s": 100.1},
                "entrou_por": {"nle": "avid", "forma": "avid"}})
            lista.append(mid)
    subs = []
    for i in range(0, n, 2):
        sid = uuid.uuid4().hex
        _gravar(ocultas / f"S{i:05d}.item.json", {
            "carta_aberta": "item/1", "id": sid, "nome": f"S{i:05d}", "tipo": "sincronizado", "duracao_q": 2400,
            "imagem": {"midia": videos[i], "inicio_q": 0}, "som": {"midia": sons[i], "inicio_q": 0, "canais": [1, 2]},
            "entrou_por": {"nle": "avid"}})
        subs.append(sid)
    clipes = [{"item": s, "inicio_q": k * 48, "fim_q": k * 48 + 48, "entrada_q": 0} for k, s in enumerate(subs)]
    _gravar(montagem / "CORTE.item.json", {
        "carta_aberta": "item/1", "id": uuid.uuid4().hex, "nome": "CORTE", "tipo": "sequencia", "timeline": True,
        "fps": "24000/1001", "tc_inicio_q": 86400, "trilhas": [{"tipo": "V", "k": 1, "clipes": clipes}],
        "entrou_por": {"nle": "avid"}})
    from cicloassist.carta import bins
    bins.converter(proj, fazer=True)      # ⭐ desde 2026-11-28 a Carta é de BINS: Diarias.cartabin e Montagem.cartabin
    return {"raiz": str(raiz), "videos": len(videos), "sons": len(sons), "subclipes": len(subs)}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser()
    a.add_argument("pasta")
    a.add_argument("--midias", type=int, default=5000)
    args = a.parse_args()
    print(gerar(Path(args.pasta), args.midias))
