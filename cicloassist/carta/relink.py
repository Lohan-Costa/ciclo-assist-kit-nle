"""O RELINK AUTOMÁTICO em lote da Carta (etapa 5.4, `docs/plano/2026-11-28-carta-navegador/construcao.md`).

O editor só vê o botão "Relinkar mídia"; o programa decide sozinho, nesta ordem:

1. **O escopo:** só as mídias da seleção (um item = tudo o que ele usa) cuja forma, AQUI, está offline.
2. **A forma que esta máquina usa:** a que ela já teve (o diário dela) → a única que se conhece → a que os vizinhos da
   seleção usam aqui → o destino que o editor escolheu (`destino`) → senão, a PERGUNTA, em palavra de editor ("mídia
   original" / "mídia convertida" / "mídia OP-Atom"), e só para as mídias que ficaram em dúvida.
3. **O mesmo caminho em outro volume** antes de qualquer busca: a Carta guarda volume + relativo, então o HD com outro
   nome (ou o mesmo HD em outra máquina) resolve com `stat`. Religa direto, sem perguntar (decisão 4 do autor,
   2026-11-28) — mas a IMPRESSÃO, quando o diário a tem, tem de bater: o mesmo caminho com outro arquivo não é a mídia.
4. **O resto, numa pasta** (`pasta`): só abre o que pode ser aquela forma (as extensões que ela já teve e a faixa de
   tamanho), acha a CÓPIA pela impressão (tamanho igual + começo e fim iguais) e casa o resto pela identidade com o
   casador do `anexar` (UMID, nome da fonte, taxa, TC, quadros; o conteúdo desempata). Empate é do EDITOR: volta em
   `empates`, com o porquê de cada candidato, e nada é gravado para aquela mídia (`escolher` grava a escolha dele).
5. **Grava** um fato `forma` novo para esta máquina (com o `por` que diz como voltou) e TIRA o vínculo antigo DESTA
   máquina para a mesma forma (o diário só acrescenta: o caminho antigo fica no histórico). O das outras máquinas não é
   nosso: lá ele pode estar certo.

⛔ O relativo vem de DENTRO da Carta (gravado por outra máquina): `..`, absoluto ou UNC é recusado ANTES do `stat`
(matriz de plataforma, "caminho UNC": um `exists` dispara handshake SMB). ⛔ A busca não desce em pasta oculta
(`.sync/` guardava 955 `.mxf` com o UMID dos originais) nem nas de sistema.
⭐ Sem cadeado: o diário é por máquina, e quem está só lendo uma Carta também relinka (a bin não muda).
"""

from __future__ import annotations

import os
import re
import time
from collections import Counter
from pathlib import Path

from . import anexar, diario
from . import itens as _itens
from . import referencias as _refs
from .projeto import CartaErro, Projeto, maquina

#: a pergunta, em palavra de editor — os MESMOS nomes do "Adicionar referência" (autor, 2026-11-28)
PALAVRA_DA_FORMA = {"original": "mídia original", "trabalho": "mídia convertida", "avid": "mídia OP-Atom"}
#: a faixa de tamanho que a busca na pasta aceita, em torno do tamanho conhecido da forma; fora dela o arquivo nem é
#  aberto. ⚠️ Larga de propósito: MEDIDO (2026-11-28) o mesmo vídeo em mpeg4 q3 → q8 = 0,46× (e outro codec muda mais);
#  a 0,5–2× o convertido refeito ficava "não achei", calado. O original de câmera (~10× o convertido) segue de fora.
FAIXA = (0.2, 5.0)
_PASTAS_DE_FORA = {"$RECYCLE.BIN", "System Volume Information", "node_modules", "__pycache__"}


# ── os caminhos ───────────────────────────────────────────────────────────────────────────────────────────────────

def _relativo_seguro(rel: str) -> list[str] | None:
    """As partes do relativo gravado no diário, ou None se ele não é um relativo de verdade (`..`, absoluto, UNC)."""
    r = str(rel or "")
    if not r or r.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", r):
        return None
    partes = [p for p in re.split(r"[\\/]", r) if p]
    if not partes or any(p in ("..", ".") for p in partes):
        return None
    return partes


def _nome(caminho: str) -> str:
    """O nome do arquivo, venha o caminho de qual sistema vier (`F:\\x\\y.mov` lido no Mac)."""
    return re.split(r"[\\/]", str(caminho or ""))[-1]


def _de_outro_sistema(c: str) -> bool:
    if os.name == "nt":
        return c.startswith("/")
    return bool(re.match(r"^[A-Za-z]:[\\/]|^\\\\", c))


def _online(f: dict, letras: dict) -> bool:
    from .vista import traduzir
    aqui = traduzir(f, letras)
    if not aqui or _de_outro_sistema(aqui) or aqui.startswith(("\\\\", "//")):
        return False
    return os.path.exists(aqui)


# ── o escopo ──────────────────────────────────────────────────────────────────────────────────────────────────────

def midias_da_selecao(proj: Projeto, ids: list[str]) -> list[str]:
    """As MÍDIAS por trás da seleção (a própria; de um item, tudo o que ele usa, descendo as camadas), sem repetir."""
    from .vista import _midias_de_baixo
    refs = {d["id"] for _c, d in _refs.todas(proj)}
    itens_ = {d["id"]: (c, d) for c, d in _itens.todos(proj)}
    out: list[str] = []
    vistos: set[str] = set()
    for i in ids or []:
        for m in ([i] if i in refs else _midias_de_baixo(i, itens_, vistos) if i in itens_ else []):
            if m in refs and m not in out:
                out.append(m)
    return out


def _escolher_forma(fs: list[dict], esta: str, vizinhos: Counter, destino: str | None) -> tuple[list[str], str]:
    """(as formas a religar, por que essas) — vazio = a pergunta."""
    minhas = sorted({f.get("forma") for f in fs if f.get("maquina") == esta and f.get("forma")})
    if minhas:
        return minhas, "a que esta máquina usava"
    conhecidas = sorted({f.get("forma") for f in fs if f.get("forma")})
    if len(conhecidas) == 1:
        return conhecidas, "a única que se conhece"
    if conhecidas:
        votos = [(vizinhos.get(k, 0), k) for k in conhecidas]
        votos.sort(reverse=True)
        if votos[0][0] > 0 and (len(votos) == 1 or votos[0][0] > votos[1][0]):
            return [votos[0][1]], "a que as vizinhas usam aqui"
    if destino:
        return [destino], "a escolhida pelo editor"
    return [], ""


# ── o passo 3: o mesmo caminho em outro volume ────────────────────────────────────────────────────────────────────

def _impressao(c: str) -> str | None:
    try:
        from ..midia import identidade as _id
        return _id.impressao(c)
    except OSError:
        return None


def _no_outro_volume(fs_da_forma: list[dict], vols: list[dict], letras: dict) -> tuple[list[tuple], list[str]]:
    """Os candidatos `(principal, [arquivos], volume, fato de onde veio)` pelo mesmo relativo em cada volume montado, e
    o que foi recusado (o porquê). Cópias idênticas (a mesma impressão) viram UM candidato."""
    from .vista import traduzir
    achados: dict[str, tuple] = {}
    recusas: list[str] = []
    for f in fs_da_forma:
        partes = _relativo_seguro(f.get("relativo"))
        if not partes:
            continue
        aqui = os.path.normpath(traduzir(f, letras) or "")
        outros = [_nome(a) for a in (f.get("arquivos") or []) if _nome(a) != partes[-1]]
        for v in vols:
            c = os.path.normpath(os.path.join(v["caminho"], *partes))
            if c == aqui or c in achados or not os.path.isfile(c):
                continue
            # a OP-Atom: todos os arquivos (uma trilha cada) ao lado do principal, ou nenhum
            arqs = [c] + [os.path.join(os.path.dirname(c), n) for n in outros]
            if not all(os.path.isfile(a) for a in arqs):
                recusas.append(f"{v['nome']}: faltam trilhas de {partes[-1]}")
                continue
            imp = f.get("impressao")
            if imp and _impressao(c) != imp:
                recusas.append(f"{v['nome']}: {partes[-1]} é outro arquivo (a impressão não bate)")
                continue
            achados[c] = (c, arqs if len(arqs) > 1 else None, v["nome"], f, imp or _impressao(c))
    # ⭐ a mesma impressão em dois volumes (o HD e o backup dele) = a mesma mídia: fica a primeira, sem perguntar
    unicos: dict[str, tuple] = {}
    for c, t in achados.items():
        unicos.setdefault(t[4] or c, t)
    return [t[:4] for t in unicos.values()], recusas


# ── o passo 4: a busca filtrada numa pasta ────────────────────────────────────────────────────────────────────────

def _varrer(pasta: Path, prazo: float) -> tuple[list[tuple[Path, int]], bool]:
    """Os arquivos de mídia da pasta (recursivo) com o tamanho; sem pasta oculta, sem as do sistema."""
    out: list[tuple[Path, int]] = []
    for raiz, dirs, nomes in os.walk(pasta):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in _PASTAS_DE_FORA)
        for n in sorted(nomes):
            if n.startswith(".") or os.path.splitext(n)[1].lower() not in anexar.EXTENSOES:
                continue
            c = os.path.join(raiz, n)
            try:
                out.append((Path(c), os.stat(c).st_size))
            except OSError:
                continue
        if time.monotonic() > prazo:
            return out, False
    return out, True


def _filtro(fs_da_forma: list[dict], forma: str):
    """(extensões aceitas, faixas de tamanho) da forma procurada; faixas vazias = sem tamanho conhecido (não filtra)."""
    exts = {os.path.splitext(_nome(f.get("arquivo")))[1].lower() for f in fs_da_forma} - {""}
    if not exts:
        exts = {".mxf"} if forma == "avid" else set(anexar.EXTENSOES)
    faixas = [(int(f["tamanho"] * FAIXA[0]), int(f["tamanho"] * FAIXA[1])) for f in fs_da_forma
              if isinstance(f.get("tamanho"), int) and f["tamanho"] > 0]
    return exts, faixas


def _passa(arq: Path, tam: int, exts: set, faixas: list) -> bool:
    if arq.suffix.lower() not in exts:
        return False
    return not faixas or any(a <= tam <= b for a, b in faixas)


# ── o relink ──────────────────────────────────────────────────────────────────────────────────────────────────────

def _gravar(proj: Projeto, midia: str, forma: str, principal: str, arquivos: list[str] | None, por: str,
            conta: anexar.Conta, medida: float | None = None) -> None:
    """O fato novo desta máquina + o `tirar` do vínculo antigo DESTA máquina para a mesma forma (que estava offline)."""
    esta = maquina()
    antigos = [f for f in diario.formas(proj).get(midia, []) if f.get("forma") == forma and f.get("maquina") == esta]
    anexar._vincular(proj, midia, forma, Path(principal), por, conta, medida=medida, arquivos=arquivos)
    novo = os.path.normpath(principal)
    for f in antigos:
        if os.path.normpath(str(f.get("arquivo") or "")) != novo and not os.path.exists(str(f.get("arquivo") or "")):
            diario.acrescentar(proj, {"fato": "tirar", "vinculo": f["id"], "midia": midia,
                                      "porque": f"religada em {principal}"})


def _nfc(s: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFC", str(s))


def _casar_e_gravar(proj, refs, ms, arquivos, k, conta, fazer, out, resolvidos, como, so_um=False) -> None:
    """O casador sobre `arquivos` para as mídias `ms`: um candidato = religa; mais de um = empate do editor (com
    `so_um`, o empate não é dito aqui: o passo seguinte, mais largo, ainda pode decidir)."""
    for d, achados, por, medida, medidas in anexar.casar(proj, [refs[m] for m in ms], arquivos, k, conta):
        m = d["id"]
        rotulo = f"{como} ({por})" if como else por
        if len(achados) == 1:
            arqs = [str(x) for x in achados[0]]
            if fazer:
                _gravar(proj, m, k, arqs[0], arqs if len(arqs) > 1 else None, f"relink: {rotulo} na pasta",
                        conta, medida=medida)
            out["religadas"].append({"id": m, "nome": d.get("nome", ""), "forma": k, "arquivo": arqs[0],
                                     "por": f"{rotulo} na pasta"})
        elif so_um:
            continue
        else:
            out["empates"].append({"id": m, "nome": d.get("nome", ""), "forma": k, "candidatos": [
                {"arquivos": [str(x) for x in g], "porque": medidas[i] if i < len(medidas) else ""}
                for i, g in enumerate(achados)]})
        resolvidos.add((m, k))


def relinkar(proj: Projeto, ids: list[str], pasta: str | Path | None = None, destino: str | None = None,
             vols: list[dict] | None = None, fazer: bool = True, prazo_s: float = 120.0,
             formas_pedidas: dict[str, list[str]] | None = None) -> dict:
    """Religa as mídias offline da seleção `ids` (veja o docstring do módulo). Devolve, para o editor:

    `religadas` [{id, nome, forma, arquivo, por}], `ja_online` (quantas já estavam), `pergunta` (None ou
    {midias, opcoes: [{forma, texto}]}), `faltam` [{id, nome, forma, motivo}], `empates` [{id, nome, forma,
    candidatos: [{arquivos, porque}]}], `completo` (false = o prazo da varredura acabou) e `pasta`.
    `fazer=False` só conta (a prova do plano), sem gravar nada.

    ⭐ O PONTUAL (5.5): `formas_pedidas` = {mídia: [formas]} — as linhas que o editor selecionou na aba Arquivos. Para
    essas mídias a forma NÃO é escolhida pelo programa: vale a que ele apontou (nunca a pergunta); as outras mídias da
    seleção ficam intocadas (o escopo é só `ids`)."""
    pedidas = {m: [k for k in ks if k in anexar.FORMAS] for m, ks in (formas_pedidas or {}).items()}
    if destino is not None and destino not in anexar.FORMAS:
        raise CartaErro(f"forma desconhecida: {destino}")
    from .navegador import volumes
    from .vista import _letras_por_rotulo
    vols = volumes() if vols is None else vols
    letras = _letras_por_rotulo()
    esta = maquina()
    fim = time.monotonic() + prazo_s
    refs = {d["id"]: d for _c, d in _refs.todas(proj)}
    formas = diario.formas(proj)
    midias = midias_da_selecao(proj, ids)

    # os vizinhos: que forma as mídias da seleção usam ONLINE aqui
    online: dict[str, set[str]] = {}
    vizinhos: Counter = Counter()
    for m in midias:
        ks = {f.get("forma") for f in formas.get(m, []) if _online(f, letras)}
        online[m] = ks
        vizinhos.update(k for k in ks if k)

    out = {"religadas": [], "ja_online": 0, "pergunta": None, "faltam": [], "empates": [], "completo": True,
           "pasta": str(pasta) if pasta else ""}
    conta = anexar.Conta()
    duvida: Counter = Counter()
    pendentes: list[tuple[str, str]] = []           # (mídia, forma) que o passo 3 não resolveu
    for m in midias:
        d, fs = refs[m], formas.get(m, [])
        ks, _porque = (pedidas[m], "a que o editor apontou") if pedidas.get(m) else \
            _escolher_forma(fs, esta, vizinhos, destino)
        if not ks:
            if fs:
                for k in {f.get("forma") for f in fs if f.get("forma")}:
                    duvida[k] += 1
                duvida["_midias"] += 1
            else:
                out["faltam"].append({"id": m, "nome": d.get("nome", ""), "forma": "",
                                      "motivo": "nenhum arquivo conhecido: use Adicionar referência"})
            continue
        if all(k in online[m] for k in ks):
            out["ja_online"] += 1
            continue
        for k in ks:
            if k in online[m]:
                continue
            fs_k = [f for f in fs if f.get("forma") == k]
            fs_k.sort(key=lambda f: (f.get("maquina") != esta, str(f.get("ts", ""))), reverse=False)
            cands, recusas = _no_outro_volume(fs_k, vols, letras)
            if len(cands) == 1:
                principal, arqs, vol, _f = cands[0]
                if fazer:
                    _gravar(proj, m, k, principal, arqs, f"relink: mesmo caminho em {vol}", conta)
                out["religadas"].append({"id": m, "nome": d.get("nome", ""), "forma": k, "arquivo": principal,
                                         "por": f"mesmo caminho em {vol}"})
            elif len(cands) > 1:
                out["empates"].append({"id": m, "nome": d.get("nome", ""), "forma": k, "candidatos": [
                    {"arquivos": arqs or [p], "porque": f"o mesmo caminho em {vol} (sem impressão para comparar)"}
                    for p, arqs, vol, _f in cands]})
            else:
                pendentes.append((m, k))
                if recusas:
                    out.setdefault("recusas", {})[m] = recusas
    if duvida.get("_midias"):
        opcoes = [k for k in ("trabalho", "original", "avid") if duvida.get(k)]
        out["pergunta"] = {"midias": duvida["_midias"],
                           "opcoes": [{"forma": k, "texto": PALAVRA_DA_FORMA[k]} for k in opcoes]}

    # o passo 4: a pasta
    if pendentes and pasta:
        arquivos, completo = _varrer(Path(pasta), fim)
        out["completo"] = completo
        resolvidos: set[tuple[str, str]] = set()
        por_forma: dict[str, list[str]] = {}
        for m, k in pendentes:
            por_forma.setdefault(k, []).append(m)
        for k, ms in por_forma.items():
            filtros = {m: _filtro([f for f in formas.get(m, []) if f.get("forma") == k], k) for m in ms}
            # ⭐ a CÓPIA primeiro: tamanho exato + a impressão (lê 8 MB, nenhum ffprobe)
            for m in ms:
                imps = {f.get("impressao"): f.get("tamanho") for f in formas.get(m, [])
                        if f.get("forma") == k and f.get("impressao") and isinstance(f.get("tamanho"), int)}
                if not imps:
                    continue
                tams = set(imps.values())
                iguais = {}
                for a, tam in arquivos:
                    if tam in tams and _passa(a, tam, filtros[m][0], []) and _impressao(str(a)) in imps:
                        iguais.setdefault(_impressao(str(a)), a)
                if len(iguais) == 1:
                    a = next(iter(iguais.values()))
                    if k == "avid":            # a OP-Atom: a cópia de UMA trilha não traz as outras; o casador junta
                        continue
                    if fazer:
                        _gravar(proj, m, k, str(a), None, "relink: a cópia (impressão) na pasta", conta)
                    out["religadas"].append({"id": m, "nome": refs[m].get("nome", ""), "forma": k, "arquivo": str(a),
                                             "por": "a cópia na pasta (impressão)"})
                    resolvidos.add((m, k))
            # ⭐ o MESMO NOME de arquivo (a pasta movida, o HD copiado para outra árvore): só esses são abertos, e o
            #   casador confere a identidade. MEDIDO na PRODA (2026-11-28): a pasta da mídia do MC tem 2.418 MXF, e as
            #   formas antigas não têm tamanho — sem este passo o casador abriria todas (dois ffprobe cada).
            por_nome: dict[str, list[Path]] = {}
            for a, _tam in arquivos:
                por_nome.setdefault(_nfc(a.name), []).append(a)
            for m in [m for m in ms if (m, k) not in resolvidos]:
                nomes = {_nfc(_nome(x)) for f in formas.get(m, []) if f.get("forma") == k
                         for x in (f.get("arquivos") or [f.get("arquivo")]) if x}
                mesmos = [a for n in sorted(nomes) for a in por_nome.get(n, [])]
                if mesmos:
                    _casar_e_gravar(proj, refs, [m], mesmos, k, conta, fazer, out, resolvidos, "o mesmo nome", so_um=True)
            resto = [m for m in ms if (m, k) not in resolvidos]
            if not resto:
                continue
            if time.monotonic() > fim:
                out["completo"] = False
                continue
            candidatos = [a for a, tam in arquivos
                          if any(_passa(a, tam, *filtros[m]) for m in resto)]
            _casar_e_gravar(proj, refs, resto, candidatos, k, conta, fazer, out, resolvidos, "")
        pendentes = [(m, k) for m, k in pendentes if (m, k) not in resolvidos]
        motivo = "não achei na pasta" + ("" if out["completo"] else " (a varredura parou no prazo)")
    else:
        motivo = "não voltou pelo outro volume: indique a pasta onde procurar"
    for m, k in pendentes:
        out["faltam"].append({"id": m, "nome": refs[m].get("nome", ""), "forma": k, "motivo": motivo})
    return out


def escolher(proj: Projeto, midia: str, forma: str, arquivos: list[str]) -> dict:
    """A resposta do editor a um EMPATE do relink: o candidato que ele escolheu vira a forma desta máquina."""
    if forma not in anexar.FORMAS:
        raise CartaErro(f"forma desconhecida: {forma}")
    if midia not in {d["id"] for _c, d in _refs.todas(proj)}:
        raise CartaErro("essa mídia não está neste projeto")
    arqs = [str(a) for a in arquivos or [] if isinstance(a, str)]
    if not arqs:
        raise CartaErro("nenhum arquivo escolhido")
    for a in arqs:
        if a.startswith(("\\\\", "//")) or not os.path.isabs(a) or ".." in re.split(r"[\\/]", a):
            raise CartaErro("caminho não aceito")
        if not os.path.isfile(a):
            raise CartaErro(f"{_nome(a)} não está mais lá")
    conta = anexar.Conta()
    _gravar(proj, midia, forma, arqs[0], arqs if len(arqs) > 1 else None, "relink: escolhido pelo editor", conta)
    return {"arquivo": arqs[0], "forma": forma}


# ── ADICIONAR REFERÊNCIA (5.5): uma forma NOVA para as mídias da seleção, achada numa pasta ───────────────────────────

def _tronco(nome: str) -> str:
    return _nfc(os.path.splitext(_nome(nome))[0]).lower()


def adicionar(proj: Projeto, ids: list[str], pasta: str | Path, forma: str, fazer: bool = True,
              prazo_s: float = 120.0) -> dict:
    """"Adicionar referência" (em lote, ou só nas linhas selecionadas): procura em `pasta` a forma `forma` (o original
    da câmera, o convertido, a do MC) de cada mídia da seleção `ids` e grava a que casar como forma DESTA máquina — sem
    tirar nenhuma (é acréscimo; trocar é o relink). A mesma ordem barata → cara do relink: só os arquivos com extensão
    possível; primeiro os de NOME igual ao da mídia (o convertido costuma ter o nome do original: `A001_C001.mov` →
    `A001_C001.mp4`), e o casador do `anexar` decide (UMID, nome da fonte, TC, quadros; o conteúdo desempata); só o que
    sobrar abre a pasta inteira. Empate = do editor (`empates`, resolvido por `escolher`).

    Devolve `adicionadas` [{id, nome, arquivo, por}], `ja_tinham` (a forma já online aqui), `faltam`, `empates`,
    `completo`, `pasta`, `forma`."""
    if forma not in anexar.FORMAS:
        raise CartaErro(f"forma desconhecida: {forma}")
    from .vista import _letras_por_rotulo
    letras = _letras_por_rotulo()
    fim = time.monotonic() + prazo_s
    refs = {d["id"]: d for _c, d in _refs.todas(proj)}
    formas = diario.formas(proj)
    out = {"adicionadas": [], "ja_tinham": 0, "faltam": [], "empates": [], "completo": True, "pasta": str(pasta),
           "forma": forma}
    alvo = []
    for m in midias_da_selecao(proj, ids):
        if any(f.get("forma") == forma and _online(f, letras) for f in formas.get(m, [])):
            out["ja_tinham"] += 1
        else:
            alvo.append(m)
    if not alvo:
        return out
    exts = {".mxf"} if forma == "avid" else set(anexar.EXTENSOES)
    arquivos, out["completo"] = _varrer(Path(pasta), fim)
    arquivos = [(a, tam) for a, tam in arquivos if a.suffix.lower() in exts]
    conta = anexar.Conta()
    feitos: set[str] = set()

    def casar(ms: list[str], cands: list[Path], so_um: bool) -> None:
        for d, achados, por, medida, medidas in anexar.casar(proj, [refs[m] for m in ms], cands, forma, conta):
            m = d["id"]
            if len(achados) == 1:
                arqs = [str(x) for x in achados[0]]
                if fazer:
                    anexar._vincular(proj, m, forma, Path(arqs[0]), f"adicionada: {por}", conta, medida=medida,
                                     arquivos=arqs if len(arqs) > 1 else None)
                out["adicionadas"].append({"id": m, "nome": d.get("nome", ""), "arquivo": arqs[0], "por": por})
            elif so_um:
                continue
            else:
                out["empates"].append({"id": m, "nome": d.get("nome", ""), "forma": forma, "candidatos": [
                    {"arquivos": [str(x) for x in g], "porque": medidas[i] if i < len(medidas) else ""}
                    for i, g in enumerate(achados)]})
            feitos.add(m)

    # ⭐ o NOME primeiro: o tronco do arquivo igual ao nome da mídia ou ao da fonte (sem abrir o resto da pasta)
    por_tronco: dict[str, list[Path]] = {}
    for a, _tam in arquivos:
        por_tronco.setdefault(_tronco(a.name), []).append(a)
    for m in alvo:
        ident = refs[m].get("identidade") or {}
        troncos = {_tronco(refs[m].get("nome", "")), _tronco(str(ident.get("nome_da_fonte") or ""))} - {""}
        cands = [a for t_ in sorted(troncos) for a in por_tronco.get(t_, [])]
        if forma == "avid":        # a OP-Atom tem o nome do clipe + trilha (…V01, …A01): o prefixo serve
            cands += [a for t_ in troncos for k, v in por_tronco.items() if k.startswith(t_) and k != t_ for a in v]
        if cands:
            casar([m], sorted(set(cands)), so_um=True)
    resto = [m for m in alvo if m not in feitos]
    if resto and time.monotonic() < fim:
        casar(resto, [a for a, _ in arquivos], so_um=False)
    elif resto:
        out["completo"] = False
    # ⛔ sem o manifesto de conversão aqui (`relacoes.registrar_do_manifesto`): ele acrescenta forma a mídias FORA da
    #    seleção — e o pontual promete que as outras ficam intocadas. A relação vem pelo "Anexar" da pasta inteira.
    for m in alvo:
        if m not in feitos:
            out["faltam"].append({"id": m, "nome": refs[m].get("nome", ""), "forma": forma,
                                  "motivo": "não achei na pasta" + ("" if out["completo"] else " (a varredura parou no prazo)")})
    return out



# ── A REFERÊNCIA INDICADA (5.6): o editor aponta o arquivo certo de UMA mídia, e as provas decidem ────────────────────
#
# O caso real: os sons da PRODUCAO-A com um caractere perdido no nome (o "Brühe", o "SALÃO"), que nenhum
# casador acha. A referência antiga NÃO sai: a indicada entra AO LADO, marcada "indicada pelo editor" (decisão do autor,
# 2026-11-28; a mídia mantém o nome da origem). Três níveis, como no plano `construcao.md`:
#   recusa   — o impossível: tipo trocado; mais curto que o trecho que as timelines/itens da Carta usam (2 quadros de
#              tolerância); falta um canal usado. Nada se grava; diz o porquê e o que fazer.
#   confirma — a divergência forte: a duração (contra a da mídia), o TC, a taxa, o número de canais. Mostra os números lado
#              a lado e só grava com `confirmar=True` ("É esta mesmo"), marcada "indicada com diferença".
#   aceita   — as provas batem, ou não se sabe uma delas ("não medido" nunca aprova nem recusa).

TOLERANCIA_QUADROS = 2


def _taxa(texto) -> float | None:
    from fractions import Fraction
    try:
        f = Fraction(str(texto))
        return float(f) if f > 0 else None
    except (ValueError, ZeroDivisionError):
        return None


def _uso_da_midia(proj: Projeto, midia: str) -> dict:
    """O que a Carta USA desta mídia: `fim_s` (até onde o trecho mais longo vai, em segundos da mídia), `canais` (o maior
    canal usado) e `onde` (o nome de quem usa o trecho mais longo). Vazio = nada na Carta usa (ou não se mede)."""
    taxa_proj = _taxa(getattr(proj, "taxa", "")) or 24.0
    fim, canal, onde = 0.0, 0, ""
    for _c, d in _itens.todos(proj):
        taxa = float(_itens.taxa_do_item(d) or taxa_proj)
        t = d.get("tipo")
        usos: list[tuple[dict, float]] = []          # (o lugar que aponta a mídia, até onde ele vai em quadros)
        if t == "recorte" and d.get("midia") == midia:
            usos.append((d, float(d.get("saida_q") or 0)))
        elif t == "sincronizado":
            for lado in ("imagem", "som"):
                l = d.get(lado) or {}
                if l.get("midia") == midia:
                    usos.append((l, float(l.get("inicio_q") or 0) + float(d.get("duracao_q") or 0)))
        elif t == "sequencia":
            for tr in d.get("trilhas", []):
                for cl in tr.get("clipes", []):
                    if cl.get("midia") == midia:
                        dur = float(cl.get("fim_q") or 0) - float(cl.get("inicio_q") or 0)
                        usos.append((cl, float(cl.get("entrada_q") or 0) + max(0.0, dur)))
        for lugar, ate_q in usos:
            if ate_q / taxa > fim:
                fim, onde = ate_q / taxa, d.get("nome", "")
            for k in lugar.get("canais") or []:
                if isinstance(k, int) and k > canal:
                    canal = k
    return {"fim_s": fim, "canais": canal, "onde": onde}


def _seg(s: float | None) -> str:
    if s is None:
        return "—"
    m, x = divmod(max(0.0, s), 60)
    return f"{int(m)} min {x:04.1f} s" if m else f"{x:.1f} s"


def provas(proj: Projeto, midia: str, arquivos: list[str]) -> dict:
    """As provas do arquivo indicado contra a mídia: `{nivel: recusa|confirma|aceita, porque, provas: [{criterio, midia,
    arquivo, bate: True|False|None}]}`. Lê o arquivo (ffprobe), nunca grava."""
    from ..midia import identidade as _id
    refs = {d["id"]: d for _c, d in _refs.todas(proj)}
    if midia not in refs:
        raise CartaErro("essa mídia não está neste projeto")
    ident = refs[midia].get("identidade") or {}
    try:
        sondas = [_id.sondar(a) for a in arquivos]
    except _id.IdentidadeErro as e:
        return {"nivel": "recusa", "porque": f"não consegui ler o arquivo: {e}", "provas": []}
    s = next((x for x in sondas if x.get("tipo") == "video"), sondas[0])
    tem_video = any(x.get("tipo") == "video" for x in sondas)
    tem_audio = any(x.get("pistas_de_som") for x in sondas)
    canais_arq = sum(sum(x.get("canais_de_som") or []) for x in sondas) or None
    uso = _uso_da_midia(proj, midia)
    lista, recusa, diverge = [], [], []

    def prova(criterio, na_midia, no_arquivo, bate):
        lista.append({"criterio": criterio, "midia": na_midia, "arquivo": no_arquivo, "bate": bate})
        return bate

    # o TIPO
    tipo = ident.get("tipo") or refs[midia].get("tipo")
    if tipo == "video" and not tem_video:
        prova("tipo", "imagem", "sem imagem", False)
        recusa.append("a mídia é imagem e o arquivo não tem vídeo: escolha um arquivo de vídeo")
    elif tipo == "audio" and not tem_audio:
        prova("tipo", "som", "sem som", False)
        recusa.append("a mídia é som e o arquivo não tem áudio: escolha um arquivo de áudio")
    else:
        prova("tipo", {"video": "imagem", "audio": "som"}.get(tipo, "—"), "imagem" if tem_video else "som", True)

    # o TRECHO USADO (recusa) e a DURAÇÃO da mídia (confirma)
    dur_arq = max((float(x.get("duracao_s") or 0) for x in sondas), default=0.0) or None
    taxa = _taxa(ident.get("fps")) or _taxa(getattr(proj, "taxa", "")) or 24.0
    tol = TOLERANCIA_QUADROS / taxa
    if uso["fim_s"] and dur_arq is not None:
        if dur_arq + tol < uso["fim_s"]:
            prova("trecho usado", _seg(uso["fim_s"]) + (f" ({uso['onde']})" if uso["onde"] else ""), _seg(dur_arq), False)
            recusa.append(f"a Carta usa {_seg(uso['fim_s'])} desta mídia ({uso['onde']}) e o arquivo tem {_seg(dur_arq)}:"
                          " um trecho que o arquivo não tem não se relinka — escolha outro arquivo")
        else:
            prova("trecho usado", _seg(uso["fim_s"]), _seg(dur_arq), True)
    dur_midia = float(ident.get("duracao_s") or 0) or None
    if dur_midia and dur_arq is not None:
        if abs(dur_midia - dur_arq) > tol:
            prova("duração", _seg(dur_midia), _seg(dur_arq), False)
            diverge.append("a duração")
        else:
            prova("duração", _seg(dur_midia), _seg(dur_arq), True)
    else:
        prova("duração", _seg(dur_midia), _seg(dur_arq), None)

    # os CANAIS: o usado (recusa) e o total (confirma)
    if uso["canais"] and canais_arq is not None and canais_arq < uso["canais"]:
        prova("canal usado", f"canal {uso['canais']}", f"{canais_arq} canais", False)
        recusa.append(f"a Carta usa o canal {uso['canais']} desta mídia e o arquivo tem {canais_arq}"
                      f" {'canal' if canais_arq == 1 else 'canais'}: escolha um arquivo com os canais todos")
    # ⛔ na OP-Atom do MC cada canal é um ARQUIVO (A01, A02…): a identidade guarda os canais do primeiro (1) e as
    #    trilhas em `trilhas.audio` — medido nos sons da PRODUCAO-A (2026-11-28): o WAV de 2 canais dava "não bate"
    trilhas = (ident.get("trilhas") or {}).get("audio") if isinstance(ident.get("trilhas"), dict) else None
    canais_midia = max(int(trilhas or 0), sum(ident.get("canais_de_som") or [])) or None
    if canais_midia and canais_arq:
        b = prova("canais", str(canais_midia), str(canais_arq), canais_midia == canais_arq)
        if not b:
            diverge.append("o número de canais")

    # o TC e a TAXA (só confirmam)
    tc_m, tc_a = str(ident.get("tc") or ""), str(s.get("tc") or "")
    if tc_m and tc_a:
        if not prova("TC", tc_m, tc_a, tc_m.replace(";", ":") == tc_a.replace(";", ":")):
            diverge.append("o TC")
    else:
        prova("TC", tc_m or "—", tc_a or "—", None)
    fm, fa = _taxa(ident.get("fps")), _taxa(s.get("fps"))
    if fm and fa:
        if not prova("taxa", f"{fm:.3f}".rstrip("0").rstrip("."), f"{fa:.3f}".rstrip("0").rstrip("."), abs(fm - fa) < 0.01):
            diverge.append("a taxa")

    if recusa:
        return {"nivel": "recusa", "porque": "; ".join(recusa), "provas": lista}
    if diverge:
        return {"nivel": "confirma", "porque": "diferem " + ", ".join(diverge) + ". Confira os números antes de usar.",
                "provas": lista}
    return {"nivel": "aceita", "porque": "as provas batem", "provas": lista}


def indicar(proj: Projeto, midia: str, forma: str, arquivos: list[str], confirmar: bool = False) -> dict:
    """Grava o arquivo indicado pelo editor como forma DESTA máquina, AO LADO das que a mídia já tem (nada sai).
    Devolve as provas e `gravada` (True só quando gravou). `confirma` sem `confirmar` = nada gravado: a janela mostra os
    números e pergunta; `recusa` nunca grava."""
    if forma not in anexar.FORMAS:
        raise CartaErro(f"forma desconhecida: {forma}")
    arqs = [str(a) for a in arquivos or [] if isinstance(a, str)]
    if not arqs:
        raise CartaErro("nenhum arquivo indicado")
    for a in arqs:
        if a.startswith(("\\\\", "//")) or not os.path.isabs(a) or ".." in re.split(r"[\\/]", a):
            raise CartaErro("caminho não aceito")
        if not os.path.isfile(a):
            raise CartaErro(f"{_nome(a)} não está mais lá")
    p = provas(proj, midia, arqs)
    p["gravada"] = False
    if p["nivel"] == "recusa" or (p["nivel"] == "confirma" and not confirmar):
        return p
    por = "indicada pelo editor" if p["nivel"] == "aceita" else "indicada com diferença"
    conta = anexar.Conta()
    antes = len(diario.formas(proj).get(midia, []))
    anexar._vincular(proj, midia, forma, Path(arqs[0]), por, conta, arquivos=arqs if len(arqs) > 1 else None)
    if len(diario.formas(proj).get(midia, [])) == antes:
        p["porque"] = "esse arquivo já é uma forma desta mídia nesta máquina"
        return p
    # as provas vão junto do fato (o registro do porquê, para quem olhar depois em outra máquina)
    diario.acrescentar(proj, {"fato": "provas", "midia": midia, "arquivo": arqs[0], "nivel": p["nivel"],
                              "provas": p["provas"]})
    p["gravada"] = True
    p["por"] = por
    return p
