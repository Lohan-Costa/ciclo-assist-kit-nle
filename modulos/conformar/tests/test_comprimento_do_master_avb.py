"""O comprimento do MASTER que o clamp do OUT usa (`translate.comprimento_da_trilha`), com a trilha em `Sequence` ou em
`SourceClip` direto.

Rodar:

    .venv/bin/python tests/test_comprimento_do_master_avb.py        (Windows: .venv-win/Scripts/python)

⛔ Medido em 2026-12-01 (o Importar da Carta para o MC 21.12, PRODA_CORTE): o master do room tone `.wav` (1 de 109) tem a
trilha de som como um SourceClip DIRETO, sem Sequence. O `build_avb` somava `components` → 0, e o clamp aparava cada
clipe dele a 1 quadro, com o resto em filler: as A6/A7 terminavam em 70 606 quadros em vez de 38 150. A importação de
30/11 no MC 24.6 tinha o mesmo defeito, escondido (o 24.6 manteve o comprimento declarado).
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))

import avb  # noqa: E402
from avb_export import translate as T  # noqa: E402

casos = 0
falhas: list[str] = []


def ok(nome, obtido, esperado):
    global casos
    casos += 1
    passou = obtido == esperado
    print(f"  {'✓' if passou else '✗'} {nome}" + ("" if passou else f": {obtido!r} ≠ {esperado!r}"))
    if not passou:
        falhas.append(nome)


def principal():
    print("o comprimento de uma trilha de master")
    with avb.open() as f:
        direto = f.create.SourceClip(edit_rate=24000 / 1001, media_kind="sound")
        direto.length = 12714
        ok("⭐ SourceClip DIRETO: o comprimento dele (antes 0 — o clamp aparava o clipe a 1 quadro)",
           T.comprimento_da_trilha(direto), 12714)
        seq = f.create.Sequence(edit_rate=24000 / 1001, media_kind="sound")
        partes = []
        for n in (0, 100, 250):
            c = f.create.SourceClip(edit_rate=24000 / 1001, media_kind="sound")
            c.length = n
            partes.append(c)
        seq.components = partes
        ok("Sequence: a soma das partes", T.comprimento_da_trilha(seq), 350)
        vazia = f.create.Sequence(edit_rate=24000 / 1001, media_kind="sound")
        vazia.components = []
        ok("Sequence vazia: 0", T.comprimento_da_trilha(vazia), 0)


if __name__ == "__main__":
    principal()
    print(f"\n{casos - len(falhas)}/{casos} casos")
    sys.exit(1 if falhas else 0)
