"""O caminho de REDE que vem escrito na Carta — recusado antes de qualquer toque no disco (2026-12-12, vermelho × azul
das ilhas, H1-1).

⛔⛔ A pasta da Carta é escrita por OUTRAS ilhas (e, na rede, por quem tiver a pasta). Um fato `forma` com
`arquivo = \\\\atacante\\share\\isca.mov` chegava a um `os.path.exists` (no Windows isso abre sessão SMB com o host e
entrega o hash NTLM do editor) e ao `<pathurl>` do XML que o Premiere abre. É a falha V2 do De Lá Pra Cá (24/09), cuja
trava (`avb_bin.segmentos.caminho_confiavel`) nunca tinha vindo para `cicloassist/carta`.

A regra: caminho de rede (`\\\\host\\…`, `//host/…`, `smb://`, `file://`, qualquer `esquema://`) só vale se estiver
DENTRO da própria Carta (a pasta que o editor escolheu, que já é um lugar de rede em que ele confia). Fora dela, a
leitura do diário o tira do fato (`arquivo_recusado` guarda o texto, para a tela dizer) e a mídia fica sem arquivo
nesta máquina — como uma forma de outra ilha. Mídia de verdade num servidor se usa por uma LETRA/volume montado, como o
MC já exige (ele não enxerga mídia em rede).
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

_INVISIVEL = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\u00ad]")
_ESQUEMA = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]+:")   # 2+ letras: `C:` é letra de disco, não esquema


def de_rede(caminho: str) -> bool:
    """O texto aponta para a rede (ou para um esquema de URL)? Pela FORMA, sem tocar em nada."""
    # ⛔ rodada 3: a largura total (`＼＼host`), o invisível e o espaço da frente não escondem a forma
    c = unicodedata.normalize("NFKC", caminho or "")
    c = _INVISIVEL.sub("", c).strip()
    if not c:
        return False
    barras = c.replace("\\", "/")
    if barras.startswith("//"):
        return True
    if barras[:4] in ("/??/", "/?/"):
        return True                     # o prefixo NT (`\??\UNC\host\…`, `\??\C:\…`): nunca é caminho de mídia
    return bool(_ESQUEMA.match(c))


def _chave(caminho: str) -> str:
    return _INVISIVEL.sub("", unicodedata.normalize("NFKC", caminho)).strip().replace("\\", "/").rstrip("/").casefold()


def aceito(caminho: str, raizes: list[str | Path] | tuple = ()) -> bool:
    """O caminho pode ser tocado: não é de rede, ou é de rede mas mora dentro de uma das `raizes` (a Carta)."""
    if not de_rede(caminho):
        return True
    c = _chave(caminho)
    if ".." in c.split("/"):
        return False                    # `\\nas\carta\..\outro` começa pela Carta e sai dela
    for r in raizes:
        rr = _chave(str(r))
        if rr and de_rede(str(r)) and (c == rr or c.startswith(rr + "/")):
            return True
    return False
