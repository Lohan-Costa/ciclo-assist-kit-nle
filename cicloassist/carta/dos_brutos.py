"""O agente que monta a Carta a partir dos BRUTOS (C0 de `docs/plano/2026-12-07-carta-transcricao-e-analise-visual`).

Quem põe mídia na Carta a partir dos arquivos brutos é um AGENTE (decisão do autor, 2026-12-07): o usuário não importa
à mão. O agente:

1. PROPÕE a árvore simplificada pelo caminho (`arvore_dos_brutos.propor`) — nada é criado sem `confirmado`;
2. cria a Carta (a pasta raiz, as pastas de dia/câmera e as bins) e põe cada arquivo pelo MESMO caminho do "mandar"
   (`anexar.mandar_arquivos`: a identidade pela sonda, a régua contra o que já existe, empate e homônimo para o editor);
3. prende a forma `trabalho` (o proxy, a cópia do som) à mídia do original — só se a régua (nome, taxa, TC, quadros;
   no som, a duração) concordar; senão fica dito em `sem_par`, nunca vinculado no chute;
4. cria os itens `sincronizado` numa bin única de sync (autor, 2026-12-07: "uma bin única de timelines de sync"),
   com a procedência do Sincronizar.

Som (autor, 2026-12-07): o take de várias trilhas (a pasta `.TAKE` do gravador) entra com a MISTURA visível e as
trilhas isoladas OCULTAS na mesma bin; o take de um arquivo só entra visível.

⛔ A Carta nunca copia nem move mídia: registra os caminhos. ⛔ Os brutos são só leitura (ler não escreve ao lado deles:
a sonda e a impressão ficam no cache do app).

O `casamento` é o que o agente já sabe de antes (no PRODUCAO-P, a Carta por script e a cópia do som conferida por MD5):

    {"taxa": "30000/1001",
     "trabalho": [{"original": "<bruto>", "trabalho": "<proxy ou cópia>", "prova": "md5 igual"}],
     "sincronias": [{"imagem": "<bruto da câmera>", "som": "<bruto do som>", "offset_q": 245,
                     "quadros": 65, "nome": "A001C001_…", "procedencia": {…}, "aviso": ""}]}

`offset_q` é a convenção do Sincronizar (`som.start − imagem.start`, na grade do projeto: onde o quadro 0 da câmera cai
no som). O item guarda cada lado com o SEU início (`itens.py`): offset ≥ 0 → imagem 0, som offset; offset < 0 (a câmera
começou antes do som) → imagem −offset, som 0, e a cabeça da câmera antes do som fica fora do item (dito em `avisos`).
"""

from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from pathlib import Path

from ..midia import identidade as _id
from . import anexar, arvore_dos_brutos, bins, diario, itens, projeto, referencias

SYNC = "SYNC"
#: a mistura do take de várias trilhas (MixPre/Sound Devices: `_TrL_R`; outros gravadores: `_Mix`, `_LR`)
_MISTURA = re.compile(r"_(trl_r|tr_?lr|mix|lr)$", re.I)


@dataclass
class Montagem:
    """O que aconteceu, dito ao editor."""
    carta: str = ""
    bins_criadas: list[str] = field(default_factory=list)
    imagem: dict = field(default_factory=dict)          # o `Conta` do mandar, por bin
    som: dict = field(default_factory=dict)
    trabalho: list[str] = field(default_factory=list)   # vínculos da forma trabalho
    sem_par: dict[str, str] = field(default_factory=dict)
    sincronizados: list[str] = field(default_factory=list)
    sync_ja_estavam: list[str] = field(default_factory=list)
    sync_recusados: dict[str, str] = field(default_factory=dict)
    avisos: dict[str, str] = field(default_factory=dict)
    empates: dict[str, list] = field(default_factory=dict)
    tempo_s: dict[str, float] = field(default_factory=dict)


def _partes_da_bin(chave: str) -> tuple[str, str]:
    """`DIA01/CAM_A/A001` → (`DIA01/CAM_A`, `A001`); `DIA07/SOM` → (`DIA07`, `SOM`)."""
    pasta, _, nome = chave.rpartition("/")
    return pasta, nome


def _garantir_bin(proj: projeto.Projeto, chave: str, m: Montagem) -> str:
    if not chave:
        # os arquivos soltos na raiz dos brutos (chave "") moram na bin do projeto, que é onde o `anexar` os põe; aqui
        # nascia uma bin vazia chamada "bin" a cada rodada — "bin (2)", "bin (3)"… (2026-12-24)
        if not (proj.raiz / f"{bins._nome_limpo(proj.nome)}{bins.SUFIXO}").is_file():
            m.bins_criadas.append(bins.nome_da_bin(bins.padrao(proj)))
        return chave
    pasta, nome = _partes_da_bin(chave)
    alvo = proj.raiz / pasta / f"{nome}{bins.SUFIXO}" if pasta else proj.raiz / f"{nome}{bins.SUFIXO}"
    if not alvo.is_file():
        (proj.raiz / pasta).mkdir(parents=True, exist_ok=True)   # só depois do "pode criar" (quem chama confere)
        bins.nova(proj, pasta or ".", nome)
        m.bins_criadas.append(chave)
    return chave


def takes_de_som(arquivos: list[str]) -> list[tuple[str, list[str]]]:
    """[(o arquivo visível, [as trilhas isoladas, ocultas])]. A pasta `.TAKE` é um take; sem mistura reconhecível, o
    primeiro arquivo fica visível e o take vai para os avisos de quem chama (nada some)."""
    por_take: dict[str, list[str]] = {}
    soltos: list[str] = []
    for a in arquivos:
        p = Path(a)
        if p.parent.name.lower().endswith(".take"):
            por_take.setdefault(str(p.parent), []).append(a)
        else:
            soltos.append(a)
    out = [(a, []) for a in soltos]
    for _pasta, arqs in sorted(por_take.items()):
        arqs = sorted(arqs)
        mix = [a for a in arqs if _MISTURA.search(Path(a).stem)]
        visivel = mix[0] if len(mix) == 1 else arqs[0]
        out.append((visivel, [a for a in arqs if a != visivel]))
    return out


def _quadros_do_projeto(quadros: int, taxa_clipe: str | None, taxa_proj: Fraction) -> int:
    """Os quadros do clipe na grade do PROJETO (um 59,94p num projeto 29,97 tem metade)."""
    if not taxa_clipe:
        return quadros
    try:
        t = Fraction(str(taxa_clipe))
    except (ValueError, ZeroDivisionError):
        return quadros
    return int(round(Fraction(quadros) / t * taxa_proj)) if t else quadros


_EXT_SOM = {".wav", ".bwf", ".aif", ".aiff", ".mp3", ".flac"}


def _componentes(caminho: str) -> tuple[str, ...]:
    """O caminho em componentes comparáveis: o acento junto (NFC) e sem o espaço do fim de cada um.
    ⛔ (2026-12-24) o disco do Mac devolve o acento separado (NFD), e o `Making of ` do DIT tem um espaço no fim que
    ninguém digita: comparada ao pé da letra, a pasta não era achada e o making of entrava calado. Componente INTEIRO:
    `Making of` não tira `Making of 2`. No Windows o espaço do fim criado no Mac chega como U+F028."""
    partes = (anexar._nfc(x).rstrip(" \uf028") for x in str(caminho).replace("\\", "/").split("/"))
    return tuple(x for x in partes if x and x != ".")


def _tirar_o_que_fica_fora(prop: dict, brutos: str | Path, fora: list[str]) -> dict[str, int]:
    """Tira da proposta os arquivos sob as pastas `fora` (relativas aos brutos), e a bin que ficar vazia.
    ⭐ PRODUCAO-P (2026-12-23): o making of (`<dia>/Camera_Media/Making of `) não é câmera nem material de trabalho
    (decisão do autor) e caía na bin do DIA, na raiz, misturado. Devolve quantos arquivos saíram por pasta."""
    base = _componentes(str(brutos))
    prefixos = {f: base + _componentes(f) for f in fora if _componentes(f)}
    tirados = {f: 0 for f in prefixos}
    for chave in list(prop["bins"]):
        b = prop["bins"][chave]
        ficam = []
        for a in b.get("arquivos") or []:
            n = _componentes(a)
            dono = next((f for f, p in prefixos.items() if n[:len(p)] == p and len(n) > len(p)), None)
            if dono is None:
                ficam.append(a)
            else:
                tirados[dono] += 1
                tipo = "som" if Path(n[-1]).suffix.lower() in _EXT_SOM else "imagem"
                b[tipo] = max(0, int(b.get(tipo) or 0) - 1)
        if len(ficam) != len(b.get("arquivos") or []):
            if ficam:
                b["arquivos"] = ficam
            else:
                del prop["bins"][chave]
    return tirados


def montar(carta: str | Path, brutos: str | Path, casamento: dict, nome: str, confirmado: bool = False,
           dias: list[str] | None = None, fora: list[str] | None = None) -> dict:
    """Sem `confirmado`: só a proposta (nada criado). Com: monta e devolve a `Montagem` + a proposta usada.
    `dias`: só as bins destes dias (montar por partes; rodar de novo não duplica nada).
    `fora`: pastas (relativas aos brutos) que NÃO entram — o making of, por exemplo."""
    prop = arvore_dos_brutos.propor(brutos, com_arquivos=True)
    todos = [a for b in prop["bins"].values() for a in b.get("arquivos") or []]
    if dias:
        prop["bins"] = {k: v for k, v in prop["bins"].items() if k.split("/")[0] in dias}
    if fora:
        prop["fora_pedido"] = _tirar_o_que_fica_fora(prop, brutos, fora)
        pedidas = {_componentes(f) for f in fora}
        prop["atencao"] = [a for a in prop.get("atencao", []) if _componentes(a.get("pasta", "")) not in pedidas]
        # ⛔ pedir para deixar de fora e não tirar NADA é um caminho errado, e montar assim põe na Carta o que o editor
        #    mandou deixar fora (2026-12-24). A pasta de um dia que não está nesta rodada (`dias`) não conta.
        base = _componentes(str(brutos))
        achadas = {f for f in prop["fora_pedido"]
                   if any(_componentes(a)[:len(base + _componentes(f))] == base + _componentes(f) for a in todos)}
        sumidas = [f for f in prop["fora_pedido"] if f not in achadas]
        if confirmado and sumidas:
            raise projeto.CartaErro("nada foi criado: não achei arquivo nenhum nesta(s) pasta(s) que deviam ficar de "
                                    "fora: " + ", ".join(repr(f) for f in sumidas) + f" (relativas a {brutos}). "
                                    "Confira o nome na proposta")
    if not confirmado:
        return {"proposta": {k: v for k, v in prop.items()},
                "texto": arvore_dos_brutos.texto(prop), "criado": False}
    t0 = time.monotonic()
    carta = Path(carta)
    m = Montagem(carta=str(carta))
    taxa = casamento.get("taxa") or "30000/1001"
    carta.mkdir(exist_ok=True)                           # a raiz da Carta: só a pasta final (a mãe tem de existir)
    proj = (projeto.abrir(carta) if (carta / projeto.PASTA_INTERNA / "projeto.json").exists()
            else projeto.novo(carta, nome, taxa))
    entrou = {"nle": "agente", "por": "agente:carta-dos-brutos"}

    # 1. as mídias, bin por bin
    for chave, b in prop["bins"].items():
        _garantir_bin(proj, chave, m)
        arqs = b.get("arquivos") or []
        if b["imagem"]:
            c = anexar.mandar_arquivos(proj, chave, arqs, "original", "agente")
            m.imagem[chave] = _conta(c)
        else:
            cs = anexar.Conta()
            for visivel, ocultas in takes_de_som(arqs):
                c1 = anexar.mandar_arquivos(proj, chave, [visivel], "original", "agente")
                c2 = anexar.mandar_arquivos(proj, chave, ocultas, "original", "agente", visivel=False) if ocultas \
                    else anexar.Conta()
                for c in (c1, c2):
                    for k, v in asdict(c).items():
                        getattr(cs, k).update(v) if isinstance(v, dict) else getattr(cs, k).extend(v)
                if ocultas and not _MISTURA.search(Path(visivel).stem):
                    m.avisos[Path(visivel).parent.name] = "sem a mistura reconhecível: o primeiro arquivo ficou visível"
            m.som[chave] = _conta(cs)
        for k, v in (m.imagem.get(chave) or m.som.get(chave) or {}).get("empates", {}).items():
            m.empates[f"{chave}/{k}"] = v
    m.tempo_s["midias"] = round(time.monotonic() - t0, 1)

    # 2. a forma trabalho, presa pelo original — só com a régua
    t1 = time.monotonic()
    por_arquivo = _midia_por_arquivo(proj)
    refs = {d["id"]: d for _, d in referencias.todas(proj)}
    conta_t = anexar.Conta()
    def desta_rodada(caminho: str) -> bool:
        return not dias or any(f"/{d}/" in str(caminho).replace("\\", "/") for d in dias)

    for par in casamento.get("trabalho", []):
        orig, trab = par["original"], par["trabalho"]
        if not desta_rodada(orig):
            continue
        mid = por_arquivo.get(_n(orig))
        if not mid:
            m.sem_par[Path(trab).name] = "o original dele não entrou na Carta"
            continue
        try:
            s = _id.sondar(trab)
        except _id.IdentidadeErro as e:
            m.sem_par[Path(trab).name] = str(e)
            continue
        ident = {**referencias.identidade_da_sonda(s), "nome_da_fonte": Path(trab).stem}   # o proxy leva o nome do clipe
        ri = anexar._ident(refs[mid])
        prova = par.get("prova") or "par conhecido; régua conferida (nome, taxa, TC, quadros)"
        if not _id.e_candidato(ri, ident) and _id.e_candidato(ri, {**ident, "tc": ri.get("tc")}) \
                and _df_pelo_xml(orig, ri.get("tc")) and _so_o_separador(ri.get("tc"), ident.get("tc")):
            prova = (f"par conhecido; régua conferida — o TC difere só no separador ({ri.get('tc')} × {ident.get('tc')}): "
                     f"o XML da câmera marca drop-frame no LtcChange, o MP4 não")
            m.avisos[Path(orig).name] = f"o MP4 diz {ri.get('tc')} (sem drop-frame); a câmera gravou DF ({ident.get('tc')})"
        elif not _id.e_candidato(ri, ident):
            m.sem_par[Path(trab).name] = (f"a régua não confere com {refs[mid]['nome']} (taxa {ident.get('fps')} × "
                                          f"{ri.get('fps')}, quadros {ident.get('quadros')} × {ri.get('quadros')}, "
                                          f"TC {ident.get('tc')} × {ri.get('tc')})")
            continue
        anexar._vincular(proj, mid, "trabalho", Path(trab), prova, conta_t)
    m.trabalho = conta_t.vinculos
    m.tempo_s["trabalho"] = round(time.monotonic() - t1, 1)

    # 3. os sincronizados, numa bin só
    t2 = time.monotonic()
    if casamento.get("sincronias"):
        _garantir_bin(proj, SYNC, m)
        tp = Fraction(taxa)
        por_arquivo = _midia_por_arquivo(proj)
        pedidos = []
        for s in casamento["sincronias"]:
            if not desta_rodada(s["imagem"]):
                continue
            nome_i = s.get("nome") or Path(s["imagem"]).stem
            img, som = por_arquivo.get(_n(s["imagem"])), por_arquivo.get(_n(s["som"]))
            if not img or not som:
                m.sync_recusados[nome_i] = "a " + ("câmera" if not img else "mídia de som") + " não está na Carta"
                continue
            off = int(s["offset_q"])
            dur = _quadros_do_projeto(int(s["quadros"]), s.get("taxa_clipe"), tp)
            ini_img, ini_som = (0, off) if off >= 0 else (-off, 0)
            if off < 0:
                m.avisos[nome_i] = f"a câmera começou {-off} quadros antes do som: a cabeça fica fora do sincronizado"
            if dur - ini_img <= 0:
                seg = round((ini_img - dur) / float(tp), 1)
                m.sync_recusados[nome_i] = (f"sem trecho em comum: o som começa {seg} s depois do fim da câmera "
                                            f"(o Sincronizar casou com {(s.get('procedencia') or {}).get('fonte')}, "
                                            f"{(s.get('procedencia') or {}).get('confianca')}) — o editor confere")
                m.avisos.pop(nome_i, None)
                continue
            proc = dict(s.get("procedencia") or {})
            item = {"tipo": "sincronizado", "duracao_q": dur - ini_img, "quadro_taxa": taxa,
                    "imagem": {"midia": img, "inicio_q": ini_img}, "som": {"midia": som, "inicio_q": ini_som},
                    "procedencia": {**proc, **({"aviso": s["aviso"]} if s.get("aviso") else {})}}
            pedidos.append((nome_i, item, entrou))
        feitos, recusados = itens.criar_varios(proj, SYNC, pedidos)    # uma gravação da bin, não 2 × 495
        m.sincronizados = [n for n, _d, novo in feitos if novo]
        m.sync_ja_estavam = [n for n, _d, novo in feitos if not novo]
        m.sync_recusados.update(recusados)
    m.tempo_s["sincronizados"] = round(time.monotonic() - t2, 1)
    m.tempo_s["total"] = round(time.monotonic() - t0, 1)
    return {"montagem": asdict(m), "proposta": {k: v for k, v in prop.items() if k != "bins"},
            "texto": arvore_dos_brutos.texto(prop), "criado": True}


def _so_o_separador(a: str | None, b: str | None) -> bool:
    return bool(a and b) and re.sub(r"[:;.]", ":", a) == re.sub(r"[:;.]", ":", b) and a != b


_LTC = re.compile(r'<LtcChange[^>]*value="([0-9A-Fa-f]{8})"')
_LTC_DA_PASTA: dict[str, dict[str, bool]] = {}


def _ltc(texto: str) -> tuple[str, bool] | None:
    """O primeiro `LtcChange` do sidecar Sony: (`hh:mm:ss:ff`, drop-frame?). BCD quadro·seg·min·hora; o bit 0x40 do byte
    do quadro é a marca DF (medido no C7568 da FX3: `63163717` = 17:37:16;23)."""
    m = _LTC.search(texto)
    if not m:
        return None
    v = m.group(1)
    q, s, mi, h = (int(v[i:i + 2], 16) for i in (0, 2, 4, 6))
    df = bool(q & 0x40)
    bcd = lambda b, dezenas: (b >> 4 & dezenas) * 10 + (b & 0xF)   # o resto dos bits são marcas (DF, cor, fase)
    return f"{bcd(h, 0x3):02d}:{bcd(mi, 0x7):02d}:{bcd(s, 0x7):02d}:{bcd(q, 0x3):02d}", df


def _df_pelo_xml(original: str, tc: str | None = None) -> bool:
    """O sidecar Sony diz drop-frame? Primeiro o de mesmo nome (`<clipe>M01.XML`, `<clipe>.XML`); sem ele, e com o `tc`
    do clipe, o XML da MESMA pasta cujo LTC é esse TC.
    ⭐ PRODUCAO-P (2026-12-23, FX3 dos cartões B042/B043): o renomeador do DIT numerou MP4 e XML em sequência — o
    `B042C00120261213_0001.MP4` tem o XML `B042C00120261214_0002.XML` — e os 94 proxies ficaram sem vínculo."""
    p = Path(original)
    for xml in (p.with_name(p.stem + "M01.XML"), p.with_name(p.stem + "M01.xml"),
                p.with_name(p.stem + ".XML"), p.with_name(p.stem + ".xml")):
        try:
            lido = _ltc(xml.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        return bool(lido) and lido[1]
    if not tc:
        return False
    pasta = str(p.parent)
    if pasta not in _LTC_DA_PASTA:
        tab: dict[str, bool] = {}
        for xml in p.parent.glob("*.[xX][mM][lL]"):
            if xml.name.startswith("._"):
                continue
            try:
                lido = _ltc(xml.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            if lido:
                tab[lido[0]] = tab.get(lido[0], False) or lido[1]
        _LTC_DA_PASTA[pasta] = tab
    return _LTC_DA_PASTA[pasta].get(re.sub(r"[;.]", ":", tc), False)


def _n(caminho: str) -> str:
    return anexar._nfc(str(Path(caminho)))


def _midia_por_arquivo(proj: projeto.Projeto) -> dict[str, str]:
    """{o arquivo NESTA máquina: o id da mídia} pelas formas do diário."""
    out = {}
    for mid, fs in diario.formas(proj).items():
        for f in fs:
            if f.get("maquina") == diario.maquina() and f.get("arquivo"):
                out[_n(f["arquivo"])] = mid
    return out


def _conta(c: anexar.Conta) -> dict:
    d = asdict(c)
    return {"novas": len(d["novas"]), "ja_estavam": len(d["ja_estavam"]), "vinculos": len(d["vinculos"]),
            **{k: d[k] for k in ("empates", "sem_par", "ilegiveis", "homonimos", "fora_da_forma") if d[k]}}
