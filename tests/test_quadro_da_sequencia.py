"""O quadro da sequência que vai ao Premiere (autor, 2026-11-30): o curta 1920×1080 do Avid chegou 2048×1080 — o
tamanho da 1ª câmera (2K DCI). O ARRASTO chamava `importar_timeline` sem `quadro` e o do projeto do Avid, guardado no
item da Carta, não era lido; a sequência-molde do Premiere (`createNewSequenceFromClips` do 1º clipe de imagem)
ficava com o tamanho dele, calada."""

import inspect

from cicloassist.carta import arrasto_saida
from cicloassist.carta import importar_premiere as IP


def test_o_quadro_do_projeto_do_avid_vale_sem_o_pedido():
    q, origem = IP.quadro_da_sequencia({"quadro": [1920, 1080]}, None)
    assert q == (1920, 1080) and origem["fonte"] == "projeto do Media Composer"


def test_o_pedido_vence_o_item():
    q, origem = IP.quadro_da_sequencia({"quadro": [1920, 1080]}, (3840, 2160))
    assert q == (3840, 2160) and origem["fonte"] == "pedido"


def test_sem_quadro_e_dito_que_veio_do_primeiro_clipe():
    for item in ({}, {"quadro": None}, {"quadro": [0, 0]}, {"quadro": ["x", 1]}):
        q, origem = IP.quadro_da_sequencia(item, None)
        assert q is None and origem["fonte"] == "1º clipe de imagem" and "Media Composer" in origem["aviso"]


def test_a_escrita_recebe_o_quadro_resolvido_em_todo_caminho():
    fonte = inspect.getsource(IP.importar_timeline)
    assert fonte.index("quadro_da_sequencia(item, quadro)") < fonte.index("_ep.escrever_timeline(")
    assert "quadro=quadro" in fonte[fonte.index("_ep.escrever_timeline("):]


def test_o_arrasto_deixa_o_quadro_no_diario():
    assert '"quadro": rel.get("quadro")' in inspect.getsource(arrasto_saida)
