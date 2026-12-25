"""A revisão de 2026-12-24, a interface: o que o editor fazia na tela e se perdia (IF-01 a 06, 08 e 10).

⚠️ Sem dependência nova: `node` puro com um DOM falso mínimo. O script da página roda INTEIRO, com o serviço falso, e o
teste entra no escopo dele (o texto do teste é colado no fim). Pula sem node, como os outros do painel.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

RAIZ = Path(__file__).resolve().parent.parent
PAINEL = RAIZ / "cicloassist" / "painel"
sys.path.insert(0, str(RAIZ / "tools"))
import servico_sem_janela as SJ  # noqa: E402

DOM = r"""
function El(tag) {
  this.tagName = (tag || "div").toUpperCase(); this.childNodes = []; this.children = this.childNodes; this.parentNode = null;
  this.dataset = {}; this.hidden = false; this.disabled = false; this.checked = false; this.value = ""; this.className = "";
  this.innerHTML = ""; this.title = ""; this.options = []; this.files = []; this.ouvintes = {}; this.achados = {}; this.atributos = {};
  this.style = { setProperty: function () {}, removeProperty: function () {} }; this._t = "";
  var eu = this;
  this.classList = {
    lista: function () { return eu.className.split(/\s+/).filter(Boolean); },
    contains: function (c) { return this.lista().indexOf(c) >= 0; },
    add: function () { [].forEach.call(arguments, function (c) { if (!eu.classList.contains(c)) { eu.className = (eu.className + " " + c).trim(); } }); },
    remove: function () { var f = [].slice.call(arguments); eu.className = this.lista().filter(function (c) { return f.indexOf(c) < 0; }).join(" "); },
    toggle: function (c, sim) { var q = sim === undefined ? !this.contains(c) : sim; if (q) { this.add(c); } else { this.remove(c); } return q; } };
}
El.prototype = {
  get textContent() { return this.childNodes.length ? this.childNodes.map(function (c) { return c.textContent; }).join("") : this._t; },
  set textContent(t) { this.childNodes.forEach(function (c) { c.parentNode = null; }); this.childNodes.length = 0; this._t = String(t); },
  get firstChild() { return this.childNodes[0] || this.querySelector(":primeiro"); },
  get lastElementChild() { return this.childNodes[this.childNodes.length - 1] || null; },
  get isConnected() { return true; }, get parentElement() { return this.parentNode; },
  appendChild: function (f) { return this.insertBefore(f, null); },
  insertBefore: function (f, antes) {
    if (f.parentNode) { f.remove(); }
    var i = antes ? this.childNodes.indexOf(antes) : -1;
    if (i < 0) { this.childNodes.push(f); } else { this.childNodes.splice(i, 0, f); }
    f.parentNode = this; return f; },
  remove: function () { if (this.parentNode) { var v = this.parentNode.childNodes; v.splice(v.indexOf(this), 1); this.parentNode = null; } },
  replaceWith: function (n) { var p = this.parentNode; if (p) { p.insertBefore(n, this); this.remove(); } },
  addEventListener: function (t, f) { (this.ouvintes[t] = this.ouvintes[t] || []).push(f); }, removeEventListener: function () {},
  dispara: function (t, extra) { var eu = this, e = Object.assign({ target: this, preventDefault: function () {}, stopPropagation: function () {} }, extra);
    (this.ouvintes[t] || []).forEach(function (f) { f.call(eu, e); }); },
  click: function () { if (!this.disabled) { this.dispara("click"); } },
  setAttribute: function (k, v) { this.atributos[k] = String(v); }, getAttribute: function (k) { return k in this.atributos ? this.atributos[k] : null; },
  removeAttribute: function (k) { delete this.atributos[k]; },
  querySelector: function (s) { return this.achados[s] || (this.achados[s] = new El()); }, querySelectorAll: function () { return []; },
  closest: function () { return null; }, contains: function () { return false; }, insertAdjacentHTML: function () {},
  getBoundingClientRect: function () { return { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 }; },
  scrollIntoView: function () {}, focus: function () {}, blur: function () {}, select: function () {},
  offsetWidth: 100, offsetHeight: 20, clientWidth: 800, clientHeight: 600, scrollWidth: 0, scrollHeight: 0, scrollTop: 0
};
var porId = {}, guardado = {}, pedidos = [], navegou = [];
var document = Object.assign(new El("document"), { hidden: false, body: new El("body"), documentElement: new El("html"), activeElement: null,
  getElementById: function (i) { return porId[i] || (porId[i] = new El()); }, createElement: function (t) { return new El(t); },
  createElementNS: function (n, t) { return new El(t); }, createTextNode: function (t) { var e = new El(); e._t = t; return e; },
  elementFromPoint: function () { return null; } });
var localStorage = { getItem: function (k) { return k in guardado ? guardado[k] : null; }, setItem: function (k, v) { guardado[k] = v; }, removeItem: function (k) { delete guardado[k]; } };
var sessionStorage = localStorage;
var location = { search: BUSCA_DA_URL, pathname: "/painel", hash: "", href: "http://127.0.0.1/painel", replace: function (u) { navegou.push(u); }, reload: function () { navegou.push("reload"); } };
var navigator = { platform: "MacIntel", userAgent: "node" };
var window = globalThis; window.location = location; window.document = document; window.addEventListener = function () {}; window.parent = window; window.innerHeight = 800; window.innerWidth = 1200;
window.matchMedia = function () { return { matches: false, addEventListener: function () {} }; };
globalThis.localStorage = localStorage;
function fetch(u, o) {
  var c = o && o.body ? JSON.parse(o.body) : null; pedidos.push([u, c]);
  return Promise.resolve(servico(u, c)).then(function (r) { r = r || { ok: true };
    return { ok: true, status: 200, body: null, json: function () { return Promise.resolve(JSON.parse(JSON.stringify(r))); } }; });
}
// ⏱ o relógio da página anda 20× mais depressa: o teste não espera os segundos do editor
var relogioReal = setTimeout, agoraReal = Date.now, nasceu = Date.now(), VEZES = 20;
globalThis.setTimeout = function (f, ms) { return relogioReal(f, (ms || 0) / VEZES); };
globalThis.setInterval = function (f, ms) { return 0; };
Date.now = function () { return nasceu + (agoraReal() - nasceu) * VEZES; };
function espera(ms) { return new Promise(function (r) { relogioReal(r, ms); }); }
"""


def pagina(script: str, servico: str, prova: str, url: str = "") -> dict:
    """Roda o script da página com `servico(rota, corpo)` e o corpo de `prova` (async) no escopo dele; devolve o que ela disse."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node não está instalado; o painel não é conferido nesta máquina")
    fonte = (PAINEL / script).read_text(encoding="utf-8")
    programa = (f"var BUSCA_DA_URL = {json.dumps(url)};\n{DOM}\n{servico}\n{fonte}\n"
                f"(async function () {{ await espera(60);\n{prova}\n}})().then(function (r) {{ console.log('PROVA' + JSON.stringify(r)); process.exit(0); }},"
                " function (e) { console.error(e && e.stack || e); process.exit(3); });")
    r = subprocess.run([node, "-"], input=programa, capture_output=True, text=True, timeout=60, encoding="utf-8")
    dito = [x for x in r.stdout.splitlines() if x.startswith("PROVA")]
    assert r.returncode == 0 and dito, r.stderr[-3000:] or r.stdout[-3000:]
    return json.loads(dito[-1][5:])


# ── a Carta Aberta ───────────────────────────────────────────────────────────────────────────────────────────────

CARTA = r"""
var N = 250, fase = "trabalhando", existe = ["/V", "/V/P", "/V/P/cenas", "/V/P/A.cartabin"];
guardado["carta.caminho"] = "/V/P/A.cartabin";
function linhaFalsa(i) { return { id: "r" + i, nome: "clipe " + i, tipo: i ? "vídeo" : "timeline", timeline: !i, status: "ok", filhos: 0, caminhos: [], pasta: "A.cartabin", duracao: "" }; }
function servico(u, c) {
  if (u === "/carta/nav/locais") { return { ok: true, volumes: [{ nome: "V", caminho: "/V" }], favoritos: [] }; }
  if (u === "/carta/projetos") { return { projetos: [] }; }
  if (u === "/conexao") { return { avid: true }; }
  if (u === "/carta/nav/caminho") {
    if (existe.indexOf(c.caminho) < 0) { return { ok: false, motivo: "essa pasta não existe: " + c.caminho }; }
    var a = ""; return { ok: true, degraus: c.caminho.split("/").slice(1).map(function (x) { a += "/" + x; return { nome: x, caminho: a }; }) };
  }
  if (u === "/carta/nav/coluna") {
    if (existe.indexOf(c.caminho) < 0) { return { ok: false, motivo: "não existe" }; }
    return { ok: true, caminho: c.caminho, nome: c.caminho, carta: c.caminho.indexOf("/V/P") === 0 ? { raiz: "/V/P" } : null,
      pastas: existe.filter(function (x) { return x.indexOf(c.caminho + "/") === 0 && x.slice(c.caminho.length + 1).indexOf("/") < 0; })
        .map(function (x) { return { nome: x.split("/").pop(), caminho: x, tipo: /cartabin$/.test(x) ? "bin" : "pasta" }; }) };
  }
  if (u === "/carta/nav/abrir") { return { ok: true, projeto: { raiz: "/V/P", nome: "P" } }; }
  if (u === "/carta/arvore") { return { ok: true, projeto: { raiz: "/V/P", nome: "P" }, pastas: [] }; }
  if (u === "/carta/decidir") { return { ok: true, casos: [] }; }
  if (u === "/carta/nav/lista") {   // ⚠️ o teto de 2000 por pedido é o de `navegador.lista`
    var ls = []; for (var i = c.inicio; i < Math.min(N, c.inicio + Math.min(c.quantos, 2000)); i++) { ls.push(linhaFalsa(i)); }
    return { ok: true, linhas: ls, total: N };
  }
  if (u === "/carta/nav/arquivos") { return { ok: true, completo: true, midias: [], contas: { online: 0, midias: 0 } }; }
  if (u === "/carta/nav/ciclo") { return { ok: true, cadeado: { estado: "meu" }, abertas: [] }; }
  if (u === "/carta/avid/bins") { return { ok: true, bins: ["X.avb"], sugerida: "X.avb" }; }
  if (u === "/carta/avid/importar") { return { ok: true, trabalho: "t" }; }
  if (u === "/carta/avid/andamento") { return fase === "feito" ? { fase: fase, resultado: { nome: "TL", bin: "X.avb", planos: 3 } } : { fase: fase }; }
  if (u === "/carta/pasta/renomear") { existe = existe.map(function (x) { return x === "/V/P/cenas" ? "/V/P/" + c.nome : x; }); return { ok: true, pasta: c.nome }; }
  if (u === "/carta/pasta/remover") { existe = existe.filter(function (x) { return x !== "/V/P/cenas"; }); return { ok: true, removidos: [] }; }
  return { ok: true };
}
function pediu(rota) { return pedidos.some(function (p) { return p[0] === rota; }); }
"""


def test_IF01_o_importar_em_andamento_nao_prende_nem_fecha_o_dialogo_seguinte():
    r = pagina("carta.js", CARTA, r"""
      document.querySelector = function (s) { return /ondeAvid/.test(s) ? { value: "bin" } : null; };
      perguntarAvid(linhasNaTela[0]); await espera(30);
      $("campoBinAvid").value = "X.avb"; $("dialogo").dispara("submit"); await espera(30);
      var pedidoDeImportar = pediu("/carta/avid/importar"), fechou = $("dialogoFundo").hidden;
      dialogoNovaPasta(""); $("campoPasta").value = "Cena 12";
      var okVivo = !$("dOk").disabled;
      fase = "feito"; await espera(300);
      var aberto = !$("dialogoFundo").hidden && !importando;
      if (!$("dOk").disabled) { $("dialogo").dispara("submit"); } await espera(30);
      return { importou: pedidoDeImportar && fechou, okVivo: okVivo, aberto: aberto, criou: pediu("/carta/pasta") };""")
    assert r == {"importou": True, "okVivo": True, "aberto": True, "criou": True}


def test_IF01_o_dialogo_comum_segue_fechando_ao_dar_certo_e_mostrando_o_erro():
    r = pagina("carta.js", CARTA, r"""
      dialogo("a", "b", "ok", "", function () { return Promise.reject("deu ruim"); });
      $("dialogo").dispara("submit"); await espera(5);
      var erro = [$("dErro").textContent, $("dErro").hidden, $("dOk").disabled, $("dialogoFundo").hidden];
      dialogo("a", "b", "ok", "", function () { return Promise.resolve(); });
      $("dialogo").dispara("submit"); await espera(5);
      return { erro: erro, fechou: $("dialogoFundo").hidden, livre: !$("dOk").disabled };""")
    assert r == {"erro": ["deu ruim", False, False, False], "fechou": True, "livre": True}


@pytest.mark.parametrize("total,alvo", [(250, 240), (3200, 3100)])
def test_IF04_o_achado_da_busca_alem_da_pagina_carregada_e_selecionado(total, alvo):
    """E o relógio (`lerConteudo` a cada 10 s) não pode encolher a lista de volta (o serviço entrega 2000 por pedido)."""
    r = pagina("carta.js", CARTA.replace("N = 250", f"N = {total}"), r"""
      var antes = linhasNaTela.length;
      irPara("r%d", "A.cartabin", false); await espera(250);
      var ids = idsSelecionados(); await lerConteudo();
      return { antes: antes, ids: ids, segue: linhasSelecionadas().length };""" % alvo)
    assert r == {"antes": 200, "ids": [f"r{alvo}"], "segue": 1}


def test_IF04_o_item_que_saiu_da_carta_e_dito_e_nao_fica_pendente():
    r = pagina("carta.js", CARTA, r"""
      irPara("sumiu", "A.cartabin", false); await espera(100);
      return { faixa: $("faixa").querySelector(".conta").innerHTML, sel: idsSelecionados().length };""")
    assert "não está mais nesta Carta" in r["faixa"] and r["sel"] == 0


@pytest.mark.parametrize("gesto,destino", [("renomear", "/V/P/CENAS 2"), ("remover", "/V/P")])
def test_IF05_mexer_na_pasta_em_que_se_esta_leva_as_colunas_junto(gesto, destino):
    r = pagina("carta.js", CARTA, r"""
      await navegar("/V/P/cenas"); $("faixa").hidden = true; $("faixa").className = "";
      if ("%s" === "renomear") { dialogoRenomearPasta("cenas"); $("campoPasta").value = "CENAS 2"; } else { dialogoRemoverPasta("cenas"); }
      $("dialogo").dispara("submit"); await espera(60);
      var nomes = colunasNav.reduce(function (s, c) { return s.concat(c.pastas.map(function (p) { return p.nome; })); }, []);
      return { aqui: caminhoAtual, erro: /erro/.test($("faixa").className), velha: nomes.indexOf("cenas") >= 0 };""" % gesto)
    assert r == {"aqui": destino, "erro": False, "velha": False}


# ── a janela Fluxos e Agentes ────────────────────────────────────────────────────────────────────────────────────

OFICINA = r"""
function fl(nome, titulo) { return { nome: nome, titulo: titulo, descricao: "", parametros: {}, origem: "editor", nos: [], ligacoes: [], posicoes: null, problemas: [] }; }
var disco = [fl("a", "Fluxo A")];
function servico(u, c) {
  if (u === "/oficina/dados") { return { fluxos: disco, agentes: [], pecas: [], programas: {}, excluidos_do_programa: [] }; }
  if (u === "/fluxo") { return { fluxo: null }; }
  if (u === "/oficina/importar") { disco.push(fl("b", "Importado B")); return { ok: true, nome: "b", avisos: [] }; }
  if (u === "/oficina/salvar") { disco[0].titulo = c.titulo; return { ok: true, nome: "a" }; }
  return { ok: true };
}
"""


def test_IF03_importar_um_fluxo_nao_descarta_o_que_nao_foi_salvo_no_aberto():
    r = pagina("oficina.js", OFICINA, r"""
      var g = grafoDe(aberto); g.titulo = g.fluxo.titulo = "EDITADO"; g.sujo = true;
      document.getElementById("importarFluxo").dispara("click"); await espera(40);
      var a = dados.fluxos.filter(function (f) { return f.nome === "a"; })[0];
      var depois = { aberto: aberto.nome, titulo: a.titulo, sujo: !!(a.grafo && a.grafo.sujo) };
      abrir(a); salvar(); await espera(40);
      a = dados.fluxos.filter(function (f) { return f.nome === "a"; })[0];
      depois.salvo = [a.titulo, !!(a.grafo && a.grafo.sujo)];
      return depois;""")
    assert r == {"aberto": "b", "titulo": "EDITADO", "sujo": True, "salvo": ["EDITADO", False]}


# ── o painel ─────────────────────────────────────────────────────────────────────────────────────────────────────

ASSISTIR = r"""
var turnoVivo = [], conexao = { avid: true };
function servico(u, c) {
  if (u === "/busca/frase") { return espera(c.termos === "drone" ? 80 : 5).then(function () { return { ok: false, erro: "RESPOSTA DE " + c.termos }; }); }
  if (u === "/conversa/historico") { return { turnos: turnoVivo }; }
  if (u === "/conexao") { return conexao; }
  if (u === "/nle") { return { ok: true, nle: "premiere" }; }
  return { ok: true };
}
"""


def test_IF06_a_resposta_da_busca_anterior_nao_cobre_a_nova():
    r = pagina("painel.js", ASSISTIR, r"""
      busFrase.value = "drone"; procurarPorFrase(); busFrase.value = "praia"; procurarPorFrase();
      await espera(150); return busRecado.textContent;""")
    assert r == "RESPOSTA DE praia"


def test_IF08_trocar_de_nle_no_meio_da_resposta_espera_o_turno_acabar():
    r = pagina("painel.js", ASSISTIR, r"""
      conexao = { avid: true, premiere: true }; navegou = []; ocupado = true;
      var s = document.getElementById("qualNle"); s.value = "premiere"; s.dispara("change"); await espera(20);
      escolherONle(); await espera(20);
      var no_meio = { navegou: navegou.length, gravou: pedidos.some(function (p) { return p[0] === "/nle" && p[1] && p[1].nle === "premiere"; }), seletor: s.value };
      ocupado = false; escolherONle(); await espera(20);
      return { no_meio: no_meio, depois: navegou };""", url="?casca=app&nle=avid")
    assert r["no_meio"] == {"navegou": 0, "gravou": True, "seletor": "premiere"}
    assert len(r["depois"]) == 1 and "nle=premiere" in r["depois"][0]


@pytest.mark.parametrize("fim,aviso", [({"estado": "pronto", "erro": ""}, None), ({"estado": "erro", "erro": "sem conta"}, "sem conta")])
def test_IF08_a_tela_recarregada_no_meio_acompanha_o_turno_ate_o_fim(fim, aviso):
    r = pagina("painel.js", ASSISTIR, r"""
      conversa.textContent = "";
      turnoVivo = [{ id: "t1", editor: "monte", ferramentas: [], resposta: "co", estado: "correndo" }];
      redesenharAConversa(); await espera(30);
      var antes = conversa.textContent;
      Object.assign(turnoVivo[0], { resposta: "corte pronto" }, %s); await espera(250);
      return { antes: antes, depois: conversa.textContent };""" % json.dumps(fim))
    assert "ainda respondendo" in r["antes"]
    assert "ainda respondendo" not in r["depois"] and "corte pronto" in r["depois"]
    assert aviso is None or aviso in r["depois"]


# ── a janela de espera ───────────────────────────────────────────────────────────────────────────────────────────

def test_IF10_sem_tarefa_a_janela_de_espera_para_de_dizer_que_trabalha():
    r = pagina("espera.js", r"""
      var tarefa = { estado: "andando", segundos: 3, parada_ha: 0, titulo: "Levando", etapa: "x", de: 0 };
      function servico() { return { ok: true, tarefa: tarefa }; }""", r"""
      var t = document.getElementById("titulo"), viva = t.textContent;
      tarefa = null; await espera(250); var fim = [t.textContent, document.getElementById("relogio").textContent];
      tarefa = { estado: "andando", segundos: 1, parada_ha: 0, titulo: "Outra", etapa: "y", de: 0 }; await espera(60);
      return { viva: viva, fim: fim, outra: t.textContent };""")
    assert r == {"viva": "Levando", "fim": ["Terminado", ""], "outra": "Outra"}


# ── o conjunto sem janela (IF-02) ────────────────────────────────────────────────────────────────────────────────

class _Motor:
    """Um motor falso numa porta livre; com `token`, sabe responder ao desafio."""

    def __init__(self, token: str = ""):
        import hashlib

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                d = (parse_qs(urlparse(self.path).query).get("desafio") or [""])[0]
                corpo = {"ok": True}
                if token:
                    corpo["prova"] = hashlib.sha256(f"{token}:{d}:{self.server.server_address[1]}".encode()).hexdigest()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(corpo).encode())

            def log_message(self, *a):
                pass
        self.http = HTTPServer(("127.0.0.1", 0), H)
        self.porta = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def fechar(self):
        self.http.shutdown()
        self.http.server_close()


def _livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture()
def conjunto(monkeypatch, tmp_path):
    """⛔ Portas livres e a pasta de dados do teste: os serviços do editor não são tocados."""
    monkeypatch.setenv("CICLOASSIST_DADOS", str(tmp_path))
    for nome in ("PORTA_SERVICO", "PORTA_SINCRONIZAR", "PORTA_CONFORMAR"):
        monkeypatch.setattr(SJ, nome, _livre())
    (tmp_path / "plugin-token").write_text("segredo-do-teste", encoding="utf-8")
    monkeypatch.setattr(SJ, "_python", lambda raiz: Path(sys.executable))
    motores, subidos = [], []

    class P:
        def __init__(self, cmd, **k):
            subidos.append(cmd)
            porta = (SJ.PORTA_SERVICO if "cicloassist.servico" in cmd else
                     SJ.PORTA_CONFORMAR if "conformar" in cmd[1] else SJ.PORTA_SINCRONIZAR)
            s = socket.create_server(("127.0.0.1", porta))
            motores.append(s)
            self.pid = os.getpid()
    monkeypatch.setattr(SJ.subprocess, "Popen", P)
    yield subidos
    for s in motores:
        s.close()


def test_IF02_sobe_so_o_que_falta_e_adota_o_motor_que_prova_quem_e(conjunto, monkeypatch):
    """A janela abriu por cima do conjunto e fechou: o Sincronizar ficou, o serviço não. O MCP tem de voltar."""
    m = _Motor("segredo-do-teste")
    monkeypatch.setattr(SJ, "PORTA_SINCRONIZAR", m.porta)
    try:
        assert SJ.iniciar() == 0
    finally:
        m.fechar()
    assert len(conjunto) == 2 and not any("sincronizar" in " ".join(c) for c in conjunto)
    assert "/externo" in SJ._ler()["url"] and "sincronizar" not in SJ._ler()["pids"]


@pytest.mark.parametrize("qual", ["PORTA_SINCRONIZAR", "PORTA_CONFORMAR"])
def test_IF02_quem_nao_prova_nao_e_adotado_e_nada_sobe(conjunto, monkeypatch, capsys, qual):
    m = _Motor()
    monkeypatch.setattr(SJ, qual, m.porta)
    try:
        assert SJ.iniciar() == 1
    finally:
        m.fechar()
    assert conjunto == [] and "não provou" in capsys.readouterr().out


def test_IF02_com_o_servico_no_ar_continua_recusando(conjunto, monkeypatch):
    m = _Motor("segredo-do-teste")
    monkeypatch.setattr(SJ, "PORTA_SERVICO", m.porta)
    try:
        assert SJ.iniciar() == 1 and conjunto == []
    finally:
        m.fechar()


def _processo(caminho: Path, porta: int, *args: str) -> subprocess.Popen:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text("import socket,sys,time\ns=socket.create_server(('127.0.0.1',int(sys.argv[1])))\nprint('ok',flush=True)\ntime.sleep(60)\n",
                       encoding="utf-8")
    p = subprocess.Popen([sys.executable, str(caminho), str(porta), *args], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "ok"
    return p


@pytest.mark.skipif(os.name != "nt" and not shutil.which("lsof"), reason="sem lsof")
def test_IF02_parar_encerra_o_sincronizar_que_sobrou_e_nunca_o_que_nao_reconhece(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("CICLOASSIST_DADOS", str(tmp_path / "dados"))
    monkeypatch.setattr(SJ, "PORTA_SERVICO", _livre())
    relogio = iter(range(0, 10_000, 15))
    monkeypatch.setattr(SJ.time, "time", lambda: next(relogio))          # as portas dos que ficam: sem esperar 20 s
    ps, pc = _livre(), _livre()
    monkeypatch.setattr(SJ, "PORTA_SINCRONIZAR", ps)
    monkeypatch.setattr(SJ, "PORTA_CONFORMAR", pc)
    nosso = _processo(tmp_path / "modulos/sincronizar/servidor/servidor.py", ps)
    da_janela = _processo(tmp_path / "plugins/media-composer/servico/main.py", pc, "--pai", "1")
    alheio = _processo(tmp_path / "outro.py", _livre())
    try:
        SJ.arquivo().parent.mkdir(parents=True, exist_ok=True)
        # ⚠️ o PID gravado foi reciclado: hoje é de outro programa
        SJ.arquivo().write_text(json.dumps({"url": "x", "pids": {"servico": alheio.pid}}), encoding="utf-8")
        assert SJ.parar() == 0
        assert nosso.wait(10) is not None
        assert alheio.poll() is None and da_janela.poll() is None
        assert "não reconheço" in capsys.readouterr().out and not SJ.arquivo().exists()
    finally:
        for p in (nosso, da_janela, alheio):
            p.kill()
            p.wait()
