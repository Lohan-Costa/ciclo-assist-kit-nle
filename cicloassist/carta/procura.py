"""A aba Análise visual e a busca por PALAVRA da Carta (C3 de `docs/plano/2026-12-07-carta-transcricao-e-analise-visual`).

Sem modelo e sem custo: a busca lê as duas camadas do diário de análise (`analise.py`) da Carta aberta.

- **Fala:** a frase da transcrição. Ela mora no SOM; o achado vai para o CLIPE DE CÂMERA pelo `sincronizado` (a mesma
  conta da aba Transcrição, `fala.py`), com o TC da câmera. Som sem câmera sincronizada: o achado fica no próprio som.
- **Visual:** a nota da decupagem (descrição, etiquetas, enquadramento, local, claquete) do clipe de câmera.

Regra da palavra: sem acento e sem caixa; cada termo casa pelo COMEÇO de uma palavra (`carro` acha "carros", não
"bicarbonato"); todos os termos na MESMA frase (fala) ou na MESMA nota (visual). ⛔ O que passa do teto é DITO.
"""

from __future__ import annotations

import re
import time
import unicodedata
from fractions import Fraction
from pathlib import Path

from . import analise
from . import itens as _itens
from . import referencias as _refs
from . import vitrine as _vitrine
from .fala import _gerador, _preferida, _rotulo, _sync_duvidoso, _taxa
from .projeto import Projeto, assinatura
from .vista import _rel, _taxa_do_projeto, tc_mais

TETO_CLIPES = 200
TETO_ACHADOS = 5
_INDICES: dict[str, tuple] = {}
CAMPOS_FECHADOS = ("enquadramento", "angulo", "camera", "local", "momento")


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode("ascii")
    return t.lower()


def _termos(busca: str) -> list[re.Pattern]:
    # ⭐ termo de até 3 letras casa a palavra INTEIRA: sem acento, "vó" viraria o começo de "voltar" e "vou" (medido:
    #   430 clipes); de 4 letras para cima, o começo ("carro" acha "carros")
    return [re.compile(r"(?<![a-z0-9])" + re.escape(t) + (r"(?![a-z0-9])" if len(t) <= 3 else ""))
            for t in normalizar(busca).split() if t]


def _casa(padroes: list[re.Pattern], texto_norm: str) -> bool:
    return bool(padroes) and all(p.search(texto_norm) for p in padroes)


# ── a aba Análise visual ────────────────────────────────────────────────────────────────────────────────────────

def visual_da_linha(proj: Projeto, linha_id: str) -> dict:
    """`{nome, estado, nota, gerador, camadas}` da linha (mídia de câmera, ou o sincronizado: a da imagem dele)."""
    refs = {d["id"]: d for _, d in _refs.todas(proj)}
    itens_ = {d["id"]: d for _, d in _itens.todos(proj)}
    nome = (refs.get(linha_id) or itens_.get(linha_id) or {}).get("nome")
    midia = linha_id
    if linha_id in itens_:
        it = itens_[linha_id]
        midia = (it.get("imagem") or {}).get("midia") or ""
        if not midia:
            return {"nome": nome, "estado": "tipo", "motivo": "a análise visual aparece na mídia de câmera e no sincronizado"}
    elif (refs.get(linha_id) or {}).get("tipo") == "audio":
        return {"nome": nome, "estado": "som", "motivo": "a análise visual é das imagens; esta linha é um som"}
    camadas = analise.da_midia(proj, midia, "decupagem")
    c = _preferida(camadas)
    if c is None:
        return {"nome": nome, "estado": "sem_analise", "motivo": "esta imagem ainda não foi analisada"}
    return {"nome": nome, "estado": "ok", "nota": c.get("dados") or {}, "gerador": _gerador(c), "camadas": len(camadas),
            "de_item": midia != linha_id}


def da_selecao(caminho: str, ids: list[str]) -> dict:
    from .navegador import _bin
    proj, _rel_ = _bin(caminho)
    if len(ids) != 1:
        return {"estado": "varias", "motivo": f"{len(ids)} selecionadas: a análise visual é de uma linha por vez"}
    return visual_da_linha(proj, ids[0])


# ── o índice da busca (refeito só quando o diário de análise ou as bins mudam) ───────────────────────────────────

def _texto_da_nota(n: dict) -> str:
    cl = n.get("claquete") or {}
    partes = [n.get("descricao"), " ".join(n.get("etiquetas") or []), *(n.get(k) for k in CAMPOS_FECHADOS),
              cl.get("texto") if cl.get("legivel") else "", cl.get("cena") if cl.get("legivel") else ""]
    return " · ".join(str(p) for p in partes if p)


def _indice(proj: Projeto) -> dict:
    sig = analise._assinatura(proj)

    def montar() -> dict:
        refs = {d["id"]: (c, d) for c, d in _refs.todas(proj)}
        itens_ = [d for _, d in _itens.todos(proj)]
        taxa = _taxa_do_projeto(proj) or Fraction(30000, 1001)
        por = analise.indice(proj)
        falas, notas = [], []
        for midia, camadas in por.items():
            t = _preferida([c for c in camadas if c["camada"] == "transcricao"])
            if t:
                for s in (t.get("dados") or {}).get("segmentos") or []:
                    if s.get("texto") and s.get("ini") is not None:
                        falas.append((midia, float(s["ini"]), float(s.get("fim") or s["ini"]), s["texto"].strip(),
                                      normalizar(s["texto"])))
            n = _preferida([c for c in camadas if c["camada"] == "decupagem"])
            if n:
                dados = n.get("dados") or {}
                notas.append((midia, dados, normalizar(_texto_da_nota(dados))))
        syncs: dict[str, list[dict]] = {}
        for it in itens_:
            if it.get("tipo") == "sincronizado" and (it.get("som") or {}).get("midia"):
                syncs.setdefault(it["som"]["midia"], []).append(it)
        return {"sig": sig, "refs": refs, "taxa": taxa, "falas": falas, "notas": notas, "syncs": syncs,
                "proprias_de_camera": {m for m, cs in por.items()
                                       if any(c["camada"] == "transcricao" for c in cs)
                                       and (refs.get(m, (None, {}))[1].get("tipo") != "audio")}}
    # ⭐ refeito quando as bins (a assinatura da Carta) OU o diário de análise mudam
    chave, sigs = str(proj.raiz), (assinatura(proj), sig)
    velho = _INDICES.get(chave)
    if velho and velho[0] == sigs:
        return velho[1]
    ix = montar()
    _INDICES[chave] = (sigs, ix)
    return ix


def _trecho(texto: str, padroes: list[re.Pattern], largura: int = 140) -> str:
    """Um pedaço de `texto` em volta do primeiro termo (a descrição tem ~800 caracteres)."""
    if len(texto) <= largura:
        return texto
    norm = normalizar(texto)
    m = padroes[0].search(norm) if padroes else None
    i = max(0, (m.start() if m else 0) - largura // 3)
    return ("…" if i else "") + texto[i:i + largura].strip() + ("…" if i + largura < len(texto) else "")


def procurar(proj: Projeto, busca: str, teto: int = TETO_CLIPES) -> dict:
    """`{busca, total, resultados: [{id, nome, tipo, mora, oculta, achados: [...], mais}], ms}`."""
    t0 = time.monotonic()
    padroes = _termos(busca)
    if not padroes:
        return {"busca": busca, "total": 0, "resultados": [], "ms": 0}
    ix = _indice(proj)
    refs, taxa = ix["refs"], ix["taxa"]
    por: dict[str, dict] = {}

    def resultado(midia: str) -> dict:
        if midia not in por:
            c, d = refs.get(midia, (None, {}))
            oculta = c is None or _vitrine.oculta(proj, c)
            por[midia] = {"id": midia, "nome": d.get("nome") or "", "tipo": d.get("tipo") or "",
                          "mora": None if oculta else _rel(proj, Path(c).parent), "oculta": oculta,
                          "achados": [], "visual": 0, "fala": 0}
        return por[midia]

    for midia, dados, norm in ix["notas"]:
        if _casa(padroes, norm):
            cl = dados.get("claquete") or {}
            campos = [("", ", ".join(dados.get("etiquetas") or [])), ("", str(dados.get("descricao") or "")),
                      ("claquete: ", str(cl.get("texto") or "") if cl.get("legivel") else ""),
                      ("", " · ".join(str(dados.get(k)) for k in CAMPOS_FECHADOS if dados.get(k)))]
            # o trecho do campo em que o termo aparece (todos juntos, ou ao menos o primeiro)
            rot, texto = next((c for c in campos if c[1] and _casa(padroes, normalizar(c[1]))),
                              next((c for c in campos if c[1] and padroes[0].search(normalizar(c[1]))), campos[1]))
            texto = rot + texto
            r = resultado(midia)
            r["visual"] += 1
            r["achados"].append({"camada": "visual", "trecho": _trecho(texto, padroes)})

    for midia, ini, fim, texto, norm in ix["falas"]:
        if not _casa(padroes, norm):
            continue
        levou = False
        for it in ix["syncs"].get(midia, []):
            img, som = it.get("imagem") or {}, it.get("som") or {}
            ini_img = int(img.get("inicio_q") or 0)
            taxa_it = float(_itens.taxa_do_item(it, taxa))       # a mesma conta da aba Transcrição (`fala._herdada`)
            desloc = (int(som.get("inicio_q") or 0) - ini_img) / taxa_it
            de = ini_img / taxa_it
            ate = de + int(it.get("duracao_q") or 0) / taxa_it
            t = ini - desloc
            if fim - desloc <= de or t >= ate:
                continue
            cam = (refs.get(img.get("midia"), (None, {}))[1].get("identidade")) or {}
            fps = _taxa(cam.get("fps")) or taxa
            r = resultado(img["midia"])
            r["fala"] += 1
            achado = {"camada": "fala", "trecho": texto, "t": round(max(t, de), 3),
                      "tc": _rotulo(tc_mais(cam.get("tc") or "", int(round(max(t, de) * float(fps))), fps)),
                      "som": refs.get(midia, (None, {}))[1].get("nome") or ""}
            if _sync_duvidoso(it):
                achado["aviso"] = "sync só por TC ou com pouca certeza"
            r["achados"].append(achado)
            levou = True
        if not levou:                       # som sem câmera sincronizada, ou a câmera da DIA09 com o som dela
            d = refs.get(midia, (None, {}))[1]
            ident = d.get("identidade") or {}
            fps = _taxa(ident.get("fps"))
            r = resultado(midia)
            r["fala"] += 1
            r["achados"].append({"camada": "fala", "trecho": texto, "t": round(ini, 3),
                                 "tc": _rotulo(tc_mais(ident.get("tc") or "", int(round(ini * float(fps))), fps))
                                 if fps else ""})

    lista = sorted(por.values(), key=lambda r: (-(r["visual"] > 0 and r["fala"] > 0), -r["visual"] * 3 - r["fala"],
                                                r["nome"]))
    for r in lista:
        r["achados"].sort(key=lambda a: (a["camada"] != "visual", a.get("t", 0)))
        if len(r["achados"]) > TETO_ACHADOS:
            r["mais"] = len(r["achados"]) - TETO_ACHADOS
            r["achados"] = r["achados"][:TETO_ACHADOS]
    return {"busca": busca, "total": len(lista), "resultados": lista[:teto],
            "cortados": max(0, len(lista) - teto), "ms": round((time.monotonic() - t0) * 1000)}


def procurar_na_carta(caminho: str, busca: str) -> dict:
    """A rota: `caminho` é qualquer pasta ou bin DENTRO da Carta (a busca é na Carta inteira)."""
    from .navegador import caminho_aceito, carta_de
    from .projeto import abrir
    p = caminho_aceito(caminho)
    raiz = carta_de(p.parent if p.is_file() else p)
    if raiz is None:
        from .projeto import CartaErro
        raise CartaErro("abra uma Carta para procurar nela")
    return procurar(abrir(raiz), busca)
