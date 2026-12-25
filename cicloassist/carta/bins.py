"""A bin da Carta num arquivo só, `<nome>.cartabin` (formato `bin/1`; proposta 2026-11-28-bin-com-cadeado).

As pastas do editor são só ORGANIZAÇÃO; o conteúdo mora nas bins, como a `.avb` do Media Composer. Uma bin guarda as
mídias (a identidade de cada uma), os itens (subclipe, sincronizado, multicâmera, timeline) e as colunas — e carrega,
OCULTO, tudo o que os seus itens usam (o fecho da bin do Avid): quem puxa uma bin leva tudo, sem abrir outras.

    {"carta_aberta": "bin/1", "id": "…", "nome": "D01",
     "colunas": {"colunas": [...], "larguras": {...}} | null,
     "entradas": [{"arquivo": "A001_C003.ref.json", "oculta": false, "dados": {<o .ref.json/.item.json de antes>}}],
     "gravado": {"por": "lohan", "maquina": "MAQUINA-1", "ts": "…"}}

⭐ Por que um arquivo (medido no NAS por SMB, 2026-11-28): abrir um arquivo custa 13–18 ms e o SMB não guarda cache —
uma Carta de 5.000 mídias em arquivos soltos levava 227 s para abrir e 14 min para gravar; a mesma bin num arquivo de
~4 MB se lê em 0,02 s e se grava em 0,18 s.

⭐ Só quem tem o CADEADO grava (`cadeado.py`); antes de gravar, a versão anterior vai para
`.carta/versoes/<id da bin>/` — o nosso Attic (decisão do autor: todas, por enquanto; nada se apaga).
⛔ Quem perdeu o cadeado não grava por cima: grava `<nome> – cópia de <quem> <data>.cartabin` (`copia_de_quem_perdeu`).

O que é de UMA máquina (onde cada mídia está nela, o relink) continua no diário, fora da bin e sem cadeado.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from ..troca import trocar
from . import cadeado as _cad
from . import forma as _forma
from .projeto import PARCIAL, CartaErro, Projeto, _podar, maquina

FORMATO = "bin/1"
SUFIXO = ".cartabin"
VERSOES = "versoes"
ANTIGO = "antigo"


class CadeadoPerdido(CartaErro):
    """A bin não é mais desta máquina (assumida por outro, ou o cadeado apagado à mão): nada foi gravado nela."""


class CadeadoIlegivel(CartaErro):
    """Não deu para LER o cadeado agora (a rede ou o disco piscou): não se sabe se a bin é minha, então nada se grava —
    e nada se perde, a bin continua aberta e o gesto se repete (2026-12-24)."""

    def __init__(self, bin_: str | Path) -> None:
        super().__init__(f"não consegui ler o cadeado da Carta {nome_da_bin(bin_)} agora: nada foi gravado, tente de "
                         f"novo. Se continuar, apague {_cad.do_arquivo(bin_).name} na pasta dela")


def e_bin(p: str | Path) -> bool:
    return Path(p).name.endswith(SUFIXO) and not Path(p).name.startswith("._")


def nome_da_bin(p: str | Path) -> str:
    n = Path(p).name
    return n[: -len(SUFIXO)] if n.endswith(SUFIXO) else n


def ler(caminho: str | Path) -> dict | None:
    """A bin, ou None se não for uma bin legível deste formato."""
    try:
        d = json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):   # ⛔ H2-1 (2026-12-12): a bin funda levanta RecursionError
        return None
    if not isinstance(d, dict) or d.get("carta_aberta") != FORMATO or not d.get("id"):
        return None
    d.setdefault("entradas", [])
    d.setdefault("colunas", None)
    # ⛔ (2026-12-24) o `id` da bin vira pasta (`versoes/<id>`) e o `arquivo` da entrada vira caminho: com barra, saíam da
    #   Carta ou procuravam um host da rede. A entrada torta sai da vista e fica guardada na própria bin: nada se perde.
    if not _forma.nome_simples(d["id"]) or not isinstance(d["entradas"], list):
        return None
    tortas = [e for e in d["entradas"] if not _forma.entrada(e)]
    if tortas:
        antes = d.get("ilegiveis")
        d["ilegiveis"] = (antes if isinstance(antes, list) else []) + tortas
        d["entradas"] = [e for e in d["entradas"] if _forma.entrada(e)]
    for e in d["entradas"]:
        e["dados"].setdefault("nome", e["arquivo"].split(".")[0])
    return d


def _nome_limpo(nome: str) -> str:
    limpo = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nome or "").strip(" .")
    return limpo or "bin"


def _livre(pasta: Path, base: str) -> Path:
    n, destino = 1, pasta / f"{base}{SUFIXO}"
    while destino.exists():
        n += 1
        destino = pasta / f"{base} ({n}){SUFIXO}"
    return destino


def _carimbo() -> dict:
    return {"por": _cad._usuario(), "maquina": maquina(), "ts": _cad._agora()}


def _escrever(caminho: Path, dados: dict) -> None:
    # nome único por gravação: com o PID só, duas threads do serviço escreviam no mesmo parcial (2026-12-24)
    tmp = caminho.with_name(f"{caminho.name}.{uuid.uuid4().hex}{PARCIAL}")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(dados, ensure_ascii=False, indent=1) + "\n")
        f.flush()
        os.fsync(f.fileno())
    trocar(tmp, caminho)


def nova(proj: Projeto, pasta: str | Path, nome: str) -> tuple[Path, dict]:
    """Cria a bin VAZIA `<pasta>/<nome>.cartabin` (a pasta é do editor e tem de existir). Nunca por cima de outra:
    mesmo nome ganha " (2)"; a criação é exclusiva (`O_EXCL`), duas máquinas criando juntas não se pisam."""
    destino_dir = (proj.raiz / pasta).resolve()
    raiz = proj.raiz.resolve()
    if destino_dir != raiz and raiz not in destino_dir.parents:
        raise CartaErro(f"{pasta} fica fora do projeto")
    if not destino_dir.is_dir():
        raise CartaErro(f"a pasta {pasta} não existe no projeto")
    dados = {"carta_aberta": FORMATO, "id": uuid.uuid4().hex, "nome": nome.strip() or "bin", "colunas": None,
             "entradas": [], "gravado": _carimbo()}
    base = _nome_limpo(nome)
    while True:
        destino = _livre(destino_dir, base)
        try:
            fd = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(dados, ensure_ascii=False, indent=1) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return destino, dados


def guardar_versao(proj: Projeto, caminho: Path, bin_id: str) -> Path | None:
    """O Attic: a bin como está AGORA vai para `.carta/versoes/<id>/<data>__<máquina>.cartabin` (cópia; a bin fica)."""
    if not caminho.exists():
        return None
    pasta = proj.interna / VERSOES / bin_id
    pasta.mkdir(parents=True, exist_ok=True)
    marca = datetime.datetime.now().strftime("%Y-%m-%dT%H%M%S-%f")
    destino = pasta / f"{marca}__{maquina()}{SUFIXO}"
    shutil.copyfile(caminho, destino.with_name(destino.name + PARCIAL))
    os.replace(destino.with_name(destino.name + PARCIAL), destino)
    return destino


def gravar(proj: Projeto, caminho: str | Path, dados: dict, cad: _cad.Cadeado) -> Path:
    """Grava a bin — SÓ com o cadeado dela, conferido agora. A versão anterior vai para o Attic antes."""
    caminho = Path(caminho)
    if cad.bin.resolve() != caminho.resolve() or cad.bin_id != dados.get("id"):
        raise CartaErro("o cadeado é de outra bin")
    if not cad.conferir():
        if cad.ilegivel:
            raise CadeadoIlegivel(caminho)
        raise CadeadoPerdido(f"a Carta {nome_da_bin(caminho)} não está mais com você: nada foi gravado nela")
    guardar_versao(proj, caminho, dados["id"])
    dados = {**dados, "gravado": _carimbo()}
    _escrever(caminho, dados)
    return caminho


def copia_de_quem_perdeu(proj: Projeto, caminho: str | Path, dados: dict) -> Path:
    """O trabalho de quem perdeu o cadeado vai para uma bin NOVA ao lado: "CENA 07 – cópia de lohan 28-11 15h10".
    Nunca por cima da bin de outro (regra da casa: sem perda). As entradas mantêm o `id` (a mesma mídia em duas bins é
    a mesma mídia)."""
    caminho = Path(caminho)
    quando = datetime.datetime.now().strftime("%d-%m %Hh%M")
    nome = f"{nome_da_bin(caminho)} – cópia de {_cad._usuario()} {quando}"
    # ⛔ as duas resolvidas (2026-12-24): a bin já vem resolvida e a raiz não; com a Carta aberta por um atalho (o
    #    `/tmp` do Mac, um volume montado por outro nome) o `relative_to` falhava e o trabalho não ia para cópia nenhuma
    destino, nova_bin = nova(proj, caminho.parent.resolve().relative_to(proj.raiz.resolve()), nome)
    nova_bin.update({k: v for k, v in dados.items() if k in ("entradas", "colunas", "ilegiveis")})
    nova_bin["copia_de"] = {"bin": dados.get("id"), "nome": dados.get("nome")}
    _escrever(destino, nova_bin)
    return destino


def todas(proj: Projeto) -> list[Path]:
    """Os arquivos de bin do projeto (fora da `.carta/` e da quarentena), em ordem de caminho."""
    out = []
    for pasta, subpastas, arquivos in os.walk(proj.raiz):
        _podar(Path(pasta), subpastas)
        out.extend(Path(pasta) / a for a in arquivos if e_bin(a))
    return sorted(out)


# ── as ENTRADAS: onde cada mídia e item mora, agora dentro de uma bin ─────────
#
# ⭐ O resto da Carta continua vendo `(caminho, dados)`: o caminho de uma entrada é VIRTUAL — `<bin>/<arquivo>` (a
#   `.parent` é a bin: "a pasta onde mora" vira "a bin onde mora") e o oculto é `<bin>/.ocultas/<arquivo>` (o fecho da
#   bin do Avid: o que os itens dela usam e a lista não mostra). A mesma `id` pode morar em várias bins (o oculto é
#   CÓPIA: cada bin é completa sozinha); o projeto inteiro junta pela `id`, a visível primeiro.

OCULTAS = ".ocultas"

#: os cadeados que ESTE processo tem (a janela abriu a bin): {bin resolvida: Cadeado}
_MEUS: dict[str, _cad.Cadeado] = {}
_OBS = _cad.Observador()
#: os PEDIDOS que esta máquina fez (bin → o cadeado reservado, que vale se o dono liberar)
_PEDIDOS: dict[str, _cad.Cadeado] = {}
#: ⭐ (autor, 2026-11-29: "clique vê, duplo clique abre") um gesto que ESCREVE numa bin só vista e livre a ABRE: o
#  cadeado fica (a bin entra nas Abertas). Só no serviço — o `__main__` liga; um script ou outro motor que grava pega e
#  solta, como sempre.
MANTER_AO_GRAVAR = False
_LIDAS: dict[str, tuple[tuple, dict]] = {}


class BinDeOutro(CartaErro):
    """A bin está aberta por outra pessoa: só leitura aqui."""


def _chave(p: Path) -> str:
    return os.path.normcase(str(Path(p).resolve()))


# ── a trava de cada bin, entre as threads DESTE processo ─────────────────────
#
# ⛔ O cadeado em disco separa MÁQUINAS; dentro do serviço (uma thread por pedido) não havia nada: com a bin aberta na
#   janela, dois gestos juntos liam a mesma bin e o último a gravar apagava o do outro, os dois dizendo "ok" (medido em
#   2026-12-24: 5 a 7 mídias perdidas por rodada). A trava cobre da leitura à gravação.
# ⭐ Ordem: primeiro a trava, depois o cadeado. Quem precisa de duas bins usa `travar`, que pega na ordem da chave — e
#   dentro dela só edita as bins que travou. Nunca pegar uma trava nova segurando outra.

_TRAVAS: dict[str, threading.RLock] = {}
_TRAVA_DAS_TRAVAS = threading.Lock()
#: gravar uma bin custa ~0,2 s no NAS; passar disto é defeito, e o editor lê uma frase em vez de uma janela parada
PRAZO_DA_TRAVA_S = 60.0


def _trava(k: str) -> threading.RLock:
    with _TRAVA_DAS_TRAVAS:
        return _TRAVAS.setdefault(k, threading.RLock())


def _prender(bin_: str | Path, prazo: float | None = None) -> threading.RLock:
    t = _trava(_chave(bin_))
    if not t.acquire(timeout=PRAZO_DA_TRAVA_S if prazo is None else max(0.0, prazo)):
        raise CartaErro(f"a Carta {nome_da_bin(bin_)} está ocupada com outra gravação deste app: nada foi gravado, "
                        "tente de novo")
    return t


@contextmanager
def travar(*bins_: str | Path):
    """Segura uma ou mais bins neste processo, sempre na mesma ordem (dois gestos cruzados não se esperam)."""
    presas, fim = [], time.monotonic() + PRAZO_DA_TRAVA_S
    try:
        for b in sorted({_chave(b): b for b in bins_}.items()):
            presas.append(_prender(b[1], fim - time.monotonic()))
        yield
    finally:
        for t in reversed(presas):
            t.release()


def lugar(bin_: Path, arquivo: str, oculta: bool = False) -> Path:
    return Path(bin_) / OCULTAS / arquivo if oculta else Path(bin_) / arquivo


def do_lugar(c: str | Path) -> tuple[Path, str, bool]:
    """(a bin, o arquivo, oculta?) de um caminho de entrada — ou CartaErro se não for de uma bin."""
    c = Path(c)
    if c.parent.name == OCULTAS and e_bin(c.parent.parent):
        return c.parent.parent, c.name, True
    if e_bin(c.parent):
        return c.parent, c.name, False
    raise CartaErro(f"{c.name} não mora numa bin")


def e_oculto(c: str | Path) -> bool:
    c = Path(c)
    return c.parent.name == OCULTAS and e_bin(c.parent.parent)


def lida(bin_: str | Path) -> dict | None:
    """A bin lida, guardada enquanto a data e o tamanho do arquivo não mudam (⚠️ quem usa não altera os dicionários)."""
    b = Path(bin_)
    try:
        st = os.stat(b)
    except OSError:
        return None
    marca = (st.st_mtime_ns, st.st_size)
    k = _chave(b)
    memo = _LIDAS.get(k)
    if memo and memo[0] == marca:
        return memo[1]
    d = ler(b)
    if d is not None:
        _LIDAS[k] = (marca, d)
    return d


def entradas(proj: Projeto) -> list[tuple[Path, dict]]:
    """Todas as entradas de todas as bins: `(caminho virtual, dados)`."""
    out = []
    for b in todas(proj):
        d = lida(b)
        if d:
            out.extend((lugar(b, e["arquivo"], bool(e.get("oculta"))), e["dados"]) for e in d["entradas"]
                       if isinstance(e, dict) and isinstance(e.get("dados"), dict) and e.get("arquivo"))
    return out


def unicas(proj: Projeto, sufixo: str) -> list[tuple[Path, dict]]:
    """As entradas de um tipo (`.ref.json` ou `.item.json`), UMA por `id`: a visível antes da oculta, e entre visíveis a
    primeira pela ordem das bins."""
    por_id: dict[str, tuple[Path, dict]] = {}
    for c, d in entradas(proj):
        if not c.name.endswith(sufixo) or not d.get("id"):
            continue
        antes = por_id.get(d["id"])
        if antes is None or (e_oculto(antes[0]) and not e_oculto(c)):
            por_id[d["id"]] = (c, d)
    return list(por_id.values())


def entrada(c: str | Path) -> dict | None:
    """Os dados da entrada no caminho `c`, ou None."""
    try:
        b, arq, oculta = do_lugar(c)
    except CartaErro:
        return None
    d = lida(b)
    for e in (d or {}).get("entradas", []):
        if e.get("arquivo") == arq and bool(e.get("oculta")) == oculta:
            return e["dados"]
    return None


def resolver(proj: Projeto, bin_: str | Path) -> Path:
    """A bin do pedido: `Cenas/CENA 07.cartabin`, `Cenas/CENA 07` (sem o sufixo) ou o caminho absoluto. Tem de ser uma
    bin que existe DENTRO do projeto — ou CartaErro dizendo."""
    raiz = proj.raiz.resolve()
    if str(bin_) in ("", "."):
        return padrao(proj).resolve()          # "a raiz" = a bin com o nome do projeto
    b = Path(bin_)
    if ".." in b.parts:
        raise CartaErro(f"{bin_} fica fora do projeto")
    if not b.is_absolute():
        b = raiz / b
    if not e_bin(b):
        b = b.with_name(b.name + SUFIXO)
    b = b.resolve()
    if raiz not in b.parents:
        raise CartaErro(f"{bin_} fica fora do projeto")
    if not b.is_file():
        raise CartaErro(f"a Carta {nome_da_bin(b)} não existe mais no projeto (outro editor pode tê-la mudado)")
    return b


# ── o cadeado das bins, neste processo ────────────────────────────────────────

def estado(bin_: str | Path) -> dict:
    """{estado: meu|livre|de_outro|parado, quem, maquina, desde, parado_ha_s} — o que a janela mostra na bin."""
    c = _MEUS.get(_chave(bin_))
    if c is not None and (c.conferir() or c.ilegivel):
        return {"estado": "meu", "quem": c.quem, "maquina": c.maquina, "desde": c.desde}
    if c is not None and _MEUS.get(_chave(bin_)) is c:
        _MEUS.pop(_chave(bin_), None)
    visto = _OBS.olhar(bin_)
    if visto["estado"] != "livre" and _cad.e_sobra(_cad.ler(bin_)):
        # a SOBRA do app anterior desta máquina: para quem olha é livre (abrir a retoma na hora)
        return {"estado": "livre", "sobra": True, "desde": visto.get("desde", "")}
    r = _PEDIDOS.get(_chave(bin_))
    if r is not None:
        visto["pedido"] = {"quando": r.desde}
    return visto


def abrir_para_editar(proj: Projeto, bin_: str | Path) -> dict:
    """A janela abriu a bin: pega o cadeado se ela estiver livre (decisão do autor: como no MC). Devolve o `estado`."""
    b = resolver(proj, bin_)
    with travar(b):      # um gesto que está gravando nesta bin termina antes (2026-12-24)
        return _abrir_para_editar(proj, b)


def _abrir_para_editar(proj: Projeto, b: Path) -> dict:
    k = _chave(b)
    c = _MEUS.get(k)
    retomada = None
    if c is None or not (c.conferir() or c.ilegivel):
        d = lida(b) or {}
        c = _cad.pegar(b, d.get("id", ""))
        acao = "pegou"
        if c is None:
            sobra = _cad.ler(b)
            if _cad.e_sobra(sobra):
                c = _cad.retomar(b, d.get("id", ""), sobra)
                acao, retomada = "retomou", {"desde": sobra.get("desde", ""), "pid": sobra.get("pid")}
        if c is None:
            _MEUS.pop(k, None)
            return estado(b)
        _MEUS[k] = c
        _cancelar_reserva(k)
        from . import diario
        fato = {"fato": "cadeado", "acao": acao, "bin": d.get("id"), "nome": nome_da_bin(b)}
        if retomada:
            fato["de"] = retomada
        diario.acrescentar(proj, fato)
    out = estado(b)
    if retomada:
        out["retomada"] = retomada
    return out


def abertas() -> list[dict]:
    """As bins que esta máquina tem abertas (o cadeado é meu): a seção "Abertas" da janela (autor, 2026-11-29)."""
    out = []
    for c in list(_MEUS.values()):
        if not c.perdido:
            out.append({"caminho": str(c.bin), "nome": nome_da_bin(c.bin)})
    return sorted(out, key=lambda x: x["nome"].lower())


def _cancelar_reserva(k: str) -> None:
    r = _PEDIDOS.pop(k, None)
    if r is not None:
        _cad.cancelar_pedido(r)


def pedir(proj: Projeto, bin_: str | Path) -> dict:
    """Quem vê a bin com outra pessoa PEDE (autor, 2026-11-29). O dono vê em até 5 s e libera ou mantém."""
    b = resolver(proj, bin_)
    e = estado(b)
    if e["estado"] in ("meu", "livre"):
        return abrir_para_editar(proj, b)
    d = lida(b) or {}
    _PEDIDOS[_chave(b)] = _cad.pedir(b, d.get("id", ""))
    from . import diario
    diario.acrescentar(proj, {"fato": "cadeado", "acao": "pediu", "bin": d.get("id"), "nome": nome_da_bin(b),
                              "a": {"quem": e.get("quem"), "maquina": e.get("maquina")}})
    return estado(b)


def cancelar_pedido(proj: Projeto, bin_: str | Path) -> dict:
    b = resolver(proj, bin_)
    _cancelar_reserva(_chave(b))
    return estado(b)


def pedidos_para_mim() -> list[dict]:
    """Os pedidos sem resposta das bins que ESTA máquina tem: a janela mostra o diálogo "X pede a Carta"."""
    out = []
    for c in list(_MEUS.values()):
        p = _cad.ler_pedido(c.bin)
        if p and not p.get("resposta") and p.get("token") != c.token and not c.perdido:
            out.append({"caminho": str(c.bin), "nome": nome_da_bin(c.bin), "quem": p.get("quem") or "alguém",
                        "maquina": p.get("maquina") or "", "quando": p.get("quando") or ""})
    return out


def responder(proj: Projeto, bin_: str | Path, liberar: bool) -> dict:
    """O dono responde: liberar passa a bin a quem pediu (a minha vai para leitura); manter fica escrito para ele."""
    b = resolver(proj, bin_)
    with travar(b):      # liberar no meio de uma gravação minha mandaria o gesto para uma cópia (2026-12-24)
        return _responder(proj, b, liberar)


def _responder(proj: Projeto, b: Path, liberar: bool) -> dict:
    c = _MEUS.get(_chave(b))
    if c is None or not c.conferir():
        if c is not None and c.ilegivel:
            raise CadeadoIlegivel(b)
        raise BinDeOutro(f"a Carta {nome_da_bin(b)} não está mais com você")
    p = _cad.ler_pedido(b) or {}
    if not _cad.responder(c, liberar):
        return estado(b)
    if liberar:
        _MEUS.pop(_chave(b), None)
    from . import diario
    diario.acrescentar(proj, {"fato": "cadeado", "acao": "liberou a pedido" if liberar else "manteve a pedido",
                              "bin": c.bin_id, "nome": nome_da_bin(b),
                              "para": {"quem": p.get("quem"), "maquina": p.get("maquina")}})
    return estado(b)


def respostas_dos_meus_pedidos() -> list[dict]:
    """O ciclo de quem pediu: o dono liberou (o cadeado no disco tem o MEU token reservado → a bin é minha) ou manteve.
    Pedido apagado sem resposta (o dono fechou a bin, ou alguém apagou à mão) = some, e a janela relê o estado."""
    out = []
    for k, r in list(_PEDIDOS.items()):
        lck = _cad.ler(r.bin) or {}
        if lck.get("ilegivel"):
            continue                                          # não deu para ler: o próximo ciclo olha de novo
        if lck.get("token") == r.token:                       # liberou: o cadeado já é o meu
            _PEDIDOS.pop(k, None)
            r.renovado_em = 0.0                               # renova já (o "n" do dono vira o meu)
            r.n = int(lck.get("n") or 0)
            _MEUS[k] = r
            _cad.cancelar_pedido(r)
            out.append({"caminho": str(r.bin), "nome": nome_da_bin(r.bin), "resposta": "liberou"})
            continue
        p = _cad.ler_pedido(r.bin)
        if p is None or p.get("token") != r.token:
            _PEDIDOS.pop(k, None)
            out.append({"caminho": str(r.bin), "nome": nome_da_bin(r.bin), "resposta": "sumiu"})
        elif p.get("resposta") == "manteve":
            _cad.cancelar_pedido(r)
            _PEDIDOS.pop(k, None)
            out.append({"caminho": str(r.bin), "nome": nome_da_bin(r.bin), "resposta": "manteve",
                        "quem": lck.get("quem") or ""})
    return out


def fechar(proj: Projeto, bin_: str | Path) -> None:
    """A janela fechou a bin (ou o app): libera o cadeado, se for meu."""
    k = _chave(bin_)
    with travar(bin_):   # espera a gravação em curso: soltar no meio dela perdia o gesto (2026-12-24)
        c = _MEUS.get(k)
        if c is None:
            return
        meu = c.conferir()
        if c.ilegivel or not c.liberar():
            raise CadeadoIlegivel(bin_)      # continua nas Abertas: solto sem ler, o cadeado ficaria sem dono no disco
        _MEUS.pop(k, None)
        if meu:
            from . import diario
            diario.acrescentar(proj, {"fato": "cadeado", "acao": "liberou", "bin": c.bin_id, "nome": nome_da_bin(bin_)})


def fechar_todas(proj_de=None) -> None:
    """O app fechando: libera todos os cadeados deste processo."""
    for k, c in list(_MEUS.items()):
        try:
            t = _prender(c.bin, 5.0)         # a gravação em curso termina; presa além disso, o app fecha assim mesmo
        except CartaErro:
            t = None
        try:
            c.liberar()
        except OSError:
            pass
        finally:
            if t is not None:
                t.release()
        _MEUS.pop(k, None)
    for k in list(_PEDIDOS):
        try:
            _cancelar_reserva(k)
        except OSError:
            pass


def assumir(proj: Projeto, bin_: str | Path) -> dict:
    """Assume a bin PARADA (o prazo passou sem renovação). Recusa se ela não estiver parada para quem olha daqui."""
    b = resolver(proj, bin_)
    visto = _OBS.olhar(b)
    if visto["estado"] == "livre":
        return abrir_para_editar(proj, b)
    if visto["estado"] != "parado":
        raise BinDeOutro(f"a Carta {nome_da_bin(b)} está com {visto.get('quem')} e não está parada: não dá para assumir")
    d = lida(b) or {}
    c = _cad.assumir(b, d.get("id", ""), visto)
    if c is None:
        return estado(b)
    _MEUS[_chave(b)] = c
    from . import diario
    diario.acrescentar(proj, {"fato": "cadeado", "acao": "assumiu", "bin": d.get("id"), "nome": nome_da_bin(b),
                              "de": {"quem": visto.get("quem"), "maquina": visto.get("maquina"),
                                     "desde": visto.get("desde")}})
    return estado(b)


def renovar_todas() -> None:
    """O SERVIÇO renova sozinho as bins abertas (a cada `CONFERIR_S`, `__main__`): com a janela da Carta fechada, as
    Abertas continuam suas (2026-11-29). Não tira nada de `_MEUS`: a perdida a janela avisa pelo `ciclo`."""
    for k, c in list(_MEUS.items()):
        t = _trava(k)
        if not t.acquire(blocking=False):
            continue                         # sendo gravada agora: o próximo ciclo renova
        try:
            if _MEUS.get(k) is c:            # fechada enquanto isso: renovar a poria de volta no disco
                c.renovar()
        except OSError:
            pass
        finally:
            t.release()


def ciclo() -> list[dict]:
    """O ciclo de 5 s (a janela chama): confere e, quando é hora, renova cada cadeado meu. Devolve as bins PERDIDAS
    agora (assumidas por outro ou com o cadeado apagado à mão) — a janela avisa na hora."""
    perdidas = []
    for k, c in list(_MEUS.items()):
        t = _trava(k)
        if not t.acquire(blocking=False):
            continue                         # sendo gravada agora: o próximo ciclo confere
        try:
            if _MEUS.get(k) is c and not c.ciclo():
                _MEUS.pop(k, None)
                perdidas.append({"bin": str(c.bin), "nome": nome_da_bin(c.bin)})
        finally:
            t.release()
    return perdidas


class Edicao:
    """O conteúdo de UMA bin aberto para mudar (dentro de `editar`)."""

    def __init__(self, bin_: Path, dados: dict) -> None:
        self.bin, self.dados, self.mudou = bin_, dados, False

    def achar(self, arquivo: str, oculta: bool) -> dict | None:
        return next((e for e in self.dados["entradas"] if e.get("arquivo") == arquivo
                     and bool(e.get("oculta")) == oculta), None)

    def tem_id(self, i: str) -> dict | None:
        return next((e for e in self.dados["entradas"] if (e.get("dados") or {}).get("id") == i), None)

    def livre(self, base: str, sufixo: str, oculta: bool = False) -> str:
        nomes = {e.get("arquivo") for e in self.dados["entradas"] if bool(e.get("oculta")) == oculta}
        n, arq = 1, base + sufixo
        while arq in nomes:
            n += 1
            arq = f"{base} ({n}){sufixo}"
        return arq

    def por(self, arquivo: str, dados: dict, oculta: bool = False) -> Path:
        self.dados["entradas"].append({"arquivo": arquivo, "oculta": oculta, "dados": dados})
        self.mudou = True
        return lugar(self.bin, arquivo, oculta)

    def tirar(self, arquivo: str, oculta: bool) -> dict | None:
        e = self.achar(arquivo, oculta)
        if e is not None:
            self.dados["entradas"].remove(e)
            self.mudou = True
        return e


class editar:
    """`with editar(proj, bin) as ed:` — a bin aberta para mudar, gravada na saída (só se mudou).

    Com o cadeado que a janela já tem; sem ele, pega um SÓ para esta gravação, se a bin estiver livre (um "mandar" do
    NLE com a bin fechada na janela), e solta depois. Bin de outro = `BinDeOutro`, nada muda. ⛔ Se o cadeado se perder
    no meio, o que mudou vai para a CÓPIA ao lado e a mensagem diz (`copia_de_quem_perdeu`)."""

    def __init__(self, proj: Projeto, bin_: str | Path) -> None:
        self.proj, self.bin = proj, resolver(proj, bin_)
        self._cad: _cad.Cadeado | None = None
        self._so_agora = False
        self._perdido = False
        self._presa: threading.RLock | None = None

    def __enter__(self) -> Edicao:
        self._presa = _prender(self.bin)
        try:
            return self._entrar()
        except BaseException:      # sem `__exit__` quando a entrada falha: o cadeado e a trava saem aqui
            try:
                self._soltar()
            finally:
                self._destravar()
            raise

    @property
    def perdida(self) -> bool:
        """A janela tinha a bin e a perdeu: na saída, o que mudar vai para a cópia ao lado."""
        return self._perdido

    def _destravar(self) -> None:
        t, self._presa = self._presa, None
        if t is not None:
            t.release()

    def _entrar(self) -> Edicao:
        k = _chave(self.bin)
        c = _MEUS.get(k)
        if c is not None and not c.conferir():
            if c.ilegivel:
                raise CadeadoIlegivel(self.bin)
            # ⛔ a janela TINHA a bin e a perdeu (assumida, ou o cadeado apagado à mão): o gesto não se perde — vai para
            #    a cópia ao lado, e a mensagem diz
            _MEUS.pop(k, None)
            self._perdido = True
        elif c is None:
            d0 = lida(self.bin) or {}
            c = _cad.pegar(self.bin, d0.get("id", ""))
            if c is None and _cad.e_sobra(_cad.ler(self.bin)):
                c = _cad.retomar(self.bin, d0.get("id", ""), _cad.ler(self.bin) or {})
            if c is None:
                if (_cad.ler_insistindo(self.bin) or {}).get("ilegivel"):
                    raise CadeadoIlegivel(self.bin)
                e = estado(self.bin)
                raise BinDeOutro(f"a Carta {nome_da_bin(self.bin)} está aberta por {e.get('quem') or 'outra pessoa'}"
                                 + (f" ({e['maquina']})" if e.get("maquina") else "") + ": só leitura aqui")
            self._so_agora = True
        self._cad = c
        dados = ler(self.bin)
        if dados is None:
            raise CartaErro(f"a Carta {nome_da_bin(self.bin)} não se lê (formato desconhecido ou estragada)")
        self._ed = Edicao(self.bin, json.loads(json.dumps(dados)))
        return self._ed

    def _soltar(self) -> None:
        if self._so_agora and self._cad is not None:
            if MANTER_AO_GRAVAR and getattr(self, "_ed", None) is not None and self._ed.mudou and not self._cad.perdido:
                # a bin só vista e livre que recebeu um gesto de escrita: fica ABERTA (o cadeado verde, nas Abertas)
                _MEUS[_chave(self.bin)] = self._cad
                from . import diario
                diario.acrescentar(self.proj, {"fato": "cadeado", "acao": "pegou ao gravar", "bin": self._cad.bin_id,
                                               "nome": nome_da_bin(self.bin)})
                return
            if not self._cad.liberar():
                # não deu para ler o cadeado ao soltar: ele ficou no disco e é meu. Vai para as Abertas, que renovam e
                # fecham — largado, a bin apareceria "aberta por" este mesmo editor (2026-12-24)
                _MEUS[_chave(self.bin)] = self._cad

    def __exit__(self, tipo, valor, tb) -> bool:
        try:
            if tipo is None and self._ed.mudou and self._perdido:
                copia = copia_de_quem_perdeu(self.proj, self.bin, self._ed.dados)
                raise CadeadoPerdido(f"a Carta {nome_da_bin(self.bin)} não está mais com você: o que mudou foi "
                                     f"gravado em {nome_da_bin(copia)}, ao lado dela")
            if tipo is None and self._ed.mudou:
                try:
                    gravar(self.proj, self.bin, self._ed.dados, self._cad)
                except CadeadoPerdido:
                    _MEUS.pop(_chave(self.bin), None)
                    copia = copia_de_quem_perdeu(self.proj, self.bin, self._ed.dados)
                    raise CadeadoPerdido(f"a Carta {nome_da_bin(self.bin)} não está mais com você: o que mudou foi "
                                         f"gravado em {nome_da_bin(copia)}, ao lado dela") from None
                _LIDAS.pop(_chave(self.bin), None)
        finally:
            try:
                self._soltar()
            finally:
                self._destravar()
        return False


def relocar(antes: Path, depois: Path) -> None:
    """A bin (ou a pasta com bins) mudou de nome ou de lugar: os cadeados deste processo seguem o caminho novo."""
    a, d = Path(antes).resolve().parent / Path(antes).name, Path(depois).resolve()
    for k, c in list(_MEUS.items()):
        b = c.bin
        try:
            rel = b.resolve().relative_to(a) if b.resolve() != a else Path()
        except ValueError:
            continue
        novo = d / rel if str(rel) != "." else d
        _MEUS.pop(k, None)
        c.bin = novo
        _MEUS[_chave(novo)] = c


def padrao(proj: Projeto) -> Path:
    """A bin com o nome do projeto, na raiz — para quem grava sem saber a bin (a Carta oculta de um envio do
    Conformar). Criada na primeira vez."""
    b = proj.raiz / f"{_nome_limpo(proj.nome)}{SUFIXO}"
    if not b.is_file():
        try:
            b, _ = nova(proj, "", proj.nome)
        except CartaErro:
            pass
    return b


def garantir(proj: Projeto, bin_: str | Path, ids: list[str]) -> int:
    """A bin carrega OCULTO tudo o que os seus itens usam: põe uma cópia de cada `id` (e do que ele usa, descendo) que
    ainda não estiver nela. Devolve quantas entraram."""
    from . import itens as _itens
    por_id: dict[str, tuple[Path, dict]] = {}
    for c, d in entradas(proj):
        if d.get("id") and (d["id"] not in por_id or (e_oculto(por_id[d["id"]][0]) and not e_oculto(c))):
            por_id[d["id"]] = (c, d)
    b = resolver(proj, bin_)
    atual = lida(b) or {"entradas": []}
    presentes = {(e.get("dados") or {}).get("id") for e in atual["entradas"]}
    faltam, fila, vistos = [], list(ids), set()
    while fila:
        i = fila.pop()
        if i in vistos or i not in por_id:
            continue
        vistos.add(i)
        c, d = por_id[i]
        if i not in presentes:
            faltam.append((c, d))
        if d.get("carta_aberta") == _itens.FORMATO:
            fila.extend(pid for _, pid in _itens.partes(d))
    if not faltam:
        return 0
    with editar(proj, b) as ed:
        for c, d in faltam:
            if not ed.tem_id(d["id"]):
                ed.por(d["id"] + _sufixo(c), d, oculta=True)
    return len(faltam)


# ── o conversor: a Carta de arquivos soltos → bins ────────────────────────────

def _soltos(proj: Projeto):
    from . import itens, referencias
    from .projeto import arquivos_do_editor, arquivos_ocultos
    for p in [*arquivos_do_editor(proj), *arquivos_ocultos(proj)]:
        if p.name.endswith(referencias.SUFIXO):
            d = referencias.ler(p)
        elif p.name.endswith(itens.SUFIXO):
            d = itens.ler(p)
        else:
            continue
        if d:
            yield p, d


def converter(proj: Projeto, fazer: bool = False) -> dict:
    """Leva uma Carta de arquivos soltos (`.ref.json`/`.item.json`) ao formato de bins. Sem `fazer`, só diz o plano.

    Cada pasta do editor que tem referências ou itens vira UMA bin com o nome dela, ao lado dela (a raiz vira a bin
    com o nome do projeto, dentro da raiz). Cada bin leva, OCULTO, tudo o que os seus itens usam (de qualquer lugar).
    As colunas da pasta vão para a bin. ⛔ Nada se apaga: os arquivos antigos (e a pasta que ficar vazia) vão para
    `.carta/antigo/<data>/<de onde vieram>`."""
    from . import itens as _itens
    from .navegador import COLUNAS_DA_BIN
    raiz = proj.raiz.resolve()
    por_id: dict[str, tuple[Path, dict]] = {}
    por_pasta: dict[Path, list[tuple[Path, dict]]] = {}
    for p, d in _soltos(proj):
        por_id.setdefault(d["id"], (p, d))
        if p.parent.resolve() != proj.ocultas.resolve():
            por_pasta.setdefault(p.parent.resolve(), []).append((p, d))

    def fecho(ids: list[str]) -> list[str]:
        vistos, fila = [], list(ids)
        while fila:
            i = fila.pop()
            if i in vistos or i not in por_id:
                continue
            vistos.append(i)
            d = por_id[i][1]
            if d.get("carta_aberta") == _itens.FORMATO:
                fila.extend(pid for _, pid in _itens.partes(d))
        return vistos

    plano = []
    for pasta in sorted(por_pasta):
        visiveis = sorted(por_pasta[pasta], key=lambda t: t[0].name.lower())
        ids_vis = [d["id"] for _, d in visiveis]
        ocultos = [i for i in fecho(ids_vis) if i not in ids_vis]
        if pasta == raiz:
            destino_dir, nome = raiz, proj.nome
        else:
            destino_dir, nome = pasta.parent, pasta.name
        plano.append({"pasta": pasta, "destino_dir": destino_dir, "nome": nome, "visiveis": visiveis,
                      "ocultos": [por_id[i] for i in ocultos]})
    conta = {"bins": [], "entradas": 0, "ocultas": 0, "sem_uso": 0}
    usados_ocultos = {d["id"] for b in plano for _, d in b["ocultos"]}
    sem_uso = [(p, d) for p, d in _soltos(proj)
               if p.parent.resolve() == proj.ocultas.resolve() and d["id"] not in usados_ocultos]
    conta["sem_uso"] = len(sem_uso)
    for b in plano:
        conta["bins"].append((b["destino_dir"] / f"{_nome_limpo(b['nome'])}{SUFIXO}").relative_to(raiz).as_posix())
        conta["entradas"] += len(b["visiveis"])
        conta["ocultas"] += len(b["ocultos"])
    if not fazer:
        return conta

    data = datetime.date.today().isoformat()
    antigo = proj.interna / ANTIGO / data

    def guardar_antigo(p: Path) -> None:
        try:
            rel = p.resolve().relative_to(raiz)
        except ValueError:
            return
        destino = antigo / rel
        destino.parent.mkdir(parents=True, exist_ok=True)
        if p.exists():
            shutil.move(str(p), str(destino))

    feitas = []
    for b in plano:
        caminho, dados = nova(proj, b["destino_dir"].relative_to(raiz), b["nome"])
        dados["entradas"] = ([{"arquivo": p.name, "oculta": False, "dados": d} for p, d in b["visiveis"]]
                             + [{"arquivo": d["id"] + _sufixo(p), "oculta": True, "dados": d} for p, d in b["ocultos"]])
        try:
            cols = json.loads((b["pasta"] / COLUNAS_DA_BIN).read_text(encoding="utf-8"))
            dados["colunas"] = {"colunas": cols.get("colunas"), "larguras": cols.get("larguras") or {}}
        except (OSError, ValueError, RecursionError, AttributeError):
            pass
        dados["convertida_de"] = str(b["pasta"].relative_to(raiz)) if b["pasta"] != raiz else ""
        _escrever(caminho, dados)
        feitas.append((b, caminho))
    if sem_uso:
        # ⭐ o oculto que nenhum item usa (removido da vista): fica no fecho da bin do projeto, com a MESMA `id` — mandá-lo
        #    de novo o traz de volta, com as formas que o diário já tem
        b_raiz = padrao(proj)
        d_raiz = ler(b_raiz) or {}
        d_raiz.setdefault("entradas", []).extend({"arquivo": d["id"] + _sufixo(p), "oculta": True, "dados": d}
                                                 for p, d in sem_uso)
        _escrever(b_raiz, d_raiz)
    for b, _ in feitas:
        for p, _d in b["visiveis"]:
            guardar_antigo(p)
        guardar_antigo(b["pasta"] / COLUNAS_DA_BIN)
    for p, _d in [*(o for b in plano for o in b["ocultos"]), *sem_uso]:
        if p.parent.resolve() == proj.ocultas.resolve():
            guardar_antigo(p)
    for b, _ in feitas:   # a pasta que ficou vazia (só sombras do sistema) vai junto: a bin ao lado já é ela
        pasta = b["pasta"]
        if pasta != raiz and pasta.is_dir() and all(
                x.name.startswith("._") or x.name in (".DS_Store", "Thumbs.db", "desktop.ini") for x in pasta.iterdir()):
            guardar_antigo(pasta)
    return conta


def _sufixo(p: Path) -> str:
    from . import itens, referencias
    return itens.SUFIXO if p.name.endswith(itens.SUFIXO) else referencias.SUFIXO
