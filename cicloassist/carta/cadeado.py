"""O cadeado de uma bin da Carta: quem abre primeiro edita, os outros leem (proposta 2026-11-28-bin-com-cadeado).

`CENA 07.cartabin` + `CENA 07.cartalck`, lado a lado, como o `.binlck` do Media Composer e o `.prlck` do Premiere
Productions (decisão do autor): o editor que vê uma bin presa sabe ir lá e apagar o cadeado à mão — e isso LIBERA.

⛔ NÃO é a trava do sistema (em SMB ela não é confiável: banco `banco-de-midias-compartilhado.md` §4). É um arquivo
NOSSO, criado só se ainda não existir (`O_CREAT | O_EXCL` — medido no NAS por SMB: 4 processos ao mesmo tempo, 30 de
30 rodadas com um vencedor só).

⭐ Ninguém compara relógios. Quem tem o cadeado RENOVA (soma 1 no contador, a cada `RENOVAR_S`); quem olha de fora
guarda, no SEU relógio, quando viu o contador mudar pela última vez — parado por `PARADO_S`, a bin pode ser
assumida. A hora gravada (`desde`) só aparece na frase.

⭐ Um ciclo de `CONFERIR_S` (autor, 2026-11-28) para tudo o que é CONFERIR: quem tem o cadeado lê se ele ainda é seu
(assumido ou apagado à mão = perdeu, e a janela avisa na hora); a renovação, que é GRAVAÇÃO (~80 ms no NAS), é só a
cada minuto — o prazo de parado é de 30 min, e 20 bins abertas custariam 20 gravações a cada 5 s.
"""

from __future__ import annotations

import datetime
import getpass
import json
import os
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .projeto import PARCIAL, maquina

SUFIXO = ".cartalck"
#: o PEDIDO de quem quer a bin, ao lado do cadeado (autor, 2026-11-29): o dono vê no ciclo e libera ou mantém
SUFIXO_PEDIDO = ".cartapedido"
#: parado depois de 2 min sem renovação (autor, 2026-11-29: "o prazo é para o programa que fechou sem ninguém avisar";
#  era 30 min). Com o app aberto a bin nunca fica parada: ele renova a cada `RENOVAR_S`. Nos testes, pela variável.
PARADO_S = float(os.environ.get("CICLO_CARTA_PARADO_S", 2 * 60))
CONFERIR_S = 5.0
RENOVAR_S = 30.0
#: depois de assumir, espera e relê: dois assumindo juntos, fica um
ESPERA_AO_ASSUMIR_S = 1.0


def do_arquivo(bin_: str | Path) -> Path:
    """O cadeado mora AO LADO da bin, com o mesmo nome: `CENA 07.cartabin` → `CENA 07.cartalck`."""
    b = Path(bin_)
    return b.with_name(b.name[: -len(b.suffix)] + SUFIXO) if b.suffix else b.with_name(b.name + SUFIXO)


def ler(bin_: str | Path) -> dict | None:
    """O que o cadeado diz (quem, máquina, desde, n, token), ou None se a bin está livre. Ilegível = não é livre: um
    arquivo de cadeado que não se lê (sendo gravado agora, ou estragado) é tratado como de alguém sem nome."""
    arq = do_arquivo(bin_)
    try:
        texto = arq.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError:
        return {"quem": "", "maquina": "", "desde": "", "n": None, "token": None}
    try:
        d = json.loads(texto)
    except json.JSONDecodeError:
        return {"quem": "", "maquina": "", "desde": "", "n": None, "token": None}
    return d if isinstance(d, dict) else {"quem": "", "maquina": "", "desde": "", "n": None, "token": None}


def _usuario() -> str:
    try:
        return getpass.getuser()
    except Exception:  # noqa: BLE001
        return "editor"


def _agora() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _gravar_por_cima(arq: Path, dados: dict) -> None:
    """Parcial + troca: quem lê vê o antigo ou o novo, nunca a metade. O parcial leva o PID (dois processos não
    disputam o mesmo temporário)."""
    tmp = arq.with_name(f"{arq.name}.{os.getpid()}{PARCIAL}")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(dados, ensure_ascii=False))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, arq)


@dataclass
class Cadeado:
    """O cadeado QUE ESTA MÁQUINA TEM. Perdido (`perdido=True`) não volta: a janela passa a bin para leitura."""
    bin: Path
    bin_id: str
    token: str
    quem: str
    maquina: str
    desde: str
    n: int = 0
    perdido: bool = False
    renovado_em: float = field(default_factory=time.monotonic)

    pid: int = field(default_factory=os.getpid)

    def _dados(self) -> dict:
        # `cadeado/2` (2026-11-29): + o `pid` do serviço — o cadeado desta máquina com o processo morto é SOBRA
        return {"carta_aberta": "cadeado/2", "bin": self.bin_id, "quem": self.quem, "maquina": self.maquina,
                "desde": self.desde, "n": self.n, "token": self.token, "pid": self.pid}

    def conferir(self) -> bool:
        """Ainda é meu? (lido do disco: assumido por outro ou apagado à mão = perdido, de vez)."""
        if self.perdido:
            return False
        d = ler(self.bin)
        if not d or d.get("token") != self.token:
            self.perdido = True
        return not self.perdido

    def renovar(self, forcar: bool = False) -> bool:
        """Soma 1 no contador, se já for hora (ou `forcar`). Devolve se o cadeado continua meu."""
        if not self.conferir():
            return False
        if not forcar and time.monotonic() - self.renovado_em < RENOVAR_S:
            return True
        self.n += 1
        try:
            _gravar_por_cima(do_arquivo(self.bin), self._dados())
        except OSError:
            return True        # a rede piscou: o próximo ciclo tenta de novo (o cadeado continua no disco)
        self.renovado_em = time.monotonic()
        return self.conferir()   # alguém assumiu no mesmo instante? quem ficou no disco é o dono

    def ciclo(self) -> bool:
        """O ciclo de `CONFERIR_S`: conferir sempre, renovar quando for hora."""
        return self.renovar()

    def liberar(self) -> None:
        """Ao fechar a bin ou o app. Só tira o cadeado se ele ainda for meu (o de outro nunca)."""
        if self.conferir():
            try:
                do_arquivo(self.bin).unlink()
            except FileNotFoundError:
                pass
        self.perdido = True


def pegar(bin_: str | Path, bin_id: str, quem: str | None = None, maq: str | None = None) -> Cadeado | None:
    """O cadeado, se a bin estiver livre; None se outro já o tem (a bin abre em leitura)."""
    c = Cadeado(bin=Path(bin_), bin_id=bin_id, token=uuid.uuid4().hex, quem=quem or _usuario(),
                maquina=maq or maquina(), desde=_agora())
    try:
        fd = os.open(do_arquivo(bin_), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        return None
    try:
        os.write(fd, json.dumps(c._dados(), ensure_ascii=False).encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)
    return c


class Observador:
    """Quem olha a bin de FORA: guarda, no relógio desta máquina, quando viu o cadeado mudar pela última vez."""

    def __init__(self) -> None:
        self._visto: dict[str, tuple[tuple, float]] = {}

    def olhar(self, bin_: str | Path, agora: float | None = None) -> dict:
        """{estado: livre|de_outro|parado, quem, maquina, desde, parado_ha_s}."""
        agora = time.monotonic() if agora is None else agora
        d = ler(bin_)
        chave = str(Path(bin_))
        if d is None:
            self._visto.pop(chave, None)
            return {"estado": "livre"}
        marca = (d.get("token"), d.get("n"))
        antes = self._visto.get(chave)
        if not antes or antes[0] != marca:
            self._visto[chave] = (marca, agora)
            parado_ha = 0.0
        else:
            parado_ha = agora - antes[1]
        estado = "parado" if parado_ha >= PARADO_S else "de_outro"
        return {"estado": estado, "quem": d.get("quem") or "alguém", "maquina": d.get("maquina") or "",
                "desde": d.get("desde") or "", "parado_ha_s": round(parado_ha),
                "token": d.get("token"), "n": d.get("n")}


def assumir(bin_: str | Path, bin_id: str, visto: dict | None, quem: str | None = None,
            maq: str | None = None, espera_s: float = ESPERA_AO_ASSUMIR_S) -> Cadeado | None:
    """Assume a bin PARADA (quem chama já viu o "parado" pelo `Observador`). `visto` é o cadeado que o editor viu: se
    ele mudou desde então (o dono voltou), não assume. Troca o cadeado, espera e relê: ficou o meu, ganhei.

    O fato vai ao diário por quem chama (`bins` sabe o projeto)."""
    atual = ler(bin_)
    if atual is None:
        return pegar(bin_, bin_id, quem, maq)
    if visto is not None and (atual.get("token"), atual.get("n")) != (visto.get("token"), visto.get("n")):
        return None
    c = Cadeado(bin=Path(bin_), bin_id=bin_id, token=uuid.uuid4().hex, quem=quem or _usuario(),
                maquina=maq or maquina(), desde=_agora())
    _gravar_por_cima(do_arquivo(bin_), c._dados())
    if espera_s:
        time.sleep(espera_s)
    return c if c.conferir() else None


# ── a SOBRA desta máquina (autor, 2026-11-29: o app fechado à força deixava a bin "aberta por" o próprio editor) ──────

def processo_vivo(pid: int) -> bool:
    """O processo `pid` existe nesta máquina? ⛔ No Windows o `os.kill(pid, 0)` NÃO pergunta: ele chama o
    `TerminateProcess` e MATA o processo — lá se pergunta pelo `OpenProcess` + `GetExitCodeProcess`."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        h = k.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ctypes.get_last_error() == 5         # acesso negado = existe (de outro usuário)
        try:
            codigo = wintypes.DWORD()
            ok = k.GetExitCodeProcess(h, ctypes.byref(codigo))
            return bool(ok) and codigo.value == 259     # STILL_ACTIVE
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def e_sobra(d: dict | None, maq: str | None = None) -> bool:
    """O cadeado `d` é SOBRA desta máquina: o mesmo `USUARIO-HOST` e o processo dono não existe mais (o app anterior,
    fechado à força ou caído). Só há UM serviço por máquina (a porta 7824 é exclusiva), então ninguém mais desta máquina
    pode estar com ele. Sem `pid` (o `cadeado/1`, de antes desta mudança) e desta máquina = sobra também.
    ⚠️ O `pid` reaproveitado por outro programa faz o cadeado parecer vivo: cai na regra de quem é de fora (o prazo e o
    "Assumir"). O erro possível é o seguro: nunca se tira a bin de quem está gravando."""
    if not d or not d.get("maquina") or d.get("maquina") != (maq or maquina()):
        return False
    pid = d.get("pid")
    if not isinstance(pid, int):
        return True
    if pid == os.getpid():
        return False                                   # este serviço (outra thread gravando agora): não é sobra
    return not processo_vivo(pid)


def retomar(bin_: str | Path, bin_id: str, visto: dict, quem: str | None = None, maq: str | None = None) -> Cadeado | None:
    """Troca a SOBRA desta máquina por um cadeado meu, na hora (sem o prazo). Relê: se outro o trocou junto, ganha o
    que ficou no disco."""
    atual = ler(bin_)
    if atual is None:
        return pegar(bin_, bin_id, quem, maq)
    if (atual.get("token"), atual.get("n")) != (visto.get("token"), visto.get("n")) or not e_sobra(atual, maq):
        return None
    c = Cadeado(bin=Path(bin_), bin_id=bin_id, token=uuid.uuid4().hex, quem=quem or _usuario(),
                maquina=maq or maquina(), desde=_agora())
    _gravar_por_cima(do_arquivo(bin_), c._dados())
    return c if c.conferir() else None


# ── o PEDIDO (autor, 2026-11-29): quem vê o cadeado de outro pede; o dono libera ou mantém ───────────────────────────
#
# Um arquivo ao lado do cadeado (`<bin>.cartapedido`), na mesma pasta: funciona no NAS como o cadeado, sem servidor.
# ⭐ A passagem não tem disputa: quem pede já manda o TOKEN que vai usar; ao liberar, o dono grava o cadeado com ESSE
# token (e o nome de quem pediu), e a janela de quem pediu o reconhece como seu no próximo ciclo.

def do_pedido(bin_: str | Path) -> Path:
    b = Path(bin_)
    return b.with_name(b.name[: -len(b.suffix)] + SUFIXO_PEDIDO) if b.suffix else b.with_name(b.name + SUFIXO_PEDIDO)


def ler_pedido(bin_: str | Path) -> dict | None:
    try:
        d = json.loads(do_pedido(bin_).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def pedir(bin_: str | Path, bin_id: str, quem: str | None = None, maq: str | None = None) -> Cadeado:
    """Grava o pedido (por cima de um anterior: o mais novo vale) e devolve o cadeado RESERVADO — o que passa a valer
    se o dono liberar. Ainda não é dono de nada."""
    c = Cadeado(bin=Path(bin_), bin_id=bin_id, token=uuid.uuid4().hex, quem=quem or _usuario(),
                maquina=maq or maquina(), desde=_agora())
    _gravar_por_cima(do_pedido(bin_), {"carta_aberta": "pedido/1", "bin": bin_id, "quem": c.quem,
                                       "maquina": c.maquina, "quando": _agora(), "token": c.token, "pid": c.pid,
                                       "resposta": None})
    return c


def responder(dono: Cadeado, liberar: bool) -> bool:
    """O DONO responde ao pedido da sua bin. Liberar = o cadeado passa a ser de quem pediu (o token dele), e o meu se
    perde; manter = a resposta fica escrita para quem pediu ver. Devolve False se não havia pedido."""
    p = ler_pedido(dono.bin)
    if not p or p.get("resposta") or not dono.conferir():
        return False
    if liberar:
        novo = Cadeado(bin=dono.bin, bin_id=dono.bin_id, token=str(p.get("token") or uuid.uuid4().hex),
                       quem=str(p.get("quem") or "alguém"), maquina=str(p.get("maquina") or ""), desde=_agora(),
                       pid=int(p.get("pid") or 0))
        _gravar_por_cima(do_arquivo(dono.bin), novo._dados())
        dono.perdido = True
    p["resposta"] = "liberou" if liberar else "manteve"
    p["respondido"] = _agora()
    _gravar_por_cima(do_pedido(dono.bin), p)
    return True


def cancelar_pedido(reserva: Cadeado) -> None:
    """Quem pediu desistiu (ou já viu a resposta): o pedido sai, se ainda for o seu."""
    p = ler_pedido(reserva.bin)
    if p and p.get("token") == reserva.token:
        try:
            do_pedido(reserva.bin).unlink()
        except FileNotFoundError:
            pass
