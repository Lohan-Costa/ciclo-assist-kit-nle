"""O Media Composer 2021 (sem a API gRPC) pelo ARO — o que ESCREVE no projeto.

Motor: `cicloassist/avid/aro.py` (a biblioteca nossa dentro do MC). A leitura da seleção mora em `avid.py`
(`selecao_da_timeline`), que vale para qualquer versão. Aqui: importar arquivos numa bin, que no 2021 não tem
`ImportFile` — pelo "Import Media…" do próprio MC, dirigido por dentro (banco `avid-panel-sdk/aro-windows.md`).
"""

from __future__ import annotations

import sys
from pathlib import Path

from ...avid import aro
from ..registro import ferramenta

_PROIBIDOS = '\\/:*?"<>|'


def _conferir(arquivos: list | None = None, bin: str = "", **_) -> str:
    if sys.platform != "win32":
        return "Importar pelo canal interno é só no Media Composer 2021 do Windows; nos outros, use a importação de sempre."
    lista = [str(a) for a in (arquivos or []) if str(a).strip()]
    if not lista:
        return "Diga os arquivos a importar (o caminho completo de cada um)."
    faltam = [a for a in lista if not Path(a).is_file()]
    if faltam:
        return "Estes arquivos não existem: " + "; ".join(faltam[:5])
    if not bin.strip() or any(c in bin for c in _PROIBIDOS):
        return "Diga o nome da bin de destino (sem barra nem caracteres de arquivo)."
    if not aro.garantir():
        return ("O canal interno do Media Composer não ligou: o Media Composer 2021 (21.12.10) precisa estar aberto "
                "com o projeto, e a biblioteca do Ciclo Assist instalada.")
    return ""


@ferramenta(
    nome="importar_no_media_composer_2021",
    descricao=(
        "Importa arquivos (AAF, mídia) numa bin do Avid Media Composer 2021, que não tem a API dos mais "
        "novos: usa o 'Import Media…' do próprio Media Composer, por dentro. A bin precisa estar aberta "
        "como aba visível no Media Composer; se não der para deixá-la ativa, a ferramenta RECUSA (nunca "
        "importa na bin errada). Devolve o que entrou na bin."
    ),
    esquema={
        "type": "object",
        "properties": {
            "arquivos": {"type": "array", "items": {"type": "string"},
                         "description": "Os caminhos completos dos arquivos (AAF ou mídia)."},
            "bin": {"type": "string", "description": "O nome da bin de destino."},
        },
        "required": ["arquivos", "bin"],
    },
    escreve=True,
    conferir=_conferir,
)
def importar_no_media_composer_2021(arquivos: list | None = None, bin: str = "") -> dict[str, object]:
    r = aro.importar([str(a) for a in (arquivos or [])], bin.strip())
    if not r.get("ok"):
        return {"erro": r.get("erro") or "a importação não aconteceu"}
    return {**r, "manchete": f"{len(r['novos'])} item(ns) na bin {r['bin']}"}


def _conferir_mover(nomes: list | None = None, de: str = "", para: str = "", **_) -> str:
    if sys.platform != "win32":
        return "Mover pelo canal interno é só no Media Composer 2021 do Windows."
    if not [n for n in (nomes or []) if str(n).strip()]:
        return "Diga os nomes dos itens a mover, como aparecem na bin."
    for b in (de, para):
        if not b.strip() or any(c in b for c in _PROIBIDOS):
            return "Diga a bin de origem e a de destino (sem barra nem caracteres de arquivo)."
    if de.strip() == para.strip():
        return "A bin de origem e a de destino são a mesma."
    if not aro.garantir():
        return ("O canal interno do Media Composer não ligou: o Media Composer 2021 (21.12.10) precisa estar aberto "
                "com o projeto, e a biblioteca do Ciclo Assist instalada.")
    return ""


@ferramenta(
    nome="mover_na_bin_do_media_composer_2021",
    descricao=(
        "Move itens (masters, sequências, subclipes) de uma bin para outra no Avid Media Composer 2021, pelo "
        "nome que aparece na bin. Não depende de seleção nem de foco. A bin de origem precisa existir; a de "
        "destino é criada se faltar. Item que já está no destino escondido (porque uma sequência de lá o usa) é "
        "RECUSADO, para não duplicar. Salva as bins no fim e devolve o que moveu, o que não achou e o que recusou."
    ),
    esquema={
        "type": "object",
        "properties": {
            "nomes": {"type": "array", "items": {"type": "string"},
                      "description": "Os nomes dos itens, exatamente como na bin de origem."},
            "de": {"type": "string", "description": "A bin de origem."},
            "para": {"type": "string", "description": "A bin de destino."},
        },
        "required": ["nomes", "de", "para"],
    },
    escreve=True,
    conferir=_conferir_mover,
)
def mover_na_bin_do_media_composer_2021(nomes: list | None = None, de: str = "", para: str = "") -> dict[str, object]:
    r = aro.mover_clipes([str(n) for n in (nomes or []) if str(n).strip()], de.strip(), para.strip())
    if not r.get("movidos") and r.get("erro"):
        return {"erro": r["erro"], **{k: r[k] for k in ("nao_achados", "falhas") if r.get(k)}}
    return {**r, "manchete": f"{len(r.get('movidos', []))} item(ns) de {de.strip()} para {para.strip()}"}
