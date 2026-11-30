"""A janela da Carta com o NAVEGADOR (etapa 5.2, 2026-11-28): o que se confere sem abrir a janela.

⚠️ Um `$("x")` sem o elemento no HTML não dá erro de sintaxe: dá `null.addEventListener` na PARTIDA, e o resto do arquivo
não roda — a janela fica vazia com o serviço bem. O `node --check` está em `test_servico`."""
from __future__ import annotations

import re
from pathlib import Path

PAINEL = Path(__file__).resolve().parent.parent / "cicloassist" / "painel"


def test_todo_elemento_que_o_js_procura_existe_no_html():
    html = (PAINEL / "carta.html").read_text(encoding="utf-8")
    js = (PAINEL / "carta.js").read_text(encoding="utf-8")
    ids_html = set(re.findall(r'\bid="([^"]+)"', html))
    # os que o próprio JS cria (o fantasma do puxão, o "voltar ao padrão" do pop-up, os campos dos diálogos)
    criados = set(re.findall(r'id="([^"]+)"', js)) | set(re.findall(r'\.id = "([^"]+)"', js))
    pedidos = set(re.findall(r'\$\("([^"]+)"\)', js))
    faltam = sorted(pedidos - ids_html - criados)
    assert not faltam, f"o carta.js procura e o carta.html não tem: {faltam}"


def test_a_arvore_saiu_e_o_navegador_entrou():
    html = (PAINEL / "carta.html").read_text(encoding="utf-8")
    js = (PAINEL / "carta.js").read_text(encoding="utf-8")
    for peca in ('id="volumes"', 'id="favoritos"', 'id="colunas"', 'id="barraCaminho"', 'id="botaoColunas"'):
        assert peca in html
    assert 'id="arvore"' not in html
    for rota in ("/carta/nav/locais", "/carta/nav/coluna", "/carta/nav/caminho", "/carta/nav/lista", "/carta/nav/filhos",
                 "/carta/nav/abrir", "/carta/nav/colunas", "/carta/nav/favorito"):
        assert rota in js, rota
    assert "/carta/conteudo" not in js          # a lista vem em PÁGINAS, nunca a bin inteira de uma vez


def test_a_timeline_abre_aberta_e_o_resto_fechado():
    """Decisão 5 do autor (2026-11-28): ao abrir a bin, a timeline aberta e os subclipes fechados."""
    js = (PAINEL / "carta.js").read_text(encoding="utf-8")
    corpo = re.search(r"function grupoAberto\(chave, l, nivel\) \{(.*?)\n\}", js, re.S).group(1)
    assert "nivel === 0 && !!l.timeline" in corpo


def test_as_colunas_da_tabela_sao_as_que_o_servico_aceita():
    from cicloassist.carta import navegador as N
    js = (PAINEL / "carta.js").read_text(encoding="utf-8")
    bloco = re.search(r"var COLS = \[(.*?)\];", js, re.S).group(1)
    ids = re.findall(r'id: "([^"]+)"', bloco)
    assert set(ids) == set(N.COLUNAS_CONHECIDAS)
