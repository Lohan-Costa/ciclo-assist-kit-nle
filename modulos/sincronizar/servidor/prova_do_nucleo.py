"""A prova de identidade do Ciclo Assist para quem vai mandar o token a ele (P1 do vermelho × azul, 2026-12-12).

O mesmo texto de `motor/avid/canal_do_nucleo.py` (este servidor não importa o pacote do motor)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request


# ── P1 do vermelho × azul (2026-12-12): provar que quem atende a porta é o Ciclo Assist ANTES de mandar o token ──────
# ⛔ Um programa que ocupa a 7824 antes do Assist recebia o `X-Ciclo-Token` de todo módulo. Agora o módulo manda um
#    desafio a `/saude` e só segue se a resposta for `sha256(token:desafio:porta)` — só o serviço que gravou o
#    `plugin-token` (0600) sabe. ⛔ A prova não se guarda (S7, 2026-12-24): valia 30 s, e quem tomasse a porta nesse meio
#    tempo recebia o token. Custa ~1 ms por chamada.
# ⛔ A `porta` (V-PORTAS-1, 2026-12-24): a do socket em quem responde, a discada em quem confere. Sem ela, o impostor numa
#    porta repassava o desafio a outro motor de verdade e devolvia a resposta dele.
import hashlib as _hashlib  # noqa: E402
import hmac as _hmac  # noqa: E402
import http.client as _http_client  # noqa: E402
import secrets as _secrets  # noqa: E402

NAO_PROVOU = ("quem responde na porta {porta} não provou ser o Ciclo Assist, e nada foi mandado. Feche o Ciclo Assist e "
              "abra de novo (pode ser a versão anterior ainda no ar); se repetir, outro programa está usando a porta")


def prova(token: str, desafio: str, porta: int) -> str:
    return _hashlib.sha256(f"{token}:{desafio}:{porta}".encode("utf-8")).hexdigest()


def nucleo_provado(token: str, porta: int = 7824, rota: str = "/saude") -> bool | None:
    """`True` provou · `False` respondeu sem a prova certa (impostor, ou o token lido é de um Assist anterior: releia)
    · `None` ninguém atendeu, ou não a tempo. ⛔ Só `True` libera o token."""
    desafio = _secrets.token_hex(16)
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{porta}{rota}?desafio={desafio}",
                                     headers={"Sec-Fetch-Site": "same-origin"})
        with urllib.request.urlopen(req, timeout=5) as r:
            d = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError:
        return False
    except OSError:                      # antes do `HTTPException`: `RemoteDisconnected` é dos dois, e é queda
        return None
    except (ValueError, _http_client.HTTPException):
        return False
    return isinstance(d, dict) and _hmac.compare_digest(str(d.get("prova") or ""), prova(token, desafio, porta))
