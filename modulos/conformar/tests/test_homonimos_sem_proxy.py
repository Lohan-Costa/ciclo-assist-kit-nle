"""Dois sons (ou imagens paradas) de MESMO nome e conteúdo diferente viram empate do editor (2026-12-10).

Rodar:

    .venv/bin/python tests/test_homonimos_sem_proxy.py        (Windows: .venv-win/Scripts/python)

Achado na revisão de código de 10/12: em 22/11 a confirmação visual do empate (o quadro do DAILY × o de cada
candidato) foi colada também em `prproj/originais.pelo_nome`, onde não há daily nenhum — ela usava `proxy_existe`,
`proxy` e `px`, que ali não existem. O som direto com dois homônimos diferentes nas pastas indicadas derrubava o
relink com NameError em vez de ir para a revisão (memória "empate no casamento é do editor").
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "motor")]

from prproj import originais as O  # noqa: E402


def _indice():
    return {O._CHAVE_NOME + "local-3-005.wav": ["/A/LOCAL-3-005.WAV", "/B/LOCAL-3-005.WAV"]}


def test_dois_homonimos_diferentes_ficam_para_o_editor():
    with mock.patch.object(O, "_impressao", lambda c: c):          # conteúdos diferentes
        bons, copias = O.pelo_nome("Y:/x/LOCAL-3-005.WAV", _indice())
    assert sorted(bons) == ["/A/LOCAL-3-005.WAV", "/B/LOCAL-3-005.WAV"] and copias == []


def test_relocar_sons_com_homonimos_da_candidatos():
    segs = [{"is_audio": True, "media_ref": {"local_path": "Y:/x/LOCAL-3-005.WAV"}}]
    with mock.patch.object(O, "_impressao", lambda c: c):
        r = O.relocar_sons(segs, _indice())
    assert r["Y:/x/LOCAL-3-005.WAV"] == {"candidatos": ["/A/LOCAL-3-005.WAV", "/B/LOCAL-3-005.WAV"]}, r


if __name__ == "__main__":
    for t in [test_dois_homonimos_diferentes_ficam_para_o_editor, test_relocar_sons_com_homonimos_da_candidatos]:
        t()
        print("ok", t.__name__)
    sys.exit(0)
