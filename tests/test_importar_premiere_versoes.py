"""O "Importar para o Premiere" nas versões ANTIGAS (2026-11-29, o teste do autor no 23.6 e no 26.0.2).

Medido no 23.6.0 (Mac): o item "Arquivo offline" que a Carta escreve (o formato do 26.0.2) faz o `importSequences`
responder ok e NÃO trazer nada — 91 → 91 clipes, nem a timeline, nem os merged, nem os subclipes. O mesmo C04 sem o
offline entrou inteiro (a timeline, 15 merged, 1 subclipe, o marker)."""

import inspect

from cicloassist.carta import importar_premiere as IP


def test_o_offline_no_lugar_so_onde_foi_medido():
    assert IP.offline_no_lugar("26.0.2")              # medido em 2026-11-25
    assert IP.offline_no_lugar("27.1.0")
    assert IP.offline_no_lugar("23.6.0")              # 2026-11-29: com os campos do 23 (`_campos_da_versao`), entra
    assert not IP.offline_no_lugar("25.6.5")          # ⬜ não medido: vai o caminho conhecido
    assert not IP.offline_no_lugar("")


def test_a_escrita_recebe_a_versao_do_premiere_para_o_offline():
    fonte = inspect.getsource(IP.importar_timeline)
    assert 'com_offline=offline_no_lugar(rel["premiere"])' in fonte


def test_ok_sem_a_sequencia_e_erro_dito():
    fonte = inspect.getsource(IP.importar_timeline)
    assert "SEQUENCIA_NAO_VEIO" in fonte
    frase = IP.SEQUENCIA_NAO_VEIO.format(versao="23.6.0", nome="C04")
    assert "23.6.0" in frase and "C04" in frase and "não trouxe" in frase


def test_os_campos_do_offline_seguem_a_versao_do_projeto():
    """O "Arquivo offline" que o 23.6 grava (pilotado, 2026-11-29) × o do gerador do 26: só VideoStream e
    AudioComponentChain mudam de campos."""
    import xml.etree.ElementTree as ET
    from cicloassist.carta import entrega_prproj as E
    vs = ET.fromstring('<VideoStream Version="19"><OriginalColorSpace>{}</OriginalColorSpace></VideoStream>')
    E._campos_da_versao(vs)
    assert vs.find("OriginalColorSpace") is None
    assert [vs.findtext(c) for c in ("InputLUTSpecified", "OverriddenColorSpace", "SelectedColorSpace")] == \
        ["false", "{}", "{}"]
    novo = ET.fromstring('<VideoStream Version="22"><OriginalColorSpace>{}</OriginalColorSpace></VideoStream>')
    E._campos_da_versao(novo)
    assert novo.find("OriginalColorSpace") is not None and novo.find("InputLUTID") is None
    ac = ET.fromstring('<AudioComponentChain Version="3"/>')
    E._campos_da_versao(ac)
    assert (ac.findtext("AutomationMode"), ac.findtext("FrameRate")) == ("1", "5292000")


def test_a_cross_dissolve_do_23_e_o_molde_da_dissolve():
    """No 23.6 a Cross Dissolve se chama "ADBE Cross Dissolve" (no 26, "AE.AE_Impact_Dissolve"): o molde montado pelo
    23.6 estava na cópia e não era achado — o fade do título do CORTE ficava "sem molde" (2026-11-29)."""
    import xml.etree.ElementTree as ET
    from cicloassist.carta import entrega_prproj as E
    R = ET.fromstring(
        '<PremiereData><VideoTransitionTrackItem ObjectID="9" Version="5"><TransitionTrackItem>'
        '<MatchName>ADBE Cross Dissolve</MatchName><HasOutgoingClip>true</HasOutgoingClip>'
        '<HasIncomingClip>true</HasIncomingClip></TransitionTrackItem></VideoTransitionTrackItem></PremiereData>')
    assert list(E._moldes_de_transicao(R)) == ["V"]
