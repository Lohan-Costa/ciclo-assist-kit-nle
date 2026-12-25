"""Etapa B das três versões da mídia (plano `docs/plano/2026-12-10-tres-versoes-da-midia/`): o MERGED do Premiere sobre a
forma CONVERTIDA — MP4 + WAV POLIFÔNICO.

O Premiere importa o WAV de N canais com UM `Media` mono por canal (`StreamNumber`) e um clipe por canal no master; o
componente do canal k do merged é a cópia desse master com o grupo de canais em DIAGONAL (só o vetor k mapeado — banco
`protocolos/prproj/estruturas.md` §6). O sintoma do erro é o canal 1 em todas as trilhas, ou o passo 2.

O caso real é a "cena 04" levada da Carta ao Premiere 26.0.2 (Mac) em convertidos e SALVA PELO PREMIERE (v08, 10/12):
kit `MIDIAS DE TESTES/3 CONJUNTOS DOS APPS/_CICLO ASSIST/carta_aberta/c3-timeline-do-premiere/`. Sem o kit, PULA."""

import gzip
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from cicloassist.carta import merged_prproj as MP

KIT = "c3-timeline-do-premiere/cena 04 - merged sobre WAV polifonico (v08).prproj"


def _kit() -> Path | None:
    for d in Path(__file__).resolve().parents:
        f = d / "MIDIAS DE TESTES" / "3 CONJUNTOS DOS APPS" / "_CICLO ASSIST" / "carta_aberta" / KIT
        if f.is_file():
            return f
    return None


def _master_de_wav(n: int) -> tuple[ET.Element, dict]:
    """Um MasterClip como o Premiere grava o WAV de `n` canais: n AudioClips e o grupo "per-source" (i, 0)."""
    objs = []
    mc = ET.Element("MasterClip", {"ObjectUID": "mc"})
    clips = ET.SubElement(mc, "Clips")
    grp = ET.Element("ClipChannelGroupVectorSerializer", {"ObjectID": "g"})
    vets = ET.SubElement(grp, "ClipChannelVectors")
    for i in range(n):
        ac = ET.Element("AudioClip", {"ObjectID": f"ac{i}"})
        ET.SubElement(clips, "Clip", {"Index": str(i), "ObjectRef": f"ac{i}"})
        cs = ET.Element("ClipChannelSerializer", {"ObjectID": f"cs{i}"})
        ET.SubElement(cs, "SourceClipIndex").text = str(i)
        ET.SubElement(cs, "mSourceChannelIndex").text = "0"
        vec = ET.Element("ClipChannelVectorSerializer", {"ObjectID": f"v{i}"})
        ET.SubElement(ET.SubElement(vec, "ClipChannels"), "ClipChannelItem", {"Index": "0", "ObjectRef": f"cs{i}"})
        ET.SubElement(vets, "ClipChannelVectorItem", {"Index": str(i), "ObjectRef": f"v{i}"})
        objs += [ac, cs, vec]
    ET.SubElement(mc, "AudioClipChannelGroups", {"ObjectRef": "g"})
    objs += [mc, grp]
    return mc, {MP._chave(e): e for e in objs}


def test_o_master_do_wav_inteiro_toca_o_primeiro_clipe():
    mc, por = _master_de_wav(5)
    ac, i = MP.clipe_vivo(mc, por)
    assert (MP._chave(ac), i) == ("ac0", 0)


def test_a_diagonal_deixa_vivo_so_o_canal_do_componente():
    mc, por = _master_de_wav(5)
    MP._diagonal(mc, por, 3)
    ac, i = MP.clipe_vivo(mc, por)
    assert (MP._chave(ac), i) == ("ac3", 3)
    mapeados = [cs.findtext("SourceClipIndex") for cs in MP._vetores(mc, por)]
    assert mapeados == [MP.NAO_MAPEADO] * 3 + ["3", MP.NAO_MAPEADO]


@pytest.fixture(scope="module")
def v08():
    k = _kit()
    if k is None:
        pytest.skip("sem o kit da C3 (MIDIAS DE TESTES/…/carta_aberta/c3-timeline-do-premiere)")
    R = ET.fromstring(gzip.open(k).read())
    return R, {MP._chave(e): e for e in R if MP._chave(e)}


def _media(src: ET.Element, por: dict) -> tuple[str, int]:
    med = por[src.find(".//Media").get("ObjectURef")]
    caminho = med.findtext("ActualMediaFilePath") or med.findtext("FilePath") or ""
    return caminho.rsplit("/", 1)[-1], int(med.findtext("StreamNumber") or 0)


def test_cada_trilha_do_merged_toca_o_seu_canal_do_wav(v08):
    """Depois de o PREMIERE abrir e regravar: A1 → canal 0 … A5 → canal 4, nos 4 merged (20 peças)."""
    R, por = v08
    seq = next(e for e in R if e.tag == "Sequence" and e.findtext("Name") == "cena 04")
    pecas = 0
    for tg in seq.iter("TrackGroup"):
        g = por.get(tg.find("Second").get("ObjectRef")) if tg.find("Second") is not None else None
        if g is None or g.tag != "AudioTrackGroup":
            continue
        for t in g.find("./TrackGroup/Tracks"):
            k = int(t.get("Index"))
            tr = por[t.get("ObjectURef")]
            for ti in tr.findall("./ClipTrack/ClipItems/TrackItems/TrackItem"):
                sc = por[por[ti.get("ObjectRef")].find("./ClipTrackItem/SubClip").get("ObjectRef")]
                ac = por[sc.find("Clip").get("ObjectRef")]
                arq, canal = _media(por[ac.find("./Clip/Source").get("ObjectRef")], por)
                if not arq.upper().endswith(".WAV"):
                    continue
                comp = por[sc.find("MasterClip").get("ObjectURef")]
                vivo, i = MP.clipe_vivo(comp, por)
                assert (canal, int(sc.findtext("OrigChGrp")), i) == (k, k, k), (arq, k)
                pecas += 1
    assert pecas == 20


def test_o_merged_ja_no_projeto_e_lido_pelo_canal_vivo(v08):
    """Reimportar não pode tocar o canal 1 em todas as trilhas: `merged_existentes` lê o clipe VIVO de cada canal."""
    R, por = v08
    wav = [v for k, v in MP.merged_existentes(R, por).items() if k[2] and k[2][0][0].endswith(".wav")]
    assert len(wav) == 4
    for m in wav:
        assert [g for _uid, _ac, g in m["canais"]] == [0, 1, 2, 3, 4]



def _separa(mc, por, vivo):
    MP._diagonal(mc, por, vivo)
    MP._conferir_diagonal(mc, por, vivo)


def test_o_canal_que_a_diagonal_nao_separa_vai_pela_midia_nativa():
    """Revisão de 10/12: master sem grupo de canais (ou com menos vetores que o canal) ficava com o mapa de antes e
    tocava o canal 1 em todas as trilhas, contado como merged. Agora é `CartaErro` (o merged vai para `merged_fora`)."""
    mc, por = _master_de_wav(3)
    _separa(mc, por, 2)                                       # com o grupo: separa
    mc, por = _master_de_wav(3)
    mc.remove(mc.find("AudioClipChannelGroups"))
    with pytest.raises(MP.CartaErro):
        _separa(mc, por, 2)
    mc, por = _master_de_wav(2)
    with pytest.raises(MP.CartaErro):
        _separa(mc, por, 4)                                   # o canal 5 de um WAV de 2
