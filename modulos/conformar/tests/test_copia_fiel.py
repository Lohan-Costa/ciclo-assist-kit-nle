"""A CÓPIA FIEL do efeito do Avid (Carta → MC, autor 2026-11-28) e o nome do offline que a bin aceita.

Rodar:

    .venv/bin/python tests/test_copia_fiel.py        (Windows: .venv-win/Scripts/python)

- o leitor da bin guarda o nó do efeito como o MC o gravou (`bruto`: sem o render e sem o de dentro);
- recriado (`merge.efeito_de_bruto`) ele é IGUAL ao guardado — inclusive o AudioSuite (o `ASPIPlugin` pede o arquivo);
- o escritor põe os guardados em volta do clipe, o de dentro primeiro (`translate._com_brutos`);
- ⛔ o nome do offline que o MacRoman não grava não PULA mais o master (o plano virava vazio: 4 na PRODA_CORTE).
Usa a PRODA_CORTE.02 da bin `03_OC_EDIT VALENDO.avb` (a mídia de teste do Conformar); sem ela, pula.
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "motor"), str(RAIZ), str(RAIZ / "tests")]

import avb  # noqa: E402

from avb_bin import segmentos as S  # noqa: E402
from avb_export import translate as T  # noqa: E402
from avb_export.media_bin import nome_para_bin  # noqa: E402
from avb_export.merge import _para_json, efeito_de_bruto, serialize  # noqa: E402
from casos import amostras  # noqa: E402

casos, falhas = 0, []


def ok(nome, obtido, esperado):
    global casos
    casos += 1
    passou = obtido == esperado
    print(f"  {'✓' if passou else '✗'} {nome}" + ("" if passou else f": {obtido!r} ≠ {esperado!r}"))
    if not passou:
        falhas.append(nome)


def _sem_o_de_dentro(spec: dict) -> dict:
    """O nó serializado sem o que a cópia troca: a duração, a taxa e o componente das faixas."""
    props = dict(spec["__props__"])
    for k in ("length", "edit_rate"):
        props.pop(k, None)
    tr = props.get("tracks") or {}
    itens = tr.get("__items__") or tr.get("__list__") or []
    for faixa in itens:
        faixa["__props__"]["component"] = None
    return props


def main() -> int:
    ok("o nome lido duas vezes volta ao certo (…)", nome_para_bin("DopplerCarâ\x80¦chedHorn"), "DopplerCar…chedHorn")
    ok("…e o acento", nome_para_bin("PATÃ\x83O DRONE"), "PATÃO DRONE")
    ok("o que o MacRoman não grava vira _ (o master entra)", nome_para_bin("1¼ volta"), "1_ volta")
    ok("o nome bom não muda", nome_para_bin("PRODUCAO-A - PRAIA 03-04 001"), "PRODUCAO-A - PRAIA 03-04 001")

    e = T._com_brutos({"efeitos_brutos": ["fora", "dentro"]}, ("clip", "h", 0, 10, 1), 10)
    ok("os guardados em volta do clipe, o de dentro primeiro", (e[0], e[1], e[2][1], e[2][2][0]),
       ("bruto", "fora", "dentro", "clip"))

    base = amostras()
    avb_ = base / "02 PROJETOS AVID" / "PRODUCAO-A" / "03_OC_EDIT VALENDO.avb" if base else None
    if not (avb_ and avb_.is_file()):
        print(f"  (pulou a PRODA: sem {avb_})")
    else:
        with avb.open(str(avb_)) as f:
            seq = next(m for m in f.content.mobs if m.name == "PRODA_CORTE.02")
            r = S.ler_timeline(f, seq)
        brutos = {}
        for s in r["segments"]:
            for ef in s.get("effects") or []:
                if ef.get("bruto"):
                    brutos.setdefault(ef["name"], []).append(ef["bruto"])
        print("    guardados:", {k: len(v) for k, v in brutos.items()})
        ok("a PRODA guarda o AudioSuite, a cor e o estabilizador",
           {"EFF_AUDIO_AS_PLUG_IN", "EFF2_RGB_COLOR_CORRECTION", "EFF2_STABILIZE"} <= set(brutos), True)
        ok("sem o render da origem", all(b["__props__"].get("precomputed") is None
                                         for v in brutos.values() for b in v), True)
        novo = avb.open()
        for nome, v in sorted(brutos.items()):
            te = efeito_de_bruto(novo, v[0], None, 48, (24000, 1001))
            ok(f"{nome}: recriado IGUAL ao guardado", _sem_o_de_dentro(_para_json(serialize(te))), _sem_o_de_dentro(v[0]))
            ok(f"{nome}: com a duração do plano", te.length, 48)
    print(f"{casos - len(falhas)}/{casos} casos")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
