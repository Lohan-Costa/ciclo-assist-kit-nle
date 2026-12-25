"""A MÍDIA PREFERIDA do editor: "preferir convertidos" ou "preferir originais" (decisão do autor, 2026-12-10).

A Carta conhece as três versões de cada mídia — o original de câmera (`original`: BRAW + WAV), o convertido simples
(`trabalho`: MP4/MOV + WAV) e a OP-Atom (`avid`) — e a troca de programas manda cada NLE ao arquivo mais indicado:

- **Premiere:** a forma preferida, depois a outra, e a OP-Atom só por último (o editor pode não ter acesso a ela; e o
  Premiere não deve ler a Avid MediaFiles quando há outra forma). Plano `docs/plano/2026-12-10-tres-versoes-da-midia/`.
- **Media Composer:** a OP-Atom PRIMEIRO — ela entra IMPORTADA, pelo master (`prproj_avid.gerenciados`, nunca linkada);
  sem ela, a forma preferida, LINKADA.

É do editor nesta máquina (o acesso à mídia é dele): mora nos ajustes do app (`config.json`, `carta_preferir`).
"""

from __future__ import annotations

PREFERIR = ("convertidos", "originais")
PADRAO = "convertidos"


def atual() -> str:
    from ..servico import config
    v = config.ler().get("carta_preferir")
    return v if v in PREFERIR else PADRAO


def gravar(preferir: str) -> str:
    if preferir not in PREFERIR:
        raise ValueError(f"preferência desconhecida: {preferir!r} (convertidos ou originais)")
    from ..servico import config
    config.gravar({"carta_preferir": preferir})
    return preferir


def _base(preferir: str | None = None) -> tuple[str, str]:
    return ("trabalho", "original") if (preferir or atual()) == "convertidos" else ("original", "trabalho")


def ordem(destino: str, preferir: str | None = None) -> tuple[str, ...]:
    """As formas na ordem em que o `destino` ("premiere" ou "mc") as procura."""
    b = _base(preferir)
    return ("avid",) + b if destino == "mc" else b + ("avid",)


def forma_do_premiere(preferir: str | None = None) -> str:
    """A chave de `entrega_premiere.ORDEM_DAS_FORMAS` que dá a ordem do Premiere (trabalho → original → avid, ou
    original → trabalho → avid)."""
    return _base(preferir)[0]
