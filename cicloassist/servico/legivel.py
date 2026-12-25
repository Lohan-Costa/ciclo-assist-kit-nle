"""O texto que o editor lê para APROVAR: o que não aparece na tela passa a aparecer (2026-12-24, vermelho × azul, IA-3).

⛔ O cartão desenha nome de bin, caminho e texto que vieram do modelo ou do material. Um caractere de direção (U+202E)
inverte o que se lê, e um de largura zero separa dois nomes que parecem iguais: o editor aprovava uma coisa lendo outra.
⭐ Só o que vai para a TELA passa por aqui. O que roda é a entrada original, guardada na pendência.
"""

from __future__ import annotations

import unicodedata
from typing import Any

#: Invisíveis que o Unicode não classifica como controle: os preenchedores do Hangul, o braile vazio e afins.
_VAZIOS = frozenset("\u034f\u115f\u1160\u17b4\u17b5\u2065\u2800\u3164\uffa0")
#: Os que o Unicode manda não desenhar (seletores de variação e afins): dois nomes com o mesmo desenho (2ª rodada).
_FAIXAS = ((0x180B, 0x180F), (0xFE00, 0xFE0F), (0xFFF0, 0xFFF8), (0xE0000, 0xE0FFF))


def _some(c: str, antes: str) -> bool:
    if c in "\n\t ":
        return False
    if c == "\ufe0f" and antes and unicodedata.category(antes) == "So":
        return False                    # o emoji colorido: `✂` + U+FE0F é a grafia comum dele
    # ⚠️ Zs = os espaços que não são o da barra (o que não quebra, o largo): iguais a ele na tela, outro nome no disco.
    return (unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs", "Zl", "Zp", "Zs") or c in _VAZIOS
            or any(a <= ord(c) <= b for a, b in _FAIXAS))


def texto(t: str) -> str:
    """`t` com cada caractere invisível, de controle ou de direção escrito por extenso: `⟨U+202E⟩`."""
    if t.isascii() and t.isprintable():
        return t
    return "".join(f"⟨U+{ord(c):04X}⟩" if _some(c, t[i - 1] if i else "") else c for i, c in enumerate(t))


def visivel(valor: Any) -> Any:
    """O mesmo objeto (texto, lista, dicionário), com todo texto legível, chaves incluídas."""
    if isinstance(valor, str):
        return texto(valor)
    if isinstance(valor, dict):
        return {visivel(k): visivel(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [visivel(v) for v in valor]
    return valor
