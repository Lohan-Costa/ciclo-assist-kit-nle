"""Trocar um arquivo por outro (`os.replace`) quando alguém pode estar LENDO o destino.

⛔ MEDIDO no Windows (2026-12-24): com o destino aberto para leitura por outra thread (ou outra máquina), o `os.replace`
levanta `PermissionError` (WinError 5, às vezes 32) e a gravação se perdia: mover e criar juntos na Carta falhou em 3 de
4 rodadas. No macOS a troca passa sempre. A leitura dura milissegundos: tenta de novo por um prazo curto e, se o arquivo
segue preso, o erro sobe como antes.
"""
from __future__ import annotations

import os
import time

PRAZO_S = 2.0


def trocar(origem, destino, prazo: float = PRAZO_S) -> None:
    fim, espera = time.monotonic() + prazo, 0.005
    while True:
        try:
            os.replace(origem, destino)
            return
        except PermissionError:
            if os.name != "nt" or time.monotonic() >= fim:
                raise
        time.sleep(espera)
        espera = min(espera * 2, 0.1)
