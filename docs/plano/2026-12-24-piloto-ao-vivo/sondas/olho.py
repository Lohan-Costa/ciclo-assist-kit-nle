"""P1: o olho que só LÊ. Recebe o JSONL do `lote.swift` e diz, por foto: qual diálogo do catálogo é e onde clicaria.
Texto do corpo (nos dois sentidos) + botão achado por palavra inteira + geometria da foto de referência. Dúvida = None."""
import json, os, re, sys, unicodedata
from difflib import SequenceMatcher

HOMO = str.maketrans("ОКАСЕНРТХМВ", "OKACEHPTXMB")                 # o Vision devolve "ОK" com O cirílico
def norm(t):
    t = unicodedata.normalize("NFKD", t.translate(HOMO)).encode("ascii", "ignore").decode().lower().replace("'", "")
    return ["ok" if w == "0k" else w for w in re.sub(r"[^a-z0-9]+", " ", t).split()]    # o OCR do Windows lê "OK" como "0K"
def igual(a, b):
    return a == b or (len(a) > 4 and len(b) > 4 and SequenceMatcher(None, a, b).ratio() >= 0.8)

def catalogos(raiz):
    from PIL import Image
    saida = []
    for app in ("avid", "premiere"):
        p = os.path.join(raiz, app)
        for it in json.load(open(os.path.join(p, "catalogo.json"), encoding="utf-8")):
            corpo = re.sub(r"\[[^\]]*\]", " ", it["texto"].split(" — ")[0])
            it["_corpo"] = [w for w in norm(corpo) if len(w) > 2]
            it["_wh"] = Image.open(os.path.join(p, it["foto"])).size
            b = [x for x in re.findall(r"\[([^\]]+)\]", it["texto"]) if norm(x)]
            alvo = " ".join(norm(it["acao_em_palavras"].split("(")[0].split(" — ")[0]))
            it["_botao"] = next((norm(x) for x in b if " ".join(norm(x)) == alvo), None)
            it["_todos"] = [norm(x) for x in b]
            saida.append(it)
    return saida

def palavras(r):
    out = []
    for l in r.get("l", []):
        ps = [(n, w[1:]) for w in l[6] for n in norm(w[0])]
        out.append(ps)
    return out

def botoes(linhas, nome, todos):
    """Ocorrências do rótulo; "Yes" dentro de "Yes To All" e palavra no meio de frase não contam."""
    achados = []
    for ps in linhas:
        ns = [p[0] for p in ps]
        rotulos = [w for b in todos for w in b]
        if sum(len(n) for n in ns if not any(igual(n, w) for w in rotulos)) > 3:                       # a linha tem mais que botões: é frase
            continue
        for i in range(len(ns) - len(nome) + 1):
            if not all(igual(p, q) for p, q in zip(ns[i:i + len(nome)], nome)):   # "agaln" = "again"
                continue
            if any(len(b) > len(nome) and b[:len(nome)] == nome and ns[i:i + len(b)] == b for b in todos):
                continue
            cx = [p[1] for p in ps[i:i + len(nome)]]
            achados.append(((min(c[0] for c in cx) + max(c[2] for c in cx)) / 2,
                            (min(c[1] for c in cx) + max(c[3] for c in cx)) / 2))
    return achados

def olhar(r, cat, minimo=0.85):
    linhas = palavras(r); melhor = []
    for it in cat:
        if not it["_botao"] or "clique" not in it or len(it["_corpo"]) < 2:
            continue
        W, H = it["_wh"]; bx, by = it["clique"]
        for (x, y) in botoes(linhas, it["_botao"], it["_todos"]):
            for e in (1.0, 0.8, 1.25):
                x0, y0 = x - bx * e - 8, y - by * e - 8
                x1, y1 = x0 + W * e + 16, y0 + H * e + 16
                dentro = [n for ps in linhas for n, c in ps
                          if x0 <= (c[0] + c[2]) / 2 <= x1 and y0 <= (c[1] + c[3]) / 2 <= y1 and len(n) > 2]
                ida = sum(any(igual(w, d) for d in dentro) for w in it["_corpo"]) / len(it["_corpo"])
                conhecido = it["_corpo"] + [w for b in it["_todos"] for w in b] + ["avid", "media", "composer"]
                volta = sum(any(igual(d, w) for w in conhecido) for d in dentro) / max(1, len(dentro))
                if ida >= minimo and volta >= 0.7:
                    melhor.append((round(ida + volta, 3), it["nome"], x, y, it))
    if not melhor:
        return None
    melhor.sort(key=lambda m: -m[0]); m = melhor[0]
    if any((abs(o[2] - m[2]) > 15 or abs(o[3] - m[3]) > 15) for o in melhor):
        return None                                               # dois lugares possíveis = não age
    return m
