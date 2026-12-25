"""A CARTA ABERTA para agentes (autor, 2026-11-29: "o Ciclo Assist deve ter um código aberto para MCP ou API controlar
tudo sem depender do frontend"; proposta `docs/plano/2026-11-29-origem-barra-porta/`, a porta, D3 = a Carta primeiro).

⭐ A ferramenta É o botão: `carta_ler`/`carta_fazer` rodam a MESMA rota que a janela chama (`http.chamar_como_agente`),
com a mesma regra e o mesmo diário — nada é reimplementado aqui, e não há botão sem ferramenta: toda rota da Carta está
numa das três listas abaixo, e um teste (`tests/test_porta_da_carta.py`) barra a rota nova que não estiver, e o
`postar("/carta/…")` da página que não tiver rota.

- LEITURA: não muda disco, Carta nem NLE (nunca pergunta).
- ESCRITA: muda (sempre pergunta — `escreve=True`).
- SO_TELA: existe pela janela (a própria página, o arrasto, o pino, abrir o Finder na frente do editor, o ciclo de 5 s
  da janela). Um agente não as chama: a ferramenta as recusa dizendo.
⛔ As que abririam o seletor do sistema tomam o caminho do corpo (`pasta`; o Indicar, `arquivos`) — `rotas_carta.
_escolher_pasta`. As de PROJETO exigem a `raiz` autorizada: `/carta/abrir` com `pasta` a autoriza.
"""

from __future__ import annotations

import json

from ..registro import AMBOS, ferramenta

LEITURA = {
    ("GET", "/carta/projetos"), ("POST", "/carta/estado"), ("POST", "/carta/arvore"), ("POST", "/carta/conteudo"),
    ("POST", "/carta/decidir"), ("POST", "/carta/avid/andamento"), ("POST", "/carta/avid/bins"),
    ("POST", "/carta/baselight/jobs"), ("POST", "/carta/premiere/bin"), ("POST", "/carta/premiere/ler"),
    ("POST", "/carta/nav/abaixo"), ("POST", "/carta/nav/arquivos"), ("POST", "/carta/nav/caminho"),
    ("POST", "/carta/nav/coluna"), ("POST", "/carta/nav/filhos"), ("POST", "/carta/nav/lista"),
    ("POST", "/carta/nav/locais"), ("POST", "/carta/tarefa"), ("POST", "/carta/tarefa/espera"),
    ("POST", "/carta/nav/transcricao"),     # a aba Transcrição (C2, 2026-12-07)
    ("POST", "/carta/nav/visual"), ("POST", "/carta/procurar"),   # a aba Análise visual e a busca por palavra (C3)
    ("POST", "/carta/procurar-frase"),      # a busca por frase na imagem, pelo SigLIP do Mac (C4)
    ("POST", "/carta/procurar-parecidos"),  # parecidos com esta imagem, sem modelo (C4.1)
}

ESCRITA = {
    ("POST", "/carta/montar-dos-brutos"),   # o agente que monta a Carta dos brutos (C0, 2026-12-07); sem botão
    ("POST", "/carta/preferencia"),         # "preferir convertidos / originais" (lê e grava; autor, 2026-12-10)
    ("POST", "/carta/trazer-analise"),      # o agente traz a análise que já existe (C1, 2026-12-07); sem botão
    ("POST", "/carta/novo"), ("POST", "/carta/abrir"), ("POST", "/carta/nav/abrir"), ("POST", "/carta/mandar"),
    ("POST", "/carta/entregar"), ("POST", "/carta/anexar"), ("POST", "/carta/bin"), ("POST", "/carta/pasta"),
    ("POST", "/carta/pasta/renomear"), ("POST", "/carta/pasta/mover"), ("POST", "/carta/pasta/remover"),
    ("POST", "/carta/remover"), ("POST", "/carta/mover"), ("POST", "/carta/decidir/responder"),
    ("POST", "/carta/premiere/importar"), ("POST", "/carta/avid/importar"), ("POST", "/carta/baselight/importar"),
    ("POST", "/carta/baselight/conformar"), ("POST", "/carta/premiere/projetos"),
    ("POST", "/carta/premiere/importar_sequencias"), ("POST", "/carta/premiere/preparar"),
    ("POST", "/carta/premiere/molde"), ("POST", "/carta/relink"), ("POST", "/carta/relink/escolher"),
    ("POST", "/carta/referencia/adicionar"), ("POST", "/carta/referencia/indicar"), ("POST", "/carta/nav/bin/abrir"),
    ("POST", "/carta/nav/bin/fechar"), ("POST", "/carta/nav/bin/assumir"), ("POST", "/carta/nav/bin/pedir"),
    ("POST", "/carta/nav/bin/cancelar-pedido"), ("POST", "/carta/nav/bin/responder"), ("POST", "/carta/nav/favorito"),
    ("POST", "/carta/nav/colunas"), ("POST", "/carta/tarefa/cancelar"),
}

SO_TELA = {
    ("GET", "/carta"), ("POST", "/app/carta"), ("POST", "/app/carta/fixar"), ("POST", "/carta/arrasto/armar"),
    ("POST", "/carta/arrasto/soltou"), ("GET", "/carta/arrasto/estado"), ("GET", "/carta/miniatura"),
    ("POST", "/carta/nav/ciclo"), ("POST", "/carta/revelar"),
}


def rotas_da_carta() -> list[tuple[str, str]]:
    from ...servico import http
    return sorted(k for k in http.ROTAS if k[1].startswith(("/carta", "/app/carta")))


def catalogo() -> list[dict]:
    """Cada rota da Carta: método, caminho, se lê/escreve/é da tela, e a descrição do próprio handler (o que o corpo
    leva está nela)."""
    from ...servico import http
    out = []
    for m, c in rotas_da_carta():
        fn = http.ROTAS[(m, c)][0]
        classe = "leitura" if (m, c) in LEITURA else "escrita" if (m, c) in ESCRITA else "tela"
        out.append({"metodo": m, "rota": c, "classe": classe,
                    "descricao": " ".join((fn.__doc__ or "").split())[:900]})
    return out


def _recusa_do_caminho(corpo: dict | None) -> str:
    """⛔ O modelo navega DENTRO das Cartas abertas (2026-12-24, IA-6): as colunas listavam qualquer pasta da máquina, sem
    arrasto nem cartão. A janela não passa por aqui; o agente de fora (papel "externo") é o do editor, com o disco
    dele, e perde só as pastas de configuração (IA-5)."""
    from pathlib import Path

    from ...servico import arrastados as _arrastados
    from ...servico import config as _config
    from .. import servidor as _servidor
    caminho = str((corpo if isinstance(corpo, dict) else {}).get("caminho") or "").strip()
    if not caminho:
        return ""
    if recusa := _arrastados.rede_nos_argumentos(caminho):
        return recusa
    if _arrastados.protegido(caminho):
        return _arrastados.recusa(caminho)
    if _servidor.papel() == "externo":
        return ""
    alvo = Path(caminho).resolve()
    for raiz in _config.ler_estado().get("carta_projetos") or []:
        if isinstance(raiz, str) and alvo.is_relative_to(Path(raiz).resolve()):
            return ""
    return ("só navego dentro de uma Carta que o editor abriu (as de /carta/projetos). Peça a ele para abrir o projeto "
            "na janela da Carta.")


def _chamar(rota: str, corpo: dict | None, permitidas: set, classe: str) -> str:
    from ...servico import http
    rota = str(rota or "").strip()
    alvo = next(((m, c) for m, c in permitidas if c == rota), None)
    if alvo is None:
        onde = ("é de ESCRITA: use carta_fazer" if any(c == rota for _m, c in ESCRITA) else
                "é de LEITURA: use carta_ler" if any(c == rota for _m, c in LEITURA) else
                "existe só pela janela (arrasto, pino, Finder, a própria página)" if any(c == rota for _m, c in SO_TELA)
                else "não existe — carta_catalogo lista as rotas")
        return json.dumps({"ok": False, "erro": f"{rota} {onde}"}, ensure_ascii=False)
    recusa = _recusa_do_caminho(corpo) if classe == "leitura" else ""
    if recusa:
        return json.dumps({"ok": False, "erro": recusa}, ensure_ascii=False)
    if alvo[0] == "GET" and corpo:
        return json.dumps({"ok": False, "erro": f"{rota} é GET: sem corpo"}, ensure_ascii=False)
    try:
        r = http.chamar_como_agente(alvo[0], alvo[1], corpo if isinstance(corpo, dict) else {})
    except Exception as e:  # noqa: BLE001 — a frase vai ao agente
        return json.dumps({"ok": False, "erro": f"{type(e).__name__}: {e}"}, ensure_ascii=False)
    return json.dumps(r, ensure_ascii=False, default=str)


_ESQUEMA = {
    "type": "object",
    "properties": {
        "rota": {"type": "string", "description": "o caminho da rota, como no carta_catalogo (ex.: /carta/bin)"},
        "corpo": {"type": "object", "description": "o JSON que a janela mandaria (quase sempre com `raiz`, a pasta "
                                                   "do projeto). Onde a janela abriria o seletor: `pasta`."},
    },
    "required": ["rota"],
}


@ferramenta(
    "carta_catalogo",
    "As rotas da Carta Aberta que um agente pode chamar: método, caminho, se lê ou escreve, e a descrição (o que o "
    "corpo leva). Comece por aqui; depois carta_ler (leitura) ou carta_fazer (escrita).",
    escreve=False, nles=AMBOS,
)
def carta_catalogo() -> str:
    return json.dumps([x for x in catalogo() if x["classe"] != "tela"], ensure_ascii=False)


@ferramenta(
    "carta_ler",
    "Roda uma rota de LEITURA da Carta Aberta (a mesma que a janela chama): projetos, Cartas, o conteúdo, as mídias e "
    "as formas, o andamento de uma importação.",
    _ESQUEMA, escreve=False, nles=AMBOS,
)
def carta_ler(rota: str, corpo: dict | None = None) -> str:
    return _chamar(rota, corpo, LEITURA, "leitura")


@ferramenta(
    "carta_fazer",
    "Roda uma rota de ESCRITA da Carta Aberta (a mesma do botão da janela): criar projeto, pasta ou Carta, abrir e "
    "fechar (o cadeado), mandar do NLE (`mob_ids` do Avid), importar uma timeline para o Premiere/MC/Baselight, "
    "relinkar, adicionar ou indicar referência, remover da vista. As longas (`/carta/mandar`, `/carta/premiere/importar`) "
    "aceitam `tarefa` (um id seu, 6–64 letras/números): o andamento em carta_ler `/carta/tarefa` e o Cancelar em "
    "carta_fazer `/carta/tarefa/cancelar`.",
    _ESQUEMA, escreve=True, nles=AMBOS,
)
def carta_fazer(rota: str, corpo: dict | None = None) -> str:
    return _chamar(rota, corpo, ESCRITA, "escrita")
