"""A aba Transcrição da Carta (C2 de `docs/plano/2026-12-07-carta-transcricao-e-analise-visual`).

⭐ A fala mora no SOM (a camada `transcricao` do WAV, `analise.py`); o clipe de câmera a HERDA pelo item
`sincronizado`: no item, o quadro `u` mostra a câmera em `imagem.inicio_q + u` e toca o som em `som.inicio_q + u`
(quadros do item). Então um instante do som `t_s` está na câmera em

    t_c = t_s − (som.inicio_q − imagem.inicio_q) / taxa_do_item        (`itens.taxa_do_item`)

e o TC da frase é o TC da câmera mais `t_c`. Corrigir o sync muda o item, e a fala acompanha: nada se recopia.

O que a aba mostra, pela linha selecionada:
- uma MÍDIA de som → a transcrição dela, no tempo do arquivo;
- uma MÍDIA de câmera → a transcrição própria (diária sem som direto: o som da câmera transcrito como mídia dela) ou a
  herdada de cada `sincronizado` que a usa, no TC da câmera, só o trecho em que câmera e som se sobrepõem;
- um item `sincronizado` → a do som dele, no TC da câmera, só o trecho do item.
Câmera sem nada disso: "sem som direto". Sync que não foi confirmado pela forma de onda: o aviso de que o TC pode errar.
"""

from __future__ import annotations

from fractions import Fraction

from . import analise
from . import itens as _itens
from . import referencias as _refs
from .navegador import _bin
from .projeto import Projeto
from .vista import _taxa_do_projeto, tc_mais

TETO_FRASES = 5000           # uma entrevista de 1 h tem ~1.200; o que passar disso é DITO


def _taxa(s) -> Fraction | None:
    try:
        f = Fraction(str(s))
        return f if f > 0 else None
    except (ValueError, ZeroDivisionError):
        return None


def _preferida(camadas: list[dict]) -> dict | None:
    """A mais nova (o editor ainda não escolhe; quando houver mais de uma, a aba diz quantas)."""
    return camadas[-1] if camadas else None


def _gerador(c: dict) -> str:
    g = c.get("gerador") or {}
    p = c.get("procedencia") or {}
    partes = [" ".join(str(x) for x in (g.get("motor"), g.get("modelo")) if x), p.get("confianca"), p.get("medida")]
    return " · ".join(x for x in partes if x)


def _rotulo(tc: str) -> str:
    """`14;51;13;24` (a grafia do Avid para drop-frame) → `14:51:13;24`, a da Identidade e dos NLEs na tela."""
    if tc.count(";") == 3:
        return tc.replace(";", ":", 2)
    return tc


def _relogio(s: float) -> str:
    s = max(0.0, float(s))
    return f"{int(s // 3600):02d}:{int(s // 60) % 60:02d}:{s % 60:05.2f}"


def _frases(camada: dict, deslocamento_s: float = 0.0, de_s: float | None = None, ate_s: float | None = None,
            tc: str = "", fps: Fraction | None = None) -> tuple[list[dict], int]:
    """As frases no tempo de quem mostra (`t − deslocamento`) que TOCAM [de, ate); e quantas ficaram fora.
    A frase que começou antes de a câmera rodar e termina com ela gravando entra no início, marcada `antes` (a Carta
    por script fazia o mesmo: 186 dos 471 sincronizados do PRODUCAO-P têm uma assim)."""
    out, fora = [], 0
    for s in (camada.get("dados") or {}).get("segmentos") or []:
        if s.get("ini") is None:
            continue
        t = float(s["ini"]) - deslocamento_s
        t_fim = float(s.get("fim") or s["ini"]) - deslocamento_s
        if (de_s is not None and t_fim <= de_s) or (ate_s is not None and t >= ate_s):
            fora += 1
            continue
        antes = de_s is not None and t < de_s
        if antes:
            t = de_s
        f = {"t": round(t, 3), "fim": round(t_fim, 3), "texto": (s.get("texto") or "").strip(),
             "relogio": _relogio(t)}
        if antes:
            f["antes"] = True
        if s.get("conf") is not None:
            f["conf"] = s["conf"]
        if tc and fps:
            f["tc"] = _rotulo(tc_mais(tc, int(round(t * float(fps))), fps))
        out.append(f)
    return out, fora


def _sync_duvidoso(item: dict) -> str:
    p = item.get("procedencia") or {}
    if p.get("confianca") == "confirmado" and "onda" in str(p.get("fonte") or ""):
        return ""
    return ("sincronizado só pelo timecode: a fala pode estar alguns segundos fora (n'PRODUCAO-A o TC errou 7–8 s)"
            if "onda" not in str(p.get("fonte") or "") else
            f"sincronização com pouca certeza ({p.get('medida') or 'sem medida'}): conferir no NLE")


def _herdada(proj: Projeto, item: dict, refs: dict, taxa: Fraction) -> dict:
    """O bloco da fala de UM `sincronizado`, no tempo e no TC da câmera."""
    img, som = item.get("imagem") or {}, item.get("som") or {}
    cam = (refs.get(img.get("midia")) or {}).get("identidade") or {}
    snd = refs.get(som.get("midia")) or {}
    camadas = analise.da_midia(proj, som.get("midia"), "transcricao") if som.get("midia") else []
    bloco = {"de": "som sincronizado", "som": snd.get("nome") or "", "item": item.get("nome") or "",
             "sync": item.get("procedencia") or {}, "avisos": []}
    c = _preferida(camadas)
    if c is None:
        bloco.update(frases=[], estado="sem_transcricao")
        return bloco
    fps_cam = _taxa(cam.get("fps")) or taxa
    taxa = _itens.taxa_do_item(item, taxa)
    ini_img = int(img.get("inicio_q") or 0)
    desloc = (int(som.get("inicio_q") or 0) - ini_img) / float(taxa)
    de = ini_img / float(taxa)
    ate = de + int(item.get("duracao_q") or 0) / float(taxa)
    frases, fora = _frases(c, desloc, de, ate, cam.get("tc") or "", fps_cam)
    bloco.update(frases=frases, fora=fora, estado="ok", gerador=_gerador(c), camadas=len(camadas))
    aviso = _sync_duvidoso(item)
    if aviso:
        bloco["avisos"].append(aviso)
    return bloco


def _propria(c: dict, ident: dict, camadas: int, de: str) -> dict:
    fps = _taxa(ident.get("fps"))
    frases, _ = _frases(c, tc=ident.get("tc") or "", fps=fps)
    ouvido = (c.get("dados") or {}).get("ouvido")
    return {"de": de, "frases": frases, "estado": "ok", "gerador": _gerador(c), "camadas": camadas,
            "ouvido": ouvido if isinstance(ouvido, str) else "", "avisos": []}


def da_linha(proj: Projeto, linha_id: str) -> dict:
    """`{nome, tipo, blocos: [...], estado}` da linha `linha_id` (mídia ou item)."""
    refs = {d["id"]: d for _, d in _refs.todas(proj)}
    itens_ = {d["id"]: d for _, d in _itens.todos(proj)}
    taxa = _taxa_do_projeto(proj) or Fraction(30000, 1001)
    if linha_id in itens_:
        it = itens_[linha_id]
        if it.get("tipo") != "sincronizado":
            return {"nome": it.get("nome"), "tipo": it.get("tipo"), "blocos": [], "estado": "tipo",
                    "motivo": "a transcrição aparece no som, na câmera e no sincronizado; neste tipo de item, ainda não"}
        return {"nome": it.get("nome"), "tipo": "sincronizado", "blocos": [_herdada(proj, it, refs, taxa)], "estado": "ok"}
    d = refs.get(linha_id)
    if d is None:
        return {"blocos": [], "estado": "nada", "motivo": "a linha não está nesta Carta"}
    ident = d.get("identidade") or {}
    proprias = analise.da_midia(proj, linha_id, "transcricao")
    blocos = []
    if d.get("tipo") == "audio":
        if proprias:
            blocos.append(_propria(_preferida(proprias), ident, len(proprias), "este som"))
    else:
        if proprias:
            blocos.append(_propria(_preferida(proprias), ident, len(proprias), "o som da própria câmera"))
        for it in itens_.values():
            if it.get("tipo") == "sincronizado" and (it.get("imagem") or {}).get("midia") == linha_id:
                blocos.append(_herdada(proj, it, refs, taxa))
    estado = "ok" if any(b.get("frases") for b in blocos) else (
        "sem_fala" if blocos and all(b["estado"] == "ok" for b in blocos) else
        "sem_transcricao" if blocos or d.get("tipo") == "audio" else "sem_som")
    corte = 0
    for b in blocos:
        if len(b.get("frases") or []) > TETO_FRASES:
            corte += len(b["frases"]) - TETO_FRASES
            b["frases"] = b["frases"][:TETO_FRASES]
    out = {"nome": d.get("nome"), "tipo": d.get("tipo"), "blocos": blocos, "estado": estado}
    if corte:
        out["cortadas"] = corte
    return out


def da_selecao(caminho: str, ids: list[str]) -> dict:
    """A rota `/carta/nav/transcricao`: uma linha por vez (como o Histórico)."""
    proj, _rel = _bin(caminho)
    if len(ids) != 1:
        return {"estado": "varias", "blocos": [], "motivo": f"{len(ids)} selecionadas: a transcrição é de uma linha por vez"}
    return da_linha(proj, ids[0])
