"""Quais mídias foram analisadas só até a metade (a taxa do MPEG-2, até 2026-12-24).

    python tools/analisadas_pela_metade.py

⭐ Só LÊ e lista: não apaga vetor nem nota. Para refazer, na aba Vetores: procurar a mídia de
novo (a varredura relê a taxa), marcar as da lista e refazer os estágios que ela diz.
⚠️ Mídia num volume desligado não entra na conta: ligue e rode de novo.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cicloassist.midia import inventario  # noqa: E402


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    achadas = inventario.pela_metade()
    for m in achadas:
        print(f"{m['nome']}  ({m['origem']})  refazer: {', '.join(m['estagios'])}")
    print(f"{len(achadas)} mídia(s) analisada(s) pela metade.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
