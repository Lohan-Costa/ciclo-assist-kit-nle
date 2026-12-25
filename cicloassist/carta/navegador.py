"""O serviço do NAVEGADOR da Carta (etapa 5.1, plano `docs/plano/2026-11-28-carta-navegador/construcao.md`).

A janela nova (opção C, autor 2026-11-28) anda pelo disco como o Job Manager do Baselight e o Finder em colunas:
Locais (volumes e favoritos) → colunas de pastas → a bin de uma Carta → a lista em páginas, com os grupos dos
referenciados abertos sob demanda. E responde "quais mídias estão abaixo desta pasta" — a pergunta da busca e da análise
pela Carta (`docs/plano/2026-11-28-carta-busca-e-analise/proposta.md`).

Leitura pura (os favoritos são a única escrita, numa pasta de dados do app, nunca na Carta).

⛔ Matriz de plataforma: volumes no Mac = `/Volumes/*` sem repetir pelo caminho real (o disco do sistema também está
lá, como `/`); no Windows, só as letras de disco local e pronto (leitor de cartão vazio abre diálogo, rede caída custa um
prazo por sonda). ⛔ Pasta oculta (`.` no Mac, `._`) nunca entra: `.sync/` guardava 955 `.mxf` com o UMID dos originais.
⛔ Caminho que vem da página só é aceito se for absoluto e local, sem `..`; nada de UNC (o `stat` faria handshake SMB).
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from pathlib import Path

from .projeto import PASTA_INTERNA, QUARENTENA, CartaErro, abrir

#: pastas que nunca entram nas colunas nem na busca por Cartas (sistema, lixeira, mídia gerenciada do NLE: milhares de
#: arquivos e nenhuma Carta)
_DE_FORA = {"$RECYCLE.BIN", "System Volume Information", "Avid MediaFiles", "OMFI MediaFiles", "Avid MediaFiles----desconectar",
            "node_modules", "__pycache__"}

TAM_DA_PAGINA = 200


# ── os caminhos que a página manda ─────────────────────────────────────────────────────────────────────────────────

def caminho_aceito(caminho: str) -> Path:
    """O caminho de uma pasta pedido pela página → `Path`, ou `CartaErro`. Absoluto, local, existente, sem `..`."""
    c = str(caminho or "").strip()
    if not c:
        raise CartaErro("nenhuma pasta pedida")
    if c.startswith("\\\\") or c.startswith("//"):
        raise CartaErro("caminho de rede não é aceito aqui: monte o volume e navegue por ele")
    if ".." in re.split(r"[\\/]", c):
        raise CartaErro("caminho com '..' não é aceito")
    p = Path(c)
    if not p.is_absolute():
        raise CartaErro("o caminho tem de ser absoluto")
    if not (p.is_dir() or (p.is_file() and p.name.endswith(".cartabin"))):
        raise CartaErro(f"a pasta {c} não existe nesta máquina")
    return p


def _visivel(nome: str) -> bool:
    return not nome.startswith(".") and nome not in _DE_FORA


# ── os Locais ─────────────────────────────────────────────────────────────────────────────────────────────────────

def volumes() -> list[dict]:
    """`[{nome, caminho, sistema}]` — os volumes montados nesta máquina, na ordem do nome (o do sistema por último)."""
    out: list[dict] = []
    if sys.platform == "darwin":
        vistos: set[str] = set()
        try:
            nomes = sorted(os.listdir("/Volumes"), key=str.lower)
        except OSError:
            nomes = []
        for n in nomes:
            if not _visivel(n):
                continue
            c = os.path.join("/Volumes", n)
            real = os.path.realpath(c)
            if real in vistos or not os.path.isdir(c):
                continue
            vistos.add(real)
            out.append({"nome": n, "caminho": "/" if real == "/" else c, "sistema": real == "/"})
    elif os.name == "nt":
        for letra in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            raiz = f"{letra}:\\"
            if not _disco_local_pronto(letra):
                continue
            from .referencias import _rotulo_do_volume_windows
            rotulo = _rotulo_do_volume_windows(letra) or ""
            out.append({"nome": f"{rotulo} ({letra}:)" if rotulo else f"{letra}:", "caminho": raiz,
                        "sistema": letra == os.environ.get("SystemDrive", "C:")[0]})
    else:
        out.append({"nome": "/", "caminho": "/", "sistema": True})
    out.sort(key=lambda v: (v["sistema"], v["nome"].lower()))
    return out


def _disco_local_pronto(letra: str) -> bool:
    """Windows: só disco removível (2) ou fixo (3) e com volume legível — sem a caixa de "insira um disco"."""
    try:
        import ctypes
        k = ctypes.windll.kernel32
        antes = k.SetErrorMode(0x0001)          # SEM_FAILCRITICALERRORS
        try:
            if k.GetDriveTypeW(f"{letra}:\\") not in (2, 3):
                return False
            buf = ctypes.create_unicode_buffer(261)
            return bool(k.GetVolumeInformationW(f"{letra}:\\", buf, 261, None, None, None, None, 0))
        finally:
            k.SetErrorMode(antes)
    except Exception:  # noqa: BLE001
        return False


_TRAVA_FAV = threading.Lock()


def _arquivo_dos_favoritos() -> Path:
    from ..servico import config
    return Path(config.pasta()) / "carta" / "favoritos.json"


def favoritos() -> list[dict]:
    """`[{nome, caminho, existe}]` — as pastas que o editor salvou (desta máquina)."""
    try:
        lista = json.loads(_arquivo_dos_favoritos().read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        lista = []
    return [{"nome": Path(c).name or c, "caminho": c, "existe": os.path.isdir(c)} for c in lista if isinstance(c, str)]


def mudar_favorito(caminho: str, guardar: bool) -> list[dict]:
    """Guarda (ou tira) uma pasta dos favoritos e devolve a lista nova."""
    with _TRAVA_FAV:
        atual = [f["caminho"] for f in favoritos()]
        c = str(caminho_aceito(caminho)) if guardar else str(caminho)
        if guardar and c not in atual:
            atual.append(c)
        if not guardar:
            atual = [x for x in atual if x != c]
        destino = _arquivo_dos_favoritos()
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(destino.name + ".parcial")
        tmp.write_text(json.dumps(atual, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, destino)
    return favoritos()


def locais() -> dict:
    return {"volumes": volumes(), "favoritos": favoritos()}


# ── as Cartas no disco ────────────────────────────────────────────────────────────────────────────────────────────

def e_carta(p: Path) -> bool:
    return (p / PASTA_INTERNA / "projeto.json").is_file()


def carta_de(p: Path) -> Path | None:
    """A Carta (a mais PERTO) que contém a pasta `p` — a própria, se ela for uma; ou None."""
    for x in (p, *p.parents):
        if e_carta(x):
            return x
    return None


def _tem_subpasta(p: Path) -> bool:
    try:
        with os.scandir(p) as it:
            return any(e.is_dir(follow_symlinks=False) and _visivel(e.name) for e in it)
    except OSError:
        return False


def _conta_da_bin(p: Path) -> int:
    """Quantas mídias e itens estão À VISTA na bin (o arquivo `.cartabin`)."""
    from . import bins
    d = bins.lida(p) or {}
    return sum(1 for e in d.get("entradas", []) if not e.get("oculta"))


def _tem_bin_ou_pasta(p: Path) -> bool:
    try:
        with os.scandir(p) as it:
            return any((e.is_dir(follow_symlinks=False) and _visivel(e.name))
                       or (e.name.endswith(".cartabin") and not e.name.startswith("._")) for e in it)
    except OSError:
        return False


def coluna(caminho: str) -> dict:
    """Uma coluna do navegador: o que há em `caminho` — as pastas e, dentro de uma Carta, as BINS (arquivos `.cartabin`).

    `{caminho, nome, carta, pastas: [{nome, caminho, tipo, tem_filhos, n, cadeado}]}` — `tipo`: "carta" (uma produção:
    a pasta tem `.carta/`), "sub" (uma Carta dentro de outra), "pasta" (organização) ou "bin" (o arquivo da bin: abre a
    tabela; `n` = o que está à vista nela; `cadeado` = livre · meu · de_outro · parado, com quem e desde quando).
    `carta`: a Carta onde a própria coluna está (`{raiz, nome}`) ou None."""
    from . import bins
    p = caminho_aceito(caminho)
    if p.is_file():                                 # a BIN é uma folha: não tem coluna; diz a Carta onde está
        return {"caminho": str(p), "nome": bins.nome_da_bin(p), "carta": _resumo_carta(carta_de(p.parent)),
                "pastas": [], "bin": True}
    dentro = carta_de(p)
    pastas = []
    try:
        entradas = sorted((e for e in os.scandir(p) if (e.is_dir(follow_symlinks=False) and _visivel(e.name))
                           or (dentro is not None and bins.e_bin(e.name))), key=lambda e: e.name.lower())
    except OSError as e:
        raise CartaErro(f"não consegui ler {p}: {e}") from e
    raiz_aqui = e_carta(p)
    for e in entradas:
        sub = Path(e.path)
        if bins.e_bin(e.name):
            est = bins.estado(sub)
            pastas.append({"nome": bins.nome_da_bin(sub), "caminho": str(sub), "tipo": "bin", "tem_filhos": False,
                           "n": _conta_da_bin(sub), **_datas(e),
                           "cadeado": {k: est.get(k) for k in ("estado", "quem", "maquina", "desde") if est.get(k)}})
            continue
        if raiz_aqui and e.name == QUARENTENA:      # a quarentena da Carta não é uma pasta do editor
            continue
        tipo = ("sub" if dentro is not None else "carta") if e_carta(sub) else "pasta"
        pastas.append({"nome": e.name, "caminho": str(sub), "tipo": tipo, "tem_filhos": _tem_bin_ou_pasta(sub),
                       **_datas(e)})
    return {"caminho": str(p), "nome": p.name or str(p), "carta": _resumo_carta(dentro), "pastas": pastas}


def _datas(e: os.DirEntry) -> dict:
    """`mod` e `criado` (segundos desde 1970) para a janela ordenar as pastas (autor, 2026-11-29: "por data de modificação
    ou etc", como o Finder). ⚠️ A CRIAÇÃO: `st_birthtime` no Mac; no Windows o `st_ctime` é a criação; no Linux não há
    (None). Pasta que não deixa ler a data fica sem ela (vai para o fim na ordem por data)."""
    try:
        st = e.stat(follow_symlinks=False)
    except OSError:
        return {"mod": None, "criado": None}
    criado = getattr(st, "st_birthtime", None)
    if criado is None and os.name == "nt":
        criado = st.st_ctime
    return {"mod": st.st_mtime, "criado": criado}


def _resumo_carta(raiz: Path | None) -> dict | None:
    if raiz is None:
        return None
    try:
        proj = abrir(raiz)
        return {"raiz": str(raiz), "nome": proj.nome, "taxa": proj.taxa}
    except CartaErro:
        return None


def raiz_do_volume(p: Path) -> Path:
    """O volume de `p`: `/Volumes/X` (ou `/`) no Mac, a letra no Windows."""
    if os.name == "nt":
        return Path(p.anchor or str(p))
    partes = p.parts
    if len(partes) >= 3 and partes[1] == "Volumes":
        return Path("/", "Volumes", partes[2])
    return Path("/")


def caminho_ate(caminho: str) -> list[dict]:
    """A barra de caminho e as colunas: do volume até `caminho`, um degrau por pasta (`[{nome, caminho}]`)."""
    p = caminho_aceito(caminho)
    vol = raiz_do_volume(p)
    degraus = [{"nome": vol.name or str(vol), "caminho": str(vol)}]
    try:
        rel = p.relative_to(vol)
    except ValueError:
        return degraus
    atual = vol
    for parte in rel.parts:
        atual = atual / parte
        nome = parte[: -len(".cartabin")] if parte.endswith(".cartabin") else parte   # a bin pelo nome, sem o sufixo
        degraus.append({"nome": nome, "caminho": str(atual)})
    return degraus


# ── as COLUNAS DA TABELA de cada bin (decisão 3 do autor, 2026-11-28: salvas NA BIN, iguais em todas as máquinas)

#: o arquivo de colunas de ANTES (na pasta que era a bin): só o conversor o lê
COLUNAS_DA_BIN = ".colunas.carta.json"
#: as colunas que a tabela conhece (o resto do que vier da página é descartado)
COLUNAS_CONHECIDAS = ("status", "mini", "tipo", "nome", "tc", "duracao_s", "fps", "codec", "quem", "arquivo", "como")


def _limpar_colunas(d: dict | None) -> dict:
    d = d or {}
    cols = [c for c in (d.get("colunas") or []) if c in COLUNAS_CONHECIDAS]
    larg = {k: int(v) for k, v in (d.get("larguras") or {}).items() if k in COLUNAS_CONHECIDAS and isinstance(v, (int, float))}
    return {"colunas": cols or None, "larguras": larg}


def colunas_da_bin(caminho: str) -> dict:
    """`{colunas: [ids] | None, larguras: {id: px}}` — o que o editor escolheu para esta bin (None = nunca escolheu)."""
    from . import bins
    proj, rel = _bin(caminho)
    return _limpar_colunas((bins.lida(bins.resolver(proj, rel)) or {}).get("colunas"))


def gravar_colunas(caminho: str, colunas: list, larguras: dict | None = None) -> dict:
    """Grava as colunas NA BIN (com o cadeado dela). Em leitura (a bin é de outro), não grava e diz: `so_aqui: true` —
    a janela usa as colunas só nesta visita, como o Avid faz com a bin que não é sua."""
    from . import bins
    proj, rel = _bin(caminho)
    cols = [c for c in dict.fromkeys(colunas or []) if c in COLUNAS_CONHECIDAS]
    if "nome" not in cols:
        cols.insert(0, "nome")                      # o nome é a única coluna fixa
    larg = {k: max(36, min(int(v), 2000)) for k, v in (larguras or {}).items()
            if k in COLUNAS_CONHECIDAS and isinstance(v, (int, float))}
    try:
        with bins.editar(proj, rel) as ed:
            ed.dados["colunas"] = {"colunas": cols, "larguras": larg}
            ed.mudou = True
    except bins.BinDeOutro:
        return {"colunas": cols, "larguras": larg, "so_aqui": True}
    return {"colunas": cols, "larguras": larg}


# ── a lista da bin, em páginas, com os grupos sob demanda ─────────────────────────────────────────────────────────

def _bin(caminho: str):
    """(o projeto, a bin relativa) — `caminho` tem de ser o arquivo de uma bin (`.cartabin`) dentro de uma Carta."""
    p = caminho_aceito(caminho)
    raiz = carta_de(p.parent if p.is_file() else p)
    if raiz is None:
        raise CartaErro(f"{p.name} não está dentro de um projeto")
    if not p.name.endswith(".cartabin"):
        raise CartaErro(f"{p.name} é uma pasta: escolha uma Carta dentro dela")
    proj = abrir(raiz)
    rel = "" if p.resolve() == raiz.resolve() else str(p.resolve().relative_to(raiz.resolve())).replace("\\", "/")
    return proj, rel


def _com_grupo(l: dict, referenciados: bool) -> dict:
    """Com "Mostrar clipes referenciados", o item que usa outros vira GRUPO: `filhos` = quantos ele usa (um nível)."""
    n = len(l.get("partes") or []) if l.get("item") else 0
    return {**l, "filhos": n if referenciados else 0}


def lista(caminho: str, inicio: int = 0, quantos: int = TAM_DA_PAGINA, referenciados: bool = False) -> dict:
    """Uma PÁGINA do que está direto na bin `caminho`: `{total, inicio, linhas, carta}`. Os itens vêm com `filhos`
    (o grupo); o que eles usam vem por `filhos_de`, quando o editor abre o grupo."""
    from . import vista
    proj, rel = _bin(caminho)
    todas = vista.conteudo(proj, [rel])
    inicio = max(0, int(inicio or 0))
    quantos = max(1, min(int(quantos or TAM_DA_PAGINA), 2000))
    pagina = [_com_grupo(l, referenciados) for l in todas[inicio:inicio + quantos]]
    return {"total": len(todas), "inicio": inicio, "linhas": pagina,
            "carta": {"raiz": str(proj.raiz), "nome": proj.nome, "bin": rel}}


def filhos_de(caminho: str, item_id: str, inicio: int = 0, quantos: int = TAM_DA_PAGINA) -> dict:
    """O 1º nível do que o item `item_id` usa (abrir o grupo), em PÁGINAS: `{item, total, inicio, linhas}`. As linhas
    vêm como reveladas na bin `caminho`, cada uma com `filhos` (um subclipe aberto mostra as mídias dele). A ordem — os
    itens, depois o vídeo, depois o som, por nome — sai do que já está lido; só a página vira linha."""
    from . import itens as _itens
    from . import referencias as _refs
    from . import vista
    proj, rel = _bin(caminho)
    itens_ = {d["id"]: d for _c, d in _itens.todos(proj)}
    d = itens_.get(item_id)
    if d is None:
        raise CartaErro("esse item não está mais na Carta")
    refs = {d2["id"]: d2 for _c, d2 in _refs.todas(proj)}

    def ordem(par):
        k, i = par
        if k == "item":
            return (0, str((itens_.get(i) or {}).get("nome", "")).lower())
        r = refs.get(i) or {}
        som = (r.get("identidade") or {}).get("tipo") == "audio" or r.get("tipo") == "audio"
        return (2 if som else 1, str(r.get("nome", "")).lower())

    ids = [i for _k, i in sorted(_itens.partes(d), key=ordem)]
    inicio = max(0, int(inicio or 0))
    quantos = max(1, min(int(quantos or TAM_DA_PAGINA), 2000))
    pedaco = ids[inicio:inicio + quantos]
    linhas = {l["id"]: l for l in vista.conteudo(proj, [rel], so=pedaco)}
    return {"item": item_id, "total": len(ids), "inicio": inicio,
            "linhas": [_com_grupo(linhas[i], True) for i in pedaco if i in linhas]}


# ── "quais mídias estão abaixo desta pasta" (a busca e a análise pela Carta) ─────────────────────────────────────

_CACHE_CARTAS: dict[str, tuple[float, list[str]]] = {}
_VALIDADE_S = 30.0


def cartas_abaixo(caminho: str, prazo_s: float = 20.0) -> dict:
    """As Cartas em `caminho` e abaixo dele (a própria, se for uma; e as que contêm `caminho`, pela de cima).

    `{cartas: [raiz…], completo}` — `completo: false` quando o prazo acabou antes de varrer tudo (um HD inteiro: a
    página diz que a busca foi parcial, nunca finge que viu tudo). Sem descer nas ocultas nem na mídia gerenciada."""
    p = caminho_aceito(caminho)
    chave = str(p)
    agora = time.monotonic()
    guardado = _CACHE_CARTAS.get(chave)
    if guardado and agora - guardado[0] < _VALIDADE_S:
        return {"cartas": list(guardado[1]), "completo": True}
    achadas: list[str] = []
    de_cima = carta_de(p)
    if de_cima is not None and de_cima != p:
        achadas.append(str(de_cima))
    completo = True
    fim = agora + prazo_s
    pilha = [p]
    while pilha:
        if time.monotonic() > fim:
            completo = False
            break
        atual = pilha.pop()
        if e_carta(atual):
            achadas.append(str(atual))
        try:
            with os.scandir(atual) as it:
                subs = [Path(e.path) for e in it if e.is_dir(follow_symlinks=False) and _visivel(e.name)]
        except OSError:
            continue
        pilha.extend(sorted(subs, reverse=True))
    achadas = sorted(dict.fromkeys(achadas))
    if completo:
        _CACHE_CARTAS[chave] = (agora, achadas)
    return {"cartas": achadas, "completo": completo}


def midias_abaixo(caminho: str, prazo_s: float = 20.0) -> dict:
    """`{cartas: [{raiz, nome, midias: [id…]}], total, completo}` — as mídias de cada Carta em `caminho` ou abaixo.
    Dentro de uma Carta, só as mídias das bins abaixo de `caminho` (uma bin = só ela e as de dentro)."""
    from . import itens as _itens
    from . import referencias as _refs
    from .vista import _midias_de_baixo
    r = cartas_abaixo(caminho, prazo_s)
    p = caminho_aceito(caminho).resolve()
    saida, total = [], 0
    for raiz in r["cartas"]:
        try:
            proj = abrir(raiz)
        except CartaErro:
            continue
        raiz_r = Path(raiz).resolve()
        dentro_da_bin = p != raiz_r and raiz_r in p.parents
        def na_bin(c: Path) -> bool:
            pai = c.parent.resolve()
            return pai == p or p in pai.parents

        ids = []
        refs = _refs.todas(proj)
        for c, d in refs:
            if not dentro_da_bin or na_bin(c):
                ids.append(d["id"])
        if dentro_da_bin:
            # o que os itens DA BIN usam também é dela (a timeline usa mídias que moram ocultas na Carta)
            existentes = {d["id"] for _c, d in refs}
            itens_ = {d["id"]: (c, d) for c, d in _itens.todos(proj)}
            for i, (c, _d) in itens_.items():
                if na_bin(c):
                    for m in _midias_de_baixo(i, itens_, set()):
                        if m in existentes and m not in ids:
                            ids.append(m)
        total += len(ids)
        saida.append({"raiz": raiz, "nome": proj.nome, "midias": ids})
    return {"cartas": saida, "total": total, "completo": r["completo"]}


# ── a aba ARQUIVOS (etapa 5.3): as formas de cada mídia da seleção, com o estado AQUI e o das outras máquinas ─────────

#: a forma em palavra de editor (a ordem é a das linhas: o que o MC gerencia, o original de câmera, o convertido). ⭐ Os
#  MESMOS nomes do "Adicionar referência" e do "Indicar arquivo…" (autor, 2026-11-29: "Media Composer" na coluna confundia)
ROTULO_DA_FORMA = {"avid": "OP-Atom", "original": "original", "trabalho": "convertida"}
_ORDEM_DA_FORMA = {"avid": 0, "original": 1, "trabalho": 2}
#: até quantas formas a aba SONDA o codec do que nunca foi sondado; acima disso só o guardado (uma timeline de
#: milhares de mídias não pode esperar um ffprobe por arquivo)
SONDA_ATE = 60


def _quando(ts: str) -> str:
    """`2026-11-14T10:07…` → `14/11/2026`."""
    d = str(ts or "")[:10].split("-")
    return f"{d[2]}/{d[1]}/{d[0]}" if len(d) == 3 else ""


def _no_outro_volume(f: dict, aqui: str, vols: list[dict]) -> str:
    """O volume montado AQUI onde está o mesmo caminho relativo (o HD com outro nome, outra máquina): o passo 3 do
    relink (só `stat`, sem varrer). "" = em nenhum."""
    rel = str(f.get("relativo") or "")
    if not rel:
        return ""
    for v in vols:
        c = os.path.join(v["caminho"], *rel.split("/"))
        if os.path.normpath(c) != os.path.normpath(aqui) and os.path.exists(c):
            return v["nome"]
    return ""


def arquivos(caminho: str, ids: list[str], prazo_s: float = 20.0) -> dict:
    """As MÍDIAS por trás da seleção `ids` (a própria mídia; de um item, tudo o que ele usa, descendo as camadas) e, em
    cada uma, as FORMAS do diário: `{midias: [{id, nome, tipo, tc, duracao, formas: [...]}], contas, completo}`.

    Cada forma: `forma` (avid/original/trabalho) e `rotulo`, `arquivo` (o caminho NESTA máquina), `n` (arquivos da
    OP-Atom), `estado` — "online"/"offline" MEDIDO aqui agora, ou "outra" (o caminho é de outra máquina e não se traduz
    para esta: vale o que o diário dela diz) —, `volta_por` (offline aqui, mas o mesmo caminho existe em outro volume
    montado), `maquina` e `visto` (quem gravou o fato e quando), `por` ("entrou por aqui", "indicada pelo editor"…),
    `codec` e `res`. `completo: false` = o prazo acabou (um volume de rede lento): o resto vem sem o estado medido."""
    from . import diario
    from . import itens as _itens
    from . import referencias as _refs
    from .projeto import maquina
    from .vista import _arquivos_traduzidos, _canais, _letras_por_rotulo, _midias_de_baixo, _tempos, _relogio, \
        _taxa_do_projeto, codec, codec_guardado, resolucao, traduzir, TIPO, _gravar_codecs
    proj, _rel = _bin(caminho)
    refs = {d["id"]: (c, d) for c, d in _refs.todas(proj)}
    itens_ = {d["id"]: (c, d) for c, d in _itens.todos(proj)}
    ids_midias: list[str] = []
    vistos: set[str] = set()
    for i in ids or []:
        for m in ([i] if i in refs else _midias_de_baixo(i, itens_, vistos) if i in itens_ else []):
            if m not in ids_midias:
                ids_midias.append(m)
    formas = diario.formas(proj)
    letras = _letras_por_rotulo()
    vols = volumes()
    esta = maquina()
    taxa = _taxa_do_projeto(proj)
    relogio = _relogio(refs, itens_, taxa)
    sondar = sum(len(formas.get(m, [])) for m in ids_midias) <= SONDA_ATE
    fim = time.monotonic() + prazo_s
    completo = True
    contas = {"midias": 0, "online": 0, "offline": 0, "volta": 0, "outra": 0, "sem_forma": 0, "formas": {}}
    saida = []
    for m in ids_midias:
        if m not in refs:
            continue
        _c, d = refs[m]
        ident = d.get("identidade") or {}
        fs = formas.get(m, [])
        linhas = []
        # a INDICADA pelo editor primeiro, dentro da mesma forma (5.6: a antiga fica, mas embaixo)
        for f in sorted(fs, key=lambda f: (_ORDEM_DA_FORMA.get(f.get("forma"), 9),
                                           not str(f.get("por", "")).startswith("indicada"), str(f.get("ts", "")))):
            aqui = traduzir(f, letras)
            de_outra_so = bool(re.match(r"^[A-Za-z]:[\\/]|^\\\\", aqui)) if os.name != "nt" else aqui.startswith("/")
            medir = time.monotonic() < fim
            if not medir:
                completo = False
            if de_outra_so or not aqui:
                estado = "outra"
            elif not medir:
                estado = "nao_medido"
            else:
                estado = "online" if os.path.exists(aqui) else "offline"
            volta = _no_outro_volume(f, aqui, vols) if estado == "offline" and medir else ""
            arqs = _arquivos_traduzidos(f, aqui)
            cod, res = "", ""
            if estado == "online":
                can = _canais(ident, fs)
                cod = (codec(aqui, can) if sondar else codec_guardado(aqui, can)) or ""
                res = resolucao(aqui)
            linhas.append({"forma": f.get("forma", ""), "rotulo": ROTULO_DA_FORMA.get(f.get("forma"), f.get("forma", "")),
                           "arquivo": aqui, "n": max(1, len(arqs)), "arquivos": arqs, "estado": estado, "volta_por": volta,
                           "volume": f.get("volume", ""), "maquina": f.get("maquina", ""), "esta_maquina": f.get("maquina") == esta,
                           "visto": _quando(f.get("ts", "")), "por": f.get("por", ""), "codec": cod, "res": res})
            contas["formas"][f.get("forma", "")] = contas["formas"].get(f.get("forma", ""), 0) + 1
        estados = {x["estado"] for x in linhas}
        contas["midias"] += 1
        if not linhas:
            contas["sem_forma"] += 1
        elif "online" in estados:
            contas["online"] += 1
        elif "offline" in estados:
            contas["offline"] += 1
            if any(x["volta_por"] for x in linhas):
                contas["volta"] += 1
        else:
            contas["outra"] += 1
        tempos = _tempos(relogio, m, taxa)
        saida.append({"id": m, "nome": d.get("nome", ""), "tipo": TIPO.get(d.get("tipo", ""), d.get("tipo", "")),
                      "tc": tempos.get("tc", ""), "duracao": tempos.get("duracao", ""), "formas": linhas})
    if sondar:
        _gravar_codecs()
    return {"midias": saida, "contas": contas, "completo": completo}
