"""O "Importar para o Media Composer" da Carta (`carta/importar_avid.py`): o que não precisa do MC."""
from __future__ import annotations

from cicloassist.carta import importar_avid as I


def test_o_nome_da_bin_nova_sem_o_que_o_disco_recusa():
    assert I.nome_de_bin_nova(" PRODA/CORTE: v2 ") == "PRODA CORTE v2"
    assert I.nome_de_bin_nova("...") == ""
    assert len(I.nome_de_bin_nova("x" * 200)) == 80


def test_as_bins_do_app_ficam_fora_da_lista():
    assert I._DO_APP.match("CARTA ABERTA · 222135/CARTA ABERTA · 222135_SEQ.avb")      # as de antes de 30/11
    assert I._DO_APP.match("CARTA ABERTA - 222135/CARTA ABERTA - 222135_SEQ.avb")
    assert I._DO_APP.match("CARTA ABERTA ENVELOPES.avb")
    assert not I._DO_APP.match("CARTA DESTINO C4.avb")
    assert not I._DO_APP.match("MONTAGEM/CARTA ABERTA · notas.avb")


def test_o_importar_roda_em_segundo_plano_e_conta_o_andamento(monkeypatch):
    import threading
    import time
    solta = threading.Event()

    def falso(raiz, item_id, bin_rel="", nova="", progresso=None):
        progresso("montando as bins")
        solta.wait(5)
        return {"bin": nova + ".avb"}

    monkeypatch.setattr(I, "importar", falso)
    t = I.comecar("/r", "x", nova="NOVA", depois=lambda r: {"bin": r["bin"], "ok_do_diario": True})
    for _ in range(50):
        if I.andamento(t).get("etapa") == "montando as bins":
            break
        time.sleep(0.02)
    assert I.andamento(t)["fase"] == "trabalhando" and I.andamento(t)["etapa"] == "montando as bins"
    solta.set()
    for _ in range(100):
        if I.andamento(t)["fase"] != "trabalhando":
            break
        time.sleep(0.02)
    assert I.andamento(t)["resultado"] == {"bin": "NOVA.avb", "ok_do_diario": True}
    assert I.andamento("nao-existe")["fase"] == "erro"


def test_o_online_vem_da_montagem_sem_perguntar_ao_mc():
    """2026-11-28: o `completar` perguntava ao MC master por master (~75 s nos 106 da PRODA). A montagem já diz quais
    deixou online; só a fonte de teste (sem a lista) ainda pergunta."""
    from types import SimpleNamespace as N
    from cicloassist.carta import arrasto_saida as A

    class MC:
        perguntas = 0

        def colunas_do_mob(self, _mid):
            MC.perguntas += 1
            return {"Drive": "SSD"}

        def _chamar(self, *_a, **_k):
            return N(body=N(volume_name=["SSD"]))

    mids = [N(mob_id="a", nome="A"), N(mob_id="b", nome="B")]
    assert A.online_da_montagem(MC(), mids, {"montagem": {"online_api": ["a"]}}) == {"a"}
    assert MC.perguntas == 0


def test_a_pasta_de_trabalho_no_mc_e_so_ascii():
    """⛔ MC 24.6 Windows: com o "·" no caminho da bin todo LinkFile falhava ("Bin not found", 2026-11-30)."""
    from cicloassist.carta import arrasto_saida as S
    assert S.PREFIXO_DE_TRABALHO.isascii()


def test_o_master_linkado_leva_o_nome_da_carta():
    """2026-12-10 (autor): sem a OP-Atom o MC linka o convertido e nomeia o master do jeito dele ("A001_…" do MP4); o
    nome da Carta vai pela API, só onde difere, e a lista volta com o nome novo (o que se esconde é por nome)."""
    from cicloassist.avid.mcapi import ItemDeBin
    from cicloassist.carta import arrasto_saida as A

    class MC:
        feitas: list = []

        def _chamar(self, metodo, **k):
            MC.feitas.append((metodo, k["mob_id"], k["column"]["column_value"]))

    mids = [ItemDeBin("A001_03170256_C002", "a", False), ItemDeBin("PRODUCAO-A - 05-04 C4 P1-T001", "b", False),
            ItemDeBin("a001_03170214_C001", "c", False)]
    f = {"montagem": {"nomes_api": {"a": "a001_03170256_C002", "b": "PRODUCAO-A - 05-04 C4 P1-T001"}}}
    novos = A.renomear_pela_carta(MC(), mids, f)
    assert MC.feitas == [("SetMobInfo", "a", "a001_03170256_C002")]
    assert [i.nome for i in novos] == ["a001_03170256_C002", "PRODUCAO-A - 05-04 C4 P1-T001", "a001_03170214_C001"]
    assert A.renomear_pela_carta(MC(), mids, {}) == mids          # sem a montagem (a fonte de teste): nada muda


def test_o_nome_que_o_mc_recusa_nao_derruba_a_importacao():
    """Revisão de 10/12: o `SetMobInfo` corria sem rede ANTES do `CopyBinItems` — um erro do MC no renomear (cosmético)
    deixava a bin do editor vazia. Agora o master fica com o nome dele e o relatório diz."""
    from cicloassist.avid.mcapi import ItemDeBin
    from cicloassist.carta import arrasto_saida as A

    class MC:
        def _chamar(self, metodo, **k):
            if k["mob_id"] == "a":
                raise RuntimeError("bin travada")

    mids = [ItemDeBin("A001_X", "a", False), ItemDeBin("SOM_Y", "b", False)]
    f = {"montagem": {"nomes_api": {"a": "a001_x", "b": "som_y"}}}
    novos = A.renomear_pela_carta(MC(), mids, f)
    assert [i.nome for i in novos] == ["A001_X", "som_y"]
    assert f["nomes_nao_trocados"] == [{"nome": "A001_X", "carta": "a001_x", "erro": "bin travada"}]
