"""A VITRINE da Carta Aberta: o que cada pasta mostra, e os gestos que mexem nela (C2 parte 2, decisões do autor de
2026-11-13 no plano).

⭐ A régua é a bin do Avid: a lista é a vitrine; por baixo, cada BIN carrega OCULTO (o fecho, `<bin>/.ocultas/`) o que
os itens dela precisam para serem recriados (a bin num arquivo só, 2026-11-28: `bins.py`).

- **Remover** leva a referência (ou o item) para a área oculta: some da vista, e só. Nenhum arquivo de mídia é tocado,
  e quem a usa continua a usá-la ("Mostrar clipes referenciados" a revela). Sem ninguém que a referencie, ela fica
  inacessível até ser mandada de novo — o "mandar" a reconhece e a traz de volta.
- **Mover** leva entre bins (e do fecho para a vista). O vínculo é do `id`. Pede o cadeado das duas bins.
- **Pastas e bins:** criar (`vista.nova_pasta`, `bins.nova`), renomear, mover e remover. Remover leva a pasta (com as
  bins de dentro) ou a bin para a `Quarentena/<data>/` — nada se apaga; o que outra bin usa, ela carrega no fecho.
  Com uma bin ali dentro aberta por OUTRA pessoa, o gesto é recusado dizendo.
"""

from __future__ import annotations

import datetime
import os
import shutil
from contextlib import ExitStack
from pathlib import Path

from . import itens as _itens
from . import referencias as _refs
from ..troca import trocar
from .projeto import QUARENTENA, CartaErro, Projeto
from . import bins as _bins
from .vista import pasta_do_projeto


def _todos(proj: Projeto) -> dict[str, tuple[Path, dict, str]]:
    """{id: (caminho, dados, sufixo)} de referências e itens, visíveis e ocultos (um por `id`, o visível primeiro)."""
    out = {d["id"]: (c, d, _refs.SUFIXO) for c, d in _refs.todas(proj)}
    out.update({d["id"]: (c, d, _itens.SUFIXO) for c, d in _itens.todos(proj)})
    return out


def _livre(pasta: Path, base: str, sufixo: str) -> Path:
    n, destino = 1, pasta / f"{base}{sufixo}"
    while destino.exists():
        n += 1
        destino = pasta / f"{base} ({n}){sufixo}"
    return destino


def oculta(proj: Projeto, caminho: Path) -> bool:
    """Está no fecho (oculto) de uma bin, não à vista."""
    return _bins.e_oculto(caminho)


def _usada_na_bin(ed: "_bins.Edicao", i: str) -> bool:
    """Algum item da bin usa (descendo as camadas) o `id`? Então a bin precisa guardar a cópia oculta dele."""
    por_id = {(e.get("dados") or {}).get("id"): e.get("dados") or {} for e in ed.dados["entradas"]}
    fila, vistos = [d for d in por_id.values() if d.get("carta_aberta") == _itens.FORMATO and d.get("id") != i], set()
    while fila:
        d = fila.pop()
        for _k, pid in _itens.partes(d):
            if pid == i:
                return True
            if pid not in vistos and pid in por_id:
                vistos.add(pid)
                fila.append(por_id[pid])
    return False


def esconder(proj: Projeto, caminho: Path, dados: dict, sufixo: str) -> Path:
    """Tira da VISTA na bin onde mora: a entrada vai para o fecho da mesma bin, com o `id` no nome."""
    b, arq, ja_oculta = _bins.do_lugar(caminho)
    if ja_oculta:
        return Path(caminho)
    with _bins.editar(proj, b) as ed:
        e = ed.tirar(arq, False)
        if e is not None and not ed.achar(dados["id"] + sufixo, True):
            ed.por(dados["id"] + sufixo, e["dados"], oculta=True)
    return _bins.lugar(b, dados["id"] + sufixo, True)


def mostrar_na_bin(proj: Projeto, dados: dict, sufixo: str, pasta) -> Path:
    """Passa a ser VISTA na bin `pasta`: sai do fecho dela, se estava lá; senão entra como uma entrada nova (a cópia
    oculta de outras bins fica — elas continuam completas).

    ⛔ O fecho vai ANTES (2026-12-24): o item entrava sozinho, e tirada a bin de origem o sincronizado ficava sem a
    imagem e o som dele. Também quando ele já está à vista aqui: a bin pode ser de antes desta regra."""
    b = _bins.resolver(proj, pasta)
    base = _refs._nome_de_arquivo(dados.get("nome") or dados["id"])
    if dados.get("carta_aberta") == _itens.FORMATO:
        _bins.garantir(proj, b, [i for _k, i in _itens.partes(dados)])
    with _bins.editar(proj, b) as ed:
        ed.tirar(dados["id"] + sufixo, True)
        for e in ed.dados["entradas"]:
            if not e.get("oculta") and (e.get("dados") or {}).get("id") == dados["id"]:
                return _bins.lugar(b, e["arquivo"])
        destino = ed.por(ed.livre(base, sufixo), dados)
    return destino


def remover(proj: Projeto, ids: list[str]) -> dict:
    """Some da vista: cada referência/item vai para o fecho (oculto) da bin onde mora. Devolve {removidos, nao_achados}."""
    todos = _todos(proj)
    removidos, nao = [], []
    for i in ids:
        if i not in todos:
            nao.append(i)
            continue
        c, d, suf = todos[i]
        if not oculta(proj, c):
            esconder(proj, c, d, suf)
        removidos.append(d.get("nome") or i)
    return {"removidos": removidos, "nao_achados": nao}


def mover(proj: Projeto, ids: list[str], pasta: str) -> dict:
    """Leva as referências/itens para a bin `pasta` (do fecho também: aí passam a ser vistos). Na bin de onde saem
    fica a cópia oculta se um item dela ainda os usa. Pede o cadeado das duas. {movidos, ja_estavam}.

    ⛔ Tudo ou nada (2026-12-24): os cadeados das bins de ORIGEM são pegos antes de gravar no destino. Antes, com a
    origem aberta por outra pessoa, o item já estava no destino quando o gesto era recusado, e ficava nas duas. As
    origens só gravam (ao sair do `with`) depois do destino: uma falha no meio deixa o item à vista a mais, nunca a menos."""
    destino = _bins.resolver(proj, pasta)

    def onde() -> tuple[dict, list[Path]]:
        t = _todos(proj)
        return t, sorted({b for i in ids if i in t for b in [_bins.do_lugar(t[i][0])[0].resolve()] if b != destino})

    _t, origens = onde()
    for _ in range(5):
        with _bins.travar(destino, *origens):
            todos, agora = onde()              # relido com as bins presas: outro gesto pode tê-los mudado de lugar
            if set(agora) <= set(origens):
                return _mover_presas(proj, ids, destino, todos, agora)
        origens = agora
    raise CartaErro("estes itens estão sendo movidos por outro gesto agora: nada foi movido, tente de novo")


def _mover_presas(proj: Projeto, ids: list[str], destino: Path, todos: dict, origens: list[Path]) -> dict:
    movidos, ja, sair = [], [], []
    with ExitStack() as pilha:
        eds = {}
        for b in origens:
            gesto = _bins.editar(proj, b)
            eds[b] = pilha.enter_context(gesto)
            if gesto.perdida:
                raise _bins.BinDeOutro(f"a Carta {_bins.nome_da_bin(b)} não está mais com você: nada foi movido")
        for i in dict.fromkeys(ids):
            if i not in todos:
                continue
            c, d, suf = todos[i]
            origem, arq, era_oculta = _bins.do_lugar(c)
            if origem.resolve() == destino and not era_oculta:
                ja.append(d.get("nome") or i)
                continue
            mostrar_na_bin(proj, d, suf, destino)
            if origem.resolve() != destino:
                sair.append((eds[origem.resolve()], i, arq, era_oculta, suf))
            movidos.append(d.get("nome") or i)
        for ed, i, arq, era_oculta, suf in sair:
            e = ed.tirar(arq, era_oculta)
            if e is not None and _usada_na_bin(ed, i) and not ed.achar(i + suf, True):
                ed.por(i + suf, e["dados"], oculta=True)
    return {"movidos": movidos, "ja_estavam": ja}


# ── as pastas ─────────────────────────────────────────────────────────────────

def _travas(proj: Projeto, alvo: Path) -> None:
    """Antes de renomear, mover ou remover uma pasta ou uma bin: nenhuma bin ali dentro pode estar aberta por OUTRO."""
    bins_ = [alvo] if _bins.e_bin(alvo) else [b for b in _bins.todas(proj) if alvo in b.resolve().parents]
    for b in bins_:
        with _bins.travar(b):      # o cadeado de um instante de outro gesto MEU não é "outra pessoa" (2026-12-24)
            e = _bins.estado(b)
        if e["estado"] in ("de_outro", "parado"):
            raise _bins.BinDeOutro(f"a Carta {_bins.nome_da_bin(b)} está aberta por {e.get('quem') or 'outra pessoa'}: "
                                   "espere ela fechar")


def _novo_nome(alvo: Path, nome: str) -> str:
    return nome.strip() + (_bins.SUFIXO if _bins.e_bin(alvo) else "")


def _levar(antes: Path, depois: Path) -> None:
    """Renomeia (a bin leva o cadeado junto) e avisa os cadeados deste processo do caminho novo."""
    trocar(antes, depois)
    if _bins.e_bin(antes):
        from . import cadeado
        lck = cadeado.do_arquivo(antes)
        if lck.exists():
            trocar(lck, cadeado.do_arquivo(depois))
    _bins.relocar(antes, depois)


def renomear_pasta(proj: Projeto, pasta: str, nome: str) -> str:
    """Renomeia a pasta ou a bin (não a raiz). O nome passa pela mesma régua de "+ Nova pasta"."""
    if not pasta:
        raise CartaErro("a raiz do projeto não se renomeia por aqui (é a pasta que você escolheu)")
    atual = pasta_do_projeto(proj, pasta)
    if not atual.exists():
        raise CartaErro(f"{pasta} não existe mais")
    _validar_nome(proj, atual.parent, _novo_nome(atual, nome))
    _travas(proj, atual)
    novo = atual.parent / _novo_nome(atual, nome)
    _levar(atual, novo)
    return novo.resolve().relative_to(proj.raiz.resolve()).as_posix()


def mover_pasta(proj: Projeto, pasta: str, para: str) -> str:
    """Leva a pasta (com o que tem dentro) ou a bin para dentro da pasta `para`."""
    if not pasta:
        raise CartaErro("a raiz do projeto não se move")
    atual = pasta_do_projeto(proj, pasta)
    destino = pasta_do_projeto(proj, para)
    if destino == atual or atual in destino.parents:
        raise CartaErro("uma pasta não vai para dentro dela mesma")
    if not destino.is_dir():
        raise CartaErro("o destino tem de ser uma pasta")
    if destino == atual.parent:
        return pasta
    _validar_nome(proj, destino, atual.name)
    _travas(proj, atual)
    novo = destino / atual.name
    _levar(atual, novo)
    return novo.resolve().relative_to(proj.raiz.resolve()).as_posix()


def remover_pasta(proj: Projeto, pasta: str, agora: float | None = None) -> dict:
    """Leva a pasta (com as bins de dentro) ou a bin para a Quarentena. Nada se apaga: o que outra bin usa, ela carrega
    no fecho dela."""
    if not pasta:
        raise CartaErro("a raiz do projeto não se remove")
    alvo = pasta_do_projeto(proj, pasta)
    if not alvo.exists():
        raise CartaErro(f"{pasta} não existe mais")
    _travas(proj, alvo)
    dentro = [alvo] if _bins.e_bin(alvo) else [b for b in _bins.todas(proj) if alvo in b.resolve().parents]
    removidos = [d.get("nome") or d.get("id") for b in dentro for e in (_bins.lida(b) or {}).get("entradas", [])
                 if not e.get("oculta") for d in [e.get("dados") or {}]]
    for b in dentro:
        _bins.fechar(proj, b)
    data = datetime.date.fromtimestamp(agora if agora is not None else datetime.datetime.now().timestamp()).isoformat()
    destino = _livre(proj.raiz / QUARENTENA / data, alvo.name, "")
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(alvo), str(destino))
    return {"removidos": removidos, "nao_achados": [], "quarentena": destino.relative_to(proj.raiz).as_posix()}


def _validar_nome(proj: Projeto, pai: Path, nome: str) -> None:
    import re

    from .projeto import PASTA_INTERNA
    nome = (nome or "").strip()
    if not nome or nome in (".", "..") or re.search(r'[<>:"/\\|?*\x00-\x1f]', nome) or nome.startswith("."):
        raise CartaErro("nome de pasta inválido (sem / \\ : * ? \" < > | e sem começar por ponto)")
    if pai.resolve() == proj.raiz.resolve() and nome in (PASTA_INTERNA, QUARENTENA):
        raise CartaErro(f"{nome} é um nome reservado da Carta Aberta")
    if (pai / nome).exists():
        raise CartaErro(f"já existe {_bins.nome_da_bin(nome)} ali")
