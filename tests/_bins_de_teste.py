"""Para os testes da Carta: as bins onde antes bastava uma pasta (a bin num arquivo só, 2026-11-28)."""
from __future__ import annotations

from cicloassist.carta import bins


def bin_(proj, rel: str):
    """A bin `rel` (`Diarias/D01` → `Diarias/D01.cartabin`), com as pastas de cima criadas. Devolve o caminho."""
    partes = [p for p in str(rel).split("/") if p]
    pai = proj.raiz.joinpath(*partes[:-1])
    pai.mkdir(parents=True, exist_ok=True)
    alvo = pai / (partes[-1] + bins.SUFIXO)
    if alvo.exists():
        return alvo
    caminho, _ = bins.nova(proj, "/".join(partes[:-1]), partes[-1])
    return caminho
