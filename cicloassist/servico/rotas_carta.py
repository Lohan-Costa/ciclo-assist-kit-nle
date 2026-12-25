"""As rotas da Carta Aberta (C1: o projeto e o registro; a janela é a C2). Plano `docs/plano/2026-11-11-carta-aberta.md`.

⛔⛔ ADR 0005: caminho que vem da página não abre o disco. A raiz do projeto e a pasta de mídia do "anexar" entram
pelo SELETOR do sistema (o gesto do editor); a raiz escolhida fica autorizada no `estado.json` (`carta_projetos`; memória do serviço, não escolha do editor) e só
ela é aceita depois. A `pasta` de dentro do projeto vem da página, mas é conferida contra a raiz
(`referencias.criar` recusa o que sai dela).
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from . import andamento as _andamento

from ..carta import anexar as _anexar
from ..carta import diario as _diario
from ..carta import projeto as _projeto
from ..carta import referencias as _refs
from . import config as _config
from .http import Pedido, Resposta, rota

log = logging.getLogger(__name__)


def _autorizadas() -> list[str]:
    return [str(p) for p in (_config.ler_estado().get("carta_projetos") or []) if isinstance(p, str)]


def _autorizar(raiz: Path) -> None:
    lista = [p for p in _autorizadas() if p != str(raiz)]
    _config.gravar_estado({"carta_projetos": [str(raiz), *lista][:20]})


def _projeto_do_pedido(corpo: dict) -> _projeto.Projeto:
    raiz = str(corpo.get("raiz") or "")
    if raiz not in _autorizadas():
        raise _projeto.CartaErro("este projeto não foi aberto por aqui — use Abrir projeto e escolha a pasta")
    return _projeto.abrir(raiz)


def _escolher_pasta(titulo: str) -> str | None:
    """A pasta que o editor escolhe no seletor do sistema — ou, num pedido de AGENTE (a porta, `http.pedido_de_agente`),
    a `pasta` que veio no corpo: um agente não responde a diálogo (autor, 2026-11-29)."""
    from .http import pedido_de_agente
    agente = pedido_de_agente()
    if agente is not None:
        return _pasta_do_agente((agente.json() or {}).get("pasta"), titulo)
    from . import seletor as _seletor
    pastas = _seletor.escolher("pasta", False, [], titulo)
    return pastas[0] if pastas else None


def _pasta_do_agente(valor, titulo: str) -> str:
    """A `pasta` de um agente, conferida como o seletor conferiria: absoluta, LOCAL (nunca rede por UNC — matriz de
    plataforma, "caminho UNC"), existente. Sem ela, o erro diz o que mandar."""
    v = str(valor or "").strip()
    if not v:
        raise _projeto.CartaErro(f"{titulo}: num pedido de agente, mande o caminho em `pasta`")
    if v.startswith(("\\\\", "//")) or not os.path.isabs(v):
        raise _projeto.CartaErro(f"`pasta` tem de ser um caminho absoluto local: {v!r}")
    if not Path(v).is_dir():
        raise _projeto.CartaErro(f"a pasta não existe: {v}")
    return v


def _conta(c: _anexar.Conta) -> dict:
    return {"novas": c.novas, "ja_estavam": c.ja_estavam, "vinculos": c.vinculos, "empates": c.empates,
            "sem_par": c.sem_par, "ilegiveis": c.ilegiveis, "fora_da_forma": c.fora_da_forma,
            "homonimos": c.homonimos, "voltaram": c.voltaram}


def _resumo(p: _projeto.Projeto) -> dict:
    return {"raiz": str(p.raiz), "nome": p.nome, "taxa": p.taxa}


@rota("POST", "/carta/novo", paciente=True)
def rota_carta_novo(pedido: Pedido) -> Resposta:
    """Nome e taxa vêm da página; o LOCAL, do seletor (o programa não cria pasta nenhuma sozinho)."""
    corpo = pedido.json() or {}
    try:
        raiz = _escolher_pasta("Escolha a pasta (em rede) que vai ser o projeto da Carta Aberta")
        if raiz is None:
            return Resposta.de_json({"ok": True, "cancelado": True})
        p = _projeto.novo(raiz, str(corpo.get("nome") or ""), str(corpo.get("taxa") or ""))
    except Exception as e:  # noqa: BLE001 — CartaErro, SeletorFalhou, OSError: a frase vai ao editor
        return Resposta.de_json({"ok": False, "motivo": str(e)})
    _autorizar(p.raiz)
    return Resposta.de_json({"ok": True, "projeto": _resumo(p)})


@rota("POST", "/carta/abrir", paciente=True)
def rota_carta_abrir(_: Pedido) -> Resposta:
    try:
        raiz = _escolher_pasta("Escolha a pasta do projeto da Carta Aberta")
        if raiz is None:
            return Resposta.de_json({"ok": True, "cancelado": True})
        p = _projeto.abrir(raiz)
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})
    _autorizar(p.raiz)
    return Resposta.de_json({"ok": True, "projeto": _resumo(p)})


@rota("GET", "/carta/projetos")
def rota_carta_projetos(_: Pedido) -> Resposta:
    out = []
    for raiz in _autorizadas():
        try:
            out.append(_resumo(_projeto.abrir(raiz)))
        except _projeto.CartaErro as e:            # a rede caiu, a pasta mudou: dito, não escondido
            out.append({"raiz": raiz, "erro": str(e)})
    return Resposta.de_json({"projetos": out})


@rota("POST", "/carta/estado")
def rota_carta_estado(pedido: Pedido) -> Resposta:
    """As referências do projeto, cada uma com as formas que tem (e em que máquina)."""
    try:
        p = _projeto_do_pedido(pedido.json() or {})
    except _projeto.CartaErro as e:
        return Resposta.de_json({"ok": False, "motivo": str(e)})
    formas = _diario.formas(p)
    midias = []
    for caminho, d in _refs.todas(p):
        midias.append({"id": d["id"], "nome": d["nome"], "tipo": d.get("tipo", ""),
                       "pasta": str(caminho.parent.relative_to(p.raiz)), "identidade": d["identidade"],
                       "formas": [{k: f.get(k) for k in ("id", "forma", "arquivo", "volume", "relativo", "maquina",
                                                         "por", "ts")} for f in formas.get(d["id"], [])]})
    return Resposta.de_json({"ok": True, "projeto": _resumo(p), "midias": midias})


def _com_tarefa(pedido: Pedido, titulo: str, fazer) -> Resposta:
    """Roda `fazer(pedido)` como a TAREFA `tarefa` do corpo (`servico/andamento.py`): quem chamou pergunta o andamento
    em `/carta/tarefa` e cancela em `/carta/tarefa/cancelar`. A resposta ganha `tarefa` (a foto final) e `cancelado`."""
    import json as _json
    corpo = pedido.json() or {}
    r = None
    with _andamento.rodando(corpo.get("tarefa"), titulo) as t:
        r = fazer(pedido)
    if r is None:                                  # o `Cancelada` subiu direto (o andamento o engoliu): nada a dizer além
        r = Resposta.de_json({"ok": True})
    if t is None or not isinstance(r, Resposta):
        return r
    try:
        dado = _json.loads(r.corpo.decode("utf-8") or "{}")
    except ValueError:
        return r
    if isinstance(dado, dict):
        dado["tarefa"] = t.foto()
        dado["cancelado"] = t.estado == "cancelada"
        return Resposta.de_json(dado, r.status)
    return r


@rota("POST", "/carta/tarefa")
def rota_carta_tarefa(pedido: Pedido) -> Resposta:
    """O ANDAMENTO da tarefa `id` (o `tarefa` que foi junto do pedido): etapa, feito de `de` (`fracao`; sem total, só o
    relógio), há quanto não avança (`parada_ha`), estado (andando · cancelando · pronta · cancelada · erro)."""
    f = _andamento.foto(str((pedido.json() or {}).get("id") or ""))
    return Resposta.de_json({"ok": f is not None, **({"tarefa": f} if f else {"motivo": "tarefa desconhecida"})})


@rota("POST", "/carta/tarefa/espera")
def rota_carta_tarefa_espera(_: Pedido) -> Resposta:
    """A tarefa que a JANELA DE ESPERA mostra (o passo que prende o NLE, ex. o `importSequences` do Premiere), ou
    `tarefa: null` quando não há espera — a janela some sozinha."""
    return Resposta.de_json({"ok": True, "tarefa": _andamento.em_espera()})


@rota("GET", "/espera", exige_painel=False)
def rota_espera_pagina(_: Pedido) -> Resposta:
    """A janela de espera por cima do NLE (o executável a abre com `--espera`). Quem lê dados tem porteiro."""
    from .http import DIR_PAINEL
    return Resposta(200, (DIR_PAINEL / "espera.html").read_bytes(), "text/html; charset=utf-8",
                    {"Cache-Control": "no-store"})


@rota("POST", "/carta/tarefa/cancelar")
def rota_carta_tarefa_cancelar(pedido: Pedido) -> Resposta:
    """O botão de PÂNICO: a tarefa `id` para no próximo ponto seguro (entre um master e outro, entre itens, entre os
    passos de um import); o que já entrou fica. O passo que roda dentro do NLE termina antes (`cancelando`)."""
    f = _andamento.cancelar(str((pedido.json() or {}).get("id") or ""))
    return Resposta.de_json({"ok": f is not None, **({"tarefa": f} if f else {"motivo": "tarefa desconhecida"})})


@rota("POST", "/carta/mandar", paciente=True)
def rota_carta_mandar(pedido: Pedido) -> Resposta:
    """Mandar para a Carta, como TAREFA (`_com_tarefa`): o andamento e o Cancelar. O trabalho: `_mandar`."""
    corpo = pedido.json() or {}
    return _com_tarefa(pedido, "Mandando para " + str(corpo.get("pasta") or "").replace(".cartabin", ""), _mandar)


def _mandar(pedido: Pedido) -> Resposta:
    """Mandar mídia do NLE para uma pasta do projeto.

    - Premiere: a SELEÇÃO da bin, pela ponte (o arrasto da bin não traz dado; banco `arrastar-e-selecao.md` §6f).
    - Avid: os `mob_ids` (do arrasto para a janela, `arrasto_mac`/`arrasto_win`), achados no acervo da `Avid MediaFiles`.
    """
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        pasta, nle = str(corpo.get("pasta") or ""), str(corpo.get("nle") or "")
        if nle == "premiere":
            from ..nle import premiere as _premiere
            itens = _premiere.selecao()
            arquivos = [i["arquivo"] for i in itens if i.get("arquivo")]
            # ⚠️ Merged, multicâmera, sequência: não são UMA mídia (viram `.item.json`, plano §4.6). Ficam de fora
            #    DITOS, nunca calados (medido 2026-11-12: o merged da seleção sumia da conta).
            sem_arquivo = [str(i.get("nome") or "?") for i in itens if not i.get("arquivo")]
            if not itens:
                return Resposta.de_json({"ok": False, "motivo": "nada selecionado na bin do Premiere"})
            # ⭐ merged, multicâmera e SUBCLIPE: lidos do `.prproj` SALVO pelo nome (a API não diz os arquivos das
            #    trilhas nem a janela do subclipe — o `getInPoint()` devolve o master inteiro); os arquivos deles vão
            #    ANTES, e o item depois. ⚠️ O subclipe TEM arquivo na seleção: sem o projeto salvo, ele iria calado
            #    como a mídia inteira.
            from ..carta import itens as _itens
            prproj = _premiere.projeto_aberto()
            if not (prproj and Path(prproj).suffix.lower() == ".prproj" and Path(prproj).is_file()):
                if not arquivos:
                    return Resposta.de_json({"ok": False, "motivo": "salve o projeto no Premiere: merged e "
                                             "multicâmera são lidos do projeto salvo", "sem_arquivo": sem_arquivo})
                conta = _anexar.mandar_arquivos(p, pasta, arquivos, "trabalho", "premiere")
                return Resposta.de_json({"ok": True, "conta": _conta(conta), "sem_arquivo": sem_arquivo, "itens": None})
            nomes = {str(i.get("nome") or "") for i in itens} - {""}
            # ⭐ O que veio SÓ porque um item o usa entra OCULTO (o fecho da bin do Avid, autor 2026-11-13); o que o
            #    editor selecionou, visível. ⚠️ O arquivo do SUBCLIPE está na seleção mas não é dele: é do master.
            subclipes = _itens.nomes_de_subclipes(prproj)
            visiveis = list(dict.fromkeys(str(i["arquivo"]) for i in itens
                                          if i.get("arquivo") and str(i.get("nome") or "") not in subclipes))
            de_item = [a for a in dict.fromkeys(_itens.arquivos_dos_itens(prproj, nomes) + arquivos) if a not in visiveis]
            conta = _anexar.mandar_arquivos(p, pasta, visiveis, "trabalho", "premiere")
            if de_item:
                extra = _anexar.mandar_arquivos(p, pasta, de_item, "trabalho", "premiere", visivel=False)
                for campo, valor in vars(extra).items():
                    if isinstance(valor, dict):
                        getattr(conta, campo).update(valor)
                    else:
                        getattr(conta, campo).extend(valor)
            c = _itens.do_premiere(p, pasta, prproj, nomes)
            lidos = set(c.novos + c.ja_estavam + list(c.sem_referencia) + list(c.recusados) + list(c.repetidas)
                        + list(c.a_decidir))
            for n in sem_arquivo:
                if n not in lidos:
                    c.recusados[n] = "não é merged nem multicâmera no projeto SALVO (salve o projeto no Premiere)"
            for i in itens:
                n, arq = str(i.get("nome") or ""), str(i.get("arquivo") or "")
                if arq and n not in lidos and n.lower() not in {Path(arq).name.lower(), Path(arq).stem.lower()}:
                    c.avisos[n] = ("foi como a mídia inteira: se é um subclipe novo, salve o projeto no Premiere e "
                                   "mande de novo")
            return Resposta.de_json({"ok": True, "conta": _conta(conta), "itens": vars(c)})
        elif nle == "avid":
            return Resposta.de_json({"ok": True, **_mandar_do_avid(p, pasta, list(corpo.get("mob_ids") or []))})
        else:
            return Resposta.de_json({"ok": False, "motivo": f"NLE desconhecido: {nle!r}"})
    except Exception as e:  # noqa: BLE001 — CartaErro, a ponte, o acervo: a frase vai ao editor
        return Resposta.de_json({"ok": False, "motivo": str(e)})
    return Resposta.de_json({"ok": True, "conta": _conta(conta)})


def _mandar_do_avid(p, pasta: str, mob_ids: list) -> dict:
    """Masters pelo acervo; subclipes, sincronizados e grupos pela BIN (achada pelo MobID, `bins.especies_dos_mobs`),
    com os masters de que dependem mandados ANTES (um item só nasce sobre referências que existem).

    ⭐ A ORDEM é a do custo (medido em 2026-11-29, a "demora para mandar" do autor): 1. o master que o índice da
    sondagem já conhece (milissegundos); 2. as bins do projeto aberto, que dizem o que é master e o que é item (0,27 s
    as 43 bins da PRODUCAO-A); 3. só o MASTER que sobrou varre as `Avid MediaFiles` (~15 s com a NAS montada). Antes
    a varredura vinha primeiro, para todo MobID — a timeline C04 levava 20 s, 15 deles procurando-a como mídia."""
    from ..avid import bins as _bins
    from ..avid import escopo as _escopo
    from ..carta import itens as _itens
    from ..midia import cache as _cache

    def chave(m):
        try:
            return _cache.de_umid(str(m)).lower()
        except _cache.ChaveInvalida:
            return ""

    _andamento.passo("procurando a mídia")
    clipes = _clipes_do_avid(mob_ids, exigir=False, varrer=False, arrastados=True)
    conta = _anexar.mandar_do_avid(p, pasta, clipes)
    resto = {chave(m) for m in mob_ids} - {c.chave.lower() for c in clipes} - {""}
    out = {"conta": _conta(conta), "itens": None}
    if not resto:
        return out

    def masters_pela_varredura(chaves: set[str]) -> set[str]:
        extra = _clipes_do_avid(list(chaves), exigir=False, arrastados=True)
        if extra:
            _somar_conta(out["conta"], _anexar.mandar_do_avid(p, pasta, extra))
        return {c.chave.lower() for c in extra}

    projeto_mc = _escopo.projeto_aberto()
    if not projeto_mc or projeto_mc == _escopo.SEM_PROJETO:
        resto -= masters_pela_varredura(resto)          # sem as bins, o que sobrou só pode ser master
        if resto:
            out["itens"] = {"recusados": {"?": "abra o projeto no Media Composer: subclipes, grupos e sequências são "
                                               "lidos da bin, e é o projeto aberto que diz em que bin cada um mora"}}
        return out
    _andamento.passo("lendo as bins do Media Composer")
    esp = _bins.especies_dos_mobs(projeto_mc, list(resto))
    masters = {h for h in resto if h not in esp or esp[h][1] in ("master", "fonte")}
    if masters:
        resto -= masters_pela_varredura(masters)
    soma = _itens.ContaItens()
    quadro = _quadro_do_mc()
    itens = [(h, bins) for h, (bins, especie) in esp.items() if h in resto and especie not in ("master", "fonte")]
    for i, (h, bins) in enumerate(itens):
        if _andamento.cancelada():                       # o PÂNICO: o que já entrou fica
            break
        _andamento.passo("itens", i, len(itens))
        mandar_itens_da_bin(p, pasta, Path(projeto_mc) / bins[0], {h}, out["conta"], soma, quadro)
        resto.discard(h)
    if _andamento.cancelada():
        resto.clear()
    for h in resto:
        # ⛔ antes o master sem mídia achado numa bin sumia CALADO (o `do_avid` pula master): agora é dito
        soma.recusados[h] = ("a mídia deste master não está em nenhuma Avid MediaFiles montada" if h in esp else
                             "não achei este item em nenhuma bin do projeto aberto (salve a bin)")
    out["itens"] = vars(soma)
    return out


def _somar_conta(conta: dict, extra) -> None:
    """Soma a `Conta` do `anexar` em `conta` (já em dicionário, `_conta`): empates e homônimos também — o editor tem
    de vê-los."""
    for campo, valor in _conta(extra).items():
        if isinstance(valor, dict):
            conta[campo].update(valor)
        else:
            conta[campo] += valor


def _quadro_do_mc() -> list[int] | None:
    """[largura, altura] do projeto ABERTO no Media Composer (`GetOpenProjectInfo`) — o quadro da timeline que vem dele
    (a sequência do Avid não guarda o próprio; sem ele o Premiere faria a sequência do tamanho da 1ª câmera)."""
    try:
        from ..avid import mcapi as _mcapi
        with _mcapi.MediaComposer() as mc:
            pj = mc.projeto()
        w, h = int(pj.get("largura") or 0), int(pj.get("altura") or 0)
        return [w, h] if w and h else None
    except Exception as e:  # noqa: BLE001 — sem o MC, a timeline entra sem o quadro (e o Premiere usa o da 1ª câmera)
        log.warning("o quadro do projeto do Media Composer não foi lido (%s): a timeline entra sem ele", e)
        return None


def mandar_itens_da_bin(p, pasta: str, caminho: Path, chaves: set[str], conta: dict, soma,
                        quadro: list[int] | None = None) -> None:
    """Os itens (`chaves`, 64 hex) de UMA bin: os masters de que dependem vão ANTES, ocultos (o fecho da bin, autor
    2026-11-13); o master de uma TIMELINE que continua sem forma (o AMA) entra OFFLINE, dito (plano §4.7)."""
    from ..carta import itens as _itens
    _andamento.passo("lendo a timeline e os subclipes")
    c = _itens.do_avid(p, pasta, caminho, mob_ids=chaves, quadro=quadro)
    if c.sem_referencia:                     # os masters do item ainda não estão no projeto: mandar e refazer
        faltam = {k for v in c.sem_referencia.values() for k in v}
        _somar_conta(conta, _anexar.mandar_do_avid(p, pasta, _clipes_do_avid(list(faltam), exigir=False),
                                                   visivel=False))
        if _andamento.cancelada():
            # ⛔ o PÂNICO: a passada "offline" abaixo inventaria referência OFFLINE para todo master que o cancelamento
            #   deixou de fora (medido 2026-11-29: 61 de 104 na PRODA_CORTE). O item não entra; os masters que já
            #   entraram ficam.
            for campo in ("novos", "ja_estavam", "angulos"):
                getattr(soma, campo).extend(getattr(c, campo))
            soma.sem_referencia.update(c.sem_referencia)
            return
        c = _itens.do_avid(p, pasta, caminho, mob_ids=chaves, offline=True, quadro=quadro)
    for campo in ("novos", "ja_estavam", "angulos"):
        getattr(soma, campo).extend(getattr(c, campo))
    soma.sem_referencia.update(c.sem_referencia)
    soma.recusados.update(c.recusados)
    soma.avisos.update(c.avisos)
    soma.repetidas.update(c.repetidas)
    soma.a_decidir.update(c.a_decidir)


#: quantos masters arrastados, no máximo, perguntam o `Drive` ao MC num envio: cada `GetMobInfo` custa ~0,7 s (medido
#: 2026-11-29), e o Drive de um vale para os outros do envio (o passo 2 de `_origens`)
MAX_PERGUNTAS_DE_DRIVE = 3


def _drives_do_mc(chaves: list[str]) -> dict[str, str]:
    """{chave: o volume de onde o MEDIA COMPOSER toca o master} — a coluna oculta `Drive` (`GetMobInfo` com as colunas
    ocultas). MEDIDO em 2026-11-29 (MC 25.12 Mac): o `a001_03170214_C001` com cópias no SSD e no V-001 → `Drive`
    `SSD`. ⚠️ Só responde com a BIN ABERTA (fechada: uma coluna vazia) — por isso só para o que o editor
    ARRASTOU (a bin de onde saiu está aberta); e com o id na forma da API (`mob_id_da_api`). Sem o MC: {}."""
    if not chaves:
        return {}
    out: dict[str, str] = {}
    try:
        from ..avid import mcapi as _mcapi
        with _mcapi.MediaComposer() as mc:
            for k in chaves[:MAX_PERGUNTAS_DE_DRIVE]:
                try:
                    col = {r.body.column_name: r.body.column_value
                           for r in mc._fluxo("GetMobInfo", mob_id=_mcapi.mob_id_da_api(k), only_visible_columns=False,
                                              includes_empty_columns=True)}
                except Exception:  # noqa: BLE001 — sem a coluna, vale a vizinhança
                    continue
                if (col.get("Drive") or "").strip():
                    out[k] = col["Drive"].strip()
    except Exception:  # noqa: BLE001 — o MC fechado: a vizinhança decide
        pass
    return out


def _origens(copias: dict[str, list], drives: dict[str, str]) -> list:
    """Um `Clipe` por master: a cópia de ORIGEM — o disco que o NLE usa —, com as outras em `.outras` (a Carta as guarda
    de reserva para quem não tiver o disco de origem; decisão do autor, 2026-11-29).

    A ordem: 1) o `Drive` que o MC disse para ESTE master; 2) o volume que o MC disse para os outros do envio; 3) a
    VIZINHANÇA — o volume onde estão mais masters deste envio (os da mesma timeline/bin; D1, recomendação aceita); 4) a
    primeira cópia (a ordem dos volumes)."""
    from collections import Counter
    from ..carta import referencias as _referencias

    def vol(c) -> str:
        return _referencias.onde(c.arquivos[0])["volume"] or ""

    vizinhanca = Counter(v for cs in copias.values() for v in {vol(c) for c in cs})
    ditos = [d for d, _n in Counter(drives.values()).most_common()]
    escolhidos = []
    for chave, cs in copias.items():
        if len(cs) == 1:
            escolha, por = cs[0], "a única cópia"
            escolha.outras, escolha.origem_por = [], por
            escolhidos.append(escolha)
            continue
        ordem = [(drives.get(chave), "o Drive do Media Composer")] + [(d, "o Drive dos outros do envio") for d in ditos]
        # ⛔ a vizinhança só decide com MAIORIA: empate (o master sozinho no envio, em dois discos) não diz nada — e o
        #   desempate não pode sair da ordem de um `set` (medido 2026-11-29: o a001 foi para o V-001 assim)
        contas = {vol(c): vizinhanca[vol(c)] for c in cs}
        maior = max(contas.values())
        if list(contas.values()).count(maior) == 1:
            ordem.append((next(v for v, n in contas.items() if n == maior), "a vizinhança (onde estão os outros do envio)"))
        escolha, por = next(((c, motivo) for v, motivo in ordem if v for c in cs if vol(c) == v),
                            (cs[0], "a primeira cópia (a ordem dos volumes)"))
        escolha.outras = [c for c in cs if c is not escolha]
        escolha.origem_por = por
        escolhidos.append(escolha)
    return escolhidos


def _clipes_do_avid(mob_ids: list, exigir: bool = True, varrer: bool = True, arrastados: bool = False) -> list:
    """Os masters do Avid pedidos, como `acervo.Clipe` (os N arquivos OP-Atom de cada um). ⚠️ Master que não está em
    nenhuma `Avid MediaFiles` montada não vira referência — e é DITO (`_projeto.CartaErro`)."""
    from ..midia import acervo as _acervo
    from ..midia import cache as _cache
    chaves = {}
    for m in mob_ids:
        try:
            chaves[_cache.de_umid(str(m))] = str(m)
        except _cache.ChaveInvalida:
            continue
    if not chaves:
        if not exigir:
            return []
        raise _projeto.CartaErro("nenhum master do Media Composer neste pedido")
    # ⭐ pelo índice da sondagem, sem varrer as `Avid MediaFiles` inteiras a cada soltura (~20 s → ver `acervo.achar`)
    copias: dict[str, list] = {}
    _acervo.achar(chaves, varrer_o_resto=varrer, copias=copias)
    copias = {k: cs for k, cs in copias.items() if k in chaves}
    # ⭐ a cópia de ORIGEM: o MC só é perguntado sobre o master ARRASTADO que está em mais de um disco
    drives = _drives_do_mc([k for k, cs in copias.items() if len(cs) > 1]) if arrastados else {}
    achados = {c.chave: c for c in _origens(copias, drives)}
    faltam = [chaves[k] for k in chaves if k not in achados]
    if faltam and not achados and exigir:
        raise _projeto.CartaErro(f"não achei a mídia de {len(faltam)} master(s) em nenhuma Avid MediaFiles montada")
    return list(achados.values())


@rota("POST", "/carta/entregar", paciente=True)
def rota_carta_entregar(pedido: Pedido) -> Resposta:
    """PUXAR TIMELINE: a timeline `id` da Carta vai ao NLE aberto (hoje o Premiere: XML de timeline importado numa bin,
    `carta/entrega_premiere.py`), apontando a forma pedida (padrão: a mídia preferida do editor, `carta/preferencia.py`). Devolve o relatório (o que foi, o que
    ficou de fora e por quê) e o que o Premiere de fato criou — contado lá, nunca pelo retorno do import."""
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        if str(corpo.get("nle") or "premiere") != "premiere":
            return Resposta.de_json({"ok": False, "motivo": "levar timeline ao Media Composer ainda não existe (C4)"})
        from ..carta import entrega_premiere as _entrega
        from ..nle.premiere import ponte as _ponte_premiere
        import time as _time
        destino, rel = _entrega.gravar(p, str(corpo.get("id") or ""), str(corpo.get("forma") or _forma_do_premiere()))
        bin_ = str(corpo.get("bin") or "Carta Aberta")
        antes = {s["id"] for s in (_ponte_premiere.chamar("cicloSequencias", bin_) or {}).get("sequencias", [])}
        r = _ponte_premiere.chamar("cicloImportarTimeline", str(destino), bin_, prazo=600.0)
        # ⚠️ O import de XML pode terminar DEPOIS de o `importFiles` voltar (medido 2026-11-13, 26.0.2 Mac: `true` em
        #    1,4 s e nenhuma sequência na hora): conferir de novo, por um prazo, antes de dizer que não veio.
        t0 = _time.monotonic()
        while not r.get("novas") and _time.monotonic() - t0 < 90:
            _time.sleep(2)
            agora = _ponte_premiere.chamar("cicloSequencias", bin_) or {}
            novas = [s for s in agora.get("sequencias", []) if s["id"] not in antes]
            if novas:
                r = {**r, "novas": novas, "bin": agora.get("bin"), "apareceu_em_s": round(_time.monotonic() - t0, 1)}
        if not r.get("novas"):
            r["depois"] = _ponte_premiere.chamar("cicloSequencias", bin_)
        return Resposta.de_json({"ok": bool(r.get("novas")), "xml": str(destino), "relatorio": rel, "premiere": r,
                                 **({} if r.get("novas") else {"motivo": r.get("erro") or
                                     "o Premiere não criou sequência nenhuma com o XML"})})
    except Exception as e:  # noqa: BLE001 — a frase vai ao editor
        return Resposta.de_json({"ok": False, "motivo": str(e)})


_TAXA_DO_MC: dict = {}


def _taxa_do_mc() -> str:
    """A taxa do PROJETO aberto no MC (⚠️ AAF de outra taxa pode abrir o aviso de conversão, um modal). Guardada por 2 min:
    perguntar a cada armar custava 0,8 s, mais que o gesto de arrastar (medido 2026-11-27)."""
    import time as _t
    if _TAXA_DO_MC and _t.monotonic() - _TAXA_DO_MC["quando"] < 120:
        return _TAXA_DO_MC["taxa"]
    try:
        from ..avid.mcapi import MediaComposer
        with MediaComposer() as mc:
            fps = mc.projeto().get("fps") or {}
    except Exception:  # noqa: BLE001 — sem o MC agora: a taxa da Carta
        return ""
    if not (fps.get("num") and fps.get("den")):
        return ""
    taxa = f"{fps['num']}/{fps['den']}" if fps["den"] != 1 else str(fps["num"])
    _TAXA_DO_MC.update(taxa=taxa, quando=_t.monotonic())
    return taxa


@rota("POST", "/carta/arrasto/armar")
def rota_carta_arrasto_armar(pedido: Pedido) -> Resposta:
    """O editor apertou o botão sobre uma TIMELINE na lista: escreve o AAF-envelope (`carta/arrasto_saida.py`) e devolve o
    caminho, que a página guarda para a janela nativa iniciar o arrasto do ARQUIVO."""
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        from ..carta import arrasto_saida as _as
        taxa = _taxa_do_mc() or p.taxa or "24000/1001"
        r = _as.armar(str(p.raiz), [str(i) for i in corpo.get("ids") or []], str(corpo.get("nome") or ""), taxa)
        return Resposta.de_json({"ok": True, **r})
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})


@rota("POST", "/carta/arrasto/soltou")
def rota_carta_arrasto_soltou(_: Pedido) -> Resposta:
    """A janela nativa viu o arrasto terminar num alvo que ACEITOU: completa a bin numa thread."""
    from ..carta import arrasto_saida as _as
    return Resposta.de_json(_as.soltou())


@rota("GET", "/carta/arrasto/estado")
def rota_carta_arrasto_estado(_: Pedido) -> Resposta:
    from ..carta import arrasto_saida as _as
    return Resposta.de_json(_as.estado())


@rota("POST", "/carta/anexar", paciente=True)
def rota_carta_anexar(pedido: Pedido) -> Resposta:
    """Anexar um formato: a pasta de mídia vem do seletor; `ids` limita às referências escolhidas."""
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        forma = str(corpo.get("forma") or "")
        if forma not in _anexar.FORMAS:
            return Resposta.de_json({"ok": False, "motivo": f"forma desconhecida: {forma!r}"})
        pasta = _escolher_pasta(f"Escolha a pasta da mídia ({forma})")
        if pasta is None:
            return Resposta.de_json({"ok": True, "cancelado": True})
        ids = set(corpo["ids"]) if isinstance(corpo.get("ids"), list) else None
        conta = _anexar.anexar(p, pasta, forma, ids)
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})
    return Resposta.de_json({"ok": True, "pasta": pasta, "conta": _conta(conta)})


@rota("POST", "/carta/montar-dos-brutos", paciente=True)
def rota_carta_montar_dos_brutos(pedido: Pedido) -> Resposta:
    """O AGENTE monta a Carta a partir dos brutos (C0, plano 2026-12-07): `{carta, brutos, nome, casamento (o JSON ou
    o caminho dele), confirmado, dias?, fora?}` (`fora`: pastas relativas aos brutos que não entram, ex. o making of). Sem `confirmado`: só a árvore proposta, nada criado. ⛔ Só pela porta (o
    token): a Carta não aceita mídia posta à mão (autor, 2026-12-07) — não há botão para isto."""
    from .http import pedido_de_agente
    if pedido_de_agente() is None:
        return Resposta.de_json({"ok": False, "motivo": "só um agente monta a Carta dos brutos (pela porta, com o token)"})
    corpo = pedido.json() or {}
    try:
        from ..carta import dos_brutos
        casamento = corpo.get("casamento") or {}
        if isinstance(casamento, str):
            casamento = json.loads(Path(casamento).read_text(encoding="utf-8"))
        for k in ("carta", "brutos"):
            if not corpo.get(k):
                return Resposta.de_json({"ok": False, "motivo": f"falta {k!r}"})
        if not Path(corpo["carta"]).parent.is_dir():
            return Resposta.de_json({"ok": False, "motivo": f"a pasta onde a Carta vai morar não existe: "
                                                            f"{Path(corpo['carta']).parent}"})
        r = dos_brutos.montar(corpo["carta"], corpo["brutos"], casamento, str(corpo.get("nome") or
                              Path(corpo["carta"]).parent.name), bool(corpo.get("confirmado")), corpo.get("dias"),
                              [str(f) for f in (corpo.get("fora") or [])])
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})
    return Resposta.de_json({"ok": True, **r})


@rota("POST", "/carta/trazer-analise", paciente=True)
def rota_carta_trazer_analise(pedido: Pedido) -> Resposta:
    """O AGENTE traz para a Carta a análise que já existe (C1, plano 2026-12-07): `{carta, pastas: [as transcrições e
    as notas da decupagem], raizes: [onde resolver os caminhos relativos], confirmado}`. Sem `confirmado`: só a conta.
    Nenhum modelo roda. ⛔ Só pela porta (o token), como o import dos brutos."""
    from .http import pedido_de_agente
    if pedido_de_agente() is None:
        return Resposta.de_json({"ok": False, "motivo": "só um agente traz análise para a Carta (pela porta, com o token)"})
    corpo = pedido.json() or {}
    for k in ("carta", "pastas"):
        if not corpo.get(k):
            return Resposta.de_json({"ok": False, "motivo": f"falta {k!r}"})
    try:
        from ..carta import analise
        r = analise.trazer(corpo["carta"], list(corpo["pastas"]), list(corpo.get("raizes") or []),
                           bool(corpo.get("confirmado")))
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})
    return Resposta.de_json({"ok": True, **r})


# ── a JANELA (C2): a página, a árvore, o conteúdo, nova pasta, mostrar no Finder/Explorer ──────────────────────────

@rota("POST", "/app/carta")
def rota_app_carta(_: Pedido) -> Resposta:
    """O botão "Carta Aberta". Sem o app (`{"janela": false}`), a página abre em outra aba do navegador."""
    from . import aplicativo
    return Resposta.de_json(aplicativo.chamar("--carta-aberta"))


@rota("POST", "/app/carta/fixar")
def rota_app_carta_fixar(pedido: Pedido) -> Resposta:
    """O PINO da janela da Carta (`{"fixar": true}`): na frente do NLE, ou solta (autor, 2026-11-29: "ajudando em locais
    onde só temos uma tela"). Separado do pino da janela principal. Quem mexe na janela é o executável (`chamar`)."""
    from . import aplicativo
    fixar = bool((pedido.json() or {}).get("fixar"))
    return Resposta.de_json(aplicativo.chamar("--fixar-carta" if fixar else "--soltar-carta"))


@rota("POST", "/app/ajustes")
def rota_app_ajustes(_: Pedido) -> Resposta:
    """"Configurações…" do menu Carta Aberta: a janela de configurações do Ciclo Assist (a seção Carta Aberta, quando
    existir; hoje abre em Geral). Sem o app, `{"janela": false}`."""
    from . import aplicativo
    return Resposta.de_json(aplicativo.chamar("--ajustes-carta"))


@rota("GET", "/carta", exige_painel=False)
def rota_carta_pagina(_: Pedido) -> Resposta:
    """A janela da Carta Aberta: navegação de topo, como `/oficina`. Quem lê dados tem porteiro."""
    from .http import DIR_PAINEL
    return Resposta(200, (DIR_PAINEL / "carta.html").read_bytes(), "text/html; charset=utf-8",
                    {"Cache-Control": "no-store"})


@rota("POST", "/carta/arvore")
def rota_carta_arvore(pedido: Pedido) -> Resposta:
    """As pastas do projeto. `abrindo: true` (a janela acabou de abrir o projeto) roda a quarentena e a DIZ.
    ⛔ Só a janela: a quarentena MOVE arquivos, e para o agente esta rota é de leitura, sem cartão (2026-12-24)."""
    from ..carta import vista as _vista
    from .http import pedido_de_agente
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        movidos = _projeto.quarentena(p) if corpo.get("abrindo") and pedido_de_agente() is None else []
        pastas = _vista.arvore(p)
    except Exception as e:  # noqa: BLE001 — a rede caiu, a pasta sumiu: a frase vai ao editor
        return Resposta.de_json({"ok": False, "motivo": str(e)})
    return Resposta.de_json({"ok": True, "projeto": _resumo(p), "pastas": pastas,
                             "quarentena": [str(para.relative_to(p.raiz)) for _, para in movidos]})


@rota("POST", "/carta/conteudo")
def rota_carta_conteudo(pedido: Pedido) -> Resposta:
    """As linhas das pastas pedidas (a pasta virtual: várias juntas), só o DIRETO de cada uma."""
    from ..carta import vista as _vista
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        pastas = [str(x) for x in (corpo.get("pastas") or []) if isinstance(x, str)]
        linhas = _vista.conteudo(p, pastas, referenciados=bool(corpo.get("referenciados")))
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})
    return Resposta.de_json({"ok": True, "linhas": linhas})


@rota("POST", "/carta/pasta")
def rota_carta_pasta(pedido: Pedido) -> Resposta:
    """Nova pasta dentro de `dentro` (o nome é do editor; conferido dentro da raiz)."""
    from ..carta import vista as _vista
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        nova = _vista.nova_pasta(p, str(corpo.get("dentro") or ""), str(corpo.get("nome") or ""))
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})
    return Resposta.de_json({"ok": True, "pasta": nova})


@rota("POST", "/carta/revelar")
def rota_carta_revelar(pedido: Pedido) -> Resposta:
    """Abre a pasta no Finder/Explorer com os arquivos MARCADOS (`arquivos`: a OP-Atom são N — autor, 2026-11-13: o duplo
    clique marca todos). ⛔ Só caminhos que o DIÁRIO conhece (ADR 0005)."""
    import os
    import subprocess
    import sys

    from ..carta import vista as _vista
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        pedidos = [str(a) for a in (corpo.get("arquivos") or [corpo.get("arquivo") or ""]) if a]
        if not pedidos or not all(_vista.caminho_conhecido(p, a) for a in pedidos):
            return Resposta.de_json({"ok": False, "motivo": "este caminho não é de nenhuma mídia do projeto"})
        existem = [a for a in pedidos if os.path.exists(a)]
        if not existem:
            return Resposta.de_json({"ok": False, "motivo": f"o arquivo não está acessível nesta máquina "
                                     f"(o disco ou a rede pode não estar montado): {pedidos[0]}"})
        if sys.platform == "darwin":
            # ⭐ o Finder marca TODOS (o `open -R` revela um de cada vez); os caminhos vão por argumento, nunca no texto
            script = ('on run argv\nset lista to {}\nrepeat with a in argv\nset end of lista to (POSIX file (a as text)) as alias\n'
                      'end repeat\ntell application "Finder"\nactivate\nreveal lista\nselect lista\nend tell\nend run')
            subprocess.Popen(["osascript", "-e", script, *existem], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif os.name == "nt":
            # ⚠️ o `/select,` marca UM; marcar vários exige `SHOpenFolderAndSelectItems` (matriz, `pendente`)
            subprocess.Popen(f'explorer /select,"{existem[0]}"', stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(existem[0])])
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})
    return Resposta.de_json({"ok": True, "marcados": len(existem)})


# ── C2 parte 2: remover, mover e as pastas (decisões do autor de 2026-11-13; `carta/vitrine.py`) ──────────────────

def _gesto(pedido: Pedido, faz) -> Resposta:
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        return Resposta.de_json({"ok": True, **faz(p, corpo)})
    except Exception as e:  # noqa: BLE001 — CartaErro, OSError (a rede, outro editor mexendo): a frase vai ao editor
        return Resposta.de_json({"ok": False, "motivo": str(e)})


def _ids(corpo: dict) -> list[str]:
    return [str(i) for i in (corpo.get("ids") or []) if isinstance(i, str)]


def _registrar_remocao(p, o_que: str, r: dict, **extra) -> dict:
    """QUEM removeu O QUÊ (autor, 2026-11-29: "seria bom ter registro de quem apaga o quê" — a bin CORTE apareceu na
    Quarentena sem rastro). Um fato `removido` no diário da Carta: a máquina e a hora (o diário já põe), o usuário do
    sistema, se veio da janela (o editor) ou da porta (um agente), e o que saiu. ⛔ O registro nunca desfaz o gesto:
    se falhar, o gesto já aconteceu e só se perde a linha."""
    import getpass
    from ..carta import diario as _d
    from .http import pedido_de_agente
    try:
        usuario = getpass.getuser()
    except Exception:  # noqa: BLE001
        usuario = ""
    try:
        _d.acrescentar(p, {"fato": "removido", "o_que": o_que, "usuario": usuario,
                           "por": "agente" if pedido_de_agente() is not None else "janela",
                           "removidos": r.get("removidos") or [], "quarentena": r.get("quarentena") or "", **extra})
    except Exception:  # noqa: BLE001
        log.warning("não consegui registrar a remoção no diário", exc_info=True)
    return r


@rota("POST", "/carta/remover")
def rota_carta_remover(pedido: Pedido) -> Resposta:
    """Some da VISTA (vai para a área oculta). Nenhum arquivo de mídia é tocado; quem usa continua usando."""
    from ..carta import vitrine
    return _gesto(pedido, lambda p, c: _registrar_remocao(p, "item", vitrine.remover(p, _ids(c)), ids=_ids(c)))


@rota("POST", "/carta/mover")
def rota_carta_mover(pedido: Pedido) -> Resposta:
    from ..carta import vitrine
    return _gesto(pedido, lambda p, c: vitrine.mover(p, _ids(c), str(c.get("pasta") or "")))


@rota("POST", "/carta/pasta/renomear")
def rota_carta_pasta_renomear(pedido: Pedido) -> Resposta:
    from ..carta import vitrine
    return _gesto(pedido, lambda p, c: {"pasta": vitrine.renomear_pasta(p, str(c.get("pasta") or ""), str(c.get("nome") or ""))})


@rota("POST", "/carta/pasta/mover")
def rota_carta_pasta_mover(pedido: Pedido) -> Resposta:
    from ..carta import vitrine
    return _gesto(pedido, lambda p, c: {"pasta": vitrine.mover_pasta(p, str(c.get("pasta") or ""), str(c.get("para") or ""))})


@rota("POST", "/carta/pasta/remover")
def rota_carta_pasta_remover(pedido: Pedido) -> Resposta:
    from ..carta import vitrine
    return _gesto(pedido, lambda p, c: _registrar_remocao(p, "pasta", vitrine.remover_pasta(p, str(c.get("pasta") or "")),
                                                           pasta=str(c.get("pasta") or "")))


# ── a lista "A decidir" (empates e homônimos guardados no diário; `carta/decidir.py`) ──────────────────────────────

@rota("POST", "/carta/decidir")
def rota_carta_decidir(pedido: Pedido) -> Resposta:
    from ..carta import decidir
    return _gesto(pedido, lambda p, c: {"casos": [
        {k: x.get(k) for k in ("id", "caso", "nome", "pasta", "candidatos", "porque", "maquina", "ts", "arquivo",
                                       "onde", "versao", "antes", "agora")}
        for x in decidir.pendentes(p)]})


@rota("POST", "/carta/decidir/responder")
def rota_carta_decidir_responder(pedido: Pedido) -> Resposta:
    from ..carta import decidir
    return _gesto(pedido, lambda p, c: decidir.responder(p, str(c.get("pendente") or ""), str(c.get("resposta") or "")))


@rota("GET", "/carta/miniatura")
def rota_carta_miniatura(pedido: Pedido) -> Resposta:
    """A miniatura de uma linha (`?raiz=…&id=…`): o JPEG, ou 404 (a linha fica sem ela). ⛔ Só o `id` de uma referência
    ou item do projeto, e só um arquivo que o DIÁRIO conhece: nada da URL vira caminho (ADR 0005)."""
    from ..carta import miniatura
    try:
        p = _projeto_do_pedido({"raiz": pedido.consulta.get("raiz", "")})
        a = miniatura.alvo(p, pedido.consulta.get("id", ""))
        q = str(pedido.consulta.get("q", ""))
        if a and q.isdigit() and a[2] == "video":          # o quadro achado pela busca por frase (C4); só um número
            a = (a[0], int(q), a[2], a[3])
        dados = miniatura.gerar(*a) if a else None
    except Exception:  # noqa: BLE001 — sem miniatura não é erro
        dados = None
    if not dados:
        return Resposta(404, b'{"erro":"sem miniatura"}')
    return Resposta(200, dados, "image/jpeg", {"Cache-Control": "private, max-age=3600"})


@rota("POST", "/carta/premiere/preparar")
def rota_carta_premiere_preparar(pedido: Pedido) -> Resposta:
    """Passo 1 do enxerto (`carta/entrega_prproj.py`): abre (ou cria) o projeto de entrega `prproj` no Premiere e
    importa NELE, um arquivo por chamada, a mídia da timeline `id` (`trilhas`: só estas, ex. ["V1"]). Para no primeiro
    arquivo que não voltar no prazo, e diz qual. ⛔ `prproj` tem de ser um arquivo NOVO ou de entrega: nunca o do editor."""
    import time as _time
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        from ..carta import entrega_prproj as _ep, itens as _itens
        from ..nle.premiere import ponte as _ponte_premiere
        from .. import premiere_app as _app
        item = next((d for _, d in _itens.todos(p) if d["id"] == str(corpo.get("id") or "")), None)
        if item is None:
            return Resposta.de_json({"ok": False, "motivo": "não achei esta timeline no projeto"})
        trilhas = set(corpo["trilhas"]) if isinstance(corpo.get("trilhas"), list) else None
        arquivos, offline = _ep.arquivos_da_timeline(p, item, str(corpo.get("forma") or _forma_do_premiere()), trilhas)
        if isinstance(corpo.get("arquivos"), list):  # desenvolvimento: medir com uma lista curta, só dos da timeline
            pedidos = {str(a) for a in corpo["arquivos"]}
            arquivos = [a for a in arquivos if a in pedidos]
        prproj = str(corpo.get("prproj") or "")
        if not prproj.endswith(".prproj"):
            return Resposta.de_json({"ok": False, "motivo": "falta o caminho do projeto de entrega (.prproj)"})
        Path(prproj).parent.mkdir(parents=True, exist_ok=True)
        aberto = _app.abrir(prproj)
        bin_ = str(corpo.get("bin") or "Carta Aberta/Mídia")
        prazo = float(corpo.get("prazo") or 180)
        feitos = []
        for a in arquivos:
            t0 = _time.monotonic()
            try:
                r = _ponte_premiere.chamar("cicloImportar", f"bin\t{bin_}\narq\t{a}\t\n", prazo=prazo)
                f = (r or {}).get("feitos") or [{}]
                feitos.append({"arquivo": a, "s": round(_time.monotonic() - t0, 1), **f[0]})
            except Exception as e:  # noqa: BLE001 — o arquivo que travou é a resposta
                feitos.append({"arquivo": a, "s": round(_time.monotonic() - t0, 1), "travou": str(e)})
                break
        salvo = None
        if not any("travou" in f for f in feitos):
            salvo = _ponte_premiere.chamar("cicloSalvar", prazo=120.0)
        return Resposta.de_json({"ok": all("erro" not in f and "travou" not in f for f in feitos)
                                 and len(feitos) == len(arquivos),
                                 "premiere": aberto, "arquivos": len(arquivos), "feitos": feitos,
                                 "offline": offline, "salvo": salvo})
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})


@rota("POST", "/carta/premiere/molde")
def rota_carta_premiere_molde(pedido: Pedido) -> Resposta:
    """DESENVOLVIMENTO do enxerto: o Premiere monta uma sequência curta (`plano` do `cicloMontar`) no projeto aberto e
    salva — o MOLDE de como o 26.x guarda sequência, trilha e clipe, lido de volta no `.prproj` (nunca adivinhado)."""
    corpo = pedido.json() or {}
    try:
        from ..nle.premiere import ponte as _ponte_premiere
        r = _ponte_premiere.chamar("cicloMontar", str(corpo.get("plano") or ""), prazo=120.0)
        s = _ponte_premiere.chamar("cicloSalvar", prazo=120.0)
        return Resposta.de_json({"ok": "erro" not in (r or {}), "montar": r, "salvo": s})
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})


@rota("POST", "/carta/premiere/bin")
def rota_carta_premiere_bin(pedido: Pedido) -> Resposta:
    """A bin em que o Premiere poria um item novo — o DESTINO do "Importar" (a selecionada, ou a aberta por último)."""
    try:
        from ..nle.premiere import ponte as _ponte_premiere
        return Resposta.de_json({"ok": True, **(_ponte_premiere.chamar("cicloBinDeInsercao", prazo=30.0) or {})})
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})


@rota("POST", "/carta/premiere/importar", paciente=True)
def rota_carta_premiere_importar(pedido: Pedido) -> Resposta:
    """O "Importar para o Premiere" como TAREFA (o andamento por passo e o Cancelar entre eles): `_premiere_importar`."""
    return _com_tarefa(pedido, "Importando para o Premiere", _premiere_importar)


def _premiere_importar(pedido: Pedido) -> Resposta:
    """O "Importar para o Premiere" de uma TIMELINE (`id`) no projeto ABERTO do editor (`carta/importar_premiere.py`).
    `quadro`: [largura, altura] da sequência (sem ele, o do 1º clipe de imagem)."""
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        from ..carta import importar_premiere as _imp, itens as _itens
        from ..nle.premiere import ponte as _ponte_premiere
        item = next((d for _, d in _itens.todos(p) if d["id"] == str(corpo.get("id") or "")), None)
        if item is None or not item.get("timeline"):
            return Resposta.de_json({"ok": False, "motivo": "não achei esta timeline no projeto"})
        q = corpo.get("quadro")      # o do pedido (bancada); sem ele, `importar_timeline` usa o do projeto do Avid
        quadro = (int(q[0]), int(q[1])) if isinstance(q, list) and len(q) == 2 else None
        from ..nle.premiere import avisos as _avisos_pr
        tarefa = _andamento.atual()

        def relatar(frase, fracao=None, _detalhe=""):
            if fracao is None:                       # a decisão / o desconhecido: a etapa diz ao editor na hora
                _andamento.passo(frase, tarefa=tarefa)

        # ⭐ a VIGIA dos diálogos do Premiere durante o Importar (autor, 2026-11-29/30): decisão dita, só-OK respondido,
        #    o desconhecido avisado — antes o Importar ficava parado num aviso até um prazo da ponte estourar
        with _avisos_pr.vigiando("importar", relatar) as vigia:
            rel = _imp.importar_timeline(p, item, _ponte_premiere.chamar, quadro=quadro,
                                         forma=str(corpo.get("forma") or _forma_do_premiere()),
                                         modelo=str(corpo["modelo"]) if corpo.get("modelo") else None,  # desenvolvimento
                                         transcricao=(bool(corpo["transcricao_vazia"])        # desenvolvimento: força
                                                      if "transcricao_vazia" in corpo else None))
        if vigia.feitos:
            rel["avisos_respondidos"] = vigia.feitos
        if vigia.decisoes:
            rel["decisoes_do_premiere"] = vigia.decisoes
        if vigia.desconhecido:
            rel["aviso_desconhecido"] = vigia.desconhecido
        # ⭐ "o que ficou de fora vai no REGISTRO, não num diálogo" (autor, 2026-11-14): o diário do projeto
        esc = rel.get("escrita") or {}
        _diario.acrescentar(p, {"fato": "importado", "item": item["id"], "nle": "premiere",
                                "projeto_nle": rel.get("editor"), "bin": rel.get("bin"),
                                "clipes": esc.get("clipes"), "transicoes": esc.get("transicoes"),
                                "merged": esc.get("merged"), "subclipes": esc.get("subclipes"),
                                "offline": esc.get("offline"), "fora": esc.get("fora"),
                                # ⭐ o plano sem mídia nesta máquina que entrou como "Arquivo offline" (pelo nome do
                                #   original) e o recorte que não virou subclipe: o editor tem de achar no registro por
                                #   que um clipe veio vermelho (2026-11-29, o a001 da C04)
                                "offline_no_lugar": esc.get("itens_offline") or [],
                                "subclipes_fora": esc.get("subclipes_fora") or {},
                                "premiere": rel.get("premiere"), "quadro": rel.get("quadro"),
                                "merged_fora": esc.get("merged_fora"), "moldes_fora": rel.get("moldes_fora"),
                                "midia_recusada": rel.get("midia_recusada"), "marcadores": rel.get("marcadores")})
        return Resposta.de_json({"ok": True, **rel})
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})


# ── o MEDIA COMPOSER (a C4, plano 2026-11-27-carta-bilateral): o botão com o pop-up, a garantia do arrasto ─────────

@rota("POST", "/carta/avid/bins")
def rota_carta_avid_bins(_: Pedido) -> Resposta:
    """As bins do projeto aberto no MC, para o pop-up do "Importar" (`carta/importar_avid.bins`)."""
    try:
        from ..carta import importar_avid as _imp
        return Resposta.de_json({"ok": True, **_imp.bins()})
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})


def _forma_do_premiere() -> str:
    from ..carta import preferencia as _pref
    return _pref.forma_do_premiere()


@rota("POST", "/carta/preferencia")
def rota_carta_preferencia(pedido: Pedido) -> Resposta:
    """A mídia preferida do editor nesta máquina: {"preferir": "convertidos"|"originais"} grava; sem ele, só lê. Devolve
    a preferência e a ordem das formas de cada destino (`carta/preferencia.py`)."""
    from ..carta import preferencia as _pref
    corpo = pedido.json() or {}
    try:
        if corpo.get("preferir"):
            _pref.gravar(str(corpo["preferir"]))
    except ValueError as e:
        return Resposta.de_json({"ok": False, "motivo": str(e)})
    return Resposta.de_json({"ok": True, "preferir": _pref.atual(), "premiere": list(_pref.ordem("premiere")),
                             "mc": list(_pref.ordem("mc"))})


@rota("POST", "/carta/avid/importar")
def rota_carta_avid_importar(pedido: Pedido) -> Resposta:
    """O "Importar para o Media Composer" de uma TIMELINE (`id`) na bin `bin` (relativa ao projeto) ou numa bin `nova`.
    ⛔ Em SEGUNDO PLANO: responde na hora com o `trabalho`, e a página pergunta por `/carta/avid/andamento`. Esperando a
    resposta, a janela desistia (a PRODA_CORTE levou 172 s) e dizia "não consegui falar com o serviço" com a timeline
    já na bin (2026-11-27)."""
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        from ..carta import importar_avid as _imp, itens as _itens
        item = next((d for _, d in _itens.todos(p) if d["id"] == str(corpo.get("id") or "")), None)
        if item is None or not item.get("timeline"):
            return Resposta.de_json({"ok": False, "motivo": "não achei esta timeline no projeto"})

        def depois(r: dict) -> dict:
            rel, mont = r.get("relatorio") or {}, r.get("montagem") or {}
            # ⭐ "o que ficou de fora vai no REGISTRO, não num diálogo" (autor, 2026-11-14): o diário do projeto
            _diario.acrescentar(p, {"fato": "importado", "item": item["id"], "nle": "avid", "bin": r.get("bin"),
                                    "planos": rel.get("planos"), "transicoes": rel.get("transicoes"),
                                    "offline": mont.get("offline"), "fora": rel.get("fora"),
                                    # ⭐ o MOTIVO junto (2026-11-30): 30 arquivos que existiam no disco viraram offline
                                    #   no Windows e o registro não dizia por quê
                                    "falhas": [{"arquivo": x.get("arquivo"), "motivo": x.get("erro") or x.get("motivo") or ""}
                                               for x in mont.get("falhas") or []]})
            return {"nome": item["nome"], "bin": r.get("bin"), "sequencias": r.get("sequencias"),
                    "masters": r.get("masters"), "ocultos": r.get("ocultos"), "offline_a_vista": r.get("offline_a_vista"),
                    "planos": rel.get("planos"), "fora": rel.get("fora") or {},
                    # o que a montagem pôs online e por onde (o agente e o teste conferem sem abrir a bin)
                    "online": mont.get("masters_online"), "pelo_mobid": mont.get("pelo_mobid"),
                    "offline": mont.get("offline"), "falhas": len(mont.get("falhas") or []),
                    "no_record": r.get("no_record", mont.get("no_record"))}

        t = _imp.comecar(str(p.raiz), item["id"], bin_rel=str(corpo.get("bin") or ""), nova=str(corpo.get("nova") or ""),
                         depois=depois)
        return Resposta.de_json({"ok": True, "trabalho": t})
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})


@rota("POST", "/carta/avid/andamento")
def rota_carta_avid_andamento(pedido: Pedido) -> Resposta:
    """Como vai o `trabalho` do Importar: {fase: trabalhando|feito|erro, etapa, resultado | motivo}."""
    from ..carta import importar_avid as _imp
    return Resposta.de_json(_imp.andamento(str((pedido.json() or {}).get("trabalho") or "")))


# ── o BASELIGHT (etapa 3 da proposta 2026-11-22-baselight-no-app): ele só recebe ──────────────────────────────────

@rota("POST", "/carta/baselight/jobs")
def rota_carta_baselight_jobs(pedido: Pedido) -> Resposta:
    """Os jobs do Baselight desta máquina (a escolha do job da produção) e o job sugerido (o nome do projeto)."""
    corpo = pedido.json() or {}
    try:
        from ..carta import entrega_baselight as _bl
        r = _bl.jobs()
        try:
            r["sugerido"] = _projeto_do_pedido(corpo).nome
        except _projeto.CartaErro:
            r["sugerido"] = ""
        return Resposta.de_json({"ok": True, **r})
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})


def _item_timeline(p, corpo: dict) -> dict:
    from ..carta import itens as _itens
    item = next((d for _, d in _itens.todos(p) if d["id"] == str(corpo.get("id") or "")), None)
    if item is None or not item.get("timeline"):
        raise _projeto.CartaErro("não achei esta timeline no projeto")
    return item


@rota("POST", "/carta/baselight/importar", paciente=True)
def rota_carta_baselight_importar(pedido: Pedido) -> Resposta:
    """"Importar timeline" no Baselight: as mídias da Carta (sem casar), numa scene NOVA do job, conferida plano a plano."""
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        item = _item_timeline(p, corpo)
        from ..carta import entrega_baselight as _bl
        r = _bl.importar(p, item["id"], str(corpo.get("job") or ""), markers=corpo.get("markers") is not False)
        _diario.acrescentar(p, {"fato": "importado", "item": item["id"], "nle": "baselight", "job": r.get("job"),
                                "scene": r.get("scene"), "contagem": r.get("contagem"), "trocados": r.get("trocados"),
                                "markers": r.get("markers")})
        return Resposta.de_json({"ok": True, **{k: v for k, v in r.items() if k != "xmeml"}})
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})


@rota("POST", "/carta/baselight/conformar")
def rota_carta_baselight_conformar(pedido: Pedido) -> Resposta:
    """"Conformar com De Lá Pra Cá": o pedido para o painel do Conformar e o app trocando para a aba dele."""
    corpo = pedido.json() or {}
    try:
        p = _projeto_do_pedido(corpo)
        item = _item_timeline(p, corpo)
        from ..carta import entrega_baselight as _bl
        from . import aplicativo
        r = _bl.pedir_conform(p, item["id"], str(corpo.get("job") or ""))
        return Resposta.de_json({"ok": True, "nome": r["nome"], "job": r["job"],
                                 "janela": aplicativo.chamar("--conformar")})
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})


#: acao → (função do host.jsx, leva o caminho?)
_ACOES_DE_PROJETO = {"listar": ("cicloProjetosAbertos", False), "abrir": ("cicloAbrirProjeto", True),
                     "fechar": ("cicloFecharProjeto", True), "ativar": ("cicloAtivarProjeto", True),
                     "salvar": ("cicloSalvar", False), "importar_juntos": ("cicloImportarJuntos", True),
                     "importar_projeto": ("cicloImportarProjeto", True),   # bancada: provar um projeto-modelo
                     "importar_plano": ("cicloImportar", True),   # bancada: o `caminho` é o PLANO (bin/arq tabulado)
                     "carregar_no_source": ("cicloCarregarNoSource", True),   # bancada: o `caminho` é o NOME do item
                     "abrir_sequencia": ("cicloAbrirSequencia", True),   # bancada: o `caminho` é o id ou o nome
                     "tipos_de_midia": ("cicloTiposDeMidia", True)}   # bancada: o `caminho` é a bin ("" = tudo)


@rota("POST", "/carta/premiere/projetos")
def rota_carta_premiere_projetos(pedido: Pedido) -> Resposta:
    """Os projetos ABERTOS no Premiere (`acao`: listar · abrir · fechar · ativar · salvar o ativo) — o "Importar para o
    Premiere" abre a cópia de trabalho ao lado do projeto do editor e volta a ele no fim."""
    corpo = pedido.json() or {}
    acao = str(corpo.get("acao") or "listar")
    if acao not in _ACOES_DE_PROJETO:
        return Resposta.de_json({"ok": False, "motivo": f"ação desconhecida: {acao}"})
    funcao, com_caminho = _ACOES_DE_PROJETO[acao]
    try:
        from ..nle.premiere import ponte as _ponte_premiere
        args = (str(corpo.get("caminho") or ""),) if com_caminho else ()
        return Resposta.de_json({"ok": True, **(_ponte_premiere.chamar(funcao, *args, prazo=180.0) or {})})
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})


@rota("POST", "/carta/premiere/importar_sequencias", paciente=True)
def rota_carta_premiere_importar_sequencias(pedido: Pedido) -> Resposta:
    """Traz as sequências `uids` do `.prproj` `prproj` (o enxerto) para o projeto aberto, e conta o projeto antes e depois."""
    corpo = pedido.json() or {}
    try:
        from ..nle.premiere import ponte as _ponte_premiere
        return Resposta.de_json({"ok": True, **(_ponte_premiere.chamar(
            "cicloImportarSequencias", str(corpo.get("prproj") or ""), ",".join(corpo.get("uids") or []),
            prazo=600.0) or {})})
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})


@rota("POST", "/carta/premiere/ler")
def rota_carta_premiere_ler(pedido: Pedido) -> Resposta:
    """A sequência `ref` (id ou nome) do projeto aberto no Premiere, clipe a clipe em ticks — a conferência da entrega
    é o que o Premiere LÊ, nunca o arquivo que escrevemos."""
    corpo = pedido.json() or {}
    try:
        from ..nle.premiere import ponte as _ponte_premiere
        return Resposta.de_json({"ok": True, **(_ponte_premiere.chamar(
            "cicloLerSequencia", str(corpo.get("ref") or ""), "1" if corpo.get("detalhe") else "0",
            prazo=600.0 if corpo.get("detalhe") else 120.0) or {})})
    except Exception as e:  # noqa: BLE001
        return Resposta.de_json({"ok": False, "motivo": str(e)})


# ── o NAVEGADOR (etapa 5.1, 2026-11-28): Locais, colunas, caminho, a lista em páginas, os grupos, as mídias abaixo ─────
#    Leitura pura (os favoritos são do app, nunca da Carta). Plano: docs/plano/2026-11-28-carta-navegador/construcao.md

def _nav(pedido: Pedido, fazer) -> Resposta:
    corpo = pedido.json() or {}
    try:
        return Resposta.de_json({"ok": True, **fazer(corpo)})
    except Exception as e:  # noqa: BLE001 — a pasta sumiu, o volume saiu: a frase vai ao editor
        return Resposta.de_json({"ok": False, "motivo": str(e)})


@rota("POST", "/carta/nav/locais")
def rota_carta_nav_locais(pedido: Pedido) -> Resposta:
    """Os volumes montados e os favoritos desta máquina."""
    from ..carta import navegador as _n
    return _nav(pedido, lambda c: _n.locais())


@rota("POST", "/carta/nav/favorito")
def rota_carta_nav_favorito(pedido: Pedido) -> Resposta:
    """Guarda (`guardar: true`) ou tira uma pasta dos favoritos."""
    from ..carta import navegador as _n
    return _nav(pedido, lambda c: {"favoritos": _n.mudar_favorito(str(c.get("caminho") or ""), bool(c.get("guardar")))})


@rota("POST", "/carta/nav/coluna")
def rota_carta_nav_coluna(pedido: Pedido) -> Resposta:
    """As subpastas de `caminho`, cada uma com o que é (carta, sub, bin, pasta)."""
    from ..carta import navegador as _n
    return _nav(pedido, lambda c: _n.coluna(str(c.get("caminho") or "")))


@rota("POST", "/carta/nav/caminho")
def rota_carta_nav_caminho(pedido: Pedido) -> Resposta:
    """Do volume até `caminho`, um degrau por pasta (a barra de caminho e as colunas)."""
    from ..carta import navegador as _n
    return _nav(pedido, lambda c: {"degraus": _n.caminho_ate(str(c.get("caminho") or ""))})


@rota("POST", "/carta/nav/lista")
def rota_carta_nav_lista(pedido: Pedido) -> Resposta:
    """Uma página do que está direto na bin `caminho` (`inicio`, `quantos`); `referenciados` liga os grupos."""
    from ..carta import navegador as _n
    return _nav(pedido, lambda c: _n.lista(str(c.get("caminho") or ""), int(c.get("inicio") or 0),
                                           int(c.get("quantos") or _n.TAM_DA_PAGINA), bool(c.get("referenciados"))))


@rota("POST", "/carta/nav/filhos")
def rota_carta_nav_filhos(pedido: Pedido) -> Resposta:
    """Uma página do que o item `id` usa (abrir o grupo)."""
    from ..carta import navegador as _n
    return _nav(pedido, lambda c: _n.filhos_de(str(c.get("caminho") or ""), str(c.get("id") or ""),
                                               int(c.get("inicio") or 0), int(c.get("quantos") or _n.TAM_DA_PAGINA)))


@rota("POST", "/carta/nav/abrir")
def rota_carta_nav_abrir(pedido: Pedido) -> Resposta:
    """O editor ENTROU numa Carta pelas colunas: é o mesmo gesto de "Abrir projeto…" (ela passa a ser das autorizadas).
    Só abre uma pasta que É uma Carta (tem `.carta/projeto.json`); a pasta de dentro de uma abre a Carta dela."""
    from ..carta import navegador as _n

    def fazer(c):
        raiz = _n.carta_de(_n.caminho_aceito(str(c.get("caminho") or "")))
        if raiz is None:
            raise _projeto.CartaErro("esta pasta não é um projeto")
        p = _projeto.abrir(raiz)
        _autorizar(p.raiz)
        return {"projeto": _resumo(p)}
    return _nav(pedido, fazer)


@rota("POST", "/carta/nav/colunas")
def rota_carta_nav_colunas(pedido: Pedido) -> Resposta:
    """As colunas da tabela da bin `caminho`; com `colunas` (e `larguras`), grava-as na pasta da bin."""
    from ..carta import navegador as _n

    def fazer(c):
        caminho = str(c.get("caminho") or "")
        if isinstance(c.get("colunas"), list):
            return _n.gravar_colunas(caminho, c["colunas"], c.get("larguras") if isinstance(c.get("larguras"), dict) else {})
        return _n.colunas_da_bin(caminho)
    return _nav(pedido, fazer)


@rota("POST", "/carta/nav/arquivos")
def rota_carta_nav_arquivos(pedido: Pedido) -> Resposta:
    """A aba Arquivos (5.3): as mídias por trás da seleção `ids` na bin `caminho`, com as formas e o estado de cada."""
    from ..carta import navegador as _n
    return _nav(pedido, lambda c: _n.arquivos(str(c.get("caminho") or ""),
                                              [str(i) for i in (c.get("ids") or []) if isinstance(i, str)][:5000]))


@rota("POST", "/carta/nav/transcricao")
def rota_carta_nav_transcricao(pedido: Pedido) -> Resposta:
    """A aba Transcrição (C2): a fala da linha `ids[0]` da bin `caminho` — a do som, ou a herdada pelo sincronizado,
    no TC da câmera. Só leitura."""
    from ..carta import fala
    return _nav(pedido, lambda c: fala.da_selecao(str(c.get("caminho") or ""),
                                                  [str(i) for i in (c.get("ids") or []) if isinstance(i, str)][:2]))


@rota("POST", "/carta/nav/visual")
def rota_carta_nav_visual(pedido: Pedido) -> Resposta:
    """A aba Análise visual (C3): a nota da decupagem da linha `ids[0]` (no sincronizado, a da imagem dele)."""
    from ..carta import procura
    return _nav(pedido, lambda c: procura.da_selecao(str(c.get("caminho") or ""),
                                                     [str(i) for i in (c.get("ids") or []) if isinstance(i, str)][:2]))


@rota("POST", "/carta/procurar")
def rota_carta_procurar(pedido: Pedido) -> Resposta:
    """A busca por PALAVRA (C3): `{caminho (qualquer pasta ou bin da Carta), busca}` → os clipes cuja fala ou nota
    visual tem todos os termos, com o trecho e o TC. Sem modelo; só leitura."""
    from ..carta import procura
    return _nav(pedido, lambda c: procura.procurar_na_carta(str(c.get("caminho") or ""), str(c.get("busca") or "")[:200]))


@rota("POST", "/carta/procurar-frase", paciente=True)
def rota_carta_procurar_frase(pedido: Pedido) -> Resposta:
    """A busca por FRASE na imagem (C4): `{caminho, frase}` → os clipes mais parecidos pelo SigLIP, o melhor quadro de
    cada um com o TC. A frase vira vetor no servidor SigLIP do Mac; as imagens já estão na Carta. Só leitura."""
    from ..carta import vetores
    return _nav(pedido, lambda c: vetores.procurar_frase_na_carta(str(c.get("caminho") or ""), str(c.get("frase") or "")[:400]))


@rota("POST", "/carta/procurar-parecidos")
def rota_carta_procurar_parecidos(pedido: Pedido) -> Resposta:
    """"Parecidos com esta imagem" (C4.1): `{caminho, id}` → os clipes cuja imagem mais se parece com a da linha, pelos
    vetores já na Carta. Sem modelo nenhum; só leitura."""
    from ..carta import vetores
    return _nav(pedido, lambda c: vetores.procurar_parecidos_na_carta(str(c.get("caminho") or ""), str(c.get("id") or "")))


@rota("POST", "/carta/relink", paciente=True)
def rota_carta_relink(pedido: Pedido) -> Resposta:
    """"Relinkar mídia" (5.4): as mídias offline da seleção `ids` da bin `caminho`, pela forma que esta máquina usa e
    o mesmo caminho em outro volume; `destino` responde a pergunta da forma; `procurar: true` pede ANTES a pasta onde
    procurar o resto (o seletor do sistema). Sem cadeado: o diário é desta máquina, e a bin não muda."""
    from ..carta import relink

    def fazer(c):
        proj, _rel = _bin_do_pedido(c)
        ids = [str(i) for i in (c.get("ids") or []) if isinstance(i, str)][:5000]
        pasta = None
        if c.get("procurar"):
            pasta = _escolher_pasta("Escolha a pasta onde procurar as mídias que faltam")
            if pasta is None:
                return {"cancelado": True}
        destino = str(c["destino"]) if c.get("destino") else None
        return relink.relinkar(proj, ids, pasta=pasta, destino=destino, formas_pedidas=_formas_pedidas(c))
    return _nav(pedido, fazer)


def _formas_pedidas(c: dict) -> dict[str, list[str]] | None:
    """O pontual (5.5): `formas` = {mídia: [formas]} das linhas selecionadas na aba Arquivos."""
    f = c.get("formas")
    if not isinstance(f, dict):
        return None
    return {str(m): [str(k) for k in ks if isinstance(k, str)][:3] for m, ks in list(f.items())[:5000]
            if isinstance(ks, list)}


@rota("POST", "/carta/referencia/adicionar", paciente=True)
def rota_carta_referencia_adicionar(pedido: Pedido) -> Resposta:
    """"Adicionar referência" (5.5): a forma `forma` das mídias da seleção `ids` (o lote, ou só as linhas selecionadas),
    procurada numa pasta que o seletor do sistema pede. Acréscimo: nenhuma forma sai."""
    from ..carta import relink

    def fazer(c):
        proj, _rel = _bin_do_pedido(c)
        forma = str(c.get("forma") or "")
        if forma not in _anexar.FORMAS:
            raise _projeto.CartaErro(f"forma desconhecida: {forma!r}")
        ids = [str(i) for i in (c.get("ids") or []) if isinstance(i, str)][:5000]
        if not ids:
            raise _projeto.CartaErro("nenhuma mídia selecionada")
        pasta = _escolher_pasta("Escolha a pasta onde estão os arquivos a adicionar")
        if pasta is None:
            return {"cancelado": True}
        return relink.adicionar(proj, ids, pasta, forma)
    return _nav(pedido, fazer)


@rota("POST", "/carta/relink/escolher")
def rota_carta_relink_escolher(pedido: Pedido) -> Resposta:
    """O editor resolveu um EMPATE do relink: `midia`, `forma` e os `arquivos` do candidato que ele escolheu."""
    from ..carta import relink

    def fazer(c):
        proj, _rel = _bin_do_pedido(c)
        return relink.escolher(proj, str(c.get("midia") or ""), str(c.get("forma") or ""),
                               [a for a in (c.get("arquivos") or []) if isinstance(a, str)])
    return _nav(pedido, fazer)


@rota("POST", "/carta/referencia/indicar", paciente=True)
def rota_carta_referencia_indicar(pedido: Pedido) -> Resposta:
    """A referência INDICADA (5.6): o editor aponta o arquivo certo de UMA `midia` (`forma`). Sem `arquivos`, o seletor
    do sistema pede o arquivo; com `confirmar: true` (e os `arquivos` que voltaram da 1ª chamada) grava o que só pedia
    confirmação. Devolve as provas, o nível (recusa · confirma · aceita) e `gravada`."""
    from ..carta import relink

    def fazer(c):
        proj, _rel = _bin_do_pedido(c)
        midia, forma = str(c.get("midia") or ""), str(c.get("forma") or "")
        arquivos = [a for a in (c.get("arquivos") or []) if isinstance(a, str)][:64]
        if not arquivos:
            from .http import pedido_de_agente
            if pedido_de_agente() is not None:          # um agente não responde a diálogo: ele manda os arquivos
                raise _projeto.CartaErro("num pedido de agente, mande o arquivo da mídia em `arquivos`")
            from . import seletor as _seletor
            arquivos = _seletor.escolher("arquivo", False, [], "Escolha o arquivo desta mídia")
            if not arquivos:
                return {"cancelado": True}
        return {**relink.indicar(proj, midia, forma, arquivos, confirmar=bool(c.get("confirmar"))),
                "arquivos": arquivos}
    return _nav(pedido, fazer)


@rota("POST", "/carta/nav/abaixo")
def rota_carta_nav_abaixo(pedido: Pedido) -> Resposta:
    """As mídias das Cartas em `caminho` e abaixo (a busca e a análise pela Carta); `completo: false` = o prazo acabou."""
    from ..carta import navegador as _n
    return _nav(pedido, lambda c: _n.midias_abaixo(str(c.get("caminho") or "")))


# ── a bin num arquivo só, com CADEADO (proposta 2026-11-28-bin-com-cadeado) ────────────────────────────────────────
#
# A janela ABRE a bin (pega o cadeado se ela estiver livre, como no MC), chama o CICLO a cada 5 s (conferir sempre;
# renovar a cada minuto; as bins perdidas voltam para a janela avisar na hora) e FECHA ao sair dela. Assumir só a
# parada (30 min sem renovação). Estes gestos são do editor que está com a Carta autorizada.

def _bin_do_pedido(corpo: dict):
    from ..carta import navegador as _n
    proj, rel = _n._bin(str(corpo.get("caminho") or ""))
    if str(proj.raiz) not in _autorizadas():
        raise _projeto.CartaErro("este projeto não foi aberto por aqui — entre nele pelas colunas")
    return proj, rel


@rota("POST", "/carta/nav/bin/abrir")
def rota_carta_nav_bin_abrir(pedido: Pedido) -> Resposta:
    """A janela abriu a bin `caminho`: o cadeado, se livre. Devolve `cadeado` (meu · de_outro · parado)."""
    from ..carta import bins

    def fazer(c):
        proj, rel = _bin_do_pedido(c)
        return {"cadeado": bins.abrir_para_editar(proj, rel)}
    return _nav(pedido, fazer)


@rota("POST", "/carta/nav/bin/fechar")
def rota_carta_nav_bin_fechar(pedido: Pedido) -> Resposta:
    from ..carta import bins

    def fazer(c):
        proj, rel = _bin_do_pedido(c)
        bins.fechar(proj, bins.resolver(proj, rel))
        return {}
    return _nav(pedido, fazer)


@rota("POST", "/carta/nav/bin/assumir")
def rota_carta_nav_bin_assumir(pedido: Pedido) -> Resposta:
    """Assume a bin PARADA (o editor clicou "Assumir"). Recusa a que não está parada."""
    from ..carta import bins

    def fazer(c):
        proj, rel = _bin_do_pedido(c)
        return {"cadeado": bins.assumir(proj, rel)}
    return _nav(pedido, fazer)


@rota("POST", "/carta/nav/bin/pedir")
def rota_carta_nav_bin_pedir(pedido: Pedido) -> Resposta:
    """"Pedir para editar" a bin que está com outra pessoa (autor, 2026-11-29); livre = abre."""
    from ..carta import bins

    def fazer(c):
        proj, rel = _bin_do_pedido(c)
        return {"cadeado": bins.pedir(proj, rel)}
    return _nav(pedido, fazer)


@rota("POST", "/carta/nav/bin/cancelar-pedido")
def rota_carta_nav_bin_cancelar_pedido(pedido: Pedido) -> Resposta:
    from ..carta import bins

    def fazer(c):
        proj, rel = _bin_do_pedido(c)
        return {"cadeado": bins.cancelar_pedido(proj, rel)}
    return _nav(pedido, fazer)


@rota("POST", "/carta/nav/bin/responder")
def rota_carta_nav_bin_responder(pedido: Pedido) -> Resposta:
    """O dono responde ao pedido: `liberar: true` passa a bin a quem pediu; false mantém."""
    from ..carta import bins

    def fazer(c):
        proj, rel = _bin_do_pedido(c)
        return {"cadeado": bins.responder(proj, rel, bool(c.get("liberar")))}
    return _nav(pedido, fazer)


@rota("POST", "/carta/nav/ciclo")
def rota_carta_nav_ciclo(pedido: Pedido) -> Resposta:
    """O ciclo de 5 s: os cadeados meus conferidos (e renovados quando é hora); `perdidas` = as bins que deixaram de
    ser minhas agora. Com `caminho`, o estado do cadeado da bin aberta (quem lê vê o dono, e o "parado")."""
    from ..carta import bins

    def fazer(c):
        # ⭐ (2026-11-29) + as ABERTAS (a lateral), os PEDIDOS que chegaram para as minhas bins (o diálogo do dono) e as
        #   RESPOSTAS dos meus pedidos (liberou = a bin passou a ser minha; manteve; sumiu)
        out = {"perdidas": bins.ciclo(), "respostas": bins.respostas_dos_meus_pedidos()}
        out["abertas"] = bins.abertas()
        out["pedidos"] = bins.pedidos_para_mim()
        if c.get("caminho"):
            proj, rel = _bin_do_pedido(c)
            b = bins.resolver(proj, rel)
            out["cadeado"] = bins.estado(b)
            try:
                st = b.stat()
                out["marca"] = f"{st.st_mtime_ns}:{st.st_size}"     # mudou = outra pessoa gravou: a janela relê
            except OSError:
                pass
        return out
    return _nav(pedido, fazer)


@rota("POST", "/carta/bin")
def rota_carta_bin_nova(pedido: Pedido) -> Resposta:
    """Nova bin `nome` dentro da pasta `dentro` (o nome é do editor; a pasta tem de existir na Carta)."""
    from ..carta import bins

    def faz(p, corpo):
        caminho, _d = bins.nova(p, str(corpo.get("dentro") or ""), str(corpo.get("nome") or "").strip())
        return {"bin": caminho.relative_to(p.raiz.resolve()).as_posix() if caminho.is_absolute() else str(caminho),
                "caminho": str(caminho)}
    return _gesto(pedido, faz)


@rota("GET", "/api")
def rota_api(_: Pedido) -> Resposta:
    """O CATÁLOGO da porta para agentes (2026-11-29): as rotas da Carta, cada uma com a classe (leitura · escrita ·
    tela) e a descrição do handler. Pela porta: o cabeçalho `X-Ciclo-Token` com o `<dados>/plugin-token`; pelo MCP:
    `carta_catalogo`."""
    from ..mcp.ferramentas import carta as _ferr
    return Resposta.de_json({"ok": True, "porta": {"cabecalho": "X-Ciclo-Token", "token": "<dados>/plugin-token",
                                                   "mcp": "<dados>/mcp_externo.json"},
                             "rotas": _ferr.catalogo()})
