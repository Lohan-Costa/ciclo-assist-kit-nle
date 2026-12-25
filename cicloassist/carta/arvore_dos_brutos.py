"""A árvore da Carta proposta a partir do CAMINHO dos brutos (C0 de `docs/plano/2026-12-07-carta-transcricao-e-analise-visual`).

O agente que monta a Carta dos brutos lê os caminhos e fica só com o que diz algo ao editor — o DIA, a CÂMERA, o CARTÃO
e o SOM — e descarta a estrutura do cartão de câmera (`XDROOT/Clip`, `M4ROOT/CLIP`, `Untitled`…) e as pastas de
categoria do DIT (`01_CAMERA`, `Camera_Media`…). Decisão do autor (2026-12-07): o agente PROPÕE, o editor confirma;
nada é criado aqui.

    01_BRUTO/DIA01_20261005/01_CAMERA/A001/XDROOT/Clip/A001C001.MXF          → DIA01_20261005/CAM_A/A001
    01_BRUTO/DIA10_20261120/Camera_Media/Cam_A/A013/Untitled/XDROOT/Clip/x.MXF → DIA10_20261120/CAM_A/A013
    01_BRUTO/DIA07_20261104/02_SOM/SOM_041126_DIA07/EP01-T001.TAKE/x.WAV       → DIA07_20261104/SOM

⛔ Nada some calado: o que não é imagem de câmera nem som (making-of, fotos, relatórios) volta em `fora`, com a
contagem, para o editor decidir; pasta de descarte do técnico de som (`FALSE TAKE`, `TRASH`) com arquivo dentro volta
em `atencao`. A câmera tirada da LETRA do cartão (`A001` → `CAM_A`) é `inferido` e o diz.
"""

from __future__ import annotations

import os
import re
from collections import defaultdict
from pathlib import Path

VIDEO = {".mxf", ".mp4", ".mov", ".braw", ".r3d", ".ari", ".mts", ".m4v", ".crm", ".avi"}
SOM = {".wav", ".bwf", ".aif", ".aiff"}
#: a estrutura do cartão: some do caminho (e o que vem DEPOIS dela também)
_CARTAO_ESTRUTURA = re.compile(
    r"^(xdroot|m\droot|private|avchd|bdmv|stream|dcim|contents|clip|sub|thmbnl|general|sony|avf_info|database|"
    r"untitled|\d{3}[a-z_]*)$", re.I)
#: pastas de categoria do DIT: dizem o TIPO, não um lugar
_CATEGORIA_IMAGEM = re.compile(r"^(\d{1,2}_?)?(camera|cameras|camera_media|video|imagem)$", re.I)
_CATEGORIA_SOM = re.compile(r"^(\d{1,2}_?)?(som|sound|sound_media|audio)$", re.I)
#: o dia: `DIA01_20261005`, `Day 3`, `D07`… ou a DATA sozinha (`2026_12_01`, `2026-12-01`: o DIT do PRODUCAO-P, dez/2026)
_DIA = re.compile(r"^((dia|day|d)[ _-]?\d+.*|\d{4}[_-]\d\d[_-]\d\d)$", re.I)
_CAMERA = re.compile(r"^cam(era)?[ _-]?([a-z])$", re.I)
_CARTAO = re.compile(r"^([A-Z])\d{3}$")
_DESCARTE = re.compile(r"^(false[ _-]?takes?|trash|lixo|descarte)$", re.I)
#: pastas que nunca são material (o sistema e as configurações do gravador)
_IGNORAR = re.compile(r"^(\..*|.*_settings|__macosx)$", re.I)


def _destino(partes: list[str], ext: str) -> tuple[list[str] | None, str, dict]:
    """(a pasta proposta, o tipo, a procedência) de UM arquivo, pelos componentes do caminho relativo (sem o nome)."""
    dia = next((p for p in partes if _DIA.match(p)), None)
    tipo = "som" if ext in SOM else "imagem" if ext in VIDEO else "outro"
    camera = cartao = None
    por = []
    for p in partes:
        if _CARTAO_ESTRUTURA.match(p) and not _CARTAO.match(p):
            break                                    # dali para dentro é estrutura do cartão
        m = _CAMERA.match(p)
        if m:
            camera = f"CAM_{m.group(2).upper()}"
            por.append(f"câmera pela pasta {p!r}")
        if _CARTAO.match(p):
            cartao = p
    if tipo == "outro":
        return None, tipo, {}
    if tipo == "som":
        if not any(_CATEGORIA_SOM.match(p) for p in partes):
            return None, "som fora da pasta de som", {}
        return [x for x in (dia, "SOM") if x], tipo, {"confianca": "confirmado", "fonte": "caminho",
                                                      "medida": "pasta de som"}
    if not any(_CATEGORIA_IMAGEM.match(p) or _CARTAO.match(p) for p in partes):
        return None, "imagem fora de cartão de câmera", {}
    if cartao and not camera:
        camera = f"CAM_{cartao[0]}"
        por.append(f"câmera pela letra do cartão {cartao!r}")
        conf = "inferido"
    elif not camera and not cartao:
        # ⭐ PRODUCAO-P (2026-12-23): o making of (`Camera_Media/Making of /…`) caía calado na raiz do DIA, misturado
        conf = "hipotese"
        por.append("sem pasta de câmera nem cartão no caminho")
    else:
        conf = "confirmado"
    return ([x for x in (dia, camera, cartao) if x], tipo,
            {"confianca": conf, "fonte": "caminho", "medida": "; ".join(por) or "pasta"})


def propor(raiz: str | Path, com_arquivos: bool = False) -> dict:
    """Lê a árvore dos brutos (só leitura) e devolve a proposta:

    {"raiz": …, "bins": {"DIA01_20261005/CAM_A/A001": {"imagem": 40, "som": 0, "procedencia": {…}}, …},
     "fora": {"DIA01_20261005/02_STILL_MOF": {"arquivos": 4091, "extensoes": {".NEF": 3971, …}}},
     "atencao": [{"pasta": "…/FALSE TAKE", "arquivos": 3}], "vazias_ignoradas": [...]}

    `com_arquivos`: cada bin leva também a lista `arquivos` (os caminhos absolutos, em ordem) — o que o agente que
    monta a Carta (`dos_brutos.montar`) põe nela.
    """
    raiz = Path(raiz)
    bins: dict[str, dict] = {}
    fora: dict[str, dict] = defaultdict(lambda: {"arquivos": 0, "extensoes": defaultdict(int)})
    atencao, vazias = [], []
    sem_camera: dict[str, int] = defaultdict(int)
    for pasta, subpastas, arquivos in os.walk(raiz):
        rel = Path(pasta).relative_to(raiz)
        partes = list(rel.parts)
        subpastas[:] = sorted(s for s in subpastas if not _IGNORAR.match(s) or _vazia_avisar(Path(pasta, s), vazias))
        reais = [a for a in arquivos if not a.startswith("._") and a not in {".DS_Store", "Thumbs.db", "desktop.ini"}]
        if partes and _DESCARTE.match(partes[-1]):
            if reais:
                atencao.append({"pasta": rel.as_posix(), "arquivos": len(reais),
                                "porque": "pasta de descarte do técnico: fora da Carta até o editor dizer"})
            else:
                vazias.append(rel.as_posix())
            subpastas[:] = []
            continue
        for a in reais:
            ext = Path(a).suffix.lower()
            destino, tipo, proc = _destino(partes, ext)
            if destino is None:
                if tipo == "outro" and ext in {".xml", ".jpg", ".bin", ".ind", ".int", ".inp", ".bnp", ".tmp",
                                               ".mhl", ".png", ".txt"} and _dentro_de_cartao(partes):
                    continue                         # metadado do próprio cartão (o sidecar, a miniatura, o MHL)
                chave = "/".join(partes[:2]) if len(partes) >= 2 else (rel.as_posix() or ".")
                fora[chave]["arquivos"] += 1
                fora[chave]["extensoes"][ext.upper() or "(sem)"] += 1
                continue
            k = "/".join(destino)
            if proc.get("confianca") == "hipotese":
                sem_camera["/".join(partes[:3]) if partes else "."] += 1
            b = bins.setdefault(k, {"imagem": 0, "som": 0, "procedencia": proc})
            b[tipo] += 1
            if com_arquivos:
                b.setdefault("arquivos", []).append(str(Path(pasta, a)))
    atencao += [{"pasta": k, "arquivos": n, "porque": "imagem sem pasta de câmera nem cartão: ficaria na raiz do dia "
                 "(making of? câmera extra?) — o editor diz se entra (`fora` deixa de fora)"} for k, n in sorted(sem_camera.items())]
    return {"raiz": str(raiz), "bins": dict(sorted(bins.items())),
            "fora": {k: {"arquivos": v["arquivos"], "extensoes": dict(sorted(v["extensoes"].items(),
                                                                                 key=lambda x: -x[1]))}
                     for k, v in sorted(fora.items())},
            "atencao": atencao, "vazias_ignoradas": vazias}


def _dentro_de_cartao(partes: list[str]) -> bool:
    return any(_CARTAO.match(p) for p in partes)


def _vazia_avisar(p: Path, vazias: list) -> bool:
    """Pasta ignorada (configurações do gravador, do sistema): some da proposta, mas com arquivo dentro é dita."""
    if any(f for _, _, fs in os.walk(p) for f in fs if not f.startswith("._")):
        vazias.append(f"{p.name} (ignorada: configuração, não material)")
    return False


def texto(prop: dict) -> str:
    """A proposta em linguagem de editor, para o cartão de confirmação."""
    linhas = [f"Árvore proposta a partir de {prop['raiz']}:", ""]
    por_dia: dict[str, list[str]] = defaultdict(list)
    for k, b in prop["bins"].items():
        dia, _, resto = k.partition("/")
        n = f"{b['imagem']} clipes" if b["imagem"] else f"{b['som']} arquivos de som"
        inf = " (câmera pela letra do cartão)" if b["procedencia"].get("confianca") == "inferido" else ""
        por_dia[dia].append(f"  {resto or '(raiz)'}: {n}{inf}")
    for dia, ls in por_dia.items():
        linhas += [dia, *ls]
    if prop["fora"]:
        linhas += ["", "Fora da Carta (não é imagem de câmera nem som; o editor decide):"]
        linhas += [f"  {k}: {v['arquivos']} arquivos ({', '.join(f'{e} {n}' for e, n in list(v['extensoes'].items())[:3])})"
                   for k, v in prop["fora"].items()]
    if prop["atencao"]:
        linhas += ["", "Atenção:"] + [f"  {a['pasta']}: {a['arquivos']} arquivos — {a['porque']}" for a in prop["atencao"]]
    return "\n".join(linhas)
