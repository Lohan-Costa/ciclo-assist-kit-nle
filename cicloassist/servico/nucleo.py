"""O NÚCLEO: o que o Ciclo Assist faz pelos outros módulos — hoje, a PONTE ÚNICA do Premiere.

⭐ Fase 4 do plano um app só (`docs/plano/2026-11-06-um-app-so.md` §4e, 2026-11-07): as três extensões do Premiere
(Assist, Sincronizar, De Lá Pra Cá) viram UMA — a do Assist, que carrega o ExtendScript dos três
(`nle/premiere::host_jsx_inteiro`). O Sincronizar (7817) e o Conformar (7823) não têm mais ponte: pedem aqui
(`POST /nucleo/premiere/chamar`), na MESMA fila do chat, com a mesma regra de gesto × fundo.

⛔ Quem chama é OUTRO PROCESSO, não a página: o porteiro é um segredo sorteado a cada arranque e publicado num arquivo
do usuário (0600) — o mesmo desenho do `plugin-token` do Sincronizar. E cada módulo só chama funções do PRÓPRIO
prefixo: o Sincronizar não roda `ciclo*` nem `dlpc*`.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from pathlib import Path

from . import config

HEADER = "X-Ciclo-Token"
#: ⭐ Passo 2 da fase 4: o token ÚNICO do Ciclo Assist — os módulos conferem este (o Sincronizar deixou de sortear o
#: dele), e quem fala com eles (o cliente do Assist, a ponte do Conformar) apresenta este.
ARQUIVO = "plugin-token"
#: o módulo → o prefixo das funções dele no ExtendScript
PREFIXOS = {"sincronizar": "sinc", "conformar": "dlpc"}

_token: str | None = None


def caminho(pasta: Path | None = None) -> Path:
    return (pasta or config.pasta()) / ARQUIVO


def token() -> str:
    global _token
    if _token is None:
        _token = secrets.token_hex(32)
    return _token


def publicar(pasta: Path | None = None) -> Path:
    """Grava o token (0600). Apaga o que houver antes — inclusive um atalho plantado — e cria com O_EXCL."""
    p = caminho(pasta)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        p.unlink()
    except FileNotFoundError:
        pass
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(token())
    return p


def prova(desafio: str, porta: int) -> str:
    """A resposta ao desafio do `/saude` (P1 do vermelho × azul de 12/12): `sha256(token:desafio:porta)`.

    ⛔ O impostor de porta (algo que escuta a 7824 antes do serviço) era ADOTADO pela janela e recebia o token dos módulos.
    Quem confere lê o `plugin-token` (0600, sorteado a cada arranque) e manda um desafio novo; só o serviço que gravou o
    arquivo sabe responder. Quem confere ANTES de mandar o token nunca o entrega a um impostor.
    ⛔ `porta` = a do SOCKET de quem responde, nunca a do `Host` nem do pedido (V-PORTAS-1, 2026-12-24): sem ela a prova era
    igual nos três motores, e o impostor na 7817 repassava o desafio à 7824, devolvia a resposta e era adotado."""
    return _prova(token(), desafio, porta)


def _prova(token_lido: str, desafio: str, porta: int) -> str:
    return hashlib.sha256(f"{token_lido}:{desafio}:{porta}".encode("utf-8")).hexdigest()


#: O cabeçalho da assinatura do que a ponte do Premiere vai AVALIAR (`assinar`).
HEADER_DA_PROVA = "X-Ciclo-Prova"


def assinar(caminho_da_rota: str, desafio: str, corpo: bytes) -> str:
    """A assinatura do que vai para o `evalScript` (CAD-1, 2026-12-24): HMAC do token sobre rota + desafio + corpo.

    ⛔ Provar só ao conectar não basta: o serviço pode cair e outro programa tomar a porta entre dois pedidos, sem erro
    nenhum do lado da página. Assinada, cada resposta prova a si mesma. O outro lado: `painel/ponte_prova.js`.
    ⚠️ Só as rotas da ponte assinam, e só este serviço as tem: nenhum outro motor produz isto para alguém repassar."""
    texto = f"ponte\n{caminho_da_rota}\n{desafio}\n{hashlib.sha256(corpo).hexdigest()}"
    return hmac.new(token().encode("utf-8"), texto.encode("utf-8"), hashlib.sha256).hexdigest()


def desafio_valido(desafio: str | None) -> bool:
    d = desafio or ""
    return 16 <= len(d) <= 128 and all(c in "0123456789abcdef" for c in d)


def confere_prova(token_lido: str, desafio: str, resposta: str | None, porta: int) -> bool:
    """O lado de quem pergunta (os módulos em Python): `token_lido` é o do arquivo; `porta`, a que se DISCOU."""
    esperado = _prova(token_lido.strip(), desafio, porta)
    return bool(resposta) and hmac.compare_digest(str(resposta), esperado)


PRAZO_DA_PROVA_S = 5.0


def porta_provada(porta: int, rota: str, token_lido: str) -> bool | None:
    """Quem atende `127.0.0.1:<porta>` responde ao desafio com o `token_lido`? (P1: o serviço confere o Sincronizar antes
    de lhe mandar o token.) `False` = respondeu, e não com a prova. `None` = ninguém atendeu, ou não a tempo.
    ⛔ O token só sai com `True` (S6, 2026-12-24): quem respondia com outra coisa virava `None` e o recebia.
    ⛔ A prova não se guarda (S7): valia 30 s, e quem tomasse a porta do motor que caiu recebia o token. Custa ~1 ms."""
    import http.client as _hc
    import json as _json
    import urllib.error as _ue
    import urllib.request as _ur
    desafio = secrets.token_hex(16)
    try:
        req = _ur.Request(f"http://127.0.0.1:{porta}{rota}?desafio={desafio}", headers={"Sec-Fetch-Site": "same-origin"})
        with _ur.urlopen(req, timeout=PRAZO_DA_PROVA_S) as r:
            d = _json.loads(r.read() or b"{}")
    except _ue.HTTPError:                # respondeu, mas não com a prova
        return False
    except OSError:                      # antes do `HTTPException`: `RemoteDisconnected` é dos dois, e é queda
        return None
    except (ValueError, _hc.HTTPException):
        return False
    return isinstance(d, dict) and confere_prova(token_lido, desafio, d.get("prova"), porta)


def confere(valor: str | None) -> bool:
    return bool(valor) and hmac.compare_digest(str(valor).encode(), token().encode())


def funcao_do_modulo(modulo: str, funcao: str) -> bool:
    prefixo = PREFIXOS.get(modulo)
    return bool(prefixo) and funcao.startswith(prefixo) and funcao[len(prefixo):len(prefixo) + 1].isalpha()
