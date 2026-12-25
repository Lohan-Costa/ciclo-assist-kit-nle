"""Os vetores do SigLIP na Carta e a busca por FRASE (C4 de `docs/plano/2026-12-07-carta-transcricao-e-analise-visual`).

A camada `vetores` é uma linha do diário de análise (`analise.py`) como as outras, com o gerador (a receita do
servidor: modelo, sha dos pesos, lado, como o quadro foi tirado) e os TEMPOS dos quadros; os números moram num bloco
binário ao lado, imutável, com o nome da linha:

    .carta/analise/vetores/<id da linha>.f16     float16 little-endian, `n × dim`, na ordem de `tempos`

⭐ float16: metade do disco (168 → 84 MB no PRODUCAO-P). A troca foi MEDIDA contra o float32 nas mesmas buscas antes de
ser adotada (`comparar_f16`). ⛔ O vetor do SigLIP só se compara com vetor do MESMO modelo: a busca confere a receita
da frase contra a das imagens e recusa a mistura (proposta §2: por isso ele não viaja para o NLE).

⭐⭐ A busca NÃO depende do servidor (autor, 2026-12-07: "depender dele em um servidor é ruim"). A frase vira vetor, na
ordem: (1) a GUARDADA na Carta (toda frase feita fica em `.carta/analise/frases/<máquina>.jsonl`, e qualquer máquina
reaproveita); (2) a parte de texto do SigLIP NESTA máquina (`texto_siglip.py`, num processo separado; só no macOS);
(3) o servidor do Mac, se estiver no ar; (4) o VOCABULÁRIO da Carta (etiquetas e palavras da decupagem já em vetor),
APROXIMADO e dito assim (5,5 dos 10 primeiros em comum, medido). "Parecidos com esta imagem" não precisa de modelo
nenhum. O servidor fica para o que é pesado: processar material novo. ⛔ Nunca um modelo carregado neste processo.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
import urllib.request
import uuid
from pathlib import Path

import numpy as np

from . import analise, forma as _forma, projeto
from .fala import _rotulo, _taxa
from .vista import _rel, tc_mais

PORTA_SIGLIP = 7825
TETO = 60


def pasta_dos_blocos(proj: projeto.Projeto) -> Path:
    return analise.pasta(proj) / "vetores"


def ler_bloco(proj: projeto.Projeto, camada: dict) -> np.ndarray:
    d = camada["dados"]
    # ⛔ (2026-12-24) o `bloco` vem do diário de outra ilha: com `\\\\host\\…` o numpy abria a rede, e com `../` outro arquivo
    pasta, _, nome = str(d.get("bloco") or "").replace("\\", "/").rpartition("/")
    if pasta != "vetores" or not _forma.nome_simples(nome) or d.get("dtype", "<f2") != "<f2":
        raise ValueError(f"bloco de vetores fora do lugar: {d.get('bloco')!r}")
    v = np.fromfile(pasta_dos_blocos(proj) / nome, dtype="<f2")
    return v.reshape(int(d["n"]), int(d["dim"]))


# ── trazer o que o roteiro de produção já calculou (ANALISE/VETORES/<clipe>.json + .f32) ─────────────────────────

def trazer(carta: str | Path, pastas: list[str | Path], raizes: list[str | Path] | None = None,
           confirmado: bool = False) -> dict:
    """Como `analise.trazer`: acha a mídia pelo arquivo analisado e, com `confirmado`, grava o bloco float16 e a linha.
    Rodar de novo não duplica (a fonte, pelo sha256 do JSON)."""
    from .dos_brutos import _midia_por_arquivo, _n
    t0 = time.monotonic()
    proj = projeto.abrir(carta)
    por_arquivo = _midia_por_arquivo(proj)
    raizes = [Path(r) for r in (raizes or [])]
    ja = {(f["midia"], f["camada"], (f.get("fonte") or {}).get("sha256")) for f in analise.todas(proj)}
    r = {"lidos": 0, "novas": 0, "ja_estavam": 0, "sem_midia": [], "empates": [], "ignorados": [], "quadros": 0,
         "bytes_f16": 0}
    linhas = []
    for raiz in pastas:
        for arq in sorted(Path(raiz).rglob("*.json")):
            if arq.name.startswith(("._", "_")):
                continue
            try:
                d = json.loads(arq.read_text(encoding="utf-8"))
            except (OSError, ValueError, RecursionError) as e:
                r["ignorados"].append({"arquivo": str(arq), "porque": f"não leu: {e}"})
                continue
            bruto = arq.with_suffix(".f32")
            if not isinstance(d, dict) or d.get("dtype") != "<f4" or not d.get("tempos") or not bruto.exists():
                r["ignorados"].append({"arquivo": str(arq), "porque": "não é um par de vetores (.json + .f32)"})
                continue
            r["lidos"] += 1
            cands = [c for k in ("original", "proxy") if d.get(k)
                     for c in ([d[k]] if Path(d[k]).is_absolute() else [str(x / d[k]) for x in raizes])]
            achadas = {por_arquivo[_n(c)]: c for c in cands if _n(c) in por_arquivo}
            if not achadas:
                r["sem_midia"].append({"arquivo": str(arq), "procurou": cands})
                continue
            if len(achadas) > 1:
                r["empates"].append({"arquivo": str(arq), "midias": achadas})
                continue
            midia, por = next(iter(achadas.items()))
            sha = hashlib.sha256(arq.read_bytes()).hexdigest()
            if (midia, "vetores", sha) in ja:
                r["ja_estavam"] += 1
                continue
            ja.add((midia, "vetores", sha))
            v = np.fromfile(bruto, dtype="<f4")
            n, dim = len(d["tempos"]), int(d["dim"])
            if v.size != n * dim:
                r["ignorados"].append({"arquivo": str(arq), "porque": f"{v.size} números, esperava {n} × {dim}"})
                continue
            linhas.append((midia, por, arq, sha, d, v.reshape(n, dim).astype("<f2")))
            r["novas"] += 1
            r["quadros"] += n
    if confirmado and linhas:
        pasta_dos_blocos(proj).mkdir(parents=True, exist_ok=True)
        fatos = []
        for midia, por, arq, sha, d, m16 in linhas:
            lid = uuid.uuid4().hex
            destino = pasta_dos_blocos(proj) / f"{lid}.f16"
            dados = m16.tobytes()
            tmp = destino.with_suffix(".tmp")
            tmp.write_bytes(dados)
            os.replace(tmp, destino)                  # o bloco existe ANTES da linha que o cita
            r["bytes_f16"] += len(dados)
            g = d.get("gerador") or {}
            fatos.append({"id": lid, "midia": midia, "camada": "vetores", "esquema": "vetores/1", "tempo": d.get("tempo"),
                          "gerador": {**g, "motor": g.get("motor") or "siglip", "modelo": (g.get("receita") or {}).get("modelo"),
                                      "guardado_como": "float16 (o servidor devolve float32)"},
                          "procedencia": d.get("procedencia") or {"confianca": "inferido", "fonte": "visual", "medida": ""},
                          "dados": {"dim": int(d["dim"]), "n": len(d["tempos"]), "dtype": "<f2", "normalizado": True,
                                    "tempos": d["tempos"], "bloco": f"vetores/{lid}.f16",
                                    "sha256": hashlib.sha256(dados).hexdigest()},
                          "fonte": {"arquivo": str(arq), "sha256": sha, "midia_por": por},
                          "por": "agente:trazer-vetores"})
        analise.acrescentar(proj, fatos)
    r["escrito"] = bool(confirmado)
    r["tempo_s"] = round(time.monotonic() - t0, 1)
    return r


# ── a busca por frase ────────────────────────────────────────────────────────────────────────────────────────────

_INDICES: dict[str, tuple] = {}


def _modelo_de(receita: dict | None) -> tuple:
    """O que faz dois vetores se compararem: o mesmo modelo, com os mesmos pesos."""
    return tuple((receita or {}).get(k) for k in ("modelo", "visao_sha256", "texto_sha256"))


def _indice(proj: projeto.Projeto) -> list[dict]:
    """Os vetores da Carta em matrizes float32, UMA POR MODELO, a maior primeiro (os do PRODUCAO-P: 53.745 × 768 = 157 MB
    na memória). ⛔ (2026-12-24) era uma matriz só: com parte do material reprocessado noutro modelo, a busca toda
    quebrava (tamanhos diferentes) ou se recusava."""
    sig = analise._assinatura(proj)
    velho = _INDICES.get(str(proj.raiz))
    if velho and velho[0] == sig:
        return velho[1]
    grupos: dict[tuple, dict] = {}
    for midia, camadas in analise.indice(proj).items():
        vs = [c for c in camadas if c["camada"] == "vetores"]
        if not vs:
            continue
        c = vs[-1]
        try:
            m = ler_bloco(proj, c)
            tempos = [float(t) for t in c["dados"]["tempos"]]
            modelo = _modelo_de((c.get("gerador") or {}).get("receita"))
            hash(modelo)
        except (OSError, ValueError, RecursionError, KeyError, TypeError, AttributeError):   # a camada torta não leva as outras
            continue
        if not len(m) or len(tempos) != len(m):
            continue
        g = grupos.setdefault((modelo, m.shape[1]), {"modelo": modelo, "blocos": [], "dono": [], "tempos": []})
        g["blocos"].append(m.astype(np.float32))
        g["dono"] += [midia] * len(m)
        g["tempos"] += tempos
    ix = [{"modelo": g["modelo"], "matriz": np.vstack(g["blocos"]), "dono": np.array(g["dono"]),
           "tempos": np.array(g["tempos"], dtype=np.float64)} for g in grupos.values()]
    ix.sort(key=lambda g: -len(g["matriz"]))
    _INDICES[str(proj.raiz)] = (sig, ix)
    return ix


def endereco() -> str:
    """O servidor SigLIP: `CICLOASSIST_SIGLIP` → `config.json` (`siglip`) → o host do Ollama na porta 7825. `""` se
    não houver. ⛔ Só rede local e nunca este computador pelo loopback (a mesma régua do Ollama, `motor/percepcao.py`)."""
    from ..motor import percepcao
    from ..servico import config as _config
    cfg = _config.ler()
    bruto = os.environ.get("CICLOASSIST_SIGLIP") or cfg.get("siglip") or ""
    if not bruto and (os.environ.get("CICLOASSIST_OLLAMA") or cfg.get("ollama")):
        base = percepcao.endereco()
        bruto = base.rsplit(":", 1)[0] + f":{PORTA_SIGLIP}" if base else ""
    if not bruto:
        return ""
    if "//" not in bruto:
        bruto = "http://" + bruto
    try:
        url = percepcao.validar(bruto if bruto.rsplit(":", 1)[-1].isdigit() else f"{bruto}:{PORTA_SIGLIP}")
    except ValueError:
        return ""
    return url


def vetor_da_frase(frase: str, url: str | None = None, timeout: float = 15.0) -> tuple[np.ndarray, dict]:
    url = url or endereco()
    if not url:
        raise RuntimeError("o servidor SigLIP não está configurado (Ajustes: o endereço do Mac)")
    req = urllib.request.Request(url + "/frases", data=json.dumps({"frases": [frase]}).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            d = json.loads(resp.read())
    except OSError as e:
        raise RuntimeError(f"o servidor SigLIP do Mac não respondeu em {url} ({e}); ligue-o (siglip-server/iniciar.command)") from e
    v = np.frombuffer(base64.b64decode(d["vetores"]), dtype="<f4").reshape(-1, int(d["dim"]))[0]
    return v.astype(np.float32), d.get("receita") or {}


# ── a frase → vetor, sem depender do servidor ────────────────────────────────────────────────────────────────

def _chave_frase(frase: str) -> str:
    return " ".join(frase.lower().split())


_FRASES: dict[str, tuple] = {}


def _frases_guardadas(proj: projeto.Projeto) -> dict[tuple[str, tuple], tuple[np.ndarray, dict]]:
    pasta = analise.pasta(proj) / "frases"
    try:
        sig = tuple(sorted((a.name, a.stat().st_size, a.stat().st_mtime_ns) for a in pasta.glob("*.jsonl")))
    except OSError:
        sig = ()
    velho = _FRASES.get(str(proj.raiz))
    if velho and velho[0] == sig:
        return velho[1]
    out = {}
    for arq in sorted(pasta.glob("*.jsonl")) if pasta.is_dir() else []:
        if arq.name.startswith("._"):
            continue
        for linha in arq.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                f = json.loads(linha)
                v = np.frombuffer(base64.b64decode(f["vetor"]), dtype="<f2").astype(np.float32)
                out[(f["frase"], _modelo_de(f.get("receita")))] = (v, f.get("receita") or {})
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                continue
    _FRASES[str(proj.raiz)] = (sig, out)
    return out


def _guardar_frase(proj: projeto.Projeto, frase: str, v: np.ndarray, receita: dict, como: str) -> None:
    from .diario import _abrir_para_acrescentar
    pasta = analise.pasta(proj) / "frases"
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        linha = json.dumps({"fato": "frase", "frase": _chave_frase(frase), "receita": receita, "por": como,
                            "vetor": base64.b64encode(v.astype("<f2").tobytes()).decode("ascii"),
                            "maquina": projeto.maquina(), "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z")},
                           ensure_ascii=False) + "\n"
        fd = _abrir_para_acrescentar(pasta / f"{projeto.maquina()}.jsonl")
        try:
            os.write(fd, linha.encode("utf-8"))
        finally:
            os.close(fd)
    except OSError:
        pass                                    # Carta só de leitura (de outro editor): a busca segue sem guardar


def _vocabulario(proj: projeto.Projeto):
    """(termos, matriz, receita) do vocabulário da Carta, ou None."""
    base = analise.pasta(proj) / "vocabulario"
    try:
        meta = json.loads((base.with_suffix(".json")).read_text(encoding="utf-8"))
        m = np.fromfile(base.with_suffix(".f16"), dtype="<f2").reshape(len(meta["termos"]), int(meta["dim"]))
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    return meta["termos"], m.astype(np.float32), meta.get("receita") or {}


_PARADAS = {"de", "da", "do", "das", "dos", "na", "no", "nas", "nos", "com", "uma", "um", "por", "para", "em", "e",
            "a", "o", "as", "os", "que", "ao", "à"}


def _pelo_vocabulario(proj: projeto.Projeto, frase: str):
    import re
    voc = _vocabulario(proj)
    if voc is None:
        return None
    termos, m, receita = voc
    idx = {t: i for i, t in enumerate(termos)}
    chave = _chave_frase(frase)
    usados = [chave] if chave in idx else [w for w in re.findall(r"[a-zà-ú]+", chave) if w not in _PARADAS and w in idx]
    if not usados:
        return None
    v = m[[idx[u] for u in usados]].mean(axis=0)
    return v / (np.linalg.norm(v) + 1e-9), receita, usados


def fazer_vocabulario(proj: projeto.Projeto, codificar) -> dict:
    """As etiquetas e as palavras (3+ letras) das notas da decupagem, em vetor, para a busca SEM modelo. `codificar`:
    lista de frases → (matriz, receita) — a parte de texto local ou o servidor (feito no processamento, não na busca)."""
    import re
    termos = set()
    for camadas in analise.indice(proj).values():
        for c in camadas:
            if c["camada"] == "decupagem":
                d = c.get("dados") or {}
                termos.update(e.lower() for e in d.get("etiquetas") or [])
                termos.update(w for w in re.findall(r"[a-zà-ú]+", (str(d.get("descricao") or "") + " " +
                                                                    " ".join(d.get("etiquetas") or [])).lower()) if len(w) > 2)
    termos = sorted(termos)
    blocos, receita = [], {}
    for i in range(0, len(termos), 32):
        m, receita = codificar(termos[i:i + 32])
        blocos.append(np.asarray(m, dtype=np.float32))
    matriz = np.vstack(blocos) if blocos else np.zeros((0, 768), np.float32)
    base = analise.pasta(proj) / "vocabulario"
    base.parent.mkdir(parents=True, exist_ok=True)
    tmp = base.with_suffix(".f16.tmp")
    matriz.astype("<f2").tofile(tmp)
    os.replace(tmp, base.with_suffix(".f16"))
    meta = {"termos": termos, "dim": int(matriz.shape[1]), "receita": receita, "n": len(termos),
            "de": "etiquetas e palavras das notas da decupagem", "quando": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    tmp = base.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, base.with_suffix(".json"))
    return {"termos": len(termos), "bytes": int(matriz.size * 2)}


def vetor_para(proj: projeto.Projeto, frase: str, modelos: list[tuple] | None = None
               ) -> tuple[np.ndarray, dict, str, list[str]]:
    """(vetor, receita, como, avisos): a guardada → nesta máquina → o servidor → o vocabulário (aproximada).
    `modelos`: os das imagens, na ordem de preferência. ⛔ (2026-12-24) a guardada só serve se for de um deles: a do
    modelo antigo vinha primeiro e a frase ficava sem resposta para sempre, com o modelo certo à mão."""
    from . import texto_siglip
    chave = _chave_frase(frase)
    guardadas = {mod: par for (f, mod), par in _frases_guardadas(proj).items() if f == chave}
    for mod in (list(guardadas) if modelos is None else modelos):
        if mod in guardadas:
            v, rc = guardadas[mod]
            return v, rc, "guardada", []
    avisos = []
    if texto_siglip.disponivel():
        try:
            v, rc = texto_siglip.vetor(frase)
            _guardar_frase(proj, frase, v, rc, "nesta máquina")
            return v, rc, "nesta máquina", []
        except RuntimeError as e:
            avisos.append(str(e))
    if endereco():
        try:
            v, rc = vetor_da_frase(frase, timeout=5.0)
            _guardar_frase(proj, frase, v, rc, "servidor")
            return v, rc, "servidor", avisos
        except RuntimeError as e:
            avisos.append(str(e))
    voc = _pelo_vocabulario(proj, frase)
    if voc is not None:
        v, rc, usados = voc
        return v, rc, "vocabulário", avisos + [
            "busca APROXIMADA pelo vocabulário da Carta (" + ", ".join(usados) + "): sem a parte de texto do SigLIP "
            "nesta máquina e sem o servidor. Para a frase exata, ligue o servidor do Mac."]
    raise RuntimeError("Sem como transformar a frase em vetor aqui: nem guardada, nem modelo nesta máquina, nem "
                       "servidor, nem vocabulário com estas palavras. Use “parecidos com esta imagem” na aba Análise "
                       "visual, que não precisa de modelo.")


def _ranquear(ix: dict, vetor: np.ndarray, teto: int, tirar: str | None = None) -> dict[str, tuple[float, float]]:
    notas = ix["matriz"] @ vetor
    melhor: dict[str, tuple[float, float]] = {}
    for i in np.argsort(-notas)[: teto * 60]:
        m = ix["dono"][i]
        if m != tirar and m not in melhor:
            melhor[m] = (float(notas[i]), float(ix["tempos"][i]))
            if len(melhor) >= teto:
                break
    return melhor


def procurar_frase(proj: projeto.Projeto, frase: str, teto: int = TETO, vetor: np.ndarray | None = None,
                   receita: dict | None = None) -> dict:
    """Os clipes mais parecidos com a frase: a nota do MELHOR quadro de cada um, com o tempo e o TC desse quadro.
    `vetor`/`receita`: a frase já codificada (os testes; a comparação f16 × f32)."""
    t0 = time.monotonic()
    ix = _indice(proj)
    if not ix:
        return {"frase": frase, "estado": "sem_vetores", "resultados": [], "ms": 0}
    como, avisos = "dado", []
    if vetor is None:
        try:
            vetor, receita, como, avisos = vetor_para(proj, frase, [g["modelo"] for g in ix])
        except RuntimeError as e:
            return {"frase": frase, "estado": "sem_modelo", "resultados": [], "ms": 0, "motivo": str(e)}
    g = next((g for g in ix if g["modelo"] == _modelo_de(receita) and g["matriz"].shape[1] == len(vetor)), None)
    if g is None:
        return {"frase": frase, "estado": "outro_modelo", "resultados": [], "ms": 0,
                "motivo": "os vetores das imagens são de outro modelo que o da frase: não se comparam"}
    r = _resultados(proj, _ranquear(g, vetor, teto))
    return {"frase": frase, "estado": "ok", "resultados": r, "quadros": int(len(g["matriz"])), "como": como,
            "avisos": avisos + _os_de_fora(ix, g), "ms": round((time.monotonic() - t0) * 1000)}


def _os_de_fora(ix: list[dict], usado: dict) -> list[str]:
    """O que a busca NÃO olhou, dito: os clipes cujos vetores são de outro modelo."""
    n = len({m for g in ix if g is not usado for m in g["dono"].tolist()})
    if not n:
        return []
    return [f"{n} clipe{'s' if n > 1 else ''} fora desta busca: os vetores são de outro modelo e não se comparam"]


def procurar_parecidos(proj: projeto.Projeto, midia: str, teto: int = TETO) -> dict:
    """"Parecidos com esta imagem": a média dos quadros da mídia contra todos os outros. ⭐ Sem modelo nenhum."""
    t0 = time.monotonic()
    ix = _indice(proj)
    g = next((g for g in ix if (g["dono"] == midia).any()), None)
    if g is None:
        return {"estado": "sem_vetores", "resultados": [], "ms": 0,
                "motivo": "esta imagem não tem vetores do SigLIP na Carta"}
    v = g["matriz"][g["dono"] == midia].mean(axis=0)
    v /= np.linalg.norm(v) + 1e-9
    return {"estado": "ok", "resultados": _resultados(proj, _ranquear(g, v, teto, tirar=midia)), "como": "sem modelo",
            "avisos": _os_de_fora(ix, g), "quadros": int(len(g["matriz"])), "ms": round((time.monotonic() - t0) * 1000)}


def _resultados(proj: projeto.Projeto, melhor: dict[str, tuple[float, float]]) -> list[dict]:
    from . import referencias as _refs, vitrine as _vitrine
    refs = {d["id"]: (c, d) for c, d in _refs.todas(proj)}
    out = []
    for m, (nota, t) in melhor.items():
        c, d = refs.get(m, (None, {}))
        ident = d.get("identidade") or {}
        fps = _taxa(ident.get("fps"))
        oculta = c is None or _vitrine.oculta(proj, c)
        out.append({"id": m, "nome": d.get("nome") or "", "tipo": d.get("tipo") or "", "nota": round(nota, 4),
                    "t": round(t, 3), "q": int(round(t * float(fps))) if fps else None, "tc": _rotulo(tc_mais(ident.get("tc") or "", int(round(t * float(fps))), fps))
                    if fps else "", "mora": None if oculta else _rel(proj, Path(c).parent), "oculta": oculta})
    return out


def _carta_do_caminho(caminho: str) -> projeto.Projeto:
    from .navegador import caminho_aceito, carta_de
    p = caminho_aceito(caminho)
    raiz = carta_de(p.parent if p.is_file() else p)
    if raiz is None:
        raise projeto.CartaErro("abra uma Carta para procurar nela")
    return projeto.abrir(raiz)


def procurar_frase_na_carta(caminho: str, frase: str) -> dict:
    return procurar_frase(_carta_do_caminho(caminho), frase)


def procurar_parecidos_na_carta(caminho: str, linha_id: str) -> dict:
    """Do item sincronizado, a imagem dele."""
    from . import itens as _itens
    proj = _carta_do_caminho(caminho)
    it = {d["id"]: d for _, d in _itens.todos(proj)}.get(linha_id)
    midia = ((it or {}).get("imagem") or {}).get("midia") or linha_id
    return procurar_parecidos(proj, midia)
