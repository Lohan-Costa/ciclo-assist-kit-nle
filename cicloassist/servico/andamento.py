"""O ANDAMENTO: as tarefas de toda operação da Carta e o botão de PÂNICO (autor, 2026-11-29: "a barra pode ser boa
mesmo quando for uma operação quase instantânea, porque se ela demorar, algo está errado; se for crescendo é lentidão
mas está indo; se travar é o feedback que travou — e precisamos de um botão de pânico para cancelar envios travados ou
que estão no meio"; proposta `docs/plano/2026-11-29-origem-barra-porta/`).

O desenho: a rota continua respondendo no FIM (a janela e os agentes que já a chamam não mudam); o pedido leva um
`tarefa` (um id que quem chama escolhe) e, enquanto espera, quem chamou pergunta `/carta/tarefa`. Quem faz o trabalho
relata pela tarefa DESTA thread (`passo`), sem mudar assinatura nenhuma, e confere o cancelamento nos pontos seguros
(`conferir`): entre um master e outro, entre itens, entre os passos de um import. O que já entrou fica, e é dito.

⛔ Sem fração não há porcentagem (o 0 % parado é a imagem do travamento — CLAUDE.md, o cartão do portão): `de` vazio =
só o relógio e a etapa. ⛔ O passo que roda DENTRO do NLE não se interrompe: o cancelamento vale no passo seguinte, e
a tarefa diz `cancelando`.
"""

from __future__ import annotations

import re
import threading
import time
from contextlib import contextmanager

#: quantas tarefas terminadas ficam para quem pergunta tarde (a janela que voltou, o agente que demorou)
GUARDAR = 50
#: um id que quem chama escolhe: curto e sem nada que vire caminho
_ID = re.compile(r"^[A-Za-z0-9_-]{6,64}$")


class Cancelada(Exception):
    """O editor (ou o agente) apertou Cancelar: o trabalho para no ponto seguro em que está."""


class Tarefa:
    def __init__(self, id_: str, titulo: str) -> None:
        self.id, self.titulo = id_, titulo
        self.inicio = self.ultimo_avanco = time.time()
        self.etapa, self.feito, self.de = "", 0, None
        self.estado = "andando"        # andando · cancelando · pronta · cancelada · erro
        self.motivo = ""
        self._cancelar = threading.Event()

    def foto(self) -> dict:
        agora = time.time()
        return {"id": self.id, "titulo": self.titulo, "estado": self.estado, "etapa": self.etapa, "feito": self.feito,
                "de": self.de, "fracao": (round(self.feito / self.de, 4) if self.de else None),
                "segundos": round(agora - self.inicio, 1), "parada_ha": round(agora - self.ultimo_avanco, 1),
                "motivo": self.motivo}


_trava = threading.Lock()
_tarefas: dict[str, Tarefa] = {}
_local = threading.local()


def andando() -> list[str]:
    """Os títulos das tarefas que ainda não terminaram (a janela pergunta antes de fechar)."""
    with _trava:
        return [t.titulo for t in _tarefas.values() if t.estado in ("andando", "cancelando")]


def atual() -> Tarefa | None:
    return getattr(_local, "tarefa", None)


@contextmanager
def rodando(id_: str | None, titulo: str):
    """A tarefa `id_` enquanto o bloco roda (sem id: nada é registrado, e `passo`/`conferir` não fazem nada). Sai como
    `pronta`, `cancelada` (a `Cancelada` é engolida aqui: quem chama vê `t.estado`) ou `erro` (a exceção segue)."""
    if not id_ or not _ID.match(str(id_)):
        yield None
        return
    t = Tarefa(str(id_), titulo)
    with _trava:
        _tarefas[t.id] = t
        terminadas = [k for k, v in _tarefas.items() if v.estado in ("pronta", "cancelada", "erro")]
        for k in terminadas[:-GUARDAR] if len(terminadas) > GUARDAR else []:
            _tarefas.pop(k, None)
    anterior = atual()
    _local.tarefa = t
    try:
        yield t
        t.estado = "cancelada" if t._cancelar.is_set() else "pronta"
    except Cancelada:
        t.estado = "cancelada"
    except Exception as e:
        t.estado, t.motivo = "erro", str(e)
        raise
    finally:
        t.ultimo_avanco = time.time()
        _local.tarefa = anterior


def passo(etapa: str | None = None, feito: int | None = None, de: int | None = None,
          tarefa: Tarefa | None = None) -> None:
    """Relata o andamento da tarefa desta thread (sem tarefa: nada). `tarefa`: a de OUTRA thread — o vigia que mede de
    fora enquanto a thread da tarefa está presa numa chamada (o `importSequences`, `nle/premiere/headless.py`)."""
    t = tarefa if tarefa is not None else atual()
    if t is None:
        return
    if etapa is not None and etapa != t.etapa:
        t.etapa = etapa
    if de is not None:
        t.de = de
    if feito is not None:
        t.feito = feito
    t.ultimo_avanco = time.time()


def conferir() -> None:
    """Um PONTO SEGURO: se o Cancelar foi apertado, para aqui (`Cancelada`)."""
    t = atual()
    if t is not None and t._cancelar.is_set():
        raise Cancelada(t.etapa)


def cancelada() -> bool:
    t = atual()
    return t is not None and t._cancelar.is_set()


def cancelar(id_: str) -> dict | None:
    with _trava:
        t = _tarefas.get(str(id_))
    if t is None:
        return None
    if t.estado in ("andando", "cancelando"):
        t._cancelar.set()
        t.estado = "cancelando"
    return t.foto()


def foto(id_: str) -> dict | None:
    with _trava:
        t = _tarefas.get(str(id_))
    return t.foto() if t else None


def todas() -> list[dict]:
    with _trava:
        return [t.foto() for t in _tarefas.values()]


# ── a JANELA DE ESPERA por cima do NLE (autor, 2026-11-29: "a espera do Premiere parece travada — uma janela por cima
#    com o progresso") ─────────────────────────────────────────────────────────────────────────────────────────────
#: a tarefa que a janela mostra agora (uma de cada vez: o turno do NLE é um só)
_em_espera: Tarefa | None = None


@contextmanager
def espera(tarefa: Tarefa | None, titulo: str):
    """Enquanto o bloco roda (o passo que prende o NLE), a janela de espera mostra a `tarefa` com `titulo`; no fim ela
    some. Sem tarefa, ou sem o app (navegador, testes): nada. ⛔ A janela é cortesia: nunca derruba o trabalho."""
    global _em_espera
    if tarefa is None:
        yield
        return
    from . import aplicativo
    tarefa.titulo_da_espera = titulo
    _em_espera = tarefa
    try:
        aplicativo.chamar("--espera")
    except Exception:  # noqa: BLE001
        pass
    try:
        yield
    finally:
        if _em_espera is tarefa:
            _em_espera = None
        try:
            aplicativo.chamar("--espera-fim")
        except Exception:  # noqa: BLE001
            pass


#: quanto tempo o ERRO fica na janela por cima do NLE (o editor está olhando o NLE, não a Carta)
ERRO_NA_TELA_S = 20.0


def avisar_erro(titulo: str, motivo: str, segundos: float = ERRO_NA_TELA_S) -> None:
    """Mostra o ERRO na janela por cima do NLE por `segundos` (2026-12-09: a timeline arrastada para o Premiere 2026
    falhou depois de importar a mídia e o editor não viu nada — o motivo só saía na faixa da Carta, atrás do Premiere,
    e a janela de espera só abre num passo posterior). Sem o app: nada. ⛔ Cortesia: nunca derruba quem chama."""
    global _em_espera
    t = Tarefa("erro" + str(int(time.time() * 1000)), titulo)
    t.estado, t.motivo, t.titulo_da_espera = "erro", motivo, titulo
    _em_espera = t
    from . import aplicativo
    try:
        aplicativo.chamar("--espera")
    except Exception:  # noqa: BLE001
        return

    def _fechar() -> None:
        global _em_espera
        time.sleep(segundos)
        if _em_espera is t:
            _em_espera = None
            try:
                aplicativo.chamar("--espera-fim")
            except Exception:  # noqa: BLE001
                pass
    threading.Thread(target=_fechar, name="erro-na-tela", daemon=True).start()


def em_espera() -> dict | None:
    t = _em_espera
    if t is None:
        return None
    return {**t.foto(), "titulo_da_espera": getattr(t, "titulo_da_espera", t.titulo)}
