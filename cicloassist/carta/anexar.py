"""Mandar mídia e anexar formato (plano §4.2 e §4.3).

- `mandar_arquivos`: cada arquivo (o que o NLE diz que a bin tem) vira uma `.ref.json` na pasta do editor, e a forma
  pela qual entrou vira um fato no diário (o caminho NESTA máquina).
- `anexar`: varre uma pasta, e cada arquivo que CASA com uma referência (a régua do `identidade.e_candidato`: nome da
  fonte, taxa, TC, quadros ±1; no som, a duração) vira um fato `forma`. ⛔ Dois candidatos para a mesma referência =
  empate, que é do editor: nada é gravado para ela, e o empate volta na conta.

⭐ Antes da régua, o UMID: os dois lados com o MESMO `material_package_umid` são a mesma mídia (uma cópia da mesma
OP-Atom, o MXF de câmera visto pelos dois NLEs). UMID DIFERENTE não prova nada (o AMA ganha MobID novo a cada link).
⚠️ Na D01 o WAV NÃO tem UMID (conferido; um registro meu dizia o contrário) — ali casa pela régua.
⭐ Depois da régua, o CONTEÚDO desempata (`identidade._conferir`: pixel com piso 0,95; o som, piso 0,90, quando a imagem
não pôde ser comparada), contra um arquivo que a referência JÁ tem nesta máquina. Só um passando = vínculo, com a medida;
senão o empate fica com o editor, com as medidas ditas.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path

from .. import binarios as _binarios
from ..midia import identidade as _id
from . import diario, referencias
from .projeto import Projeto

log = logging.getLogger(__name__)

FORMAS = ("avid", "trabalho", "original")
EXTENSOES = {".mov", ".mp4", ".mxf", ".wav", ".aif", ".aiff", ".braw", ".r3d", ".ari", ".mts", ".m4v", ".bwf"}


@dataclass
class Conta:
    """O que aconteceu, dito ao editor (nunca um número só): o que entrou, o que já estava, o que ficou de fora."""
    novas: list[str] = field(default_factory=list)
    ja_estavam: list[str] = field(default_factory=list)
    vinculos: list[str] = field(default_factory=list)
    empates: dict[str, list[str]] = field(default_factory=dict)
    sem_par: list[str] = field(default_factory=list)
    ilegiveis: dict[str, str] = field(default_factory=dict)
    #: arquivos que não são da forma pedida (OP-Atom anexada como `trabalho`, ou o contrário)
    fora_da_forma: list[str] = field(default_factory=list)
    #: mesmo nome e duração de uma referência, OUTRO conteúdo: o porquê do empate (decisão do autor, 2026-11-12: o
    #: homônimo é do EDITOR, como o empate — nada é gravado; a medida pode errar no convertido com burn-in/LUT)
    homonimos: dict[str, str] = field(default_factory=dict)
    #: estavam REMOVIDAS da vista (na área oculta) e voltaram à pasta porque o editor as mandou de novo
    voltaram: list[str] = field(default_factory=list)


#: o padrão operacional OP-Atom no MXF (`operational_pattern_ul` …0d010201.10…): UM arquivo por trilha
_OP_ATOM = ".0d010201.10"


def _e_op_atom(arq: Path) -> bool:
    """A OP-Atom do Avid (um arquivo por trilha), distinta do MXF OP1a de câmera (Sony, ARRI), que é mídia inteira."""
    if arq.suffix.lower() != ".mxf":
        return False
    try:
        # `achar`: o app aberto pelo Finder não herda o PATH do terminal, e a OP-Atom passava por mídia inteira (2026-12-24)
        r = subprocess.run([_binarios.achar("ffprobe") or "ffprobe", "-v", "error",
                            "-show_entries", "format_tags=operational_pattern_ul",
                            "-of", "json", "file:" + os.path.abspath(str(arq))], capture_output=True, timeout=30)
        tags = (json.loads(r.stdout or b"{}").get("format") or {}).get("tags") or {}
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return False
    return _OP_ATOM in str(tags.get("operational_pattern_ul", "")).lower()


def _sondar(arq: Path, conta: Conta) -> dict | None:
    try:
        return _id.sondar(arq)
    except _id.IdentidadeErro as e:
        conta.ilegiveis[arq.name] = str(e)
        return None


def _ident(d: dict) -> dict:
    return {**d["identidade"], "tipo": d["identidade"].get("tipo", d.get("tipo"))}


def _pela_chave(refs: list[dict], sonda: dict) -> list[dict]:
    """As referências com o MESMO UMID da sonda (prova); vazio quando não há UMID dos dois lados."""
    u = str(sonda.get("umid") or "").lower()
    return [d for d in refs if u and str(d["identidade"].get("umid") or "").lower() == u]


def _meus_arquivos(formas_da_ref: list[dict]) -> list[Path]:
    """Os arquivos que a referência já tem NESTA máquina e que existem: a base de toda conferência de conteúdo."""
    return [Path(a) for f in formas_da_ref if f.get("maquina") == diario.maquina()
            for a in (f.get("arquivos") or [f.get("arquivo")]) if a and Path(a).exists()]


#: ⛔ (2026-12-24) dois pedidos com o mesmo arquivo olhavam a Carta juntos, não achavam nada e criavam DUAS mídias (10 de
#:   10 rodadas). Quem vai criar relê e cria um por vez. A ordem é esta trava → a da bin, nunca o contrário: ninguém
#:   chama `_referencia` nem `itens.criar` (que usa esta mesma) segurando uma bin, nem um de dentro do outro. Entre MÁQUINAS a corrida continua possível.
_CRIANDO = threading.Lock()
#: {id: o arquivo que a criou}: só vale enquanto o vínculo não está no diário; o conteúdo do homônimo se compara com ele
_DE_ONDE_NASCEU: dict[str, Path] = {}


def _referencia(proj: Projeto, pasta: str, nome: str, ident: dict, entrou_por: dict, conta: Conta,
                arquivo: Path | None = None, visivel: bool = True, arquivos: list[str] | None = None) -> dict | None:
    """A referência da mídia: a que JÁ existe no projeto (o UMID, senão a mesma régua do anexar: a mesma mídia
    mandada pelo OUTRO NLE, ou de novo), ou uma nova. ⛔ Duas que servem = empate, que é do editor: nada é criado nem
    vinculado.

    ⛔⛔ A régua sozinha aceitava um HOMÔNIMO (medido 2026-11-12: o WAV da `G01_CANAIS`, outra cópia com os canais
    trocados, tem o mesmo nome e a mesma duração do som do G01). Por isso, achada UMA pela régua e havendo arquivo dela
    nesta máquina, o CONTEÚDO decide: concordou → a mesma; discordou → HOMÔNIMO, que é do editor como o empate (decisão
    do autor, 2026-11-12): nada é criado nem vinculado, e a conta diz a medida; não deu para comparar → vale a régua.
    ⚠️ Discordar não prova outra mídia: burn-in e LUT no convertido nunca foram medidos contra o piso."""
    refs = [d for _, d in referencias.todas(proj)]
    pela_chave = _pela_chave(refs, ident)
    existentes = pela_chave or [
        d for d in refs if _id.e_candidato(_ident(d), {**ident, "nome_da_fonte": ident.get("nome_da_fonte") or nome})]
    if len(existentes) > 1 and arquivo is not None:
        # várias pela régua (o homônimo já registrado, por exemplo): fica a que o CONTEÚDO confirmar, se for uma só
        formas = diario.formas(proj)
        confirmadas = []
        for d in existentes:
            meus = _meus_arquivos(formas.get(d["id"], []))
            try:
                medida, piso, _ = _id._conferir(Path(arquivo), _ident(d), meus) if meus else (_id.NAO_COMPAREI, 1, "")
            except Exception:  # noqa: BLE001
                medida, piso = _id.NAO_COMPAREI, 1.0
            if medida >= piso:
                confirmadas.append(d)
        if len(confirmadas) == 1:
            conta.ja_estavam.append(nome)
            return confirmadas[0]
    if len(existentes) > 1:
        conta.empates[nome] = [d["nome"] for d in existentes]
        if arquivo is not None:                    # ⭐ guardado: a lista "A decidir" (`decidir.py`)
            from . import decidir
            decidir.guardar(proj, "empate", nome, pasta, visivel, ident, entrou_por, Path(arquivo), arquivos,
                            [{"id": d["id"], "nome": d["nome"], "medida": None} for d in existentes],
                            f"{len(existentes)} referências do projeto servem para este arquivo")
        return None
    if existentes and not pela_chave and arquivo is not None:
        meus = _meus_arquivos(diario.formas(proj).get(existentes[0]["id"], []))
        if not meus and existentes[0]["id"] in _DE_ONDE_NASCEU:
            meus = [_DE_ONDE_NASCEU[existentes[0]["id"]]]
        if meus and Path(arquivo).resolve() not in {m.resolve() for m in meus}:
            try:
                medida, piso, fonte = _id._conferir(Path(arquivo), _ident(existentes[0]), meus)
            except Exception:  # noqa: BLE001 — conferência que quebra não decide nada
                medida, piso, fonte = _id.NAO_COMPAREI, 1.0, ""
            if _id.NAO_COMPAREI < medida < piso:
                porque = f"mesmo nome e duração de {existentes[0]['nome']}, outro conteúdo ({fonte} {medida:+.3f})"
                conta.homonimos[nome] = porque
                conta.empates[nome] = [f"{existentes[0]['nome']} ({fonte} {medida:+.3f}, abaixo do piso {piso:.2f})"]
                from . import decidir
                decidir.guardar(proj, "homonimo", nome, pasta, visivel, ident, entrou_por, Path(arquivo), arquivos,
                                [{"id": existentes[0]["id"], "nome": existentes[0]["nome"], "medida": round(medida, 3)}],
                                f"mesmo nome e duração de {existentes[0]['nome']}, mas o conteúdo não confere "
                                f"({fonte} {medida:+.3f}, abaixo do piso {piso:.2f}) — pode ser outro material, ou o mesmo com LUT ou tarja")
                return None
    if existentes:
        ref = existentes[0]
        if not visivel:                            # a camada de um item desta bin: a bin carrega uma cópia oculta
            from . import bins
            bins.garantir(proj, pasta, [ref["id"]])
        if visivel and _trazer_de_volta(proj, pasta, ref):
            conta.voltaram.append(nome)
        else:
            conta.ja_estavam.append(nome)
        return ref
    with _CRIANDO:
        vistas = {d["id"] for d in refs}
        chegaram = [d for _, d in referencias.todas(proj) if d["id"] not in vistas]
        ja = _pela_chave(chegaram, ident) or [
            d for d in chegaram if _id.e_candidato(_ident(d), {**ident, "nome_da_fonte": ident.get("nome_da_fonte") or nome})]
        if not ja:
            # ⭐ Oculta: entrou só porque um ITEM a usa (o master de um subclipe que o editor mandou), como o fecho da bin
            #    do Avid (autor, 2026-11-13). "Mostrar clipes referenciados" a revela.
            _caminho, ref = referencias.criar(proj, pasta, nome, ident, entrou_por, oculta=not visivel)
            if arquivo is not None:
                _DE_ONDE_NASCEU[ref["id"]] = Path(arquivo)
    if ja:                                         # nasceu enquanto este pedido olhava: decide de novo, com ela à vista
        return _referencia(proj, pasta, nome, ident, entrou_por, conta, arquivo, visivel, arquivos)
    conta.novas.append(nome)
    return ref


def _trazer_de_volta(proj: Projeto, pasta: str, ref: dict) -> bool:
    """A referência não está à VISTA em bin nenhuma (removida, ou só no fecho de alguma) e o editor a mandou de novo:
    passa a ser vista na bin `pasta` (a cópia oculta das outras bins fica: elas continuam completas)."""
    from . import bins, vitrine
    vistas = [c for c, d in bins.entradas(proj) if d.get("id") == ref["id"] and not bins.e_oculto(c)]
    if vistas:
        return False
    vitrine.mostrar_na_bin(proj, ref, referencias.SUFIXO, pasta)
    return True


def mandar_arquivos(proj: Projeto, pasta: str, arquivos: list[str | Path], forma: str, nle: str,
                    visivel: bool = True) -> Conta:
    if forma not in FORMAS:
        raise ValueError(f"forma desconhecida: {forma}")
    conta = Conta()
    for a in map(Path, arquivos):
        s = _sondar(a, conta)
        if s is None:
            continue
        ident = referencias.identidade_da_sonda(s)
        nome = s.get("nome_da_fonte") or a.stem
        if nome.lower() == a.name.lower():       # sem nome de material embutido, o ffprobe devolve o do arquivo
            nome = a.stem
        ref = _referencia(proj, pasta, nome, ident, {"nle": nle, "forma": forma, "arquivo": a.name}, conta, a, visivel)
        if ref is None:
            continue
        _vincular(proj, ref["id"], forma, a, "entrou por aqui", conta)
    return conta


def mandar_do_avid(proj: Projeto, pasta: str, clipes, visivel: bool = True) -> Conta:
    """Os masters do Avid (`acervo.Clipe`: os N arquivos OP-Atom de UM master, uma trilha por arquivo) viram UMA
    referência cada, com a forma `avid` apontando os N arquivos.

    ⭐ A identidade sai da SONDA de um arquivo do master, nunca do nome da bin: o editor renomeia o take na bin
    (`…LOCACAO 01-02/001`), e o nome de dentro da OP-Atom é o do arquivo do gravador (`…LOCACAO 01-02-T001.WAV`) — o que
    casa com a versão de trabalho (banco `transversal/banco-de-midias-compartilhado.md` §8b, defeito 3)."""
    from ..servico import andamento as _and
    conta = Conta()
    clipes = list(clipes)
    for i, c in enumerate(clipes):
        # ⭐ o andamento e o PÂNICO (2026-11-29): o que já entrou fica; para entre um master e outro
        if _and.cancelada():
            break
        _and.passo("masters", i, len(clipes))
        arquivos = [Path(a) for a in c.arquivos]
        principal = Path((c.por_tipo.get("video") or c.por_tipo.get("audio") or c.arquivos)[0])
        s = _sondar(principal, conta)
        if s is None:
            continue
        ident = referencias.identidade_da_sonda(s)
        ident["tipo"] = "video" if c.tem_imagem else "audio"
        if c.fps:
            ident["fps"] = c.fps
        ident["duracao_s"] = round(c.duracao_s, 3)
        ident["trilhas"] = dict(c.tracks)
        ref = _referencia(proj, pasta, c.nome.replace("/", " "), ident,
                          {"nle": "avid", "forma": "avid", "master": c.chave}, conta, principal, visivel,
                          [str(a) for a in arquivos])
        if ref is None:
            continue
        _vincular(proj, ref["id"], "avid", principal, "entrou por aqui", conta,
                  arquivos=[str(a) for a in arquivos], origem=getattr(c, "origem_por", None))
        # ⭐ as OUTRAS cópias (o mesmo UMID noutro disco) ficam de reserva para quem não tiver o disco de origem (autor,
        #   2026-11-29). Sem a impressão: ela lê o começo e o fim do arquivo, e a reserva costuma estar no disco lento.
        for o in getattr(c, "outras", None) or []:
            p_o = Path((o.por_tipo.get("video") or o.por_tipo.get("audio") or o.arquivos)[0])
            _vincular(proj, ref["id"], "avid", p_o, "outra cópia (o mesmo UMID noutro disco)", conta,
                      arquivos=list(o.arquivos), impressao=False)
    return conta


def _nfc(caminho: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFC", str(caminho))


def _vincular(proj: Projeto, midia: str, forma: str, arquivo: Path, por: str, conta: Conta,
              medida: float | None = None, arquivos: list[str] | None = None, origem: str | None = None,
              impressao: bool = True) -> None:
    """`origem`: o porquê de esta ser a cópia que o NLE de origem usa (o fato leva `origem`; a resolução de cada
    máquina a põe na frente, `entrega_premiere._forma_aqui`)."""
    if forma != "avid" and diario.na_avid_mediafiles(str(arquivo)):
        forma = "avid"                          # o lugar diz a forma: OP-Atom da Avid MediaFiles (2026-12-10)
    lugar = referencias.onde(arquivo)
    if arquivos:
        lugar["arquivos"] = arquivos            # a OP-Atom: um arquivo por trilha
    # ⛔ o MESMO caminho em duas normalizações (o caminho AMA da bin vem NFC; o `rglob` no exFAT do Mac devolve NFD):
    #   sem normalizar, a forma de um arquivo com acento entrava DUAS vezes (B30 `CENA_AÇÃO`, 2026-11-26)
    alvo = _nfc(lugar["arquivo"])
    ja = [f for f in diario.formas(proj).get(midia, [])
          if f["forma"] == forma and _nfc(f.get("arquivo") or "") == alvo and f["maquina"] == diario.maquina()]
    if ja and (not origem or any(f.get("origem") for f in ja)):
        return
    # ⭐ a IMPRESSÃO do arquivo (plano 2026-11-26: o hash em dois níveis — a rápida aqui; tamanho + começo + fim) acha a
    #   cópia movida fora do nosso controle. Arquivo que não se lê agora fica sem ela (não barra o vínculo).
    imp = None
    if impressao:
        try:
            from ..midia import identidade as _id
            imp = _id.impressao(arquivo)
        except OSError:
            imp = None
    # ⭐ o TAMANHO (5.4, 2026-11-28): o relink procura numa pasta só o que pode ser esta forma — a faixa de tamanho
    #   evita abrir (ffprobe) milhares de arquivos que nunca seriam ela; e tamanho igual + impressão igual = a cópia
    try:
        tam = arquivo.stat().st_size
    except OSError:
        tam = None
    diario.acrescentar(proj, {"fato": "forma", "midia": midia, "forma": forma, **lugar, "por": por, "medida": medida,
                              **({"origem": origem} if origem else {}),
                              **({"impressao": imp} if imp else {}), **({"tamanho": tam} if tam is not None else {})})
    conta.vinculos.append(f"{arquivo.name} → {forma}")


def anexar(proj: Projeto, pasta_de_midia: str | Path, forma: str, ids: set[str] | None = None) -> Conta:
    """Casa os arquivos de `pasta_de_midia` (recursivo) com as referências (`ids` = só estas; None = todas)."""
    if forma not in FORMAS:
        raise ValueError(f"forma desconhecida: {forma}")
    conta = Conta()
    refs = [(p, d) for p, d in referencias.todas(proj) if ids is None or d["id"] in ids]
    # ⛔ nunca de dentro de pasta OCULTA (matriz de plataforma, "pastas ocultas": `.sync/Archive/` guardava 955 `.mxf` de
    #   conflito com o MESMO UMID dos originais — viravam empate ou, pior, a forma)
    raiz = Path(pasta_de_midia)
    arquivos = [a for a in sorted(raiz.rglob("*"))
                if a.is_file() and not a.name.startswith(".") and a.suffix.lower() in EXTENSOES
                and not any(x.startswith(".") for x in a.relative_to(raiz).parts[:-1])]
    for d, achados, por, medida, medidas in casar(proj, [d for _, d in refs], arquivos, forma, conta):
        if len(achados) != 1:
            conta.empates[d["nome"]] = medidas
            continue
        arqs = achados[0]
        _vincular(proj, d["id"], forma, arqs[0], por, conta, medida=medida,
                  arquivos=[str(x) for x in arqs] if len(arqs) > 1 else None)
    # ⭐ o MANIFESTO da conversão (plano 2026-11-26, etapa 2): o par original ⇄ convertido com a transformação, gravado
    #   por quem converteu — vira o fato `relacao` no diário (`relacoes.py`)
    if forma != "avid":
        from . import relacoes
        for nome in relacoes.registrar_do_manifesto(proj, pasta_de_midia, forma, conta):
            conta.vinculos.append(f"{nome}: a relação com o original (manifesto)")
    return conta


def casar(proj: Projeto, refs: list[dict], arquivos: list[Path], forma: str, conta: Conta):
    """O CASADOR, separado de quem acha os arquivos (o `anexar` varre uma pasta; o relink da 5.4 passa só os que podem
    ser a forma procurada): para cada referência com candidato, `(ref, grupos achados, por, medida, medidas)` — um
    grupo = UM candidato (a OP-Atom: os arquivos de um UMID). Mais de um grupo depois do desempate = empate do editor."""
    # ⭐ Os arquivos de UMA OP-Atom (o mesmo UMID de material, uma trilha cada) são UM candidato — medido na D01
    #    da PRODUCAO-A (2026-11-12): `…-T001_A01/A02/A03.mxf` ao lado do WAV davam empate de 4 com 1 mídia.
    #    E a forma decide o que entra: `avid` só OP-Atom; `trabalho`/`original` nunca OP-Atom.
    grupos: dict[str, list[tuple[Path, dict]]] = {}
    for a in arquivos:
        if _e_op_atom(a) != (forma == "avid"):
            conta.fora_da_forma.append(a.name)
            continue
        s = _sondar(a, conta)
        if s is None:
            continue
        chave = f"umid:{s['umid']}" if forma == "avid" and s.get("umid") else f"arq:{a}"
        grupos.setdefault(chave, []).append((a, s))
    candidatos: dict[str, list[list[Path]]] = {d["id"]: [] for d in refs}
    por_umid: set[str] = set()
    for membros in grupos.values():
        a, s = membros[0]
        if len(membros) > 1:      # a duração do som e a imagem vêm do arquivo que tiver imagem, se houver
            a, s = next(((x, y) for x, y in membros if y.get("tipo") == "video"), membros[0])
            s = {**s, "tipo": "video" if any(y.get("tipo") == "video" for _, y in membros) else "audio"}
        pela_chave = _pela_chave(refs, s)
        alvo = pela_chave or [d for d in refs if _id.e_candidato(_ident(d), s)]
        for d in alvo:
            candidatos[d["id"]].append([x for x, _ in membros])
            if pela_chave:
                por_umid.add(d["id"])
        if not alvo:
            conta.sem_par.extend(x.name for x, _ in membros)
    formas_vivas = diario.formas(proj)
    out = []
    for d in refs:
        achados = candidatos[d["id"]]
        if not achados:
            continue
        por, medida, medidas = ("umid" if d["id"] in por_umid else "nome+taxa+tc+quadros"), None, []
        if len(achados) > 1:
            achados, por, medida, medidas = _desempatar(d, achados, formas_vivas.get(d["id"], []))
        out.append((d, achados, por, medida, medidas))
    return out


def _desempatar(ref: dict, grupos: list[list[Path]], formas_da_ref: list[dict]):
    """(grupos que sobram, por, medida, [descrição de cada candidato]) — pelo CONTEÚDO, contra os arquivos que a
    referência já tem nesta máquina. Sem arquivo conhecido aqui, não há com que comparar: o empate fica."""
    meus = _meus_arquivos(formas_da_ref)
    if not meus:
        return grupos, "", None, [" + ".join(x.name for x in g) + " (sem arquivo conhecido aqui para comparar)"
                                  for g in grupos]
    medidos = []
    for g in grupos:
        try:
            medida, piso, fonte = _id._conferir(g[0], _ident(ref), meus)
        except Exception as e:  # noqa: BLE001 — conferência que quebra não decide nada
            medida, piso, fonte = -1.0, 1.0, f"erro: {e}"
        medidos.append((g, medida, piso, fonte))
    passam = [m for m in medidos if m[1] >= m[2]]
    descricao = [f"{' + '.join(x.name for x in g)} ({fonte} {medida:+.3f})" for g, medida, _, fonte in medidos]
    if len(passam) == 1:
        g, medida, _, fonte = passam[0]
        return [g], f"conteúdo ({fonte})", round(medida, 4), descricao
    return [m[0] for m in passam] or grupos, "", None, descricao


def achar_no_acervo(proj: Projeto, midias: list[str], varrer: bool = True) -> dict[str, str]:
    """As referências `midias` que vieram do AVID e não têm arquivo NESTA máquina: procura o master delas pelo UMID nas
    `Avid MediaFiles` montadas (`acervo.achar`) e grava a forma `avid` achada. Devolve {midia: arquivo principal}.

    ⭐ Achado no CORTE (PRODA_CORTE.00.2, 2026-11-29): a timeline entrou na Carta com 16 masters sem forma ("Cruz carro
    rua", "Cruz Deixa eu ver", "car inside…" — trilha e sons do fim do curta), e a mídia ESTAVA no SSD
    (`MXF/231009_Trilhas01`, `MXF/2`), com o MESMO UMID. Sem procurar de novo na hora de levar a timeline, esses clipes
    ficavam de fora calados (61 no Premiere 23.6). O que não for achado continua offline — e é dito por quem chama."""
    from ..midia import acervo as _acervo
    from ..midia import cache as _cache
    chaves: dict[str, str] = {}
    for _, r in referencias.todas(proj):
        if r["id"] not in midias:
            continue
        ep = r.get("entrou_por") or {}
        master = ep.get("master") if ep.get("nle") == "avid" else None
        master = master or (r.get("identidade") or {}).get("umid")
        if not master:
            continue
        try:
            chaves[_cache.de_umid(str(master)).lower()] = r["id"]
        except _cache.ChaveInvalida:
            continue
    if not chaves:
        return {}
    achados = _acervo.achar(chaves, varrer_o_resto=varrer)
    conta, out = Conta(), {}
    for chave, c in achados.items():
        midia = chaves.get(chave.lower())
        if not midia:
            continue
        principal = Path((c.por_tipo.get("video") or c.por_tipo.get("audio") or c.arquivos)[0])
        _vincular(proj, midia, "avid", principal, "achada pelo UMID ao levar a timeline", conta,
                  arquivos=[str(a) for a in c.arquivos])
        out[midia] = str(principal)
    return out


def _quadros_e_tc(arquivo: str) -> tuple[int | None, str]:
    """(quadros da imagem, TC) de um arquivo pelo `ffprobe` — (None, "") se não der."""
    import json as _json
    import subprocess
    from .. import binarios as _binarios
    try:
        r = subprocess.run([_binarios.achar("ffprobe") or "ffprobe", "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=nb_frames,r_frame_rate,duration:stream_tags=timecode:format_tags=timecode",
                            "-of", "json", "file:" + os.path.abspath(str(arquivo))], capture_output=True, text=True, timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        d = _json.loads(r.stdout or "{}")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None, ""
    st = (d.get("streams") or [{}])[0] if d.get("streams") else {}
    tc = (st.get("tags") or {}).get("timecode") or ((d.get("format") or {}).get("tags") or {}).get("timecode") or ""
    q = st.get("nb_frames")
    if not q and st.get("duration") and st.get("r_frame_rate"):
        try:
            n, den = (float(x) for x in str(st["r_frame_rate"]).split("/"))
            q = round(float(st["duration"]) * n / den)
        except (ValueError, ZeroDivisionError):
            q = None
    try:
        return (int(q) if q else None), str(tc)
    except ValueError:
        return None, str(tc)


def achar_no_projeto_do_nle(proj: Projeto, midias: list[str], arquivos: list[str]) -> dict[str, str]:
    """As referências `midias` SEM arquivo nesta máquina que o editor JÁ importou no NLE por fora da Carta: entre os
    `arquivos` do projeto dele, o de mesmo NOME (o da fonte, sem extensão, sem caixa) com os mesmos QUADROS e o mesmo
    TC (quando os dois lados têm). Achado UM só, ele vira a forma `trabalho` desta máquina — e a timeline usa o item
    que o projeto já tem, em vez de um "Arquivo offline". Devolve {midia: arquivo}.

    ⭐ Pedido do autor (2026-11-30): o arquivo não passou pela Carta (o caminho nunca foi indicado nesta máquina), mas
    existe e está no projeto do Premiere. Medido no Windows (26.5.2): o `a001_03170214_C001` da C04, sem forma na Carta,
    com o `A001_03170214_C001.mp4` já importado pelo editor, entrava OFFLINE. Por NOME porque é o que sobra quando o
    UMID não está em arquivo nenhum (master linkado, original de câmera); os quadros e o TC afastam o homônimo, e o
    empate (dois candidatos) fica offline e é dito — nunca um clipe com a imagem errada."""
    refs = {r["id"]: r for _, r in referencias.todas(proj) if r["id"] in set(midias)}
    if not refs:
        return {}
    por_nome: dict[str, list[str]] = {}
    for a in arquivos:
        if a and Path(a).is_file():
            por_nome.setdefault(_nfc(Path(a).stem).lower(), []).append(a)
    conta, out = Conta(), {}
    for mid, r in refs.items():
        ident = r.get("identidade") or {}
        nomes = {_nfc(str(n)).lower() for n in (r.get("nome"), ident.get("nome_da_fonte")) if n}
        candidatos = sorted({a for n in nomes for a in por_nome.get(n, [])})
        bons = []
        for a in candidatos:
            q, tc = _quadros_e_tc(a)
            if ident.get("quadros") and q is not None and abs(int(ident["quadros"]) - q) > 1:
                continue
            if ident.get("tc") and tc and str(ident["tc"]).replace(";", ":") != tc.replace(";", ":"):
                continue
            bons.append(a)
        if len(bons) != 1:
            if len(bons) > 1:
                log.info("achar no projeto: %s tem %d candidatos iguais (%s): fica offline", r.get("nome"), len(bons), bons)
            continue
        _vincular(proj, mid, "trabalho", Path(bons[0]), "achada no projeto do NLE (nome, quadros e TC)", conta)
        out[mid] = bons[0]
    return out
