"""Os avisos conhecidos do Media Composer (`avid/avisos.py`): o catálogo, o reconhecimento e o que ele RECUSA.

As fotos de referência foram tiradas pelo `PrintWindow` na abertura real do MC 24.6 Ultimate (Windows, trial, 2026-11-30).
"""

import sys

import numpy as np
import pytest

from cicloassist.avid import avisos as A


@pytest.fixture(scope="module")
def cat():
    return A.catalogo()


def test_catalogo_tem_os_tres_da_abertura_com_foto(cat):
    nomes = {e.nome: e for e in cat}
    for n in ("licenca_trial", "licenca_internet", "teclado_ativar"):
        assert n in nomes, n
        ref = nomes[n].foto()
        assert ref is not None and ref.shape == (nomes[n].altura, nomes[n].largura)
        assert nomes[n].clique and all(0 < f < 1 for f in nomes[n].clique)


def test_cada_referencia_se_reconhece(cat):
    for e in cat:
        assert A.reconhecer(e.foto(), e.titulo, cat) is e


def test_titulo_diferente_nao_reconhece(cat):
    e = next(x for x in cat if x.nome == "licenca_internet")
    assert A.reconhecer(e.foto(), "Leave the application?", cat) is None


def test_mesma_janela_em_outra_escala_de_monitor_reconhece(cat):
    e = next(x for x in cat if x.nome == "licenca_trial")
    maior = A._no_tamanho(e.foto(), int(e.largura * 1.25), int(e.altura * 1.25))
    assert A.reconhecer(maior, e.titulo, cat) is e


def test_escala_fora_do_monitor_e_recusada(cat):
    """⛔ O piloto da família clicou no vazio por 10 min com um aviso que 'batia' a 0,64 (2026-10-13)."""
    e = next(x for x in cat if x.nome == "teclado_ativar")
    menor = A._no_tamanho(e.foto(), int(e.largura * 0.64), int(e.altura * 0.64))
    assert A.reconhecer(menor, e.titulo, cat) is None


def test_outra_janela_do_mesmo_titulo_nao_reconhece(cat):
    """O título "AvidMediaComposer" é também o da barra de carregar: o conteúdo decide."""
    e = next(x for x in cat if x.nome == "teclado_ativar")
    barra = np.full_like(e.foto(), 40)
    assert A.reconhecer(barra, e.titulo, cat) is None


def test_aviso_parecido_nao_passa_por_leave():
    """Fotos reais: o "Effect does not apply. [OK]" batia com o "Leave the application?" (quase tudo é o mesmo fundo escuro,
    diferença média 13,7 < 14) e levava o clique do Leave (achado no piloto da família, 2026-12-24)."""
    from pathlib import Path
    pasta = Path(__file__).with_name("avisos_reais")
    leave, outro = np.load(pasta / "leave_203x113.npy"), np.load(pasta / "effect_does_not_apply_249x141.npy")
    e = A.Entrada("sair", "Avid Media Composer", 203, 113, (0.3, 0.78), "Leave", _foto=leave)
    assert A.diferenca(outro, leave) < e.limite                        # a média sozinha se engana
    assert A.reconhecer(outro, e.titulo, [e]) is None
    maior = A._no_tamanho(leave, 254, 141)                             # o Leave de verdade, a 125 %
    assert A.reconhecer(maior, e.titulo, [e]) is e


def test_cada_aviso_com_clique_se_reconhece_nas_escalas_de_monitor(cat):
    for e in cat:
        if e.clique is None:
            continue
        for escala in (0.8, 1.25):
            img = A._no_tamanho(e.foto(), round(e.largura * escala), round(e.altura * escala))
            assert A.reconhecer(img, e.titulo, cat) is e, (e.nome, escala)


def test_so_quando_vale_so_no_contexto(cat):
    e = A.Entrada("sair", "Leave the application?", 10, 10, (0.5, 0.5), "Leave", so_quando="fechar",
                  _foto=np.zeros((60, 100), np.uint8))
    img = np.zeros((60, 100), np.uint8)
    assert A.reconhecer(img, "Leave the application?", [e], "abrir") is None
    assert A.reconhecer(img, "Leave the application?", [e], "fechar") is e


def test_a_foto_da_janela_nao_muda_o_ctypes_compartilhado():
    """⛔ Os tipos declarados no `ctypes.windll` vazavam para o `piloto/tela.py`: a foto da tela quebrou (OverflowError)."""
    import ctypes
    import sys
    if sys.platform != "win32":
        pytest.skip("só Windows")
    antes = (ctypes.windll.gdi32.CreateCompatibleDC.argtypes, ctypes.windll.gdi32.BitBlt.argtypes)
    A.foto_da_janela(ctypes.windll.user32.GetDesktopWindow())
    assert (ctypes.windll.gdi32.CreateCompatibleDC.argtypes, ctypes.windll.gdi32.BitBlt.argtypes) == antes


@pytest.mark.parametrize("titulo, projeto", [
    ("Avid Media Composer  - desktop", "desktop"),
    ("Avid Media Composer Ultimate  - PRODUCAO-A", "PRODUCAO-A"),     # a edição no título (24.6 Ultimate, trial)
    ("Avid Media Composer Ultimate", ""),
    ("AvidMediaComposer", ""),
])
def test_projeto_do_titulo_aceita_a_edicao(titulo, projeto):
    from cicloassist.avid import abrir
    assert abrir.projeto_do_titulo(titulo) == projeto


def test_os_seis_da_abertura_no_catalogo(cat):
    assert {"licenca_trial", "licenca_internet", "teclado_ativar", "volume_nao_montado", "progresso_lendo",
            "bin_na_lixeira"} <= {e.nome for e in cat}


def test_a_vigia_para_junto_da_operacao(monkeypatch):
    """⛔ A regra da família: nada age na máquina depois que a operação termina."""
    import sys
    chamadas = []
    monkeypatch.setattr(A, "resolver", lambda contexto="", relatar=None, taxa="": chamadas.append(contexto) or [])
    monkeypatch.setattr(A, "modal_desconhecido", lambda entradas=None, contexto="": None)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(A.Vigia, "_ler_taxa", staticmethod(lambda: "23.98"))
    with A.vigiando("teste") as v:
        import time
        time.sleep(0.3)
    n = len(chamadas)
    time.sleep(1.0)
    assert not v._thread.is_alive() and len(chamadas) == n and n >= 1


def test_a_vigia_diz_o_desconhecido_com_a_foto(monkeypatch, tmp_path):
    import sys
    import time
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(A.Vigia, "_ler_taxa", staticmethod(lambda: "23.98"))
    monkeypatch.setattr(A, "resolver", lambda contexto="", relatar=None, taxa="": [])
    monkeypatch.setattr(A, "modal_desconhecido", lambda entradas=None, contexto="": (42, "Avid Media Composer",
                                                                                      np.full((100, 300), 90, np.uint8)))
    monkeypatch.setenv("CICLOASSIST_DADOS", str(tmp_path))
    A._desconhecidas_guardadas.clear()
    ditos = []
    with A.Vigia("teste", lambda f, *a: ditos.append(f), intervalo=0.1) as v:
        fim = time.monotonic() + 5
        while not v.desconhecido and time.monotonic() < fim:
            time.sleep(0.1)
    assert v.desconhecido and v.desconhecido["foto"].endswith(".bmp") and v.desconhecido["tamanho"] == "300x100"
    assert ditos and "não conhece" in ditos[0]


def test_a_barra_de_carregar_com_texto_nao_vira_aviso_desconhecido(monkeypatch, tmp_path):
    """A barra "Reading 'Ciclo Media Settings'" (402×125, MC 21.12, 2026-12-02) tem o título do aviso de teclado e,
    com texto, passava do filtro da foto vazia: virava "aviso DESCONHECIDO" a cada abertura. A forma a separa; o
    aviso de verdade (518×190) e o "Avid Media Composer" de projeto repetido (389×117) seguem guardados."""
    import sys
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("CICLOASSIST_DADOS", str(tmp_path))
    A._desconhecidas_guardadas.clear()
    janelas = [(1, "AvidMediaComposer", (0, 0, 402, 125)), (2, "AvidMediaComposer", (0, 0, 518, 190)),
               (3, "Avid Media Composer", (0, 0, 389, 117))]
    monkeypatch.setattr(A, "_candidatas", lambda: janelas)
    monkeypatch.setattr(A, "catalogo", lambda: [])
    monkeypatch.setattr(A, "foto_da_janela", lambda h: np.tile(np.arange(0, 250, 10, dtype=np.uint8), (60, 8)))
    monkeypatch.setattr(A, "reconhecer", lambda *a, **k: None)
    monkeypatch.setattr(A._janela, "habilitada", lambda h: True)
    A._sem_nome_desde.clear()
    relogio = [100.0]
    monkeypatch.setattr(A.time, "monotonic", lambda: relogio[0])
    A.resolver("abrir")
    assert not A._desconhecidas_guardadas                    # acabou de aparecer: pode estar no meio do desenho
    relogio[0] += A.PERSISTE_S
    A.resolver("abrir")
    assert sorted(A._desconhecidas_guardadas) == [2, 3]


def test_o_aviso_meio_desenhado_nao_vira_desconhecido(monkeypatch, tmp_path):
    """2 de 6 aberturas (MC 24.6, 2026-12-24): o trial fotografado antes de terminar de desenhar era guardado como
    desconhecido e reconhecido 0,4 s depois. E o mesmo número de janela, reusado, recomeça a contagem."""
    import sys
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("CICLOASSIST_DADOS", str(tmp_path))
    A._desconhecidas_guardadas.clear()
    A._sem_nome_desde.clear()
    relogio, nome = [100.0], [None]
    trial = A.Entrada("trial", "Avid Media Composer", 389, 117, None, "esperar")
    monkeypatch.setattr(A.time, "monotonic", lambda: relogio[0])
    monkeypatch.setattr(A, "_candidatas", lambda: [(7, "Avid Media Composer", (0, 0, 389, 117))])
    monkeypatch.setattr(A, "catalogo", lambda: [])
    monkeypatch.setattr(A, "foto_da_janela", lambda h: np.tile(np.arange(0, 250, 10, dtype=np.uint8), (60, 8)))
    monkeypatch.setattr(A, "reconhecer", lambda *a, **k: nome[0])
    monkeypatch.setattr(A._janela, "habilitada", lambda h: True)
    for passo, conhecido in ((0, None), (0.4, trial), (0.4, None), (0.9, None)):
        relogio[0] += passo
        nome[0] = conhecido
        A.resolver("abrir")
    assert not A._desconhecidas_guardadas
    relogio[0] += 0.2
    A.resolver("abrir")
    assert list(A._desconhecidas_guardadas) == [7]


@pytest.mark.parametrize("num, den, drop, esperado", [
    (24000, 1001, False, "23.98"), (24, 1, False, "24"), (25, 1, False, "25"),
    (30000, 1001, True, "29.97 DF"), (30000, 1001, False, "29.97 NDF"), (30, 1, False, "30 NDF"),
    (50, 1, False, ""), (60000, 1001, False, ""),          # a lista do Audio Start-Time Options não tem: fica para o editor
])
def test_a_taxa_do_projeto_como_a_lista_escreve(num, den, drop, esperado):
    assert A.taxa_da_lista(num, den, drop) == esperado
    if esperado:
        assert esperado in A.ITENS_DA_TAXA


def test_o_start_time_se_reconhece_so_pelo_titulo(cat):
    e = next(x for x in cat if x.nome == "audio_start_time")
    assert e.so_titulo and e.especial == "taxa_do_projeto"
    assert A.reconhecer(np.zeros((10, 10), np.uint8), "Audio Start-Time Options", cat) is e


def test_sem_a_taxa_o_start_time_fica_para_o_editor(monkeypatch):
    monkeypatch.setattr(A._janela, "focar", lambda h: pytest.fail("não devia tocar na janela"))
    assert A._responder_start_time(1, (0, 0, 382, 239), "", None) is False
    assert A._responder_start_time(1, (0, 0, 382, 239), "59.94", None) is False


# `socorro._modal` lê as janelas do Windows (habilitada/popup); no Mac o modal é achado por outro caminho
@pytest.mark.skipif(sys.platform != "win32", reason="Windows")
def test_bins_soltas_nao_sao_modal_ao_abrir_o_projeto(monkeypatch):
    """⛔ MEDIDO (2026-12-02, MC 21.12, PRODUCAO-A): com a principal ainda desabilitada (carregando), a "Bins.21"
    solta virava o modal inesperado e o abrir chamava o agente do piloto em toda abertura. O aviso de verdade segue."""
    from cicloassist.avid import socorro
    jan = [(10, "Avid Media Composer Ultimate  - PRODUCAO-A", (0, 0, 1920, 1040)),
           (21, "Bins.21", (137, 27, 618, 323)), (22, "Timeline", (0, 600, 900, 900))]
    monkeypatch.setattr(socorro._janela, "janelas", lambda exe: list(jan))
    monkeypatch.setattr(socorro._janela, "escolher_principal", lambda j, t: 10)
    monkeypatch.setattr(socorro._janela, "habilitada", lambda h: h != 10)
    monkeypatch.setattr(socorro._janela, "e_popup", lambda h: False)
    assert socorro._modal() is None
    jan.append((30, "Avid Media Composer", (700, 450, 1089, 567)))     # o de projeto repetido, 389×117
    assert socorro._modal()[0] == 30
