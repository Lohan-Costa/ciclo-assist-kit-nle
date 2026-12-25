"""O cursor do Ciclo Assist (`piloto/cursor.py`): o movimento com ease in/out, o desenho, e que ele não age nos testes."""

import numpy as np

from cicloassist.piloto import cursor as C


def test_suavizar_e_ease_in_out():
    assert C.suavizar(0) == 0 and C.suavizar(1) == 1 and abs(C.suavizar(0.5) - 0.5) < 1e-9
    # devagar no começo e no fim, rápido no meio (pedido do autor: "não seria um mouse se movendo linearmente")
    assert C.suavizar(0.1) < 0.1 and C.suavizar(0.9) > 0.9
    assert C.suavizar(0.55) - C.suavizar(0.45) > C.suavizar(0.1) - C.suavizar(0.0)


def test_o_trajeto_chega_exato_e_freia():
    pts = C.trajeto((400, 300), (1500, 300))
    assert pts[-1] == (1500, 300)
    passos = [b[0] - a[0] for a, b in zip([(400, 300)] + pts, pts)]
    n = len(passos)
    assert max(passos[n // 2 - 2:n // 2 + 2]) > 3 * max(passos[:2]) and max(passos[n // 2 - 2:n // 2 + 2]) > 3 * max(passos[-2:])


def test_a_duracao_cresce_com_a_distancia_e_tem_teto():
    assert C.duracao((0, 0), (0, 0)) == 0
    assert C.duracao((0, 0), (100, 0)) < C.duracao((0, 0), (1000, 0)) <= 0.85


def test_o_desenho_e_pre_multiplicado_e_tem_a_seta():
    img = C.desenhar(None, 0)
    assert img.shape == (C.TAMANHO[1], C.TAMANHO[0], 4) and img.dtype == np.uint8
    assert (img[..., :3].max(axis=2) <= img[..., 3]).all()                 # BGR ≤ alfa: pré-multiplicado
    assert img[C.PONTA[1] + 8, C.PONTA[0] + 3, 3] > 200                    # opaco dentro da seta


def test_nos_testes_o_cursor_nao_age():
    assert not C.ligado()
    C.ir(10, 10)            # não sobe janela nem thread
    assert C._thread is None


def test_a_entrada_amplia_passa_um_pouco_e_assenta():
    n = C.QUADROS_DE_ENTRADA
    escalas = [C.entrar_escala(i / n) for i in range(0, n + 1)]
    assert abs(escalas[0] - 0.35) < 1e-9 and abs(escalas[-1] - 1.0) < 1e-9
    assert max(escalas) > 1.02                      # o leve passo além (dá vida) …
    assert max(escalas) < 1.12                      # … sem exagero


def test_escalar_mantem_a_ponta_no_lugar():
    img = C.desenhar(None, 0)
    menor = C.escalar(img, 0.5)
    assert menor[C.PONTA[1] + 2, C.PONTA[0] + 1, 3] > 100        # a ponta continua onde aponta
    assert menor[..., 3].sum() < img[..., 3].sum() * 0.5


def test_o_gesto_que_passou_nao_toca_depois(monkeypatch):
    """Autor, 2026-12-24: o cursor aparecia indo clicar quando a tela já era outra. O clique saiu sem ele: descarta."""
    monkeypatch.setattr(C, "ligado", lambda: True)
    monkeypatch.setattr(C, "_subir", lambda: None)            # um cursor que ainda está nascendo
    monkeypatch.setattr(C, "ESPERA_S", 0.01)
    fila = C.queue.Queue()
    monkeypatch.setattr(C, "_fila", fila)
    C.clicar(10, 10)
    assert fila.get_nowait()[5].is_set()


def test_a_parte_cara_do_desenho_e_feita_uma_vez():
    C.desenhar(None, 0)
    antes = C._camadas.cache_info().misses
    for k in range(9):
        C.desenhar(None, k / 8)
    assert C._camadas.cache_info().misses == antes
