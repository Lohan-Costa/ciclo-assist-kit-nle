"""P1: o olho (texto) contra o catálogo por foto (`vigia_comum.reconhecer`). Uso: comparar.py <raiz da família> <jsonl>… [--sem-foto]"""
import json, os, sys, time
from collections import Counter
raiz = sys.argv[1]; sys.path[:0] = [os.path.join(raiz, "piloto"), os.path.dirname(os.path.abspath(__file__))]
import olho
cat = olho.catalogos(os.path.join(raiz, "piloto", "catalogos"))
fotos = {}
if "--sem-foto" not in sys.argv:
    from piloto import vigia_comum as V
    for app in ("avid", "premiere"):
        fotos[app] = V.carregar_catalogo(os.path.join(raiz, "piloto", "catalogos", app))
c = Counter(); ms = []; ver = []
for a in [x for x in sys.argv[2:] if x.endswith("jsonl")]:
    for lin in open(a, encoding="utf-8"):
        r = json.loads(lin)
        if "erro" in r: c["ilegivel"] += 1; continue
        t = time.time(); o = olho.olhar(r, cat); ms.append((time.time() - t) * 1000)
        f = next((x for l in fotos.values() if (x := V.reconhecer(r["f"], l))), None) if fotos else None
        fn = f and f["nome"]; on = o and o[1]
        if o and f and "clique" in f:
            sx, sy = f["_escala"]; d = max(abs(o[2] - f["clique"][0] * sx), abs(o[3] - f["clique"][1] * sy))
            k = "os dois, mesmo ponto" if d <= 12 else "PONTO DIFERENTE"
        elif o: k = "só o olho"
        elif f: k = "só a foto" + (" (esperar)" if f.get("esperar") else "")
        else: k = "nenhum"
        c[k] += 1
        if k not in ("nenhum", "os dois, mesmo ponto"): ver.append((k, on, fn, r["w"], r["h"], r["f"], o and (int(o[2]), int(o[3]))))
print(dict(c), "regra ms mediana", sorted(ms)[len(ms) // 2] if ms else None)
g = Counter((v[0], v[1], v[2], v[3], v[4]) for v in ver)
for k, n in g.most_common(40): print(n, k, next(os.path.relpath(v[5], raiz) for v in ver if v[:5] == k), next(v[6] for v in ver if v[:5] == k))
