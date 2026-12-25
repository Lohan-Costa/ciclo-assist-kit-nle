"""A CÓPIA RELINKADA de um .prproj: o mesmo projeto com cada mídia apontando para o arquivo que o casamento decidiu.

Premiere → Premiere (organograma aprovado pelo autor em 2026-10-22): o app nunca troca a mídia dentro do projeto do
editor — grava esta cópia e o Premiere importa dela só a sequência pedida (`app.project.importSequences`), que entra
como sequência NOVA com clipes novos; a original fica intacta.

Medido (banco `plugins/premiere-cep/api-extendscript.md`): 23.2 (2026-10-09, PRODUCAO_B e B11) e 26.5.2 (2026-10-22, R04:
corte idêntico em ticks, 0 offline, 143/144 pela referência). As regras de escrita:
- num `<Media>`, `FilePath`, `ActualMediaFilePath` e `RelativePath` levam o caminho novo; o `Title` acompanha o NOME do
  arquivo quando ele muda; o `OfflineReason` sai;
- o `FrameRect` do `VideoStream` acompanha o raster do arquivo novo (a ESCALA não: corrige-se pela API depois);
- o arquivo que é um TRECHO do original (o render da cor) leva o In e o Out andados (`usos_do_trecho`, 2026-12-24);
- um arquivo pode ter vários `<Media>` (o mesmo WAV três vezes no R04): todos mudam;
- o gzip sai com o cabeçalho que o Premiere escreve (FLG=0, sem nome: banco `prproj/relink-e-geometria.md` §0).
"""

from __future__ import annotations

import gzip
import ntpath
import re
import struct
import zlib

from .projeto import TPS

_MEDIA = re.compile(r'<Media ObjectUID="[^"]+"[^>]*>.*?</Media>', re.S)
_CAMPOS = ("FilePath", "ActualMediaFilePath", "RelativePath")


def ler_xml(caminho: str) -> str:
    with open(caminho, "rb") as f:
        dados = f.read()
    if dados[:2] == b"\x1f\x8b":
        dados = gzip.decompress(dados)
    return dados.decode("utf-8")


def gravar_xml(caminho: str, xml: str) -> None:
    dados = xml.encode("utf-8")
    co = zlib.compressobj(6, zlib.DEFLATED, -zlib.MAX_WBITS)
    corpo = co.compress(dados) + co.flush()
    with open(caminho, "wb") as f:
        f.write(b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x13" + corpo
                + struct.pack("<II", zlib.crc32(dados) & 0xFFFFFFFF, len(dados) & 0xFFFFFFFF))


def _esc(texto: str) -> str:
    return texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _des(texto: str) -> str:
    return texto.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def relinkar(xml: str, troca: dict[str, str], raster: dict[str, tuple[int, int]] | None = None) -> tuple[str, dict]:
    """`troca` = {caminho declarado (o texto do `FilePath`): arquivo novo}; `raster` = {arquivo novo: (w, h)} quando o
    raster muda. Devolve o XML novo e `{media, caminhos}`: quantos `<Media>` e quantos caminhos distintos mudaram.
    A comparação do caminho declarado ignora a caixa (o Windows não a distingue; o Premiere grava como veio)."""
    chave = {k.lower(): v for k, v in troca.items() if k and v and k != v}
    raster = raster or {}
    feitos: set[str] = set()
    media = 0
    trocas_vs: list[tuple[str, tuple[int, int]]] = []

    def um(m: re.Match) -> str:
        nonlocal media
        bloco = m.group(0)
        fp = re.search(r"<FilePath>([^<]*)</FilePath>", bloco)
        if not fp:
            return bloco
        velho = _des(fp.group(1))
        novo = chave.get(velho.lower())
        if not novo:
            return bloco
        n = bloco
        for campo in _CAMPOS:
            n = re.sub(rf"<{campo}>[^<]*</{campo}>", lambda _m, c=campo: f"<{c}>{_esc(novo)}</{c}>", n)
        nome_velho, nome_novo = ntpath.basename(velho), ntpath.basename(novo)
        if nome_velho != nome_novo:
            n = n.replace(f"<Title>{_esc(nome_velho)}</Title>", f"<Title>{_esc(nome_novo)}</Title>")
        n = re.sub(r"\s*<OfflineReason>[^<]*</OfflineReason>", "", n)
        vs = re.search(r'<VideoStream ObjectRef="(\d+)"/>', n)
        if vs and novo in raster:
            trocas_vs.append((vs.group(1), raster[novo]))
        media += 1
        feitos.add(velho.lower())
        return n

    xml = _MEDIA.sub(um, xml)
    for oid, (w, h) in trocas_vs:
        xml = re.sub(r'(<VideoStream ObjectID="%s"[^>]*>.*?<FrameRect>)[^<]*(</FrameRect>)' % re.escape(oid),
                     lambda mm, w=w, h=h: f"{mm.group(1)}0,0,{w},{h}{mm.group(2)}", xml, count=1, flags=re.S)
    return xml, {"media": media, "caminhos": len(feitos)}


def usos_do_trecho(leitor, sequencia: str, trechos: dict[str, dict]) -> dict[str, dict]:
    """Onde a `sequencia` (com os nests dela) usa cada arquivo de `trechos`, e se o In pode andar COM CERTEZA.

    `trechos` = `{FilePath declarado: {quadros, fps}}`: o arquivo do projeto é um TRECHO do original e o In nele fica
    `quadros` (na taxa `fps` do original) adiante. Devolve `{FilePath: {clipes, media, ticks, motivo}}`; `motivo`
    preenchido = um uso ao menos não se desloca com certeza, e aí o arquivo NÃO se troca (a cópia fica com o do
    projeto, que está certo) e o editor é avisado.

    ⛔ (revisão de 2026-12-24) Só o `FilePath` mudava: o In de um render da cor (0, 24…) passava a contar do começo do
    original, e o plano mostrava outro momento da cena, calado. O In e o Out do Premiere são ticks da MÍDIA (não se
    dividem pela velocidade), então andam os dois o mesmo tanto. O que fica de fora, e por quê: a rampa e as animações
    (os keyframes também são tempo da mídia, e não se reescrevem aqui); o reverso (conta do FIM do arquivo); o subclipe
    com limites; o proxy anexado (é o do trecho, não o do original); a velocidade cujo passo não divide o deslocamento
    (o Premiere encaixa o In na grade do clipe, conforme a versão — `prproj/leitura.py`, ENCAIXE DO IN)."""
    p = leitor.p
    fora = {c: {"clipes": {}, "media": {}, "motivo": "", "ticks": int(t["quadros"]) * round(TPS / float(t["fps"]))}
            for c, t in trechos.items()}
    como = {c.lower(): c for c in trechos}                   # a caixa não importa, como no `relinkar`
    vistas: set[int] = set()

    def animado(item) -> bool:
        fila, ja = [x for x in [p.ref(item, "Components")] if x is not None], set()
        while fila:
            o = fila.pop()
            if o.ini in ja:
                continue
            ja.add(o.ini)
            if (p.campo(o, "Keyframes") or "").strip("; \n\t"):
                return True
            for r in re.findall(r'\bObjectRef="(\d+)"', p.corpo(o)):       # os parâmetros e os subcomponentes (máscara)
                x = p.obj(r)
                if x is not None:
                    fila.append(x)
        return False

    def porque_nao(item, clipe, fonte, media, u: dict, taxa: float, tpf_tl: int) -> str:
        if p.campo(clipe, "InPoint") is None or p.campo(clipe, "OutPoint") is None:
            return "o clipe não traz a entrada e a saída"
        if p.campo(clipe, "PlayBackwards") == "true":
            return "plano em reverso"
        tr = p.ref(clipe, "TimeRemapping")
        if tr is not None and p.ref(tr, "Keyframes") is not None:       # mesmo a reta 0→0 … D→D: D é a duração antiga
            return "plano com rampa de velocidade"
        if animado(item):
            return "plano com animação (keyframes)"
        if re.search(r"<(?:Start|End)Boundary>", p.corpo(fonte)):
            return "subclipe com limites"
        if p.ref(fonte, "ProxyMedia") is not None:
            return "o arquivo tem um proxy anexado no Premiere"
        if item.tag != "VideoClipTrackItem":
            return ""
        vs = p.ref(media, "VideoStream")
        tpf_m = int(p.campo(vs, "FrameRate") or 0) if vs is not None else 0
        if not tpf_m or abs(TPS / tpf_m - taxa) > 0.01:
            return "o original tem outra taxa que o arquivo do projeto"
        try:
            vel = abs(float(p.campo(clipe, "PlaybackSpeed") or 1.0)) or 1.0
        except ValueError:
            return "velocidade ilegível"
        for passo in {tpf_tl, vel * tpf_tl}:
            n = u["ticks"] / passo if passo else 0.5
            if abs(n - round(n)) > 1e-4:
                return "a velocidade ou a taxa da sequência não deixa o ponto de entrada cair num quadro inteiro"
        return ""

    def andar(seq) -> None:
        if seq is None or seq.ini in vistas:
            return
        vistas.add(seq.ini)
        _q, tpf_tl = leitor.quadro(seq)
        for tipo in ("Video", "Audio"):
            for _t, itens in leitor.trilhas(seq, tipo):
                for it in itens:
                    sc = p.ref(it, "SubClip") if it.tag.endswith("ClipTrackItem") else None
                    clipe = p.ref(sc, "Clip") if sc is not None else None
                    fonte = p.ref(clipe, "Source") if clipe is not None else None
                    if fonte is None:
                        continue
                    if p.ref(fonte, "Sequence") is not None:
                        andar(p.ref(fonte, "Sequence"))
                        continue
                    media = p.ref(fonte, "Media")
                    caminho = como.get((p.campo(media, "FilePath") or "").lower()) if media is not None else None
                    u = fora.get(caminho)
                    if u is None:
                        continue
                    u["clipes"][clipe.ini] = clipe
                    u["media"][media.ini] = media
                    u.setdefault("fontes", {})[fonte.ini] = fonte
                    u["motivo"] = u["motivo"] or porque_nao(it, clipe, fonte, media, u,
                                                            float(trechos[caminho]["fps"]), tpf_tl)

    andar(leitor.sequencia(sequencia))
    return fora


def deslocar(projeto, usos: dict[str, dict], duracoes: dict[str, int]) -> str:
    """O XML do projeto com o In e o Out dos `usos` (de `usos_do_trecho`, só os sem `motivo`) andados, e a duração
    declarada do arquivo = a do original (`duracoes` = `{FilePath: ticks}`): sem ela o In novo cai fora do que o
    projeto diz que o arquivo tem. `Start`/`End` na timeline não mudam: nem o corte nem a duração andam."""
    trechos: list[tuple[int, int, str]] = []                 # (início, fim, texto novo) no XML

    def campo(o, tag: str, valor) -> None:
        m = re.search(rf"<{tag}>([^<]*)</{tag}>", projeto.corpo(o))
        if m:
            trechos.append((o.ini + m.start(1), o.ini + m.end(1), str(valor(int(m.group(1))))))

    feitos: set[int] = set()
    for caminho, u in usos.items():
        if u["motivo"]:
            continue
        for c in u["clipes"].values():
            if c.ini in feitos:
                continue
            feitos.add(c.ini)
            for tag in ("InPoint", "OutPoint"):
                campo(c, tag, lambda v, d=u["ticks"]: v + d)
        dur = duracoes.get(caminho)
        if not dur:
            continue
        alvos = [(f, "OriginalDuration") for f in (u.get("fontes") or {}).values()]
        for m in u["media"].values():
            alvos += [(x, "Duration") for x in (projeto.ref(m, "VideoStream"), projeto.ref(m, "AudioStream")) if x]
        for o, tag in alvos:
            if o.ini not in feitos:
                feitos.add(o.ini)
                campo(o, tag, lambda _v, d=dur: d)
    xml = projeto.texto
    for a, b, novo in sorted(trechos, reverse=True):
        xml = xml[:a] + novo + xml[b:]
    return xml


def gravar_copia(prproj: str, saida: str, troca: dict[str, str],
                 raster: dict[str, tuple[int, int]] | None = None, xml: str | None = None) -> dict:
    """O .prproj `prproj` → `saida` relinkado (nunca o mesmo arquivo: o original fica intacto). `xml`: o texto já
    mexido (`deslocar`), no lugar do lido do disco."""
    if ntpath.normcase(prproj) == ntpath.normcase(saida):
        raise ValueError("a cópia não pode sobrescrever o projeto do editor")
    xml, conta = relinkar(ler_xml(prproj) if xml is None else xml, troca, raster)
    gravar_xml(saida, xml)
    return conta
