"""Releitura de 24/12: a diária que falhou é dita junto das que saíram, e a montagem no Premiere só esvazia a sequência
que ela mesma criou."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from cicloassist import sincronizar as S
from cicloassist.mcp.ferramentas import sincronizar as F

PAGINA = Path(__file__).resolve().parents[1] / "modulos" / "sincronizar" / "pagina"
precisa_de_node = pytest.mark.skipif(shutil.which("node") is None, reason="sem node nesta máquina")
MAPA = {"groups": [{"name": "D01", "fps": 25, "camera_groups": []}, {"name": "D02", "error": "S01.wav não abre"}]}


def _node(programa: str):
    p = subprocess.run(["node", "-"], input=programa, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr[-1500:]
    return json.loads(p.stdout)


def test_o_chat_no_premiere_diz_a_diaria_que_faltou(monkeypatch):
    monkeypatch.setattr(F, "_no_avid", lambda: False)
    monkeypatch.setattr(F, "fontes_do_pedido", lambda f: {"fontes": [], "offline": []})
    monkeypatch.setattr(F, "resumo_das", lambda f: [])
    monkeypatch.setattr(F._premiere, "projeto_aberto", lambda: "/p/A.prproj")
    monkeypatch.setattr(F, "rodar_sync", lambda f, m: ("j1", MAPA, []))
    monkeypatch.setattr(F, "projeto_mudou", lambda p: "")
    monkeypatch.setattr(F._sinc, "mandar_montar", lambda *a, **k: "m1")
    monkeypatch.setattr(F._sinc, "esperar_montagem", lambda *a, **k: {"estado": "feito", "resumo": "ok|placed=3|audio=1"})
    r = F.sincronizar(nome="D")
    assert "D02" in r["feito"] and "D02" in r["agora"] and "S01.wav não abre" in r["agora"]


def test_sem_falha_nada_muda():
    assert S.diarias_que_faltaram(S.resumo_do_mapa({"groups": [{"name": "D01"}]})) == ""


@precisa_de_node
def test_a_tela_diz_a_diaria_que_faltou():
    texto = (PAGINA / "painel.html").read_text(encoding="utf-8")
    a = texto.index("  function avisosDoSync(")
    funcao = texto[a:texto.index("\n  }\n", a) + 5]
    avisos = _node("const DUVIDAS=[]; const t=(k,v)=>k+JSON.stringify(v||{});" + funcao
                   + f"console.log(JSON.stringify(avisosDoSync({json.dumps(MAPA)})))")
    assert len(avisos) == 1 and "D02" in avisos[0] and "S01.wav" in avisos[0]
    for idioma in ("pt-BR", "en"):
        frase = json.loads((PAGINA / "i18n" / f"{idioma}.json").read_text(encoding="utf-8"))["app"]["dailiesFailed"]
        assert "{{names}}" in frase


def _nova_sequencia(cria: str):
    """`cria`: o que o Premiere faz ao criar — "ativa", "sem_ativar" (cria e não ativa) ou "nada" (sem erro e sem criar)."""
    return _node("""
const vm=require("vm"), fs=require("fs");
function trilhas(n){ const t={numTracks:1,0:{clips:null}}; const l=[]; for(let i=0;i<n;i++) l.push({remove(){ l.splice(l.indexOf(this),1); }});
  t[0].clips=new Proxy(l,{get:(o,k)=>k==="numItems"?o.length:o[k]}); t.quantos=()=>l.length; return t; }
const seq=(id)=>({sequenceID:id,videoTracks:trilhas(3),audioTracks:trilhas(3)});
const editor=seq("editor"), lista=[editor], modo=%s;
const project={activeSequence:editor, rootItem:{}, get sequences(){ return Object.assign({numSequences:lista.length},lista); },
  createNewSequenceFromClips(){ if(modo==="nada") return; const n=seq("nova"); lista.push(n); if(modo==="ativa") project.activeSequence=n; },
  createNewSequence(){} };
const ctx={app:{project}}; vm.createContext(ctx); vm.runInContext(fs.readFileSync(%s,"utf8"),ctx);
const r=ctx.sincNewEmptySequence("X",{});
console.log(JSON.stringify({id:r?r.sequenceID:null, ativa:project.activeSequence.sequenceID,
  doEditor:editor.videoTracks.quantos()+editor.audioTracks.quantos()}));
""" % (json.dumps(cria), json.dumps(str(PAGINA / "host.jsx"))))


@precisa_de_node
@pytest.mark.parametrize("cria, id_", [("ativa", "nova"), ("sem_ativar", "nova"), ("nada", None)])
def test_a_sequencia_do_editor_nunca_e_esvaziada(cria, id_):
    r = _nova_sequencia(cria)
    assert r["doEditor"] == 6 and r["id"] == id_
    if id_:
        assert r["ativa"] == id_


@precisa_de_node
@pytest.mark.parametrize("programa", ["premiere", "mc"])
def test_o_pedido_e_o_do_clique_mesmo_que_tudo_mude_durante_o_sync(programa):
    texto = (PAGINA / "painel.html").read_text(encoding="utf-8")
    rot = texto.index("  function rotulos()")
    inicio = texto.find("  function pedidoDoClique(")
    clique = texto[inicio if inicio >= 0 else texto.index('  $("btSync").addEventListener('):
                   texto.index("  // O motor responde por polling")]
    monta = texto[texto.index("  function montar(result"):texto.index("  // ── aba ⚙ ─")]
    monta_pr = texto[texto.index("  function montarNoPremiere("):texto.index("  // ── O PEDIDO DO CICLO ASSIST")]
    r = _node("""
const els={}, $=(id)=>els[id]||(els[id]={value:"",textContent:"",addEventListener(_,f){this.clicar=f}});
const t=(k)=>k, dizer=()=>{}, progresso=()=>{}, clipesDasFontes=()=>[], avisosDoSync=()=>[], camposDoResultado=()=>({});
const CASCA_APP=true, FAIXA_SYNC=0, FAIXA_MONTAGEM=1, formatoDaTimeline=()=>formato;
let formato=null, montando=false, modoNle="%s", estadoPremiere="26\\t/p/DIARIA.prproj", nomeDoProjeto="DIARIA";
let mobIds={"/a.mov":"m1"}, mobLengths={"/a.mov":9}, fim, visto=null;
let fontes=[{kind:"camera",files:["/a.mov"]},{kind:"camera",files:["/b.mov"]},{kind:"sound",files:["/s.wav"]}];
const comJob=(rota,corpo,faixa,ok)=>{ if(rota==="/syncmap") fim=ok; else visto={nome:corpo.name,projeto:corpo.projeto,mob:corpo.mob_ids}; };
const planoDoPremiere=(m,rots)=>({rots,revisar:[]});
const montarPeloPlano=(p,rots,nome,f,projeto)=>{ visto={nome,projeto,rots}; return Promise.resolve("ok|"); };
""" % programa + texto[rot:texto.index("\n  }\n", rot) + 5] + clique + monta + monta_pr + """
$("seqNome").value="D01"; els.btSync.clicar();
fontes=[fontes[1]]; modoNle=modoNle==="mc"?"premiere":"mc"; estadoPremiere="26\\t/p/OUTRO.prproj"; nomeDoProjeto="OUTRO";
mobIds=null; $("seqNome").value="X"; fim({});
console.log(JSON.stringify(visto));""")
    assert r["nome"] == "D01"
    if programa == "premiere":
        assert r["projeto"] == "/p/DIARIA.prproj"
        assert r["rots"] == {"/a.mov": "CAM A", "/b.mov": "CAM B", "/s.wav": "SOM DIRETO"}
    else:
        assert r["projeto"] == "DIARIA" and r["mob"] == {"/a.mov": "m1"}


@precisa_de_node
@pytest.mark.parametrize("acao, escrita", [("gerarMergedPremiere", "sincImportMerged"), ("aplicarRenomeacaoPremiere", "sincRenameApply")])
@pytest.mark.parametrize("ativo, escreve", [("/p/DIARIA.prproj", True), ("/p/OUTRO.prproj", False)])
def test_merged_e_renomear_nao_escrevem_em_outro_projeto(acao, escrita, ativo, escreve):
    texto = (PAGINA / "painel.html").read_text(encoding="utf-8")

    def funcao(nome):
        a = texto.index(f"  function {nome}(")
        return texto[a:texto.index("\n  }\n", a) + 5]
    nomes = ["nomeDoArquivoDeProjeto", "mesmoProjeto", "conferirProjeto", "linhasComAbas", "alvoDaVersao",
             "escreverNomesNoPremiere", acao]
    chamadas = _node("""
const els={}, $=(id)=>els[id]||(els[id]={textContent:""}); const chamadas=[];
const t=(k)=>k, dizer=()=>{}, progresso=()=>{}, mostrarResultado=()=>{};
let subLeituraId="l", renameId="r", renameItens=[], subNomeDaSequencia="S", subProjeto="/p/DIARIA.prproj", renProjeto=subProjeto;
const caixaSubclipar={valor:()=>""}, caixaRenomear=caixaSubclipar;
const comJob=(r,c,f,ok)=>ok({arquivo:"/x.prproj",aparos:[]}), postJson=()=>Promise.resolve({plano:[]});
const premiere=(f)=>{ chamadas.push(f); return Promise.resolve(f==="sincEstado"?"26\\t"+%s:""); };
""" % json.dumps(ativo) + "".join(funcao(n) for n in nomes)
                     + f"{acao}(); setTimeout(()=>console.log(JSON.stringify(chamadas)),50);")
    assert (escrita in chamadas) is escreve
