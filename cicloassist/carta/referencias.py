"""As referências da Carta Aberta: um `.ref.json` por mídia, na pasta do editor (plano §4.2).

O `.ref.json` é IMUTÁVEL e guarda só a IDENTIDADE da mídia (nome da fonte, TC, taxa, quadros, duração, tipo) e um
`id`; os vínculos (onde está cada forma, em cada máquina) moram no diário, chaveados pelo `id`. ⭐ Por isso o editor
pode mover e renomear as referências no Finder/Explorer à vontade.

⛔⛔ O caminho é DICA; a identidade é a verdade (plano §4.2): `D:\\` no Windows é `/Volumes/SSD` no Mac.
`onde()` guarda o rótulo do volume + o relativo, além do absoluto observado.
"""

from __future__ import annotations

import json
import os
import re
import sys
import uuid
from pathlib import Path

from .projeto import CartaErro, Projeto, guardado

FORMATO = "ref/1"
SUFIXO = ".ref.json"
#: os campos de `identidade.sondar` que identificam a mídia (o resto da sonda não entra)
CAMPOS = ("nome_da_fonte", "tipo", "tc", "fps", "quadros", "duracao_s", "canais_de_som", "umid")


def identidade_da_sonda(sonda: dict) -> dict:
    return {k: sonda[k] for k in CAMPOS if sonda.get(k) not in (None, "", [])}


def _nome_de_arquivo(nome: str) -> str:
    limpo = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nome).strip(" .")
    return limpo or "midia"


def criar(proj: Projeto, pasta: str | Path, nome: str, identidade: dict, entrou_por: dict,
          distinta: bool = False, oculta: bool = False) -> tuple[Path, dict]:
    """Cria a referência de UMA mídia na bin `pasta` e devolve (caminho, dados). `oculta`: no fecho da bin (entrou só
    porque um item a usa).

    ⭐ Idempotente: se a bin já tem uma referência com a MESMA identidade e o mesmo nome, devolve a que existe (mandar a
    mesma diária duas vezes não duplica). Mesmo nome com identidade diferente ganha sufixo — nunca sobrescreve."""
    from . import bins
    b = bins.resolver(proj, pasta)
    base = _nome_de_arquivo(nome)

    def a_que_ja_ha(entradas: list[dict]) -> tuple[Path, dict] | None:
        for e in entradas:
            d = e.get("dados") or {}
            if (bool(e.get("oculta")) == oculta and d.get("carta_aberta") == FORMATO and not distinta
                    and d.get("identidade") == identidade and _nome_de_arquivo(d.get("nome") or "") == base):
                return bins.lugar(b, e["arquivo"], oculta), d
        return None
    ja = a_que_ja_ha((bins.lida(b) or {}).get("entradas", []))
    if ja:
        return ja
    dados = {"carta_aberta": FORMATO, "id": uuid.uuid4().hex, "nome": nome,
             "tipo": identidade.get("tipo", ""), "identidade": identidade, "entrou_por": entrou_por}
    with bins.editar(proj, b) as ed:
        ja = a_que_ja_ha(ed.dados["entradas"])      # de novo, com a bin presa: outro pedido pode tê-la criado agora
        if ja:
            return ja
        arq = dados["id"] + SUFIXO if oculta else ed.livre(base, SUFIXO)
        destino = ed.por(arq, dados, oculta)
    return destino, dados


def ler(caminho: Path) -> dict | None:
    try:
        d = json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    return d if isinstance(d, dict) and d.get("carta_aberta") == FORMATO and d.get("id") else None


def todas(proj: Projeto) -> list[tuple[Path, dict]]:
    """As referências do projeto, em todas as bins — as OCULTAS também (continuam sendo do projeto). A mesma `id` em
    várias bins (o oculto é cópia) vem UMA vez, onde ela é vista (a visível primeiro)."""
    from . import bins
    return list(guardado(proj, "referencias", lambda: bins.unicas(proj, SUFIXO)))


def _rotulo_do_volume_windows(letra: str) -> str | None:
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(261)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(f"{letra}:\\", buf, 261, None, None, None, None, 0)
        return buf.value if ok and buf.value else None
    except Exception:  # noqa: BLE001
        return None


def onde(arquivo: str | Path) -> dict:
    """{arquivo, volume, relativo}: o absoluto DESTA máquina e o par (rótulo do volume, relativo) que outra máquina
    traduz (`/Volumes/SSD/x` ⇄ a letra cujo volume se chama `SSD`; matriz, "caminho do OUTRO SO")."""
    a = os.path.abspath(str(arquivo))
    volume, relativo = None, None
    if sys.platform == "darwin":
        m = re.match(r"^/Volumes/([^/]+)/(.*)$", a)
        if m:
            volume, relativo = m.group(1), m.group(2)
        else:
            volume, relativo = "/", a.lstrip("/")
    elif os.name == "nt":
        m = re.match(r"^([A-Za-z]):[\\/](.*)$", a)
        if m:
            volume, relativo = _rotulo_do_volume_windows(m.group(1)) or f"{m.group(1).upper()}:", m.group(2)
        relativo = relativo.replace("\\", "/") if relativo else relativo
    return {"arquivo": a, "volume": volume, "relativo": relativo}
