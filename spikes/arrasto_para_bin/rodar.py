"""Spike da Carta bilateral (2026-11-27, Mac): arrastar de OUTRO programa para a bin do MC. Resultado no banco
(`plugins/avid-panel-sdk/arrastar.md`, "Arrastar DE FORA para a bin do MC"): o XML do MobID é recusado, o .avb é
ignorado, o AAF entra na bin onde se soltou. ⛔ Mexe o mouse (piloto; F12 para). A bin de destino e o MC na tela.

    swiftc -O spikes/arrasto_para_bin/origem.swift -o "$SAIDA_SPIKE/origem"
    SAIDA_SPIKE=... python rodar.py "<mobID do arrasto>|''" <x,y da bin> <rótulo> ["<json>"|''] ["<arquivo>"]
"""
import os, sys, time, subprocess
sys.path.insert(0, "/Volumes/SSD/PROGRAMAS COM CLAUDE/piloto")
from piloto import maos, olhos
from PIL import Image
S = os.environ.get('SAIDA_SPIKE', '/tmp')  # pasta FORA do SSD: o binário compilado e as fotos
mob, alvo, nome = sys.argv[1], tuple(map(int, sys.argv[2].split(","))), sys.argv[3]
extra = sys.argv[4:6]
log = open(f"{S}/{nome}.log", "w")
p = subprocess.Popen([f"{S}/origem", mob, "1500", "200", *extra], stdout=log, stderr=subprocess.STDOUT)
try:
    time.sleep(2.5)
    js = [j for j in olhos.janelas("origem") if "ORIGEM" in j["titulo"]]
    assert js, "janela de origem não apareceu"
    x0, y0, x1, y1 = js[0]["ret"]; cx, cy = (x0 + x1) // 2, (y0 + y1) // 2 + 10
    print("origem", js[0]["ret"])
    mc = subprocess.run(["pgrep", "-x", "AvidMediaComposer"], capture_output=True, text=True).stdout.split()[0]
    subprocess.run(["osascript", "-e", f'tell application "System Events" to set frontmost of (first process whose unix id is {mc}) to true'])
    time.sleep(1.5)
    subprocess.run(["osascript", "-e", f'tell application "System Events" to set frontmost of (first process whose unix id is {p.pid}) to true'])
    time.sleep(1.2)
    # a janela de cima no ponto de soltar tem de ser do MC (janelas() vem da frente para trás)
    sob = next((j for j in olhos.janelas() if j["ret"][0] <= alvo[0] < j["ret"][2] and j["ret"][1] <= alvo[1] < j["ret"][3]
                and j.get("camada", 0) == 0), None)
    print("sob o alvo:", sob and (sob["dono"], sob["titulo"]))
    assert sob and "Avid" in sob["dono"], "outra janela cobre o alvo — não solto"
    n = subprocess.run('lsappinfo info -only name "$(lsappinfo front)"', shell=True, capture_output=True, text=True).stdout
    print("frente:", n.strip()); assert "origem" in n.lower(), n
    maos.arrastar(cx, cy, alvo[0], alvo[1], passos=40, pausa=0.03)
    time.sleep(3)
    f = olhos.foto_da_tela(S, nome); Image.open(f).resize((1280, 720)).save(f"{S}/{nome}_p.png"); print(f)
finally:
    p.terminate(); log.close()
    print(open(f"{S}/{nome}.log").read())
    print("terminal:", maos.devolver_ao_terminal())
