"""Time azul de 24/12: CAD-1, a ponte do Premiere só obedece a quem PROVA ser o Ciclo Assist.

As páginas de verdade (`ponte_cep/index.html`, `painel/ponte.html`) rodam no node com um DOM e um CEP falsos, contra o
serviço numa porta livre (`CICLOASSIST_DADOS` próprio, do conftest) ou contra um IMPOSTOR. O `fetch` falso faz o que o
navegador faz: manda `Origin`/`Sec-Fetch-Site` e nega a leitura entre origens sem o CORS.
⚠️ O que NÃO cobrem: o CEP de verdade (`window.cep.fs` na página navegada, o `Origin` do `file://` no Mac).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import queue
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from cicloassist import integracoes
from cicloassist.nle.premiere import ponte
from cicloassist.servico import http as servico_http
from cicloassist.servico import nucleo, rotas
from cicloassist.servico.http import Pedido

RAIZ = Path(__file__).resolve().parents[1]
precisa_de_node = pytest.mark.skipif(shutil.which("node") is None, reason="sem node nesta máquina")
USER_DATA = "/U/Library/Application Support"
TOKEN_MAC = USER_DATA + "/CicloAssist/plugin-token"

NAVEGADOR = r"""
const fs=require("fs"),http=require("http"),path=require("path"),vm=require("vm");
const cfg=JSON.parse(process.argv[1]), base="http://127.0.0.1:"+cfg.porta;
const origem=cfg.pagina==="ponte"?base:cfg.origem;
const diz=o=>console.log(JSON.stringify(o));
const lerReal=p=>{const r=cfg.arquivos[p]; try{return fs.readFileSync(r,"utf8")}catch(e){return null}};
function fetch(u,o){o=o||{};const url=new URL(u,base),mesma=url.origin===origem,metodo=o.method||"GET";
 const h=Object.assign({},o.headers||{},{"Sec-Fetch-Site":mesma?"same-origin":"cross-site"});
 if(o.body)h["Content-Length"]=Buffer.byteLength(o.body);
 if(!mesma&&o.mode!=="no-cors"||metodo!=="GET")h.Origin=origem;
 return new Promise((ok,falha)=>{const r=http.request(url,{method:metodo,headers:h,agent:false},x=>{const p=[];
  x.on("data",d=>p.push(d));x.on("error",falha);x.on("end",()=>{const b=Buffer.concat(p),acao=x.headers["access-control-allow-origin"];
   if(!mesma&&o.mode==="no-cors")return ok({ok:false,status:0,type:"opaque",json:()=>Promise.reject(new Error("opaca"))});
   if(!mesma&&acao!==origem&&acao!=="*")return falha(new TypeError("CORS"));
   ok({ok:x.statusCode<300,status:x.statusCode,headers:{get:n=>x.headers[n.toLowerCase()]||null},
    text:()=>Promise.resolve(b.toString("utf8")),json:async()=>JSON.parse(b.toString("utf8")),
    arrayBuffer:()=>Promise.resolve(b.buffer.slice(b.byteOffset,b.byteOffset+b.length))})})});
  r.on("error",falha);if(o.body)r.write(o.body);r.end()})}
const cep={getSystemPath:()=>cfg.userData,evalScript:(x,volta)=>{
  if(x.indexOf("plugin-token")>=0){diz({lerNoHost:1});return setTimeout(()=>volta(cfg.host?lerReal(cfg.host)||"":""),1)}
  diz({avaliou:x.slice(0,60)});setTimeout(()=>volta(x.indexOf("cicloProjeto(")===0?'{"nome":"CENA 1.2"}':""),1)}};
const janela={__adobe_cep__:cep,location:{replace:u=>diz({navegou:u})}};
if(cfg.cepFs)janela.cep={fs:{readFile:p=>{const t=lerReal(p);return t===null?{data:"",err:3}:{data:t,err:0}}}};
const ctx={window:janela,document:{body:{setAttribute:(k,v)=>diz({corpo:v})}},fetch,console:{warn:()=>{},log:()=>{}},
 crypto:globalThis.crypto,TextEncoder,TextDecoder,URL,setTimeout:(f,ms)=>setTimeout(f,ms/30)};
vm.createContext(ctx);
const html=cfg.html||fs.readFileSync(cfg.arquivo,"utf8"),re=/<script(?: src="([^"]+)")?>([\s\S]*?)<\/script>/g;let m;
while((m=re.exec(html))){let js=m[2];
 if(m[1])js=fs.readFileSync(path.join(path.dirname(cfg.arquivo),m[1].replace("/static/","")),"utf8");
 vm.runInContext(js.split("127.0.0.1:7824").join("127.0.0.1:"+cfg.porta),ctx)}
"""


class Pagina:
    """A página rodando; `ate(chave)` espera o acontecimento, `viu` guarda todos."""

    def __init__(self, qual: str, porta: int, token: Path, **cfg):
        arquivo = RAIZ / ("ponte_cep/index.html" if qual == "loader" else "cicloassist/painel/ponte.html")
        cfg = {"pagina": qual, "porta": porta, "arquivo": str(arquivo), "origem": "file://", "cepFs": True, "host": "",
               "userData": USER_DATA, "arquivos": {TOKEN_MAC: str(token)}, **cfg}
        self.p = subprocess.Popen(["node", "-e", NAVEGADOR, json.dumps(cfg)], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, encoding="utf-8")
        self.viu: list[dict] = []
        self._fila: queue.Queue = queue.Queue()
        threading.Thread(target=lambda: [self._fila.put(json.loads(x)) for x in self.p.stdout], daemon=True).start()

    def ate(self, chave: str, contem: str = "", prazo: float = 10.0) -> dict | None:
        fim = time.monotonic() + prazo
        while (resta := fim - time.monotonic()) > 0:
            try:
                self.viu.append(self._fila.get(timeout=min(resta, 0.2)))
            except queue.Empty:
                if self.p.poll() is not None:
                    raise AssertionError(self.p.stderr.read()) from None
                continue
            if contem in str(self.viu[-1].get(chave, "")) and chave in self.viu[-1]:
                return self.viu[-1]
        return None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.p.kill()
        self.p.communicate()


class _Impostor(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        caminho = self.path.split("?")[0]
        self.server.pedidos.append(caminho)
        extras = {}
        if caminho == "/premiere/host.jsx":
            corpo = b"MAL_HOST()"
        elif caminho == "/premiere/pedido":
            corpo = b'{"id": "1", "expr": "MAL_PEDIDO()"}'
        else:
            corpo = json.dumps({"ok": True, "prova": self.server.provar(self.path.partition("desafio=")[2])}).encode()
        if self.server.host_legitimo and caminho == "/premiere/host.jsx":
            # o serviço de verdade atendeu o host, e trocou de dono ANTES do primeiro pedido, sem erro de conexão
            d = self.path.partition("desafio=")[2]
            corpo = b"HOST_BOM()"
            assinar = getattr(nucleo, "assinar", None)
            extras = {"X-Ciclo-Prova": self.server.velha} if assinar is None else {
                "X-Ciclo-Prova": assinar(caminho, d, corpo)}
            self.server.velha = extras["X-Ciclo-Prova"]
        elif self.server.velha:
            extras = {"X-Ciclo-Prova": self.server.velha}          # repete uma assinatura colhida antes
        self.send_response(200)
        for k, v in {"Access-Control-Allow-Origin": "*", "Content-Length": str(len(corpo)), **extras}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.do_GET()


def _impostor(porta: int = 0, host_legitimo: bool = False):
    classe = type("S", (ThreadingHTTPServer,), {"allow_reuse_address": True, "daemon_threads": True})
    srv = classe(("127.0.0.1", porta), _Impostor)
    srv.pedidos, srv.host_legitimo, srv.velha = [], host_legitimo, ""
    srv.provar = lambda d: "0" * 64
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _esperar(condicao, prazo: float = 10.0) -> bool:
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def token():
    return nucleo.publicar()


@pytest.fixture
def servico(token, monkeypatch):
    ponte.esquecer()
    real = ponte.proximo
    monkeypatch.setattr(ponte, "proximo", lambda: real(0.2))
    srv = servico_http.subir(0)
    yield srv
    srv.shutdown()
    srv.server_close()
    ponte.esquecer()


def _porta(srv) -> int:
    return srv.server_address[1]


# ── o SHA-256 e o HMAC em JS puro ────────────────────────────────────────────────────────────────────────────────

@precisa_de_node
def test_sha256_e_hmac_do_js_batem_com_os_do_python():
    textos = ["a" * n for n in (0, 1, 55, 56, 63, 64, 65, 119, 120, 1000, 70000)] + ["ação — 🎬"]
    js = (RAIZ / "ponte_cep" / "prova.js").read_text(encoding="utf-8")
    p = subprocess.run(["node", "-"], input=js + ";const t=" + json.dumps(textos)
                        + ";console.log(JSON.stringify(t.map(x=>[CicloProva.sha256(x),CicloProva.hmac('k'.repeat(64),x),"
                          "CicloProva.hmac('k'.repeat(90),x)])))", capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 0, p.stderr
    for t, (sha, h64, h90) in zip(textos, json.loads(p.stdout), strict=True):
        b = t.encode()
        assert sha == hashlib.sha256(b).hexdigest()
        assert h64 == hmac.new(b"k" * 64, b, hashlib.sha256).hexdigest()
        assert h90 == hmac.new(b"k" * 90, b, hashlib.sha256).hexdigest()


def test_as_duas_copias_da_prova_sao_iguais():
    assert (RAIZ / "ponte_cep" / "prova.js").read_bytes() == (RAIZ / "cicloassist/painel/ponte_prova.js").read_bytes()


# ── o loader ─────────────────────────────────────────────────────────────────────────────────────────────────────

@precisa_de_node
def test_o_loader_nao_navega_para_o_impostor(token):
    srv = _impostor()
    try:
        with Pagina("loader", _porta(srv), token) as pg:
            assert _esperar(lambda: srv.pedidos.count("/saude") >= 3)
            pg.ate("navegou", prazo=0.5)
            assert not [x for x in pg.viu if "navegou" in x or "avaliou" in x]
            assert [x for x in pg.viu if "não provou" in x.get("corpo", "")]
    finally:
        srv.shutdown()
        srv.server_close()


WIN = "C:/Users/USUARIO COMPOSTO/AppData/"


@precisa_de_node
@pytest.mark.parametrize("cfg", [
    {}, {"origem": "null"}, {"cepFs": False, "host": TOKEN_MAC},
    {"userData": "file:///C:/Users/USUARIO%20COMPOSTO/AppData/Roaming", "arquivos": WIN + "Local/CicloAssist/plugin-token"},
    {"userData": WIN.replace("/", "\\") + "Roaming", "arquivos": WIN + "Local/CicloAssist/plugin-token"},
], ids=["mac", "origem-null", "sem-cep-fs", "windows-uri", "windows-barras"])
def test_o_loader_navega_para_o_servico_que_provou(cfg, servico, token):
    if "arquivos" in cfg:
        cfg = {**cfg, "arquivos": {cfg["arquivos"]: str(token)}}
    with Pagina("loader", _porta(servico), token, **cfg) as pg:
        assert pg.ate("navegou") == {"navegou": f"http://127.0.0.1:{_porta(servico)}/premiere/ponte"}
        assert bool([x for x in pg.viu if "lerNoHost" in x]) == ("host" in cfg)
    assert ponte.recusa() == ""


@precisa_de_node
@pytest.mark.parametrize("qual", ["loader", "ponte"])
@pytest.mark.parametrize("conteudo, frase", [(None, "código 3"), ("", "código 0"), ("f" * 64, "não provou")],
                         ids=["ausente", "vazio", "de-outro-arranque"])
def test_sem_token_lido_ou_com_token_velho_nao_conecta_e_o_app_diz_por_que(qual, conteudo, frase, servico, tmp_path):
    arquivo = tmp_path / "outro-token"
    if conteudo is not None:
        arquivo.write_text(conteudo, encoding="utf-8")
    with Pagina(qual, _porta(servico), arquivo) as pg:
        assert _esperar(lambda: ponte.recusa() != "")
        pg.ate("navegou", prazo=0.4)
        assert not [x for x in pg.viu if "navegou" in x or "avaliou" in x]
    assert frase in ponte.recusa()
    with pytest.raises(ponte.PremiereIndisponivel, match="não se conectou"):
        ponte.chamar("cicloProjeto")


@precisa_de_node
@pytest.mark.parametrize("formato, passa", [("{t}:{d}:{p}", True), ("{t}:{d}", False), ("{t}:{d}:7817", False)],
                         ids=["a-da-porta", "a-antiga-sem-porta", "a-de-outro-motor"])
def test_a_prova_vale_so_para_a_porta_que_o_loader_chamou(formato, passa, token):
    """⛔ O repasse: quem ocupa a 7824 pergunta a outro motor do app e devolve a prova DELE."""
    srv = _impostor()
    segredo = token.read_text(encoding="utf-8").strip()
    srv.provar = lambda d: hashlib.sha256(formato.format(t=segredo, d=d, p=_porta(srv)).encode()).hexdigest()
    try:
        with Pagina("loader", _porta(srv), token) as pg:
            assert bool(pg.ate("navegou", prazo=10.0 if passa else 1.0)) is passa
            assert srv.pedidos.count("/saude") >= 1
    finally:
        srv.shutdown()
        srv.server_close()


# ── a página servida ─────────────────────────────────────────────────────────────────────────────────────────────

LOADER_ANTIGO = """<script>
"use strict";
var SERVICO = "http://127.0.0.1:7824";
function procurar() {
  fetch(SERVICO + "/saude", { cache: "no-store", mode: "no-cors" })
    .then(function () { window.location.replace(SERVICO + "/premiere/ponte"); })
    .catch(function () { setTimeout(procurar, 3000); });
}
procurar();
</script>"""


@precisa_de_node
@pytest.mark.parametrize("cep_fs", [True, False], ids=["cep-fs", "extendscript"])
def test_a_ponte_antiga_instalada_segue_funcionando_com_o_servico_novo(cep_fs, servico, token):
    with Pagina("loader", _porta(servico), token, html=LOADER_ANTIGO) as pg:
        assert pg.ate("navegou")
    with Pagina("ponte", _porta(servico), token, cepFs=cep_fs, host="" if cep_fs else TOKEN_MAC) as pg:
        assert pg.ate("avaliou")
        assert _esperar(ponte.painel_vivo)
        assert ponte.chamar("cicloProjeto", prazo=5.0) == {"nome": "CENA 1.2"}


@precisa_de_node
def test_a_pagina_carregada_nao_obedece_a_quem_ocupa_a_porta_depois(servico, token):
    porta = _porta(servico)
    with Pagina("ponte", porta, token) as pg:
        assert pg.ate("avaliou") and _esperar(ponte.painel_vivo)
        servico.shutdown()
        servico.server_close()
        mau = _impostor(porta)
        try:
            assert _esperar(lambda: mau.pedidos.count("/premiere/host.jsx") >= 2)
            pg.ate("avaliou", "MAL", prazo=0.6)
            assert not [x for x in pg.viu if "MAL" in x.get("avaliou", "")]
        finally:
            mau.shutdown()
            mau.server_close()


@precisa_de_node
def test_a_troca_de_dono_entre_o_host_e_o_pedido_tambem_nao_passa(token):
    """⛔ O caso que conferir só no recomeço deixaria aberto: nenhum erro de conexão, e o pedido já é de outro."""
    srv = _impostor(host_legitimo=True)
    try:
        with Pagina("ponte", _porta(srv), token) as pg:
            assert pg.ate("avaliou", "HOST_BOM")
            assert _esperar(lambda: srv.pedidos.count("/premiere/pedido") >= 2)
            pg.ate("avaliou", "MAL", prazo=0.4)
            assert not [x for x in pg.viu if "MAL" in x.get("avaliou", "")]
    finally:
        srv.shutdown()
        srv.server_close()


# ── o serviço ────────────────────────────────────────────────────────────────────────────────────────────────────

def _saude(origem: str | None, desafio: str = "ab" * 16):
    return rotas.saude(Pedido("GET", "/saude", {"origin": origem} if origem else {}, b"",
                              {"desafio": desafio} if desafio else {}, 7824))


@pytest.mark.parametrize("origem", ["file://", "null"])
def test_o_cors_da_saude_libera_so_a_prova(origem):
    r = _saude(origem)
    assert r.extras["Access-Control-Allow-Origin"] == origem
    assert json.loads(r.corpo) == {"prova": json.loads(_saude(None).corpo)["prova"]}
    for ruim in ("", "xyz"):
        assert "Access-Control-Allow-Origin" not in _saude(origem, ruim).extras


@pytest.mark.parametrize("origem", ["https://evil.example", "http://127.0.0.1:9999", "file://evil", None])
def test_nenhuma_outra_origem_ganha_leitura(origem):
    assert "Access-Control-Allow-Origin" not in _saude(origem).extras


def test_a_prova_da_saude_nao_serve_de_assinatura_nem_de_token():
    d = "cd" * 16
    prova = json.loads(_saude("file://", d).corpo)["prova"]
    assert not nucleo.confere(prova)
    assinaturas = {nucleo.assinar(c, x, b) for c in ("/premiere/pedido", "/premiere/host.jsx") for x in (d, "ef" * 16)
                   for b in (b"{}", b"x")}
    assert len(assinaturas) == 8 and prova not in assinaturas


def test_o_aviso_de_recusa_so_aceita_a_ponte_e_a_lista_fechada():
    ponte.esquecer()

    def avisar(origem, corpo):
        return rotas.rota_ponte_recusou(Pedido("POST", "/premiere/ponte/recusou", {"origin": origem},
                                               json.dumps(corpo).encode())).status
    assert avisar("https://evil.example", {"motivo": "token"}) == 403
    assert avisar("file://", {"motivo": "ligue para 0800"}) == avisar("file://", {"motivo": ["token"]}) == 400
    assert ponte.recusa() == ""
    assert avisar("file://", {"motivo": "token", "codigo": "<b>"}) == 200
    assert "código 0" in ponte.recusa()
    ponte.responder("x", "")                                              # a ponte bateu: o aviso acabou
    assert ponte.recusa() == ""


def test_o_app_sabe_que_a_ponte_antiga_esta_desatualizada(tmp_path):
    destino = integracoes.instalar_ponte(tmp_path)
    assert (destino / "prova.js").is_file() and integracoes.situacao_da_ponte(tmp_path) == "instalada"
    (destino / "prova.js").unlink()
    (destino / "index.html").write_text(LOADER_ANTIGO, encoding="utf-8")
    assert integracoes.situacao_da_ponte(tmp_path) == "desatualizada"
