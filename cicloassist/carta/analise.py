"""O diário de ANÁLISE da Carta Aberta (C1 de `docs/plano/2026-12-07-carta-transcricao-e-analise-visual`).

Como o diário de formas (`diario.py`): cada máquina escreve SÓ no seu `.carta/analise/<máquina>.jsonl` e só
ACRESCENTA. Uma linha = UMA camada de UMA mídia:

    {"fato": "analise", "id": "…", "midia": "<id da .ref.json>", "camada": "transcricao|decupagem",
     "gerador": {"motor": "faster-whisper", "modelo": "small", …}, "esquema": "transcricao/1",
     "tempo": "segundos desde o início da mídia", "procedencia": {…}, "dados": {…},
     "fonte": {"arquivo": "…/x.json", "sha256": "…"}, "maquina": "…", "ts": "…"}

⭐ Cada camada guarda o GERADOR (princípio de 28/11: sem compromisso com os modelos de hoje): duas transcrições da mesma
mídia ficam as duas; quem lê escolhe a preferida e diz qual é. ⛔ Nada se reprocessa aqui: `trazer` LÊ o que já existe
(as transcrições e as notas da decupagem) e escreve as linhas. Nenhum modelo roda.

⭐ A transcrição mora no SOM (o WAV da mistura); a câmera herda pelo item `sincronizado` (C2). A câmera só tem
transcrição própria quando a diária não tem som direto (o som da câmera foi transcrito como mídia dela).
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import time
import uuid
from pathlib import Path

from . import diario, forma as _forma, projeto

ESQUEMAS = {"transcricao": "transcricao/1", "decupagem": "decupagem/1"}
TEMPO = "segundos desde o início da mídia"


def pasta(proj: projeto.Projeto) -> Path:
    return proj.interna / "analise"


def _arquivo(proj: projeto.Projeto) -> Path:
    return pasta(proj) / f"{projeto.maquina()}.jsonl"


def acrescentar(proj: projeto.Projeto, fatos: list[dict]) -> list[dict]:
    """Acrescenta as linhas ao diário de análise desta máquina (uma `os.write` por linha, no descritor de append
    atômico do `diario`). Devolve os fatos completos."""
    if not fatos:
        return []
    pasta(proj).mkdir(parents=True, exist_ok=True)
    agora = datetime.datetime.now().astimezone().isoformat(timespec="milliseconds")
    completos = [{"id": uuid.uuid4().hex, "fato": "analise", **f, "maquina": projeto.maquina(), "ts": agora}
                 for f in fatos]
    fd = diario._abrir_para_acrescentar(_arquivo(proj))
    try:
        for c in completos:
            os.write(fd, (json.dumps(c, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    finally:
        os.close(fd)
    return completos


def todas(proj: projeto.Projeto) -> list[dict]:
    """Todas as linhas de todos os diários de análise, em ordem de `ts`. Leitura defensiva (linha cortada é pulada)."""
    out = []
    for arq in sorted(pasta(proj).glob("*.jsonl")):
        if arq.name.startswith("._"):
            continue
        try:
            texto = arq.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for linha in texto.splitlines():
            try:
                f = json.loads(linha)
            except (ValueError, RecursionError):   # ⛔ RecursionError: JSON fundo (vermelho × azul, 12/12)
                continue
            if (_forma.fato(f) and f["fato"] == "analise" and f.get("midia") and f.get("camada")
                    and isinstance(f.get("dados"), dict)):
                out.append(f)
    out.sort(key=lambda f: f.get("ts") or "")
    return out


_INDICE: dict[str, tuple[tuple, dict[str, list[dict]]]] = {}


def _assinatura(proj: projeto.Projeto) -> tuple:
    try:
        return tuple(sorted((a.name, a.stat().st_size, a.stat().st_mtime_ns) for a in pasta(proj).glob("*.jsonl")))
    except OSError:
        return ()


def indice(proj: projeto.Projeto) -> dict[str, list[dict]]:
    """{mídia: [camadas, a mais nova por último]} — relido só quando um diário de análise muda (o tamanho e a hora).
    ⭐ A aba pergunta a cada clique; o diário do PRODUCAO-P tem 7 MB (~0,1 s para ler)."""
    chave, sig = str(proj.raiz), _assinatura(proj)
    guardado = _INDICE.get(chave)
    if guardado and guardado[0] == sig:
        return guardado[1]
    por: dict[str, list[dict]] = {}
    for f in todas(proj):
        por.setdefault(f["midia"], []).append(f)
    _INDICE[chave] = (sig, por)
    return por


def da_midia(proj: projeto.Projeto, midia: str, camada: str | None = None) -> list[dict]:
    """As camadas de UMA mídia (a mais nova por último)."""
    return [f for f in indice(proj).get(midia, []) if camada is None or f["camada"] == camada]


# ── os conversores: o que já existe → a linha do diário ─────────────────────────────────────────────────────────

def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _quando(p: Path) -> str:
    return datetime.datetime.fromtimestamp(p.stat().st_mtime).astimezone().isoformat(timespec="seconds")


def da_transcricao(arquivo: Path, d: dict) -> dict:
    """Uma transcrição do app (`transcrever_som`/`transcrever_camera`: `asr`, `falas` com `palavras`) → a camada."""
    asr = d.get("asr") or {}
    segs = []
    for f in d.get("falas") or []:
        s = {"ini": f.get("inicio"), "fim": f.get("fim"), "texto": f.get("texto", "")}
        if f.get("certeza") is not None:
            s["conf"] = f["certeza"]
        if f.get("palavras"):
            s["palavras"] = [{"ini": p.get("t"), "fim": p.get("fim"), "p": p.get("palavra")} for p in f["palavras"]]
        segs.append(s)
    ouvido = d.get("ouvido")
    return {"camada": "transcricao", "esquema": ESQUEMAS["transcricao"], "tempo": TEMPO,
            "gerador": {"motor": asr.get("motor"), "modelo": asr.get("modelo"), "computacao": asr.get("computacao"),
                        "por_palavra": asr.get("por_palavra"), "segundos": d.get("segundos_asr"),
                        "quando": _quando(arquivo), "quando_medida": "data do arquivo de origem"},
            "procedencia": d.get("procedencia") or {"confianca": "inferido", "fonte": "transcricao", "medida": ""},
            "dados": {"idioma": asr.get("idioma"), "duracao_s": d.get("duracao_s"), "ouvido": ouvido,
                      "tc_inicio_s": d.get("tc_inicio_s"),
                      "segmentos": segs}}


def da_nota(arquivo: Path, d: dict) -> dict:
    """Uma nota da decupagem do app (`modelo`, `quadros`, `nota` com descrição, etiquetas e claquete) → a camada."""
    return {"camada": "decupagem", "esquema": ESQUEMAS["decupagem"], "tempo": TEMPO,
            "gerador": {"motor": "claude", "modelo": d.get("modelo"), "quadros": d.get("quadros"),
                        "turno": d.get("turno"), "chave_do_cache": d.get("chave_do_cache"),
                        "quando": _quando(arquivo), "quando_medida": "data do arquivo de origem"},
            "procedencia": d.get("procedencia") or {"confianca": "inferido", "fonte": "visual", "medida": ""},
            "dados": d.get("nota") or {}}


def _tipo(d: dict) -> str | None:
    if "falas" in d and "asr" in d:
        return "transcricao"
    if isinstance(d.get("nota"), dict) and d.get("modelo"):
        return "decupagem"
    return None


def _candidatos(d: dict, raizes: list[Path]) -> list[str]:
    """Os arquivos de MÍDIA que o JSON de análise diz ter analisado, na ordem de confiança: o que foi OUVIDO/VISTO
    primeiro (a mistura; o original), depois o resto. Caminho relativo é tentado debaixo de cada raiz."""
    brutos: list[str] = []
    if d.get("original"):
        brutos.append(d["original"])
    ouvido = d.get("ouvido") if isinstance(d.get("ouvido"), list) else []   # na câmera é uma frase, não lista
    for o in ouvido:
        if isinstance(o, dict) and o.get("arquivo"):
            brutos.append(o["arquivo"])
    mistura = {Path(o).name for o in brutos}
    for o in d.get("origem") or []:                  # o take de várias trilhas: só a que foi ouvida
        if not mistura or Path(o).name in mistura:
            brutos.append(o)
    for k in ("take", "proxy"):
        if d.get(k):
            brutos.append(d[k])
    out = []
    for b in brutos:
        p = Path(b)
        out += [str(p)] if p.is_absolute() else [str(r / p) for r in raizes]
    return list(dict.fromkeys(out))


def trazer(carta: str | Path, pastas: list[str | Path], raizes: list[str | Path], confirmado: bool = False) -> dict:
    """LÊ os JSONs de análise que já existem (transcrições e notas da decupagem, em `pastas`), acha a MÍDIA de cada um
    pelas formas do diário (o caminho do arquivo analisado; `raizes` resolve os relativos) e, com `confirmado`,
    acrescenta uma linha por camada. Sem `confirmado`: só a conta, nada escrito.

    ⛔ Nada é decidido no chute: JSON cujo arquivo não está na Carta vai para `sem_midia`; o que aponta para duas mídias
    diferentes, para `empates`. ⭐ Rodar de novo não duplica: a mesma fonte (o sha256 do JSON) para a mesma mídia e
    camada já está lá."""
    from .dos_brutos import _midia_por_arquivo, _n
    t0 = time.monotonic()
    proj = projeto.abrir(carta)
    por_arquivo = _midia_por_arquivo(proj)
    raizes = [Path(r) for r in raizes]
    ja = {(f["midia"], f["camada"], (f.get("fonte") or {}).get("sha256")) for f in todas(proj)}
    r = {"lidos": 0, "novas": {"transcricao": 0, "decupagem": 0}, "ja_estavam": 0, "sem_midia": [],
         "empates": [], "ignorados": [], "midias": {"transcricao": 0, "decupagem": 0}}
    pedidos: list[dict] = []
    vistas: dict[str, set] = {"transcricao": set(), "decupagem": set()}
    for raiz in pastas:
        for arq in sorted(Path(raiz).rglob("*.json")):
            if arq.name.startswith("._"):
                continue
            try:
                d = json.loads(arq.read_text(encoding="utf-8"))
            except (OSError, ValueError, RecursionError) as e:
                r["ignorados"].append({"arquivo": str(arq), "porque": f"não leu: {e}"})
                continue
            tipo = _tipo(d) if isinstance(d, dict) else None
            if tipo is None:
                r["ignorados"].append({"arquivo": str(arq), "porque": "não é transcrição nem nota da decupagem"})
                continue
            r["lidos"] += 1
            cands = _candidatos(d, raizes)
            achadas = {por_arquivo[_n(c)]: c for c in cands if _n(c) in por_arquivo}
            if not achadas:
                r["sem_midia"].append({"arquivo": str(arq), "procurou": cands[:4]})
                continue
            if len(achadas) > 1:
                r["empates"].append({"arquivo": str(arq), "midias": achadas})
                continue
            midia, por = next(iter(achadas.items()))
            fonte = {"arquivo": str(arq), "sha256": _sha(arq), "midia_por": por}
            vistas[tipo].add(midia)
            if (midia, tipo, fonte["sha256"]) in ja:
                r["ja_estavam"] += 1
                continue
            ja.add((midia, tipo, fonte["sha256"]))
            camada = da_transcricao(arq, d) if tipo == "transcricao" else da_nota(arq, d)
            pedidos.append({"midia": midia, **camada, "fonte": fonte,
                            "por": "agente:trazer-analise"})
            r["novas"][tipo] += 1
    r["midias"] = {k: len(v) for k, v in vistas.items()}
    if confirmado:
        acrescentar(proj, pedidos)
        arq = _arquivo(proj)
        r["diario"] = str(arq)
        r["peso_bytes"] = arq.stat().st_size if arq.exists() else 0
    r["escrito"] = bool(confirmado)
    r["tempo_s"] = round(time.monotonic() - t0, 1)
    return r
