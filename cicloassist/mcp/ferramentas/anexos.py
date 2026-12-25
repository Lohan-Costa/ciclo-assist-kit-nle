"""Onde mora, NESTA máquina, o que o editor arrastou para o chat de um app que sobe ANEXOS (o app do Claude).

⭐ MEDIDO (2026-12-08, app do Claude no Mac): arrastar a pasta `DIARIA 01` do Finder para o chat NÃO entrega o caminho —
o app sobe os arquivos de dentro como anexos (os WAV na hora, os MOV carregando). O modelo vê cópias na nuvem, com os
NOMES; as ferramentas da casa (Resolve, MC) precisam do lugar no disco. Pedido do autor: "o usuário normal vai arrastar
a pasta do Finder/Explorer como se fosse um anexo — o resultado tem de ser o mesmo que escrever o caminho".

Como se acha (do mais firme ao mais fraco):
1. **A seleção do Finder/Explorer**: no gesto de arrastar, o item arrastado fica SELECIONADO na janela de onde saiu
   (visto na foto: a pasta realçada depois da soltura). A pasta selecionada que contém TODOS os nomes = é ela.
2. **As pastas abertas** no Finder/Explorer, com os nomes dentro (até 3 níveis).
3. **Procurar no disco** pelos nomes (Spotlight no Mac; volumes e pasta do usuário, com prazo).
⛔ Mais de um lugar com os mesmos nomes (a M06 existe no V-001 E no laboratório) e sem a seleção para desempatar =
PERGUNTAR ao editor qual; nunca escolher o mais provável calado.

⚠️ Lê só NOMES de arquivo e caminhos (nenhum conteúdo): a permissão de ler o arquivo continua sendo das ferramentas que
o recebem (`servico/arrastados.py` vale para a janela do app, onde o caminho chega direto).
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

from ..registro import AMBOS, ferramenta

log = logging.getLogger("cicloassist.mcp.anexos")

PROFUNDIDADE = 3
TETO_DE_ARQUIVOS = 20000
PRAZO_DA_BUSCA_S = 20.0
_PULAR = {".Trashes", ".Spotlight-V100", ".fseventsd", "System Volume Information", "$RECYCLE.BIN", "node_modules",
          ".git", "Library", "AppData", "Avid MediaFiles"}


def _n(nome: str) -> str:
    return unicodedata.normalize("NFC", os.path.basename(str(nome)).strip()).casefold()


def _selecao_e_janelas() -> tuple[list[str], list[str]]:
    """(itens selecionados, pastas das janelas abertas) no Finder (Mac) ou no Explorer (Windows)."""
    if sys.platform == "darwin":
        def ask(expr: str) -> list[str]:
            r = subprocess.run(["osascript", "-e", 'tell application "Finder"', "-e", "set out to {}",
                                "-e", f"try", "-e", f"set lista to ({expr}) as alias list", "-e", "on error",
                                "-e", "set lista to {}", "-e", "end try",
                                "-e", "repeat with i in lista", "-e",
                                "try", "-e", "set end of out to POSIX path of (i as alias)", "-e", "end try",
                                "-e", "end repeat", "-e", "set AppleScript's text item delimiters to linefeed",
                                "-e", "return out as text", "-e", "end tell"],
                               capture_output=True, text=True, timeout=15)
            return [linha for linha in (r.stdout or "").splitlines() if linha.strip()]
        return ask("selection"), ask("target of every Finder window")
    if sys.platform == "win32":
        ps = ("$s=New-Object -ComObject Shell.Application; foreach($w in $s.Windows()){ try{ "
              "foreach($i in $w.Document.SelectedItems()){ 'S|'+$i.Path }; 'J|'+$w.Document.Folder.Self.Path }catch{} }")
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=20,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        linhas = (r.stdout or "").splitlines()
        return [l[2:] for l in linhas if l.startswith("S|")], [l[2:] for l in linhas if l.startswith("J|")]
    return [], []


def _arquivos_em(raiz: Path, profundidade: int = PROFUNDIDADE) -> dict[str, str]:
    """nome normalizado → caminho, dentro de `raiz` (ou a própria, se for arquivo)."""
    if raiz.is_file():
        return {_n(raiz.name): str(raiz)}
    achados: dict[str, str] = {}
    base = len(raiz.parts)
    for d, pastas, arquivos in os.walk(raiz):
        if len(Path(d).parts) - base >= profundidade:
            pastas[:] = []
        pastas[:] = [p for p in pastas if p not in _PULAR and not p.startswith(".")]
        for a in arquivos:
            if not a.startswith("._"):
                achados.setdefault(_n(a), os.path.join(d, a))
        if len(achados) > TETO_DE_ARQUIVOS:
            break
    return achados


def _casar(raiz: Path, nomes: list[str]) -> tuple[int, dict[str, str]]:
    em = _arquivos_em(raiz)
    casados = {n: em[_n(n)] for n in nomes if _n(n) in em}
    return len(casados), casados


def _procurar_no_disco(nomes: list[str]) -> list[Path]:
    """As pastas que têm o 1º nome, pelo Spotlight (Mac) e por uma varredura com prazo (volumes + pasta do usuário)."""
    alvo = _n(nomes[0])
    pastas: set[Path] = set()
    if sys.platform == "darwin":
        try:
            r = subprocess.run(["mdfind", "-name", os.path.basename(nomes[0])], capture_output=True, text=True,
                               timeout=10)
            pastas |= {Path(p).parent for p in (r.stdout or "").splitlines() if _n(p) == alvo}
        except (OSError, subprocess.TimeoutExpired):
            pass
    raizes = ([Path("/Volumes") / v for v in sorted(os.listdir("/Volumes"))] if sys.platform == "darwin" else
              [Path(f"{l}:\\") for l in "DEFGHIJKLMNOPQRSTUVWXYZ" if os.path.exists(f"{l}:\\")]) + [Path.home()]
    fim = time.monotonic() + PRAZO_DA_BUSCA_S
    for raiz in raizes:
        if sys.platform == "darwin" and raiz.is_symlink():       # o "Macintosh HD" de /Volumes aponta para /
            continue
        for d, sub, arquivos in os.walk(raiz):
            sub[:] = [p for p in sub if p not in _PULAR and not p.startswith(".")]
            if any(_n(a) == alvo for a in arquivos):
                pastas.add(Path(d))
            if time.monotonic() > fim:
                break
        if time.monotonic() > fim:
            break
    return sorted(pastas)


def _subir_ate_conter(casados: dict[str, str]) -> str:
    """A menor pasta que contém todos os arquivos casados."""
    return os.path.commonpath([os.path.dirname(c) for c in casados.values()]) if casados else ""


def _limpo(t: str) -> str:
    return unicodedata.normalize("NFC", t).replace("\\ ", " ").replace("\\", "/").casefold()


def _continua(alvo: str, resto: str) -> bool:
    """O que vem depois de `alvo` no texto ainda é o MESMO caminho, com espaço no nome? Quem diz é o disco (2026-12-24, 2ª
    rodada): "…/PROJETOS DO CLIENTE/D01" escrito liberava a pasta "…/PROJETOS", que o editor não citou."""
    if not resto.startswith(" "):
        return False
    linha = resto.split("\n", 1)[0]
    fins = [m.start() for m in re.finditer(r"[\s/,;)\"']|$", linha) if m.start() > 1][:16]
    return any(os.path.exists(os.path.expanduser(alvo + linha[:f].rstrip())) for f in fins if linha[:f].strip())


def _o_editor_disse(caminho: str) -> bool:
    """O caminho INTEIRO está no que o editor escreveu nesta conversa? ⛔ O de uma pasta acima não vale: "/A/B/C"
    escrito não é "/A" escrito."""
    from ...servico import turno as _turno  # noqa: PLC0415
    casa = str(Path.home())
    alvos = {caminho, os.path.expanduser(caminho), "~" + caminho[len(casa):] if caminho.startswith(casa) else caminho}
    alvos = {a for a in (_limpo(x).rstrip("/") for x in alvos)
             if len([p for p in a.split("/") if p]) >= 2 and re.match(r"(?:/|~/|[a-z]:/)", a)}
    t = _turno.atual()
    ditos = _turno.da_conversa() + [getattr(t, "texto_do_editor", "") if t else ""]
    return any(not _continua(a, texto[m.end():]) for d in ditos for texto in [_limpo(d)] for a in alvos
               for m in re.finditer(r"(?<![\w/.~:-])" + re.escape(a) + r"/?(?![\w/-]|\.\w)", texto))


def _da_pasta_escrita(caminho: str) -> dict[str, object]:
    """O caminho que o EDITOR escreveu no chat: confere que existe e devolve o que há dentro (2 níveis)."""
    from ...servico import arrastados as _arrastados  # noqa: PLC0415
    from .. import servidor as _servidor  # noqa: PLC0415
    escrito = caminho.strip().strip("'\"")
    # ⛔ Antes de tocar no disco (2026-12-24): a rede, pelo texto (IA-4); a casa do usuário, em todo papel (IA-5); e no
    #   chat do Ciclo Assist, só o que o editor escreveu ou arrastou (IA-6): o modelo listava a pasta que quisesse.
    if de_rede := _arrastados.recusa_da_rede(escrito):
        return {"erro": de_rede}
    p = Path(os.path.expanduser(escrito))
    if _arrastados.protegido(p):
        return {"erro": _arrastados.recusa(p)}
    no_chat = _servidor.papel() != "externo"
    if no_chat and not (_o_editor_disse(escrito) or _arrastados.autorizado(p)):
        return {"erro": f"o editor não escreveu nem arrastou {escrito} nesta conversa. Peça a ele para arrastar a pasta "
                        "ou escrever o caminho inteiro. Não tente outros caminhos."}
    if not p.exists():
        return {"erro": f"não existe nesta máquina: {p}. Peça ao editor para conferir o caminho (ou arrastar a pasta)."}
    pasta = p if p.is_dir() else p.parent
    if no_chat and pasta != p:
        return {"pasta": str(pasta), "como_soube": "o caminho que o editor escreveu", "conteudo": {".": [p.name]},
                "agora": "Use este caminho nas ferramentas do pedido."}
    _autorizar(str(pasta))
    itens: dict[str, list[str]] = {}
    for d, sub, arquivos in os.walk(pasta):
        sub[:] = [s for s in sub if not s.startswith(".") and s not in _PULAR]
        rel = os.path.relpath(d, pasta)
        if rel.count(os.sep) >= 2:
            sub[:] = []
        vis = [a for a in arquivos if not a.startswith(".")]
        if vis:
            itens[rel] = sorted(vis)[:15] + ([f"… e mais {len(vis) - 15}"] if len(vis) > 15 else [])
        if len(itens) > 40:
            break
    return {"pasta": str(pasta), "como_soube": "o caminho que o editor escreveu", "conteudo": itens,
            "agora": "Use os caminhos desta pasta nas ferramentas do pedido."}


def _qual_delas(candidatas) -> dict[str, object]:
    return {"pergunta_ao_editor": "Os mesmos arquivos existem em mais de um lugar desta máquina. Pergunte ao editor "
                                  "qual é a pasta que ele arrastou (ou peça para ele arrastar de novo, com a janela "
                                  "do Finder/Explorer aberta nela):",
            "candidatas": sorted(candidatas)[:10]}


def onde(nomes: list[str], caminho: str = "") -> dict[str, object]:
    if caminho and caminho.strip():
        return _da_pasta_escrita(caminho)
    nomes = [str(n).strip() for n in nomes if str(n).strip()]
    if not nomes:
        return {"erro": "diga os NOMES dos arquivos anexados (como aparecem nos anexos do chat)"}
    selecao, janelas = _selecao_e_janelas()
    # 1 e 2: a seleção e as janelas abertas — a seleção vence (é o gesto do editor)
    for origem, candidatos in (("a seleção do Finder/Explorer (o que foi arrastado)", selecao),
                               ("uma pasta aberta no Finder/Explorer", janelas)):
        melhores = []
        for c in candidatos:
            p = Path(c)
            if not p.exists():
                continue
            n, casados = _casar(p, nomes)
            if n == len(nomes):
                melhores.append((p, casados))
        if origem.startswith("a seleção") and len(selecao) > 1:
            # vários itens arrastados (arquivos soltos): cada um casa um nome — junta
            casados = {}
            for c in selecao:
                casados.update(_casar(Path(c), nomes)[1])
            if len(casados) == len(nomes) and not melhores:
                melhores.append((Path(_subir_ate_conter(casados)), casados))
        if melhores:
            # a mais funda que contém tudo (a pasta arrastada, não o disco inteiro)
            p, casados = max(melhores, key=lambda m: len(m[0].parts))
            soltas = sorted({str(m[0]) for m in melhores if m[0] != p and m[0] not in p.parents})
            if candidatos is janelas and soltas:
                # ⛔ 2026-12-24: duas JANELAS com os mesmos nomes (a diária e uma cópia de teste) são um empate, e a
                #    mais funda ganhava como "confirmado". Janela aberta não é gesto: pergunta, como no disco.
                return _qual_delas({str(p), *soltas})
            pasta = str(p) if p.is_dir() else str(p.parent)
            return _resposta(pasta, casados, f"confirmado: {origem}")
    # 3: o disco
    achadas = []
    for pasta in _procurar_no_disco(nomes):
        cima = pasta
        for _ in range(3):                          # a pasta arrastada pode estar 1–2 níveis acima (CAM 1, SOM DIRETO)
            n, casados = _casar(cima, nomes)
            if n == len(nomes):
                achadas.append((cima, casados))
                break
            cima = cima.parent
    unicas = {str(p): c for p, c in achadas}
    if len(unicas) == 1:
        pasta, casados = next(iter(unicas.items()))
        return _resposta(pasta, casados, "achado no disco pelos nomes (um lugar só)")
    if len(unicas) > 1:
        return _qual_delas(unicas)
    return {"erro": "não achei esses arquivos nesta máquina (nem selecionados no Finder/Explorer, nem nas janelas "
                    "abertas, nem no disco). Peça ao editor o caminho da pasta, ou que arraste de novo com a janela "
                    "do Finder/Explorer aberta nela.",
            "nomes_procurados": nomes[:20]}


def _autorizar(pasta: str) -> bool:
    """No app do Claude (papel "externo"), a pasta que o EDITOR deu vale para as ferramentas que leem do disco."""
    from ...servico import arrastados as _arrastados  # noqa: PLC0415
    from .. import servidor as _servidor  # noqa: PLC0415
    if _servidor.papel() != "externo":
        return False
    _arrastados.autorizar(pasta)
    return True


def _resposta(pasta: str, casados: dict[str, str], como: str) -> dict[str, object]:
    _autorizar(pasta)
    subpastas = sorted({os.path.relpath(os.path.dirname(c), pasta) for c in casados.values()} - {"."})
    return {"pasta": pasta, "como_soube": como, "subpastas": subpastas, "arquivos": casados,
            "agora": "Use ESTE caminho (não os anexos) nas ferramentas do pedido — os anexos são cópias na nuvem; o "
                     "Resolve e o Media Composer trabalham com o arquivo no disco."}


@ferramenta(
    nome="onde_esta_o_que_o_editor_arrastou",
    descricao=(
        "Acha NESTA máquina a pasta (ou os arquivos) que o editor ARRASTOU para o chat. No app do Claude, uma pasta "
        "arrastada do Finder/Explorer chega como ANEXOS (cópias dos arquivos de dentro, sem o caminho); o Resolve e o "
        "Media Composer precisam do caminho no disco. Chame ANTES de qualquer ferramenta que peça pasta, passando os "
        "NOMES dos arquivos anexados (como aparecem nos anexos, ex. 'M06 C1 P1-T001.wav'). Devolve a pasta, as "
        "subpastas e cada arquivo. Se devolver pergunta_ao_editor, pergunte qual das candidatas é. Se o editor ESCREVEU "
        "o caminho de uma pasta no chat, passe-o em caminho, igual ao que ele escreveu: só vale o que o editor deu. No app "
        "do Claude isso libera a pasta para as outras ferramentas; no chat do Ciclo Assist, ler um arquivo de dentro "
        "ainda pede o arrasto dele. Pastas do sistema e de configuração do usuário (Library, AppData, as que começam "
        "com ponto) e caminho de rede que ele não arrastou não abrem."
    ),
    esquema={"type": "object",
             "properties": {"nomes": {"type": "array", "items": {"type": "string"},
                                      "description": "Os nomes dos arquivos anexados ao chat, exatamente como aparecem."},
                            "caminho": {"type": "string",
                                        "description": "O caminho de pasta/arquivo que o EDITOR escreveu no chat, se escreveu."}}},
    escreve=False,
    nles=AMBOS,
)
def onde_esta_o_que_o_editor_arrastou(nomes: list[str] | None = None, caminho: str = "") -> dict[str, object]:
    try:
        return onde(list(nomes or []), caminho)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("onde_esta_o_que_o_editor_arrastou: %s", e)
        return {"erro": f"não consegui procurar: {e}"}
