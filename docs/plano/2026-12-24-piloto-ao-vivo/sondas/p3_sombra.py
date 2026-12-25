"""P3 (sombra): o app abre e fecha o Media Composer; o olho (outro processo) só LÊ a tela. Depois, compara.

    python p3_sombra.py rodar <projeto> --pasta <fora do Git>     # mexe o mouse; F12 para
    python p3_sombra.py comparar --pasta <a mesma>

O JSONL traz o texto da tela inteira: a pasta é fora do repositório; no Git só entra o resumo.
"""
import argparse, json, subprocess, sys, time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
FAMILIA = next(p for p in AQUI.parents if (p / "piloto" / "catalogos").is_dir())
sys.path[:0] = [str(RAIZ), str(AQUI)]


def rodar(projeto, pasta):
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    from cicloassist import janela
    from cicloassist.avid import abrir as A, avisos
    from cicloassist.piloto import maos
    if A.aberto():
        raise SystemExit("o Media Composer já está aberto: a sombra abre e fecha o dela; feche-o antes")
    pasta.mkdir(parents=True, exist_ok=True)
    parar = pasta / "parar"
    parar.unlink(missing_ok=True)
    gestos, vistos = [], []

    def anotar(nome, original):
        def f(hwnd, *a):
            jan = next(((t, r) for h, t, r in janela.janelas(A.EXE) if h == hwnd), ("?", None))
            gestos.append({"t": time.time(), "gesto": nome, "args": [str(x) if isinstance(x, str) else x for x in a],
                           "titulo": jan[0], "ret": jan[1]})
            return original(hwnd, *a)
        return f
    for nome in ("clicar", "msg_clicar", "tecla", "digitar"):
        setattr(maos, nome, anotar(nome, getattr(maos, nome)))
    reconhecer = avisos.reconhecer

    def com_nota(img, titulo, entradas, contexto=""):
        e = reconhecer(img, titulo, entradas, contexto)
        vistos.append({"t": time.time(), "titulo": titulo, "nome": e and e.nome, "tamanho": [img.shape[1], img.shape[0]]})
        return e
    avisos.reconhecer = com_nota
    olho = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(AQUI / "p3_olho.ps1"),
                             "-Saida", str(pasta / "olho.jsonl"), "-Parar", str(parar)], creationflags=0x08000000)
    fases, erro = [], ""
    try:
        time.sleep(4)                                       # o OCR aquece antes
        for fase, fazer in (("abrir", lambda: A.abrir(projeto, "", lambda *a: None)), ("fechar", lambda: A.fechar(lambda *a: None))):
            t = time.time()
            r = fazer()
            fases.append({"fase": fase, "de": t, "ate": time.time(), "resultado": str(r)[:400]})
            print(fase, round(time.time() - t, 1), "s", r)
            time.sleep(1.5)
    except Exception as e:  # noqa: BLE001
        erro = f"{type(e).__name__}: {e}"
        fases.append({"fase": fase, "de": t, "ate": time.time(), "resultado": "ERRO " + erro})
        print("❌", erro)
    finally:
        parar.write_text("x")
        try:
            olho.wait(15)
        except subprocess.TimeoutExpired:
            olho.kill()
    (pasta / "app.json").write_text(json.dumps({"gestos": gestos, "vistos": vistos, "fases": fases}, ensure_ascii=False, indent=1),
                                    encoding="utf-8")
    return 1 if erro else 0


#: os avisos de abertura do MC 24.6 que o catálogo do PILOTO não tem com texto (o do app os conhece pela foto): lidos na
#: rodada 2; valem só para esta sonda. (nome, tamanho, clique, botão, todos os botões, corpo)
EXTRAS = [
    ("trial (extra)", (538, 423), (469, 397), "Continue", ["Quit", "Continue"],
     "Activation You have days remaining in your trial period. Please select one of the following options Electronic Activation "
     "Activate with Avid Link I want to activate my software using Avid Link. Hardware Key Requires a USB dongle I want to use a "
     "dongle to activate my software. Trial I want to continue running the trial. The trial expires in days. Media Composer First "
     "I want to run as Media Composer First"),
    ("licença: internet, 2ª variante (extra)", (626, 120), (223, 92), "OK", ["OK", "Go to Avid Support"],
     "In order to continue, you must connect to the internet to maintain your license"),
]


def catalogo(olho):
    cat = olho.catalogos(str(FAMILIA / "piloto" / "catalogos"))
    for nome, wh, clique, botao, todos, corpo in EXTRAS:
        cat.append({"nome": nome, "clique": clique, "_wh": wh, "_botao": olho.norm(botao),
                    "_todos": [olho.norm(b) for b in todos], "_corpo": [w for w in olho.norm(corpo) if len(w) > 2]})
    return cat


def placar(app, opinioes):
    """Cada resposta do app a um aviso × o que o olho apontou na mesma janela; e o que ele apontou sem aviso nenhum."""
    avisos = [g for g in app["gestos"] if g["titulo"].strip() != "Select Project" and g["gesto"] != "digitar" and g["ret"]]
    donos = {}                          # cada leitura é do aviso mais PERTO no tempo: as janelas se sobrepõem na tela
    for i, o in enumerate(opinioes):
        perto = [(abs(o["foto"] - g["t"]), j) for j, g in enumerate(avisos)
                 if g["ret"][0] <= o["x"] <= g["ret"][2] and g["ret"][1] <= o["y"] <= g["ret"][3] and abs(o["foto"] - g["t"]) < 6]
        if perto:
            donos[i] = min(perto)[1]
    casos = []
    for j, g in enumerate(avisos):
        o = next((opinioes[i] for i, d in donos.items() if d == j), None)
        caso = {"aviso": g["titulo"], "app": g["gesto"], "olho": o and o["nome"]}
        if o:
            caso["pronto_depois_do_app_s"] = round(o["pronto"] - g["t"], 2)
            if "clicar" in g["gesto"]:
                caso["distancia_px"] = max(abs(o["x"] - g["args"][0]), abs(o["y"] - g["args"][1]))
        casos.append(caso)
    return {"avisos": casos, "apontou_sem_aviso": [o for i, o in enumerate(opinioes) if i not in donos]}


def comparar(pasta):
    import olho
    cat = catalogo(olho)
    app = json.loads((pasta / "app.json").read_text(encoding="utf-8"))
    linhas = [json.loads(x) for x in open(pasta / "olho.jsonl", encoding="utf-8")]
    fim = next((x for x in linhas if x.get("fim")), {})
    leituras = [x for x in linhas if "l" in x]
    print("erros do olho:", [x["erro"] for x in linhas if "erro" in x][:3], "|", len(leituras), "leituras |", fim)
    atraso = sorted(x["pronto"] - x["mudou"] for x in leituras)
    if atraso:
        print(f"da mudança à leitura pronta: mediana {atraso[len(atraso) // 2]:.2f} s, máx. {atraso[-1]:.2f} s")
    t0 = app["fases"][0]["de"]
    for f in app["fases"]:
        print(f"  {f['de'] - t0:6.1f}–{f['ate'] - t0:5.1f} {f['fase']}: {f['resultado'][:160]}")
    for g in app["gestos"]:
        print(f"  {g['t'] - t0:6.1f} APP  {g['gesto']} {g['args']} em {g['titulo']!r} {g['ret']}")
    antes = None
    for v in app["vistos"]:
        if (v["titulo"], v["nome"]) != antes:
            antes = (v["titulo"], v["nome"])
            print(f"  {v['t'] - t0:6.1f} foto {v['titulo']!r} {v['tamanho']} → {v['nome']}")
    antes, opinioes = {}, []
    for x in leituras:
        m = x.get("monitor", 0)
        o = olho.olhar(x, cat)
        agora = o and (o[1], int(o[2]), int(o[3]))
        if o:
            opinioes.append({"nome": o[1], "x": int(o[2]), "y": int(o[3]), "foto": x["foto"], "pronto": x["pronto"]})
        if agora != antes.get(m):
            print(f"  {x['foto'] - t0:6.1f} OLHO monitor {m} {agora} (pronto {x['pronto'] - t0:.1f}; mudou {x['mudou'] - t0:.1f})")
            antes[m] = agora
    p = placar(app, opinioes)
    print(json.dumps(p, ensure_ascii=False, indent=1))
    (pasta / "resumo.json").write_text(json.dumps(
        {**p, "leituras": len(leituras), "da_mudanca_a_leitura_s": atraso and [round(atraso[len(atraso) // 2], 2), round(atraso[-1], 2)],
         "sonda": fim}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


ap = argparse.ArgumentParser()
ap.add_argument("acao", choices=["rodar", "comparar"])
ap.add_argument("projeto", nargs="?", default="LAB_WINDOWS")
ap.add_argument("--pasta", required=True, type=Path)
a = ap.parse_args()
raise SystemExit(rodar(a.projeto, a.pasta) if a.acao == "rodar" else comparar(a.pasta))
