"""Ensinar um AVISO do Media Composer ao catálogo do app (`cicloassist/avid/avisos_do_mc/`).

    python tools/aprender_aviso_do_mc.py --titulo "Avid Media Composer" --nome licenca_internet --clique 0.356 0.767 --acao OK
    python tools/aprender_aviso_do_mc.py --bmp foto.bmp --titulo AvidMediaComposer --nome ... --clique fx fy --acao "..."
    python tools/aprender_aviso_do_mc.py --novos          # lista as fotos guardadas de avisos DESCONHECIDOS

Ao vivo (sem `--bmp`): a janela do MC com aquele título que está na tela agora é fotografada pelo mesmo método do
produto (`avisos.foto_da_janela`, PrintWindow) — a referência tem de ser tirada ASSIM, não por foto da tela (as do
catálogo do piloto da família foram tiradas de jeitos diferentes e não comparam). `--bmp`: uma foto de JANELA em BMP
de 24 bits (`piloto.olhos.fotografar`). O clique é a FRAÇÃO da janela (x, y) do botão.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402

from cicloassist.avid import avisos  # noqa: E402


def ler_bmp(caminho: str) -> np.ndarray:
    """BMP de 24 bits (de baixo para cima, como o `PrintWindow` do piloto grava) → cinza uint8, a mesma conta do app."""
    b = Path(caminho).read_bytes()
    inicio = struct.unpack_from("<I", b, 10)[0]
    w, h = struct.unpack_from("<ii", b, 18)
    bits = struct.unpack_from("<H", b, 28)[0]
    if bits != 24:
        raise SystemExit(f"esperava BMP de 24 bits, veio {bits}")
    linha = (abs(w) * 3 + 3) & ~3
    px = np.frombuffer(b, np.uint8, linha * abs(h), inicio).reshape(abs(h), linha)[:, : abs(w) * 3]
    bgr = px.reshape(abs(h), abs(w), 3).astype(np.float32)
    if h > 0:
        bgr = bgr[::-1]
    return (bgr[:, :, 2] * 0.299 + bgr[:, :, 1] * 0.587 + bgr[:, :, 0] * 0.114).astype(np.uint8)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--titulo")
    ap.add_argument("--nome")
    ap.add_argument("--clique", nargs=2, type=float)
    ap.add_argument("--acao", default="")
    ap.add_argument("--so-quando", default="")
    ap.add_argument("--limite", type=float, default=14.0)
    ap.add_argument("--bmp")
    ap.add_argument("--novos", action="store_true")
    ap.add_argument("--nle", choices=["mc", "premiere"], default="mc")
    ap.add_argument("--especial", default="", help="decisao (a vigia não escolhe, avisa) · taxa_do_projeto")
    a = ap.parse_args()
    if a.novos:
        from cicloassist.servico import config  # noqa: PLC0415
        for f in sorted((config.pasta() / "piloto" / "avisos_novos").glob("*.bmp")):
            print(f)
        return 0
    if a.nle == "premiere":
        from cicloassist.nle.premiere import avisos as _pr  # noqa: PLC0415
        avisos.PASTA = _pr.PASTA
    if a.bmp:
        img = ler_bmp(a.bmp)
        avisos.PASTA.mkdir(exist_ok=True)
        np.save(avisos.PASTA / f"{a.nome}.npy", img)
        cat = avisos.PASTA / "catalogo.json"
        dados = [d for d in (json.loads(cat.read_text(encoding="utf-8")) if cat.is_file() else []) if d["nome"] != a.nome]
        dados.append({"nome": a.nome, "titulo": a.titulo, "largura": img.shape[1], "altura": img.shape[0],
                      "clique": a.clique, "acao": a.acao, "limite": a.limite, "so_quando": a.so_quando,
                      "especial": a.especial,
                      "aprendido": time.strftime("%Y-%m-%d")})
        cat.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
        print("aprendido de", a.bmp, img.shape)
        return 0
    h = next((h for h, t, _r in avisos._janela.janelas(avisos.EXE) if t.strip() == (a.titulo or "").strip()), 0)
    if not h:
        print("nenhuma janela do MC com esse título na tela")
        return 1
    e = avisos.aprender(h, a.nome, tuple(a.clique) if a.clique else None, a.acao, a.so_quando, a.limite)
    print("aprendido ao vivo:", e.nome, e.largura, "x", e.altura)
    return 0


if __name__ == "__main__":
    sys.exit(main())
