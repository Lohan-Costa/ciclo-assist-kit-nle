/* A janela da Carta Aberta (C2) com o NAVEGADOR da etapa 5.2 (opção C do autor, 2026-11-28). Página REMOTA, sem IPC: fala
   com o serviço (/carta/*, /carta/nav/*) e recebe o arrasto do NLE pelo Rust (`arrasto_mac`/`arrasto_win` chamam
   `window.cartaArrasto`). Plano: docs/plano/2026-11-28-carta-navegador/construcao.md; esboço: o index.html de lá.

   A moldura: Locais (volumes e favoritos) → colunas de pastas que andam para a direita → a barra de caminho → a bin em
   TABELA (colunas escolhidas e salvas NA PASTA DA BIN). Entrar numa pasta de uma Carta abre a Carta (é o "Abrir projeto"
   pelo caminho) e mostra a bin; com "Mostrar clipes referenciados", timeline/subclipe/multicam/nest viram GRUPOS com recuo,
   os filhos pedidos ao serviço só ao abrir (em páginas). A timeline abre aberta; o resto, fechado (decisão 5).

   ⛔ Puxar uma LINHA para uma pasta (mover) é movimento do mouse DENTRO da página, nunca o arrasto HTML: no Mac a webview
      registra `public.data` para o Premiere, e um arrasto HTML passaria pelo mesmo alvo do sistema. */
"use strict";

var TAXAS = [["24000/1001", "23,976"], ["24", "24"], ["25", "25"], ["30000/1001", "29,97"], ["30", "30"]];
var ST = { warn: "a decidir: um arquivo que chegou pode ser esta mídia", ok: "encontrada nesta máquina", err: "sem mídia nesta máquina", item: "item: aponta mídias do projeto" };
var RANK = { err: 0, warn: 1, ok: 2, item: 3 };
var ATUALIZAR_MS = 10000;
var PAGINA = 200;

var projeto = null;          // {raiz, nome, taxa} — a Carta onde está a pasta aberta nas colunas (ou null)
var recentes = [];
var pastas = [];             // [{caminho, nome, nivel, n}] as bins da Carta aberta (nomes e os diálogos de mover)
var caminhoAtual = "";       // a pasta aberta nas colunas (absoluta)
var binAtual = null;         // {caminho (absoluto), rel} quando o aberto é uma BIN (o arquivo `.cartabin`) de uma Carta
var pastaAqui = null;        // a pasta da Carta onde se está (a da bin aberta, ou a própria pasta aberta): "+ Nova pasta/bin"
var cadeadoAtual = null;     // o cadeado da bin aberta: {estado: meu|de_outro|parado|livre, quem, maquina, desde}
var marcaDaBin = "";         // data:tamanho do arquivo da bin: mudou = outra pessoa gravou, a lista relê
function eBin(c) { return /\.cartabin$/i.test(c || ""); }
var degraus = [];            // [{nome, caminho}] do volume até a pasta aberta
var colunasNav = [];         // uma coluna por degrau: {caminho, nome, carta, pastas}
var colunaGuardada = {};     // caminho → a coluna lida (os degraus de cima não mudam a cada clique)
var locaisDados = { volumes: [], favoritos: [] };
var topo = [], totalTopo = 0;          // a página (ou as páginas) da bin já lidas
var grupos = {};             // chave do grupo → {linhas, total, lendo}
var abertos = {};            // chave → true/false (o editor abriu ou fechou); sem chave = o padrão (timeline aberta)
var selecionadas = {};       // chave da linha na tela → id (a mesma mídia aparece debaixo de cada um que a usa)
var ordem = null;            // {col, dir}
var lidoEm = 0;
var ultimaLista = "", ultimaArvore = "", ultimosCasos = "";   // o que foi desenhado por último (o piscar)

function $(id) { return document.getElementById(id); }
function esc(t) { return String(t == null ? "" : t).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
function postar(url, corpo) {
  return fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo || {}) })
    .then(function (r) { return r.json(); });
}
function comProjeto(corpo) { corpo = corpo || {}; corpo.raiz = projeto && projeto.raiz; return corpo; }
function taxaLegivel(t) { for (var i = 0; i < TAXAS.length; i++) { if (TAXAS[i][0] === t) { return TAXAS[i][1] + " qps"; } } return t ? t + " qps" : ""; }
function nomeDaPasta(c) { for (var i = 0; i < pastas.length; i++) { if (pastas[i].caminho === c) { return pastas[i].nome; } } return c || (projeto ? projeto.nome : ""); }
function caminhoLegivel(c) { return c ? c.split("/").join(" / ") : (projeto ? projeto.nome : ""); }
function separador(c) { return c.indexOf("\\") >= 0 && c.indexOf("/") < 0 ? "\\" : "/"; }
/* a bin (relativa à Carta aberta) de uma pasta absoluta, ou null se ela não for da Carta aberta */
function relDe(abs) {
  if (!projeto || !abs) { return null; }
  var r = projeto.raiz;
  if (abs === r) { return ""; }
  var sep = separador(r), base = r.slice(-1) === sep ? r : r + sep;
  if (abs.indexOf(base) !== 0) { return null; }
  var rel = abs.slice(base.length).split("\\").join("/");
  return rel.split("/")[0] === ".carta" ? null : rel;
}
function absDe(rel) {
  if (!projeto) { return ""; }
  if (!rel) { return projeto.raiz; }
  var sep = separador(projeto.raiz);
  return projeto.raiz.replace(/[\\/]$/, "") + sep + rel.split("/").join(sep);
}

/* ── os Locais ─────────────────────────────────────────────────────────── */

var IC_VOLUME = '<svg width="14" height="12" viewBox="0 0 14 12" aria-hidden="true"><rect x="1" y="3" width="12" height="7" rx="1.5" fill="none" stroke="currentColor"/><circle cx="10.5" cy="6.5" r=".9" fill="currentColor"/></svg>';
var IC_PASTA = '<svg width="14" height="12" viewBox="0 0 14 12" aria-hidden="true"><path d="M1 3h4l1 1h7v7H1z" fill="none" stroke="currentColor"/></svg>';
/* ⭐ (autor, 2026-11-28) a CARTA é o arquivo `.cartabin` (o envelope); o PROJETO é a pasta com `.carta/` (a claquete,
   verde-água — "como as scenes do Baselight": não é uma pasta qualquer). O FAVORITO tem o ícone CHEIO. */
var IC_PROJ = '<svg class="ic-proj" width="14" height="12" viewBox="0 0 14 12" aria-hidden="true"><rect x="1.5" y="5" width="11" height="6" rx=".8" fill="none" stroke="currentColor"/><path d="M1.5 5 2.2 1.8l10.3 0.9L12.5 5" fill="none" stroke="currentColor"/><path d="M4.6 2 3.9 5M8 2.3 7.3 5M11.2 2.6 10.6 5" stroke="currentColor"/></svg>';
var IC_PROJ_FAV = '<svg class="ic-proj fav" width="14" height="12" viewBox="0 0 14 12" aria-hidden="true"><rect x="1.5" y="5" width="11" height="6" rx=".8" fill="currentColor" stroke="currentColor"/><path d="M1.5 5 2.2 1.8l10.3 0.9L12.5 5z" fill="currentColor" stroke="currentColor"/><path class="miolo" d="M4.6 2 3.9 5M8 2.3 7.3 5M11.2 2.6 10.6 5"/></svg>';
var IC_PASTA_FAV = '<svg class="fav" width="14" height="12" viewBox="0 0 14 12" aria-hidden="true"><path d="M1 3h4l1 1h7v7H1z" fill="currentColor" stroke="currentColor"/></svg>';
/* ⭐ ABERTA × fechada (autor, 2026-11-28): a pasta e a Carta que estão NO CAMINHO (a aberta e as de cima dela) */
var IC_PASTA_ABERTA = '<svg width="14" height="12" viewBox="0 0 14 12" aria-hidden="true"><path d="M1 10.5V2.5h4l1 1h5.5v1.5" fill="none" stroke="currentColor"/><path d="M1 10.5 3 5h10.3l-2 5.5z" fill="none" stroke="currentColor" stroke-linejoin="round"/></svg>';
var IC_PASTA_ABERTA_FAV = '<svg class="fav" width="14" height="12" viewBox="0 0 14 12" aria-hidden="true"><path d="M1 10.5V2.5h4l1 1h5.5v1.5" fill="currentColor" stroke="currentColor"/><path d="M1 10.5 3 5h10.3l-2 5.5z" fill="currentColor" stroke="currentColor" stroke-linejoin="round"/><path class="miolo" d="M1 10.5 3 5h10.3" fill="none"/></svg>';
var IC_BIN_ABERTA = '<svg width="14" height="12" viewBox="0 0 14 12" aria-hidden="true"><path d="M1.5 5.5 7 1.6l5.5 3.9V11h-11z" fill="none" stroke="currentColor" stroke-linejoin="round"/><path d="M1.8 5.8 7 9.2l5.2-3.4" fill="none" stroke="currentColor"/></svg>';
var IC_BIN_ABERTA_FAV = '<svg class="fav" width="14" height="12" viewBox="0 0 14 12" aria-hidden="true"><path d="M1.5 5.5 7 1.6l5.5 3.9V11h-11z" fill="currentColor" stroke="currentColor" stroke-linejoin="round"/><path class="miolo" d="M1.8 5.8 7 9.2l5.2-3.4" fill="none" stroke-width="1.1"/></svg>';
var IC_BIN = '<svg width="14" height="12" viewBox="0 0 14 12" aria-hidden="true"><rect x="1.5" y="2" width="11" height="8.5" rx="1" fill="none" stroke="currentColor"/><path d="M1.8 2.6 7 7l5.2-4.4" fill="none" stroke="currentColor"/></svg>';
var IC_BIN_FAV = '<svg class="fav" width="14" height="12" viewBox="0 0 14 12" aria-hidden="true"><rect x="1.5" y="2" width="11" height="8.5" rx="1" fill="currentColor" stroke="currentColor"/><path class="miolo" d="M1.8 2.6 7 7l5.2-4.4" fill="none" stroke-width="1.1"/></svg>';

function lerLocais() {
  return postar("/carta/nav/locais", {}).then(function (d) {
    if (d.ok) { locaisDados = { volumes: d.volumes || [], favoritos: d.favoritos || [] }; desenharLocais(); }
  }, function () {});
}

function desenharLocais() {
  var vol = degraus.length ? degraus[0].caminho : "";
  $("volumes").innerHTML = locaisDados.volumes.map(function (v) {
    return '<button type="button" class="local' + (v.caminho === vol ? " ativo" : "") + '" data-ir="' + esc(v.caminho) + '" title="' + esc(v.caminho) + '">' +
      IC_VOLUME + '<span class="nome">' + esc(v.nome) + "</span></button>";
  }).join("") || '<div class="vazio-local">nenhum volume</div>';
  $("favoritos").innerHTML = locaisDados.favoritos.map(function (f) {
    return '<button type="button" class="local' + (f.existe ? "" : " desligado") + (f.caminho === caminhoAtual ? " ativo" : "") + '" data-ir="' + esc(f.caminho) +
      '" data-favorito="' + esc(f.caminho) + '" title="' + esc(f.existe ? f.caminho : f.caminho + " — não está acessível nesta máquina") + '"' + (f.existe ? "" : " disabled") + ">" +
      IC_PASTA_FAV + '<span class="nome">' + esc(f.nome) + "</span>" + (f.existe ? "" : "<small>desligado</small>") + "</button>";
  }).join("") || '<div class="vazio-local">clique com o botão direito numa pasta para guardá-la aqui</div>';
}

$("volumes").addEventListener("click", function (e) { var b = e.target.closest("[data-ir]"); if (b) { raizNav = null; guardarRaizNav(); navegar(b.dataset.ir); } });
$("favoritos").addEventListener("click", function (e) { var b = e.target.closest("[data-ir]"); if (b && !b.disabled) { raizNav = null; guardarRaizNav(); navegar(b.dataset.ir); } });

function mudarFavorito(caminho, guardar) {
  postar("/carta/nav/favorito", { caminho: caminho, guardar: guardar }).then(function (d) {
    if (!d.ok) { faixa("erro", "Favoritos", esc(d.motivo)); return; }
    locaisDados.favoritos = d.favoritos || []; desenharLocais(); desenharColunas();   // o ícone cheio
  });
}
function eFavorito(c) { return locaisDados.favoritos.some(function (f) { return f.caminho === c; }); }

/* ── os TAMANHOS dos painéis (autor, 2026-11-28: tudo redimensionável, com mínimo e máximo; lembrado nesta máquina) ── */

var TAMANHOS = {
  locais:  { css: "--w-locais",  min: 130, max: 380, eixo: "x" },
  colunas: { css: "--h-colunas", min: 70,  max: function () { return Math.round(window.innerHeight * 0.6); }, eixo: "y" },
  detalhe: { css: "--h-detalhe", min: 90,  max: function () { return Math.round(window.innerHeight * 0.7); }, eixo: "y", inverso: true },
  coluna:  { min: 120, max: 640 }
};
var tamanhos = {};            // {locais, colunas, detalhe: px; col: {k: px}}
try { tamanhos = JSON.parse(localStorage.getItem("carta.tamanhos") || "{}") || {}; } catch (e) { tamanhos = {}; }
tamanhos.col = tamanhos.col || {};
function limite(v, t) { var max = typeof t.max === "function" ? t.max() : t.max; return Math.max(t.min, Math.min(max, Math.round(v))); }
function aplicarTamanhos() {
  ["locais", "colunas", "detalhe"].forEach(function (n) {
    if (tamanhos[n]) { $("janela").style.setProperty(TAMANHOS[n].css, limite(tamanhos[n], TAMANHOS[n]) + "px"); }
  });
}
function guardarTamanhos() { try { localStorage.setItem("carta.tamanhos", JSON.stringify(tamanhos)); } catch (e) { /* só não lembra */ } }
function larguraDaColuna(k) { return limite(tamanhos.col[k] || 210, TAMANHOS.coluna); }
aplicarTamanhos();

/* arrastar um divisor (ou a alça de uma coluna): o tamanho acompanha o mouse, dentro do mínimo e do máximo */
document.addEventListener("mousedown", function (e) {
  if (e.button !== 0) { return; }
  var alvo = e.target.closest("#divLocais, #divColunas, #divDetalhe, .alca-col");
  if (!alvo) { return; }
  e.preventDefault(); e.stopPropagation();
  var nome = alvo.id === "divLocais" ? "locais" : alvo.id === "divColunas" ? "colunas" : alvo.id === "divDetalhe" ? "detalhe" : "coluna";
  var t = TAMANHOS[nome], k = alvo.dataset.k;
  var caixa = nome === "locais" ? document.querySelector(".locais") : nome === "colunas" ? $("colunas")
            : nome === "detalhe" ? $("detalhe") : alvo.parentElement;
  if (nome === "detalhe" && $("detalhe").hidden) { return; }
  var inicio = nome === "coluna" || nome === "locais" ? caixa.offsetWidth : caixa.offsetHeight;
  var x0 = e.clientX, y0 = e.clientY;
  document.body.classList.add("redimensionando"); if (t.eixo === "y") { document.body.classList.add("vertical"); }
  alvo.classList.add("ativa");
  function mexer(ev) {
    var d = (t.eixo === "y" ? ev.clientY - y0 : ev.clientX - x0) * (t.inverso ? -1 : 1);
    var v = limite(inicio + d, t);
    if (nome === "coluna") { tamanhos.col[k] = v; caixa.style.width = v + "px"; }
    else { tamanhos[nome] = v; $("janela").style.setProperty(t.css, v + "px"); if (nome === "locais") { desenharCaminho(); } }
  }
  function soltar() {
    document.removeEventListener("mousemove", mexer); document.removeEventListener("mouseup", soltar);
    document.body.classList.remove("redimensionando", "vertical"); alvo.classList.remove("ativa");
    guardarTamanhos();
  }
  document.addEventListener("mousemove", mexer); document.addEventListener("mouseup", soltar);
}, true);
// duplo clique numa alça: a coluna volta ao tamanho de partida
document.addEventListener("dblclick", function (e) {
  var a = e.target.closest(".alca-col"); if (!a) { return; }
  delete tamanhos.col[a.dataset.k]; a.parentElement.style.width = larguraDaColuna(a.dataset.k) + "px"; guardarTamanhos();
}, true);
window.addEventListener("resize", aplicarTamanhos);

/* ── ENTRAR numa pasta (autor, 2026-11-28): o duplo clique numa Carta ou pasta faz as colunas começarem nela ── */
var raizNav = null;
try { raizNav = localStorage.getItem("carta.raizNav") || null; } catch (e) { raizNav = null; }
function guardarRaizNav() { try { if (raizNav) { localStorage.setItem("carta.raizNav", raizNav); } else { localStorage.removeItem("carta.raizNav"); } } catch (e) { /* só não lembra */ } }
function dentroDe(c, raiz) { return !!raiz && (c === raiz || c.indexOf(raiz.replace(/[\\/]$/, "") + separador(raiz)) === 0); }

/* ── o CAMINHO na barra (autor, 2026-11-28): apertado, mostra a primeira e a última, e as do meio viram "…" conforme o
   espaço pede (das mais perto do começo para o fim). O "…" leva à mais funda das escondidas; o título lista todas. ── */
function desenharCaminho() {
  var barra = $("barraCaminho"), todos = acimaDaRaiz.concat(degraus);
  function botao(g, k) {
    var acima = k < acimaDaRaiz.length;
    return '<button type="button" data-ir="' + esc(g.caminho) + '"' + (acima ? ' class="acima" data-subir="1"' : "") +
      ' title="' + esc(acima ? "Subir até " + g.caminho : g.caminho) + '">' + esc(g.nome) + "</button>";
  }
  function montar(escondidas) {
    var partes = [], k = 0;
    while (k < todos.length) {
      if (escondidas > 0 && k === 1) {
        var fim = Math.min(todos.length - 2, k + escondidas - 1), meio = todos.slice(k, fim + 1);
        var alvo = meio[meio.length - 1], acima = fim < acimaDaRaiz.length;
        partes.push('<button type="button" class="reticencias' + (acima ? " acima" : "") + '" data-ir="' + esc(alvo.caminho) + '"' +
          (acima ? ' data-subir="1"' : "") + ' title="' + esc(meio.map(function (g) { return g.nome; }).join(" › ")) + '">…</button>');
        k = fim + 1;
        continue;
      }
      partes.push(botao(todos[k], k));
      k++;
    }
    barra.innerHTML = partes.join("<span>›</span>");
  }
  montar(0);
  for (var n = 1; barra.scrollWidth > barra.clientWidth + 1 && n <= todos.length - 2; n++) { montar(n); }
}
window.addEventListener("resize", function () { if (degraus.length) { desenharCaminho(); } });

/* ── voltar, avançar e subir ───────────────────────────────────────────── */

function paiDeAgora() {
  var todos = acimaDaRaiz.concat(degraus);
  return todos.length > 1 ? todos[todos.length - 2].caminho : null;
}
function desenharNavBotoes() {
  $("navVoltar").disabled = posHist <= 0;
  $("navAvancar").disabled = posHist >= historico.length - 1;
  var pai = paiDeAgora();
  $("navSubir").disabled = !pai;
  $("navSubir").title = pai ? "Subir um nível (" + pai.split(/[\\/]/).pop() + ")" : "Subir um nível";
}
$("navVoltar").addEventListener("click", function () {
  if (posHist <= 0) { return; }
  posHist--; navegar(historico[posHist], { doHistorico: true });
});
$("navAvancar").addEventListener("click", function () {
  if (posHist >= historico.length - 1) { return; }
  posHist++; navegar(historico[posHist], { doHistorico: true });
});
$("navSubir").addEventListener("click", function () {
  var pai = paiDeAgora(); if (!pai) { return; }
  // estava no começo das colunas (tinha "entrado" aqui): o começo sobe junto
  if (raizNav && degraus.length === 1) { raizNav = acimaDaRaiz.length > 1 ? pai : null; guardarRaizNav(); }
  navegar(pai);
});

/* ── as SETAS do teclado nas colunas (autor, 2026-11-28): ← → sobem e descem um nível; ↑ ↓ andam de pasta em pasta ── */

var areaAtiva = "nav";       // onde o editor clicou por último: "nav" (lateral, colunas, barra) ou "tabela"
document.addEventListener("mousedown", function (e) {
  areaAtiva = e.target.closest("#caixa, #detalhe, .ferramentas") ? "tabela" : e.target.closest(".locais, #colunas, .cabeca") ? "nav" : areaAtiva;
}, true);

function ondeEstaNasColunas() {
  for (var i = colunasNav.length - 1; i >= 0; i--) {
    var ps = colunasNav[i].pastas || [];
    for (var j = 0; j < ps.length; j++) { if (ps[j].caminho === caminhoAtual) { return { i: i, j: j, p: ps[j] }; } }
  }
  return null;
}

document.addEventListener("keydown", function (e) {
  // ⭐ (autor, 29/11) Enter na Carta escolhida nas colunas = o duplo clique: abre para escrever
  if (e.key === "Enter" && areaAtiva === "nav" && binAtual && !e.metaKey && !e.ctrlKey && !e.altKey && $("dialogoFundo").hidden &&
      !(e.target.closest && e.target.closest("input, textarea, select, button, [contenteditable]")) && caminhoAtual === binAtual.caminho) {
    e.preventDefault(); abrirCadeado(); return;
  }
  if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].indexOf(e.key) < 0) { return; }
  if (e.metaKey || e.ctrlKey || e.altKey || areaAtiva !== "nav") { return; }
  if (e.target.closest && e.target.closest("input, textarea, select, [contenteditable], .menu, .dialogo, dialog")) { return; }
  if (document.querySelector(".menu:not([hidden]), .pop-colunas:not([hidden]), .pop-arq:not([hidden])")) { return; }
  var aqui = ondeEstaNasColunas();
  var alvo = null;
  if (e.key === "ArrowUp" || e.key === "ArrowDown") {
    if (aqui) {
      var ps = colunasNav[aqui.i].pastas, j = aqui.j + (e.key === "ArrowDown" ? 1 : -1);
      if (j >= 0 && j < ps.length) { alvo = ps[j].caminho; }
    } else {                                       // nada escolhido ainda: a primeira da última coluna
      var ult = colunasNav[colunasNav.length - 1];
      if (ult && ult.pastas.length) { alvo = ult.pastas[0].caminho; }
    }
  } else if (e.key === "ArrowRight") {
    var dentro = colunasNav[(aqui ? aqui.i : colunasNav.length - 2) + 1];
    if (dentro && dentro.pastas && dentro.pastas.length && !(aqui && aqui.p.tipo === "bin")) { alvo = dentro.pastas[0].caminho; }
  } else if (e.key === "ArrowLeft") {
    if (aqui && degraus[aqui.i]) { alvo = degraus[aqui.i].caminho; }
  }
  e.preventDefault();
  if (alvo && alvo !== caminhoAtual) { navegar(alvo); }
});

/* ── as colunas e a barra de caminho ───────────────────────────────────── */

function lerColuna(caminho, fresca) {
  if (!fresca && colunaGuardada[caminho]) { return Promise.resolve(colunaGuardada[caminho]); }
  return postar("/carta/nav/coluna", { caminho: caminho }).then(function (d) {
    if (!d.ok) { return Promise.reject(d.motivo); }
    colunaGuardada[caminho] = ordenarPastas(d);
    return d;
  });
}

/* a ORDEM das pastas (o menu da navegação): o serviço manda por nome; aqui se reordena a lista da coluna (as setas do
   teclado andam por ela). Sem data (a pasta não deixou ler), vai para o fim; empate de data, pelo nome. */
var ordemPastas = "nome";
try { ordemPastas = localStorage.getItem("carta.ordemPastas") || "nome"; } catch (e) { /* o padrão */ }
function ordenarPastas(c) {
  if (!c || !c.pastas) { return c; }
  var porNome = function (a, b) { var x = a.nome.toLowerCase(), y = b.nome.toLowerCase(); return x < y ? -1 : x > y ? 1 : 0; };
  var campo = ordemPastas === "mod" ? "mod" : ordemPastas === "criado" ? "criado" : null;
  c.pastas.sort(function (a, b) {
    if (campo) {
      var x = a[campo], y = b[campo];
      if (x == null || y == null) { if (x != null) { return -1; } if (y != null) { return 1; } return porNome(a, b); }
      return y - x || porNome(a, b);
    }
    return ordemPastas === "nome-desc" ? -porNome(a, b) : porNome(a, b);
  });
  return c;
}

var historico = [], posHist = -1;   // o que o editor abriu, em ordem (voltar/avançar); só desta janela
var acimaDaRaiz = [];
var trazerAVista = true;     // a navegação NÃO veio de um clique na coluna (voltar, subir, favorito): a pasta escolhida aparece        // os degraus acima de onde o editor "entrou" (a barra os mostra apagados; clicar sobe)
var navegando = 0;           // o pedido mais novo vale (o editor clica mais rápido que o disco lento responde)
function navegar(caminho, opcoes) {
  opcoes = opcoes || {};
  var meu = ++navegando;
  return postar("/carta/nav/caminho", { caminho: caminho }).then(function (d) {
    if (meu !== navegando) { return; }
    if (!d.ok) { faixa("erro", "Pastas", esc(d.motivo)); return; }
    var ds = d.degraus || [];
    if (raizNav && !dentroDe(caminho, raizNav)) { raizNav = null; guardarRaizNav(); }   // saiu de onde tinha entrado
    var corte = 0;
    if (raizNav) { ds.forEach(function (g, k) { if (g.caminho === raizNav) { corte = k; } }); }
    acimaDaRaiz = ds.slice(0, corte);
    ds = ds.slice(corte);
    // a última coluna (a pasta aberta) é lida de novo: é a que muda; as de cima vêm do que já foi lido
    return Promise.all(ds.map(function (g, k) { return lerColuna(g.caminho, k === ds.length - 1 || opcoes.fresca); })).then(function (cols) {
      if (meu !== navegando) { return; }
      degraus = ds; colunasNav = cols; caminhoAtual = caminho;
      trazerAVista = !opcoes.daColuna;
      if (!opcoes.doHistorico && historico[posHist] !== caminho) {      // um passo novo: o "avançar" de antes se perde
        historico = historico.slice(0, posHist + 1); historico.push(caminho); posHist = historico.length - 1;
        if (historico.length > 200) { historico.shift(); posHist--; }
      }
      desenharNavBotoes();
      try { localStorage.setItem("carta.caminho", caminho); } catch (e) { /* sem armazenamento: só não lembra */ }
      desenharColunas(); desenharLocais();
      var aqui = cols[cols.length - 1];
      if (aqui && aqui.carta) { return entrarNaCarta(aqui.carta, caminho, opcoes); }
      sairDaCarta();
    });
  }, function () { if (meu === navegando) { faixa("erro", "Pastas", "Não consegui falar com o serviço do Ciclo Assist."); } });
}

/* o ícone na coluna: o tipo (pasta, Carta, bin) e, se for favorito, CHEIO (autor, 2026-11-28) */
function icone_da_pasta(p, bin, aberta) {
  var fav = eFavorito(p.caminho);
  if (bin) { return aberta ? (fav ? IC_BIN_ABERTA_FAV : IC_BIN_ABERTA) : (fav ? IC_BIN_FAV : IC_BIN); }
  if (p.tipo === "carta" || p.tipo === "sub") { return fav ? IC_PROJ_FAV : IC_PROJ; }
  return aberta ? (fav ? IC_PASTA_ABERTA_FAV : IC_PASTA_ABERTA) : (fav ? IC_PASTA_FAV : IC_PASTA);
}

function caixaDaColuna(k, c, miolo) {
  return '<div class="col-caixa" style="width:' + larguraDaColuna(k) + 'px"><div class="coluna" data-col="' + esc(c.caminho) +
    '" role="listbox" aria-label="' + esc(c.nome) + '">' + miolo + '</div><span class="alca-col" data-k="' + k +
    '" title="Arraste para mudar a largura desta coluna"></span></div>';
}

function desenharColunas() {
  var caixa = $("colunas");
  // ⛔ as coisas não saem do lugar ao serem escolhidas (autor, 2026-11-28): redesenhar voltava cada coluna ao topo e a
  //   pasta escolhida era CENTRALIZADA (com rolagem suave) — a lista "pulava". Agora cada coluna guarda a sua rolagem;
  //   só a coluna NOVA rola, e só o mínimo para a pasta do caminho aparecer.
  var rolagens = {}, ultimaAntes = null;
  caixa.querySelectorAll(".coluna[data-col]").forEach(function (col) { rolagens[col.dataset.col] = col.scrollTop; ultimaAntes = col.dataset.col; });
  var esquerda = caixa.scrollLeft;
  var html = colunasNav.map(function (c, k) {
    var proximo = degraus[k + 1] ? degraus[k + 1].caminho : null;
    if (!c.pastas.length) { return k === colunasNav.length - 1 ? "" : caixaDaColuna(k, c, '<div class="vazia">sem pastas</div>'); }
    return caixaDaColuna(k, c, c.pastas.map(function (p) {
      var rel = relDe(p.caminho);
      var bin = p.tipo === "bin";
      var cad = bin ? iconeDoCadeado(p.cadeado) : "";
      var cls = p.caminho === caminhoAtual ? " atual" : p.caminho === proximo ? " no-caminho" : "";
      // a Carta se diz pelo ENVELOPE (autor, 2026-11-28: a tag CARTA saiu); a SUB fica: diz que está dentro de outra
      var selo = p.tipo === "sub" ? '<span class="selo" title="um projeto dentro deste">SUB</span>' : "";
      return '<button type="button" class="pasta-c' + cls + '" data-ir="' + esc(p.caminho) + '"' + (rel !== null ? ' data-rel="' + esc(rel) + '"' : "") +
        (bin ? ' data-bin="1"' : "") +
        (bin && p.cadeado ? ' data-cad="' + esc(p.cadeado.estado || "") + '"' : "") +
        ' title="' + esc(p.caminho) + '">' + icone_da_pasta(p, bin, !!cls) + cad + '<span class="n">' + esc(p.nome) + "</span>" + selo +
        (bin && p.n ? '<span class="q">' + p.n + "</span>" : "") + (p.tem_filhos ? '<span class="seta">›</span>' : "") + "</button>";
    }).join(""));
  }).join("");
  caixa.innerHTML = html;
  var novas = [];
  caixa.querySelectorAll(".coluna[data-col]").forEach(function (col) {
    if (rolagens.hasOwnProperty(col.dataset.col)) { col.scrollTop = rolagens[col.dataset.col]; } else { novas.push(col); }
  });
  // só a coluna que acabou de aparecer (vinda de um favorito, da barra, da partida) rola até a pasta do caminho: o mínimo
  // a coluna nova — e, quando o caminho mudou por voltar/avançar/subir/favorito, todas — rola o MÍNIMO para a pasta do
  // caminho aparecer; o clique dentro de uma coluna nunca rola nada (`daColuna`)
  caixa.querySelectorAll(".coluna[data-col]").forEach(function (col) {
    if (novas.indexOf(col) < 0 && !trazerAVista) { return; }
    var b = col.querySelector(".pasta-c.atual, .pasta-c.no-caminho");
    if (!b) { return; }
    var topo = b.offsetTop;                                       // a .coluna é position: relative
    if (topo < col.scrollTop) { col.scrollTop = Math.max(0, topo - 8); }
    else if (topo + b.offsetHeight > col.scrollTop + col.clientHeight) { col.scrollTop = topo + b.offsetHeight - col.clientHeight + 8; }
  });
  // na horizontal: fica onde estava; só anda se a última coluna (a nova) não couber à vista
  var ultima = caixa.lastElementChild;
  caixa.scrollLeft = esquerda;
  if (ultima && ultima.offsetLeft + ultima.offsetWidth > caixa.scrollLeft + caixa.clientWidth) {
    caixa.scrollLeft = ultima.offsetLeft + ultima.offsetWidth - caixa.clientWidth;
  }
  void ultimaAntes;
  trazerAVista = false;      // uma vez só: o redesenho do relógio (10 s) nunca rola o que o editor rolou
  desenharCaminho();
}

$("colunas").addEventListener("click", function (e) {
  var b = e.target.closest(".pasta-c"); if (!b || b.dataset.ir === caminhoAtual) { return; }
  navegar(b.dataset.ir, { daColuna: true });            // o clique na coluna: nada rola, nada sai do lugar
});
$("barraCaminho").addEventListener("click", function (e) {
  var b = e.target.closest("[data-ir]"); if (!b) { return; }
  if (b.dataset.subir) { raizNav = acimaDaRaiz[0] && b.dataset.ir === acimaDaRaiz[0].caminho ? null : b.dataset.ir; guardarRaizNav(); }
  navegar(b.dataset.ir);
});
// o duplo clique numa Carta ou numa pasta: as colunas passam a começar NELA (a bin abre no clique simples)
$("colunas").addEventListener("dblclick", function (e) {
  var b = e.target.closest(".pasta-c"); if (!b) { return; }
  if (b.dataset.bin) {                                   // ⭐ (autor, 29/11) a CARTA: o duplo clique a abre para escrever
    if (binAtual && binAtual.caminho === b.dataset.ir) { abrirCadeado(); } else { navegar(b.dataset.ir).then(abrirCadeado); }
    return;
  }
  raizNav = b.dataset.ir; guardarRaizNav();
  navegar(b.dataset.ir);
});

/* ── a Carta da pasta aberta ───────────────────────────────────────────── */

function carregarRecentes() {
  return fetch("/carta/projetos", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (d) {
    recentes = d.projetos || [];
  }, function () { recentes = []; });
}

/* Abrir um projeto (recente, novo ou escolhido no diálogo) = navegar até a raiz dele. */
function abrirProjeto(p) { return navegar(p.raiz); }

function entrarNaCarta(carta, caminho, opcoes) {
  var mesma = projeto && projeto.raiz === carta.raiz;
  var antes = mesma ? Promise.resolve(true) : postar("/carta/nav/abrir", { caminho: carta.raiz }).then(function (d) {
    if (!d.ok) { mostrarSemProjeto(d.motivo); return false; }
    projeto = d.projeto; pastas = []; ultimaArvore = ""; ultimosCasos = "";
    try { localStorage.setItem("carta.raiz", projeto.raiz); } catch (e) { /* só não lembra */ }
    return lerArvore(true).then(function () { lerDecidir(); return true; });
  });
  return antes.then(function (ok) {
    if (!ok) { return; }
    var rel = relDe(caminho);
    if (rel === null) { sairDaCarta(); return; }
    pastaAqui = eBin(caminho) ? rel.split("/").slice(0, -1).join("/") : rel;
    $("novaPasta").disabled = false; $("novaPasta").title = "Criar uma pasta dentro de " + nomeDaPasta(pastaAqui);
    $("novaBin").disabled = false; $("novaBin").title = "Criar uma Carta dentro de " + nomeDaPasta(pastaAqui);
    if (!eBin(caminho)) {                                // uma PASTA da Carta: só organiza; o conteúdo mora nas bins
      fecharBinAberta();
      mostrarPastaDaCarta();
      desenharColunas();
      return;
    }
    var outra = !binAtual || binAtual.caminho !== caminho;
    if (outra) { fecharBinAberta(); }
    binAtual = { caminho: caminho, rel: rel };
    if (outra || !cadeadoAtual) { olharCadeado(); }     // ⭐ (autor, 29/11) o clique VÊ: nada se trava; o duplo clique abre
    $("semProjeto").hidden = true; $("caixa").hidden = false;
    desenharColunas();                                   // as bins da Carta agora são alvo de soltar e de puxar
    if (outra || opcoes.fresca) {
      selecionadas = {}; ordem = null; abertos = {}; grupos = {}; topo = []; totalTopo = 0; ultimaLista = "";
      desenharTabela(); lerColunasDaBin();
      return lerConteudo(true);
    }
  });
}

function sairDaCarta() {
  fecharBinAberta(); pastaAqui = null;
  $("novaBin").disabled = true;
  binAtual = null; topo = []; totalTopo = 0; grupos = {}; selecionadas = {}; ultimaLista = "";
  if (projeto) { projeto = null; pastas = []; casos = []; $("botaoDecidir").hidden = true; }

  $("quarentena").hidden = true;
  $("novaPasta").disabled = true; $("novaPasta").title = "Entre num projeto para criar uma pasta dentro dele";
  $("botaoColunas").disabled = true;
  mostrarSemProjeto("");
}

/* ── o CADEADO da bin aberta (2026-11-28): pegar ao abrir, o ciclo de 5 s, assumir a parada, soltar ao sair ── */

/* o estado do cadeado da bin que está na tela, SEM pegar (o "modo leitura" da Carta livre) */
function olharCadeado() {
  cadeadoAtual = null; desenharCadeado();
  return cicloDoCadeado();
}

/* ABRIR para escrever (o duplo clique, o Enter, o "Abrir para editar"): pega o cadeado se a Carta estiver livre */
function abrirCadeado() {
  if (!binAtual) { return Promise.resolve(); }
  var b = binAtual.caminho;
  return postar("/carta/nav/bin/abrir", { caminho: b }).then(function (d) {
    if (!binAtual || binAtual.caminho !== b) { return; }
    cadeadoAtual = d.ok ? d.cadeado : null;
    if (!d.ok) { faixa("erro", "Carta", esc(d.motivo)); }
    if (d.ok && d.cadeado && d.cadeado.retomada) {
      faixa("ok", "Carta", "<b>Retomada.</b> Esta Carta tinha ficado presa pelo Ciclo Assist que fechou nesta máquina" +
        (hora(d.cadeado.retomada.desde) ? " às " + hora(d.cadeado.retomada.desde) : "") + ". Ela está com você de novo.");
    }
    desenharCadeado(); refrescarColunaDaBin(); cicloDoCadeado();
  }, function () {});
}

/* ⭐ (autor, 29/11) sair da Carta na tela NÃO a fecha: aberta, ela continua sua (as "Abertas" da lateral), como as bins
   abertas do Media Composer. Fecha pelo × das Abertas, ou fechando o app. */
function fecharBinAberta() {
  cadeadoAtual = null; marcaDaBin = ""; desenharCadeado();
}
function fecharParaEscrita(caminho) {
  return postar("/carta/nav/bin/fechar", { caminho: caminho }).then(function () {
    if (binAtual && binAtual.caminho === caminho) { olharCadeado(); }
    colunaGuardada = {}; refrescarColunaDaBin(); cicloDoCadeado();
  }, function () {});
}

/* a coluna onde a bin aberta aparece (a de cima dela): o ponto do cadeado muda de cor */
function refrescarColunaDaBin() {
  var k = degraus.length - 2;
  if (!binAtual || k < 0) { return; }
  lerColuna(degraus[k].caminho, true).then(function (c) {
    if (degraus[k] && degraus[k].caminho === c.caminho) { colunasNav[k] = c; desenharColunas(); }
  }, function () {});
}

function hora(iso) { var m = /T(\d\d:\d\d)/.exec(iso || ""); return m ? m[1] : ""; }

/* ⭐ os ÍCONES do cadeado (autor, 29/11: "como no Media Composer"): ABERTO verde = sua, ler e escrever; FECHADO vermelho
   = de outra pessoa, só ler; vermelho VAZADO = de outra pessoa, mas o app dela está sem sinal há 2 min (dá para assumir).
   O aberto tem a alça bem solta (o autor achou o primeiro desenho parecido demais com o fechado). */
var CAD_SVG = {
  meu: '<svg class="cadeado meu" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2.5" fill="currentColor"/><path d="M7 11V7a5 5 0 0 1 9.6-1.9" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg>',
  de_outro: '<svg class="cadeado outro" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2.5" fill="currentColor"/><path d="M7 11V7a5 5 0 0 1 10 0v4" fill="none" stroke="currentColor" stroke-width="2.6"/></svg>',
  parado: '<svg class="cadeado parado" viewBox="0 0 24 24" aria-hidden="true"><rect x="4.2" y="12.2" width="15.6" height="8.6" rx="2" fill="none" stroke="currentColor" stroke-width="2.4"/><path d="M7 11V7a5 5 0 0 1 10 0v4" fill="none" stroke="currentColor" stroke-width="2.6"/></svg>'
};
function iconeDoCadeado(c) {
  var e = c && c.estado;
  if (!CAD_SVG[e]) { return ""; }
  var t = e === "meu" ? "Aberta por você: ler e escrever" : "Com " + (c.quem || "outra pessoa") + (c.maquina ? " (" + c.maquina + ")" : "") +
    (e === "parado" ? ": sem sinal há 2 min, dá para assumir" : ": só leitura");
  return '<span class="cad-ic" title="' + esc(t) + '">' + CAD_SVG[e] + "</span>";
}

function desenharCadeado() {
  var c = cadeadoAtual, f = $("cadeadoFaixa");
  desenharTituloDoCadeado();
  if (!binAtual || !c || c.estado === "meu" || c.estado === "livre") { f.hidden = true; return; }
  var quem = esc(c.quem || "outra pessoa") + (c.maquina ? " (" + esc(c.maquina) + ")" : "");
  var desde = hora(c.desde) ? " desde " + hora(c.desde) : "";
  $("cadeadoTexto").innerHTML = c.estado === "parado"
    ? "<b>Só leitura.</b> A Carta está com " + quem + desde + ", parada há " + Math.round((c.parado_ha_s || 0) / 60) +
      " min (o app dela pode ter fechado sem soltar). Dá para assumir."
    : "<b>Só leitura.</b> A Carta está aberta por " + quem + desde + ". Dá para ver, puxar para o NLE e relinkar; mudar a Carta, não.";
  if (c.pedido) {
    $("cadeadoTexto").innerHTML = "<b>Só leitura.</b> Pedido enviado" + (hora(c.pedido.quando) ? " às " + hora(c.pedido.quando) : "") +
      ", esperando " + quem + " responder.";
  }
  $("assumirBin").hidden = c.estado !== "parado";
  $("pedirBin").hidden = c.estado !== "de_outro" || !!c.pedido;
  $("cancelarPedido").hidden = !c.pedido;
  f.className = "cadeado-faixa " + c.estado;
  f.querySelector(".cad").innerHTML = CAD_SVG[c.estado] || "";
  f.hidden = false;
}

/* o cadeado (ou o "Modo leitura") ao lado do nome da Carta, no título da tabela */
function desenharTituloDoCadeado() {
  var t = $("cadTitulo"), m = $("modoLeitura");
  var c = cadeadoAtual;
  t.innerHTML = binAtual && c ? iconeDoCadeado(c) : "";
  m.innerHTML = binAtual && c && c.estado === "livre"
    ? '<button type="button" class="modo-leitura" id="abrirParaEditar" title="Abrir esta Carta para editar (ou duplo clique nela)">Modo leitura · duplo clique para editar</button>' : "";
}
document.addEventListener("click", function (e) { if (e.target.closest("#abrirParaEditar")) { abrirCadeado(); } });

$("pedirBin").addEventListener("click", function () {
  if (!binAtual) { return; }
  postar("/carta/nav/bin/pedir", { caminho: binAtual.caminho }).then(function (d) {
    if (!d.ok) { faixa("erro", "Carta", esc(d.motivo)); return; }
    cadeadoAtual = d.cadeado; desenharCadeado();
  }, function () {});
});
$("cancelarPedido").addEventListener("click", function () {
  if (!binAtual) { return; }
  postar("/carta/nav/bin/cancelar-pedido", { caminho: binAtual.caminho }).then(function (d) {
    if (d.ok) { cadeadoAtual = d.cadeado; desenharCadeado(); }
  }, function () {});
});

/* ⭐ as ABERTAS (autor, 29/11): a lateral lista as Cartas que estão com você; o clique leva até ela, o × fecha */
var ultimasAbertas = "";
function desenharAbertas(lista) {
  var chave = JSON.stringify(lista || []);
  if (chave === ultimasAbertas) { return; }
  var mudou = ultimasAbertas !== "";
  ultimasAbertas = chave;
  if (mudou) { colunaGuardada = {}; refrescarColunaDaBin(); }   // os cadeados das colunas acompanham (pilotado, 29/11)
  $("rotAbertas").hidden = !(lista && lista.length);
  $("abertas").innerHTML = (lista || []).map(function (a) {
    return '<div class="aberta-l"><button type="button" class="local" data-ir="' + esc(a.caminho) + '" title="' + esc(a.caminho) + '">' +
      CAD_SVG.meu + '<span class="nome">' + esc(a.nome) + '</span></button><button type="button" class="fechar-aberta" data-fechar="' + esc(a.caminho) +
      '" title="Fechar ' + esc(a.nome) + ' (solta o cadeado: outra pessoa pode abri-la)" aria-label="Fechar ' + esc(a.nome) + '">×</button></div>';
  }).join("");
}
$("abertas").addEventListener("click", function (e) {
  var x = e.target.closest("[data-fechar]");
  if (x) { fecharParaEscrita(x.dataset.fechar); return; }
  var b = e.target.closest("[data-ir]");
  if (b) { raizNav = null; guardarRaizNav(); navegar(b.dataset.ir); }
});

/* ⭐ o PEDIDO que chega para uma Carta minha: o diálogo "X pede a Carta" (Manter · Liberar), uma vez por pedido */
var pedidosVistos = {};
function mostrarPedido(p) {
  var k = p.caminho + "|" + p.quando;
  if (pedidosVistos[k] || !$("dialogoFundo").hidden) { return; }
  pedidosVistos[k] = true;
  function responder(liberar) {
    return postar("/carta/nav/bin/responder", { caminho: p.caminho, liberar: liberar }).then(function (d) {
      if (!d.ok) { return Promise.reject(d.motivo); }
      if (liberar) { faixa("", "Carta", "A Carta " + esc(p.nome) + " foi liberada para " + esc(p.quem) + ". Aqui ela ficou em leitura."); }
      if (binAtual && binAtual.caminho === p.caminho) { cadeadoAtual = d.cadeado; desenharCadeado(); }
      colunaGuardada = {}; refrescarColunaDaBin(); cicloDoCadeado();
    });
  }
  dialogo(p.quem + " pede a Carta " + p.nome, (p.maquina ? p.maquina + ", " : "") + (hora(p.quando) ? "às " + hora(p.quando) + ". " : "") +
    "Liberar passa a Carta para " + p.quem + "; a sua fica em leitura.", "Liberar", "", function () { return responder(true); });
  $("dCancelar").textContent = "Manter";
  $("dCancelar").dataset.pedido = k;
  pedidoNoDialogo = function () { responder(false); };
}
var pedidoNoDialogo = null;
$("dCancelar").addEventListener("click", function () {
  if (pedidoNoDialogo && this.dataset.pedido) { var f = pedidoNoDialogo; pedidoNoDialogo = null; delete this.dataset.pedido; this.textContent = "Cancelar"; f(); }
}, true);

$("assumirBin").addEventListener("click", function () {
  if (!binAtual) { return; }
  postar("/carta/nav/bin/assumir", { caminho: binAtual.caminho }).then(function (d) {
    if (!d.ok) { faixa("erro", "Carta", esc(d.motivo)); return; }
    cadeadoAtual = d.cadeado; desenharCadeado();
    if (cadeadoAtual && cadeadoAtual.estado === "meu") { faixa("ok", "Carta", "A Carta agora está com você."); colunaGuardada = {}; refrescarColunaDaBin(); cicloDoCadeado(); atualizar(); }
  }, function () {});
});

/* ⭐ o ciclo de 5 s (autor): conferir sempre; o serviço renova a cada minuto. Roda mesmo com a janela atrás: é ele que
   segura o cadeado de quem passa uma hora num corte. */
function cicloDoCadeado() {
  var b = binAtual && binAtual.caminho;
  return postar("/carta/nav/ciclo", b ? { caminho: b } : {}).then(function (d) {
    if (!d.ok) { return; }
    (d.perdidas || []).forEach(function (p) {
      faixa("erro", "Carta", "A Carta " + esc(p.nome) + " não está mais com você (assumida, ou o cadeado foi apagado). Ela ficou só para leitura; o que você mudar agora vai para uma cópia ao lado.");
    });
    (d.respostas || []).forEach(function (r) {
      if (r.resposta === "liberou") { faixa("ok", "Carta", "A Carta " + esc(r.nome) + " foi liberada: ela está com você."); }
      else if (r.resposta === "manteve") { faixa("erro", "Carta", esc(r.quem || "Quem está com ela") + " manteve a Carta " + esc(r.nome) + "."); }
      colunaGuardada = {}; refrescarColunaDaBin();
    });
    desenharAbertas(d.abertas);
    (d.pedidos || []).forEach(mostrarPedido);
    if (!b || !binAtual || binAtual.caminho !== b) { return; }
    var antes = cadeadoAtual && cadeadoAtual.estado;
    cadeadoAtual = d.cadeado || cadeadoAtual;
    // ⭐ a Carta estava ABERTA aqui e o serviço caiu e voltou: o cadeado dela virou sobra; retoma sozinha (com o aviso)
    if (antes === "meu" && cadeadoAtual && cadeadoAtual.estado === "livre" && cadeadoAtual.sobra) { abrirCadeado(); return; }
    if (antes !== (cadeadoAtual && cadeadoAtual.estado)) { refrescarColunaDaBin(); }
    desenharCadeado();
    if (d.marca && marcaDaBin && d.marca !== marcaDaBin && !(cadeadoAtual && cadeadoAtual.estado === "meu")) { lerConteudo(); }
    if (d.marca) { marcaDaBin = d.marca; }
  }, function () {});
}
setInterval(cicloDoCadeado, 5000);
// ⭐ (29/11) fechar a JANELA da Carta não solta nada: as Abertas são do serviço, que as renova sozinho e as solta ao sair

function mostrarPastaDaCarta() {
  binAtual = null; topo = []; totalTopo = 0; grupos = {}; selecionadas = {}; ultimaLista = "";
  $("caixa").hidden = true; $("semProjeto").hidden = false; $("vazioAcoes").hidden = true; $("vazioErro").hidden = true;
  $("semProjetoTitulo").textContent = "Esta pasta organiza as Cartas";
  $("semProjetoTexto").textContent = "O conteúdo mora nas Cartas (os arquivos .cartabin). Escolha uma Carta nas colunas, ou crie uma pelo ícone de nova Carta, ao lado das setas lá em cima.";
  $("tituloPasta").innerHTML = esc(degraus.length ? degraus[degraus.length - 1].nome : "");
  $("botaoColunas").disabled = true;
  desenharDetalhe();
}

function mostrarSemProjeto(motivo) {
  $("vazioAcoes").hidden = false;
  $("semProjetoTitulo").textContent = "Esta pasta não é um projeto";
  $("semProjetoTexto").textContent = "Ande pelas colunas até um projeto (o ícone verde-água), ou crie um. A mídia nunca é copiada nem movida: só registrada.";
  $("caixa").hidden = true; $("semProjeto").hidden = false;
  $("tituloPasta").innerHTML = esc(degraus.length ? degraus[degraus.length - 1].nome : "");
  $("vazioErro").hidden = !motivo; $("vazioErro").textContent = motivo || "";
  desenharDetalhe();
}

function lerArvore(abrindo) {
  if (!projeto) { return Promise.resolve(); }
  return postar("/carta/arvore", comProjeto({ abrindo: !!abrindo })).then(function (d) {
    if (!d.ok) { faixa("erro", "Carta", esc(d.motivo)); return; }
    projeto = d.projeto;
    pastas = d.pastas || [];

    if (abrindo) {
      var q = d.quarentena || [];
      $("quarentena").hidden = !q.length;
      $("quarentena").textContent = q.length ? "Quarentena: " + q.length + " arquivo(s) que não eram do projeto foram para lá ao abrir" : "";
      $("quarentena").title = q.join("\n");
    }
  });
}

/* ── a lista da bin: páginas e grupos ──────────────────────────────────── */

var lendo = 0;               // pedidos da lista no ar: o indicador ao lado do interruptor gira enquanto houver
function comIndicador(p) {
  lendo++; $("interruptor").classList.add("carregando");
  var fim = function () { lendo = Math.max(0, lendo - 1); if (!lendo) { $("interruptor").classList.remove("carregando"); } };
  p.then(fim, fim);
  return p;
}
function refsLigados() { return $("mostrarReferenciados").checked; }

/* As primeiras `quantos` linhas da bin. ⚠️ O serviço entrega no máximo 2000 por pedido (`navegador.lista`): sem juntar os
   pedaços, o relógio encolhia para 2000 uma lista que a busca abriu até a linha 2500 (2026-12-24). */
var TETO_POR_PEDIDO = 2000;
function lerLinhas(bin, quantos, ja) {
  return postar("/carta/nav/lista", { caminho: bin, inicio: ja.length, quantos: Math.min(TETO_POR_PEDIDO, quantos - ja.length),
                                      referenciados: refsLigados() }).then(function (d) {
    if (!d.ok) { return d; }
    var vieram = d.linhas || [];
    d.linhas = ja.concat(vieram);
    return vieram.length && d.linhas.length < Math.min(quantos, d.total || 0) ? lerLinhas(bin, quantos, d.linhas) : d;
  });
}

/* `do_zero`: a primeira página; sem ele, relê TUDO o que já está à vista (o relógio) e só redesenha se mudou */
function lerConteudo(do_zero) {
  if (!projeto || !binAtual) { return Promise.resolve(); }
  var bin = binAtual.caminho;
  var quantos = do_zero ? PAGINA : Math.max(PAGINA, topo.length);
  return comIndicador(lerLinhas(bin, quantos, [])).then(function (d) {
    if (!binAtual || binAtual.caminho !== bin) { return; }          // o editor já foi para outra pasta
    if (!d.ok) { topo = []; totalTopo = 0; ultimaLista = ""; desenharLista(d.motivo); return; }
    var nova = JSON.stringify(d.linhas || []) + "|" + d.total;
    lidoEm = Date.now();
    if (nova === ultimaLista) { return; }                         // nada mudou: não redesenhar (as miniaturas piscavam)
    if (ultimaLista && !do_zero) { grupos = {}; }                 // a bin mudou: os grupos se releem ao aparecer
    ultimaLista = nova;
    topo = d.linhas || []; totalTopo = d.total || 0;
    desenharLista();
  });
}

function lerMaisTopo(quantos) {
  if (!binAtual || topo.length >= totalTopo || lerMaisTopo.lendo) { return; }
  var bin = binAtual.caminho;
  lerMaisTopo.lendo = true;
  return comIndicador(postar("/carta/nav/lista", { caminho: bin, inicio: topo.length, quantos: quantos || PAGINA, referenciados: refsLigados() })).then(function (d) {
    lerMaisTopo.lendo = false;
    if (!binAtual || binAtual.caminho !== bin || !d.ok) { return; }
    topo = topo.concat(d.linhas || []); totalTopo = d.total || totalTopo;
    ultimaLista = JSON.stringify(topo) + "|" + totalTopo;
    desenharLista();
  }, function () { lerMaisTopo.lendo = false; });
}

function lerGrupo(chave, id) {
  var g = grupos[chave] || (grupos[chave] = { linhas: [], total: null, lendo: false });
  if (g.lendo || (g.total !== null && g.linhas.length >= g.total)) { return; }
  g.lendo = true;
  var bin = binAtual.caminho;
  comIndicador(postar("/carta/nav/filhos", { caminho: bin, id: id, inicio: g.linhas.length, quantos: PAGINA })).then(function (d) {
    g.lendo = false;
    if (!binAtual || binAtual.caminho !== bin || grupos[chave] !== g) { return; }
    if (!d.ok) { g.total = g.linhas.length; g.erro = d.motivo; desenharLista(); return; }
    g.linhas = g.linhas.concat(d.linhas || []); g.total = d.total;
    desenharLista();
  }, function () { g.lendo = false; });
}

/* aberto por padrão: a timeline (no topo); o subclipe, a multicam e o nest ficam fechados (decisão 5 do autor) */
function grupoAberto(chave, l, nivel) {
  if (abertos[chave] !== undefined) { return abertos[chave]; }
  return nivel === 0 && !!l.timeline;
}

/* As linhas na ordem da tela: `linhasNaTela` só as de verdade (com `chave`, `nivel` e `pai`); `fileira` tudo o que vai
   à tabela, inclusive o "carregando…" e o "mais N" dos grupos e da bin. */
var linhasNaTela = [], fileira = [];
function montarFileira() {
  linhasNaTela = []; fileira = [];
  function por(v) { return ordem ? v.slice().sort(comparar) : v; }
  function andar(l, nivel, chave, pai) {
    var x = Object.assign({}, l, { chave: chave, nivel: nivel, pai: pai });
    x.grupo = refsLigados() && (l.filhos || 0) > 0;
    x.aberto = x.grupo && grupoAberto(chave, l, nivel);
    linhasNaTela.push(x); fileira.push({ linha: x });
    if (!x.aberto) { return; }
    var g = grupos[chave];
    if (!g || g.total === null) {
      fileira.push({ carregando: true, nivel: nivel + 1, chave: chave });
      if (!g || !g.lendo) { lerGrupo(chave, l.id); }
      return;
    }
    if (g.erro) { fileira.push({ erro: g.erro, nivel: nivel + 1, chave: chave }); return; }
    por(g.linhas).forEach(function (f) { andar(f, nivel + 1, chave + "/" + f.id, chave); });
    if (g.linhas.length < g.total) { fileira.push({ mais: g.total - g.linhas.length, nivel: nivel + 1, chave: chave, id: l.id }); }
  }
  por(topo).forEach(function (l) { andar(l, 0, l.id, null); });
  if (topo.length < totalTopo) { fileira.push({ mais: totalTopo - topo.length, nivel: 0, chave: "" }); }
}

/* ── as colunas da TABELA, salvas na pasta da bin (decisão 3) ──────────── */

var COLS = [
  { id: "status", t: "Status", w: 58, cls: "st" },
  { id: "mini", t: "", w: 76, cls: "mini", rotulo: "Miniatura" },
  { id: "tipo", t: "Tipo", w: 48, cls: "ti" },
  { id: "nome", t: "Nome", w: 300, cls: "nome", fixa: true },
  { id: "tc", t: "TC início", w: 120, cls: "tc" },
  { id: "duracao_s", t: "Duração", w: 100, cls: "tc" },
  { id: "fps", t: "FPS", w: 64, cls: "tc" },
  { id: "codec", t: "Codec", w: 150, cls: "codec" },
  { id: "quem", t: "Entrou por", w: 200, cls: "codec" },
  { id: "arquivo", t: "Arquivo", w: 240, cls: "codec" },
  { id: "como", t: "Recorte", w: 260, cls: "codec" }
];
var PADRAO = ["status", "mini", "tipo", "nome", "tc", "duracao_s", "fps", "codec"];
var colunasBin = PADRAO.slice(), largurasBin = {};

function lerColunasDaBin() {
  var bin = binAtual && binAtual.caminho;
  colunasBin = PADRAO.slice(); largurasBin = {};
  $("botaoColunas").disabled = !bin;
  if (!bin) { return; }
  postar("/carta/nav/colunas", { caminho: bin }).then(function (d) {
    if (!binAtual || binAtual.caminho !== bin || !d.ok) { return; }
    colunasBin = d.colunas || PADRAO.slice(); largurasBin = d.larguras || {};
    desenharTabela(); desenharLista();
  }, function () {});
}

var gravarColunasDepois = null;
function gravarColunas() {
  var bin = binAtual && binAtual.caminho; if (!bin) { return; }
  clearTimeout(gravarColunasDepois);
  gravarColunasDepois = setTimeout(function () {
    postar("/carta/nav/colunas", { caminho: bin, colunas: colunasBin, larguras: largurasBin }).then(function (d) {
      if (!d.ok) { faixa("erro", "Colunas", "Não gravei as colunas desta Carta: " + esc(d.motivo)); }
    });
  }, 400);
}

function colunasVisiveis() { return COLS.filter(function (c) { return c.fixa || colunasBin.indexOf(c.id) >= 0; }); }

function desenharTabela() {
  var cols = colunasVisiveis();
  $("colgroup").innerHTML = cols.map(function (c) { return '<col data-col="' + c.id + '" style="width:' + (largurasBin[c.id] || c.w) + 'px">'; }).join("");
  $("titulos").innerHTML = cols.map(function (c) { return '<th class="' + c.cls + '" data-col="' + c.id + '">' + (c.t ? esc(c.t) : "&nbsp;") + "</th>"; }).join("");
  $("tabela").style.width = Object.keys(largurasBin).length ? "max-content" : "";
}

function desenharPopColunas() {
  $("popColunas").innerHTML = "<p>Colunas desta Carta (todas as máquinas)</p>" + COLS.filter(function (c) { return !c.fixa; }).map(function (c) {
    return '<label><input type="checkbox" data-col="' + c.id + '"' + (colunasBin.indexOf(c.id) >= 0 ? " checked" : "") + "> " + esc(c.t || c.rotulo) + "</label>";
  }).join("") + '<button type="button" id="colunasPadrao">Voltar ao padrão</button>';
}
$("botaoColunas").addEventListener("click", function (e) {
  e.stopPropagation();
  var pop = $("popColunas"), abrir = pop.hidden;
  fecharMenus();
  if (abrir) { desenharPopColunas(); pop.hidden = false; }
  $("botaoColunas").setAttribute("aria-expanded", abrir ? "true" : "false");
});
$("popColunas").addEventListener("click", function (e) {
  e.stopPropagation();
  if (e.target.id !== "colunasPadrao") { return; }
  colunasBin = PADRAO.slice(); largurasBin = {};
  desenharPopColunas(); desenharTabela(); desenharLista(); gravarColunas();
});
$("popColunas").addEventListener("change", function (e) {
  var c = e.target.dataset.col; if (!c) { return; }
  var ordemCols = COLS.map(function (x) { return x.id; });
  colunasBin = colunasBin.filter(function (x) { return x !== c; });
  if (e.target.checked) { colunasBin.push(c); }
  colunasBin.sort(function (a, b) { return ordemCols.indexOf(a) - ordemCols.indexOf(b); });
  desenharTabela(); desenharLista(); gravarColunas();
});

/* ── a lista ───────────────────────────────────────────────────────────── */

var ICONE = {
  "vídeo": '<rect x="1" y="2" width="18" height="10" rx="1" fill="none" stroke="currentColor"/><path d="M4 2v10M16 2v10" stroke="currentColor"/>',
  "som": '<path d="M2 7h2M5 4v6M8 2v10M11 5v4M14 3v8M17 6v2" stroke="currentColor" stroke-width="1.4"/>',
  "subclipe (V)": '<rect x="1" y="2" width="18" height="10" rx="1" fill="none" stroke="currentColor" stroke-dasharray="2 1.5"/><path d="M7 4v6M13 4v6" stroke="currentColor"/>',
  "subclipe (A)": '<rect x="1" y="2" width="18" height="10" rx="1" fill="none" stroke="currentColor" stroke-dasharray="2 1.5"/><path d="M5 7h1M8 5v4M11 4v6M14 6v2" stroke="currentColor"/>',
  "subclipe (A\\V)": '<rect x="1" y="1" width="18" height="5" rx="1" fill="none" stroke="currentColor"/><path d="M2 10h2M5 8v4M8 9v2M11 8v4M14 9v2M17 10h1" stroke="currentColor"/>',
  "multicam": '<rect x="1" y="1" width="8" height="5" fill="none" stroke="currentColor"/><rect x="11" y="1" width="8" height="5" fill="none" stroke="currentColor"/><rect x="1" y="8" width="8" height="5" fill="none" stroke="currentColor"/><rect x="11" y="8" width="8" height="5" fill="currentColor"/>',
  "timeline": '<rect x="1" y="2" width="18" height="10" rx="1" fill="none" stroke="currentColor"/><path d="M3 5h7M7 9h9" stroke="currentColor" stroke-width="2"/>',
  "nest": '<rect x="1" y="1" width="18" height="12" rx="1" fill="none" stroke="currentColor"/><rect x="5" y="4" width="10" height="6" rx="1" fill="none" stroke="currentColor"/>'
};
var SETA = '<svg width="8" height="8" viewBox="0 0 8 8" aria-hidden="true"><path d="M2 1l4 3-4 3z" fill="currentColor"/></svg>';
function icone(t) { return '<svg class="ti-ic" viewBox="0 0 20 14" role="img" aria-label="' + esc(t) + '"><title>' + esc(t) + "</title>" + (ICONE[t] || "") + "</svg>"; }
function ponto(v) { return '<i class="ponto ' + v + '" title="' + esc(ST[v] || v) + '"></i>'; }
function recuo(n) { return n ? '<span class="recuo" aria-hidden="true">' + new Array(n + 1).join("<i></i>") + "</span>" : ""; }
function arquivoDe(l) { var c = (l.caminhos || [])[0]; return c ? c.arquivo : ""; }

function chaveDe(l, col) {
  if (col === "status") { return RANK[l.status]; }
  if (col === "duracao_s") { return l.duracao_s || 0; }
  if (col === "fps") { return parseFloat(String(l.fps || "0").replace(",", ".")) || 0; }
  if (col === "arquivo") { return arquivoDe(l).toLowerCase(); }
  return String(l[col] || "").toLowerCase();
}
function comparar(a, b) { var x = chaveDe(a, ordem.col), y = chaveDe(b, ordem.col); return (x < y ? -1 : x > y ? 1 : 0) * ordem.dir; }

function desenharTitulos() {
  document.querySelectorAll("#titulos th").forEach(function (th) {
    var c = th.dataset.col;
    th.classList.toggle("ordenada", !!ordem && ordem.col === c);
    var s = th.querySelector(".seta"); if (s) { s.remove(); }
    if (ordem && ordem.col === c) { th.insertAdjacentHTML("beforeend", '<span class="seta">' + (ordem.dir > 0 ? "▲" : "▼") + "</span>"); }
    if (!th.querySelector(".alca")) { th.insertAdjacentHTML("beforeend", '<span class="alca" title="arraste para mudar a largura"></span>'); }
  });
}

function celula(c, l) {
  var aDecidir = emCaso(l.id) && l.status === "ok";
  if (c.id === "status") { return ponto(aDecidir ? "warn" : l.status); }
  if (c.id === "mini") {
    return l.tipo === "som" ? '<span class="mini-q mini-som" aria-hidden="true"></span>'
      : semMini[l.id] ? '<span class="mini-q mini-vazia" aria-hidden="true"></span>'
      : '<img class="mini-q" alt="" draggable="false" loading="lazy" src="/carta/miniatura?raiz=' + encodeURIComponent(projeto.raiz) + "&id=" + encodeURIComponent(l.id) + '">';
  }
  if (c.id === "tipo") { return icone(l.tipo); }
  if (c.id === "nome") {
    var seta = l.grupo ? '<button type="button" class="seta-g" data-grupo="' + esc(l.chave) + '" aria-expanded="' + l.aberto + '" aria-label="' +
      (l.aberto ? "fechar" : "abrir") + " o grupo de " + esc(l.nome) + '">' + SETA + "</button>" : (refsLigados() ? '<span class="sem-seta"></span>' : "");
    var mora = l.revelada ? '<span class="mora">' + (l.mora_em === null ? "oculta" : l.mora_em === binAtual.rel ? "nesta bin" : "mora em " + esc(nomeDaPasta(l.mora_em))) + "</span>" : "";
    return '<span class="nm">' + recuo(l.nivel) + seta + '<span class="rotulo">' + esc(l.nome) + "</span>" +
      (l.grupo ? '<span class="conta-g">' + l.filhos + "</span>" : "") + (emCaso(l.id) ? '<span class="pend">a decidir</span>' : "") + mora + "</span>";
  }
  if (c.id === "fps") { return esc(l.fps || "—"); }
  if (c.id === "duracao_s") { return esc(l.duracao); }
  if (c.id === "codec") { return esc(l.codec || (l.item ? "—" : "")); }
  if (c.id === "arquivo") { var a = arquivoDe(l); return a ? '<span title="' + esc(a) + '">' + esc(a.split(/[\\/]/).pop()) + "</span>" : ""; }
  return esc(l[c.id] || "");
}

function desenharLista(erro) {
  desenharTitulos();
  var cols = colunasVisiveis();
  montarFileira();
  var reveladas = linhasNaTela.length - topo.length;
  $("tituloPasta").innerHTML = binAtual ? esc(binAtual.rel ? binAtual.rel.split("/").pop().replace(/\.cartabin$/i, "") : projeto.nome) + " <small>" + totalTopo + " mídias e itens" +
    (reveladas > 0 ? " · " + reveladas + " referenciados à vista" : "") + "</small>" : "";
  if (!fileira.length) {
    var msg = erro ? esc(erro) : "Carta vazia. Arraste para cá o que estiver na bin do Media Composer ou do Premiere.";
    $("linhas").innerHTML = '<tr><td colspan="' + cols.length + '" style="padding:40px;text-align:center;color:var(--tinta-2);background:var(--bg-1);white-space:normal">' + msg + "</td></tr>";
    desenharDetalhe();
    return;
  }
  // ⛔ redesenhar pedia TODAS as miniaturas de novo (o serviço manda no-store): elas piscavam e as linhas mudavam de
  //   altura enquanto carregavam (autor, 2026-11-28). As que já estão na tela voltam no lugar, pelo id da linha.
  var jaNaTela = {};
  $("linhas").querySelectorAll("tr.linha[data-id] img.mini-q").forEach(function (img) {
    if (img.complete) { jaNaTela[img.closest("tr").dataset.id] = img; }
  });
  var k = 0, iNome = cols.map(function (c) { return c.id; }).indexOf("nome");
  $("linhas").innerHTML = fileira.map(function (f) {
    if (!f.linha) {
      var texto = f.carregando ? "carregando…" : f.erro ? "não consegui abrir: " + esc(f.erro) : "mais " + f.mais + (f.nivel ? " neste grupo" : " nesta Carta") + " — clique ou role até aqui";
      var antes = iNome > 0 ? '<td colspan="' + iNome + '"></td>' : "";
      return '<tr class="mais" data-mais="' + esc(f.chave) + '"' + (f.id ? ' data-id-grupo="' + esc(f.id) + '"' : "") + ">" + antes +
        '<td colspan="' + (cols.length - Math.max(iNome, 0)) + '"><span class="nm">' + recuo(f.nivel) + '<span class="sem-seta"></span>' + texto + "</span></td></tr>";
    }
    var l = f.linha, i = k++;
    return '<tr class="linha' + (selecionadas[l.chave] ? " sel" : "") + (l.revelada ? " revelada" : "") + '" data-i="' + i + '" data-id="' + esc(l.id) + '">' +
      cols.map(function (c) { return '<td class="' + c.cls + '"' + (c.id === "nome" ? ' title="' + esc(l.nome) + '"' : "") + ">" + celula(c, l) + "</td>"; }).join("") + "</tr>";
  }).join("");
  $("linhas").querySelectorAll("tr.linha[data-id] img.mini-q").forEach(function (img) {
    var velha = jaNaTela[img.closest("tr").dataset.id];
    if (velha) { img.replaceWith(velha); }
  });
  vigiarMais();
  desenharDetalhe();
}

/* o "mais N" que entra na tela pede a página seguinte sozinho (a lista nunca pede a bin inteira de uma vez) */
var vigia = typeof IntersectionObserver === "function" ? new IntersectionObserver(function (es) {
  es.forEach(function (e) { if (e.isIntersecting) { pedirMais(e.target); } });
}, { root: $("caixa"), rootMargin: "200px" }) : null;
function vigiarMais() {
  if (!vigia) { return; }
  vigia.disconnect();
  $("linhas").querySelectorAll("tr.mais[data-mais]").forEach(function (tr) { vigia.observe(tr); });
}
function pedirMais(tr) {
  var chave = tr.dataset.mais;
  if (!chave) { lerMaisTopo(); return; }
  if (tr.dataset.idGrupo) { lerGrupo(chave, tr.dataset.idGrupo); }
}

/* ⭐ Selecionar só ACENDE as linhas e troca o detalhe (autor, 2026-11-28): o clique redesenhava a tabela inteira — as
   miniaturas piscavam e as linhas sem quadro (o som) pareciam "varrer" a lista a cada clique. */
function marcarSelecao() {
  $("linhas").querySelectorAll("tr.linha").forEach(function (tr) {
    var l = linhasNaTela[+tr.dataset.i];
    tr.classList.toggle("sel", !!(l && selecionadas[l.chave]));
  });
  desenharDetalhe();
}
function linhasSelecionadas() { return linhasNaTela.filter(function (l) { return selecionadas[l.chave]; }); }
function idsSelecionados() {
  var vistos = {};
  Object.keys(selecionadas).forEach(function (k) { vistos[selecionadas[k]] = true; });
  return Object.keys(vistos);
}
function selecionar(l) { selecionadas[l.chave] = l.id; }

/* ── O PAINEL DE ABAS (etapa 5.3, opção C): Identidade · Arquivos · Metadados · Markers · Histórico ──────────────────
   Identidade = o resumo do selecionado e quantas mídias estão online AQUI. Arquivos = as FORMAS de cada mídia por trás da
   seleção (o original, o convertido, a gerenciada do MC), com o estado medido aqui e o das outras máquinas pelo diário
   delas; o resumo filtra, a lista só desenha o que está à vista. Metadados e Markers: o aviso (decisão 6 do autor). */
var ABAS = ["Identidade", "Arquivos", "Metadados", "Transcrição", "Análise visual", "Markers", "Histórico"];
var abaDoPainel = "Identidade";
try { abaDoPainel = ABAS.indexOf(localStorage.getItem("carta.aba")) >= 0 ? localStorage.getItem("carta.aba") : "Identidade"; } catch (e) { /* padrão */ }
var ICONE_PEQUENO = {
  video: '<svg class="ic-ref" viewBox="0 0 20 14" aria-label="vídeo"><title>vídeo</title><rect x="1" y="2" width="18" height="10" rx="1" fill="none" stroke="currentColor"/><path d="M4 2v10M16 2v10" stroke="currentColor"/></svg>',
  audio: '<svg class="ic-ref" viewBox="0 0 20 14" aria-label="áudio"><title>áudio</title><path d="M2 7h2M5 4v6M8 2v10M11 5v4M14 3v8M17 6v2" stroke="currentColor" stroke-width="1.4"/></svg>'
};
var arq = { chave: "", dados: null, lendo: false, erro: "" };   // a aba Arquivos da seleção atual
// ⭐ as mídias começam FECHADAS (autor, 2026-11-28): `abertasArq` guarda as que o editor abriu
var abertasArq = {}, selArq = {}, ancoraArq = null;
// ⭐ (autor, 2026-11-29) o filtro virou um menu com caixas de marcar (dentro de um grupo vale QUALQUER marcada; entre os
//   grupos, as duas coisas; nada marcado = tudo) e ganhou uma BUSCA simples nas colunas à vista — não é a busca do material
var filtroArq = { estado: {}, forma: {} }, buscaArq = "", ordemArq = null, versaoArq = 0;

function chaveDaSelecao() { return binAtual ? binAtual.caminho + "|" + idsSelecionados().sort().join(",") : ""; }

/* pede as formas da seleção (uma vez por seleção; o relógio de 10 s não as pede de novo) */
var pedirArquivosDepois = null;
function lerArquivos(forcar) {
  var chave = chaveDaSelecao(), ids = idsSelecionados();
  if (!ids.length || !binAtual) { arq = { chave: "", dados: null, lendo: false, erro: "" }; return; }
  if (!forcar && arq.chave === chave) { return; }
  var mesma = arq.chave === chave;          // relida depois de uma ação (relinkar, indicar): a seleção do editor fica
  arq = { chave: chave, dados: null, lendo: true, erro: "" };
  clearTimeout(pedirArquivosDepois);
  pedirArquivosDepois = setTimeout(function () {
    comIndicador(postar("/carta/nav/arquivos", { caminho: binAtual.caminho, ids: ids })).then(function (d) {
      if (arq.chave !== chave) { return; }                    // o editor já selecionou outra coisa
      arq.lendo = false;
      if (!d.ok) { arq.erro = d.motivo || "não consegui ler"; } else { arq.dados = d; versaoArq++; }
      // ⛔ o aceite do "Indicar arquivo…" tirava a seleção (pilotado, 29/11): numa releitura da MESMA seleção, as linhas de
      //   mídia marcadas continuam (as de forma mudam de posição: saem)
      if (mesma) { Object.keys(selArq).forEach(function (k) { if (k.indexOf("m:") !== 0) { delete selArq[k]; } }); } else { selArq = {}; }
      ancoraArq = null;
      desenharPainel();
    }, function () { if (arq.chave === chave) { arq.lendo = false; arq.erro = "Não consegui falar com o serviço do Ciclo Assist."; desenharPainel(); } });
  }, 120);
}

function desenharDetalhe() {
  desenharImportar();
  lerArquivos(false);
  desenharPainel();
}

function desenharPainel() {
  var d = $("detalhe");
  if (!d.querySelector(".abas-painel")) {
    d.innerHTML = '<div class="abas-painel" role="tablist"></div><div class="aba-corpo" id="abaCorpo" role="tabpanel"></div>';
  }
  d.querySelector(".abas-painel").innerHTML = ABAS.map(function (a) {
    return '<button type="button" role="tab" data-painel="' + a + '" aria-selected="' + (a === abaDoPainel) + '">' + a + "</button>";
  }).join("");
  var corpo = $("abaCorpo");
  corpo.className = "aba-corpo" + (abaDoPainel === "Arquivos" ? " arquivos" : "");
  var sel = linhasSelecionadas();
  if (!sel.length) { corpo.innerHTML = '<p class="falta">Nada selecionado.</p>'; return; }
  if (abaDoPainel === "Identidade") { corpo.innerHTML = htmlIdentidade(sel); return; }
  if (abaDoPainel === "Arquivos") { desenharArquivos(); return; }
  if (abaDoPainel === "Metadados") {
    corpo.innerHTML = '<p class="falta">O metadado cru de cada arquivo (de câmera, de som ou de imagem: lente, ISO, gravador, canais…) entra na etapa 6, no ingest. ' +
      "O resumo (TC, taxa, duração) está na Identidade; o codec e a resolução de cada arquivo, na aba Arquivos.</p>";
    return;
  }
  if (abaDoPainel === "Transcrição") { desenharTranscricao(sel); return; }
  if (abaDoPainel === "Análise visual") { desenharVisual(sel); return; }
  if (abaDoPainel === "Markers") { corpo.innerHTML = '<p class="falta">Markers, comentários e continuidade entram na etapa 7.</p>'; return; }
  corpo.innerHTML = sel.length !== 1 ? '<p class="falta">' + sel.length + " selecionadas: o histórico é de uma linha por vez.</p>"
    : "<dl><dt>Entrou por</dt><dd>" + esc(sel[0].quem || "—") + "</dd><dt>Onde mora</dt><dd>" + esc(ondeMora(sel[0])) + "</dd>" +
      "<dt>Referência</dt><dd><code>" + esc(sel[0].id) + "</code></dd></dl>" +
      '<p class="falta">O histórico completo (cada importação, cada relink, em cada máquina) vem do diário da Carta na etapa do relink.</p>';
}

/* ── a aba Transcrição (C2, plano 2026-12-07): a fala mora no SOM; a câmera herda pelo sincronizado, no TC dela.
   Uma linha por vez; pedida uma vez por seleção (como a aba Arquivos). ── */
var trn = { chave: "", dados: null, lendo: false, erro: "" };
function lerTranscricao() {
  var chave = chaveDaSelecao(), ids = idsSelecionados();
  if (trn.chave === chave) { return; }
  trn = { chave: chave, dados: null, lendo: true, erro: "" };
  postar("/carta/nav/transcricao", { caminho: binAtual.caminho, ids: ids }).then(function (d) {
    if (trn.chave !== chave) { return; }
    trn.lendo = false;
    if (!d.ok) { trn.erro = d.motivo || "não consegui ler"; } else { trn.dados = d; }
    if (abaDoPainel === "Transcrição") { desenharPainel(); }
  }, function () { if (trn.chave === chave) { trn.lendo = false; trn.erro = "Não consegui falar com o serviço do Ciclo Assist."; desenharPainel(); } });
}
var SEM_FALA = {
  sem_som: "Sem som direto: nenhum som sincronizado com este clipe, e o som da câmera não foi transcrito.",
  sem_transcricao: "O som desta linha ainda não foi transcrito.",
  sem_fala: "Transcrito, sem fala neste trecho.",
  varias: "", tipo: "", nada: ""
};
function desenharTranscricao(sel) {
  var corpo = $("abaCorpo");
  if (sel.length !== 1) { corpo.innerHTML = '<p class="falta">' + sel.length + " selecionadas: a transcrição é de uma linha por vez.</p>"; return; }
  lerTranscricao();
  if (trn.erro) { corpo.innerHTML = '<p class="falta txt-err">' + esc(trn.erro) + "</p>"; return; }
  if (!trn.dados) { corpo.innerHTML = '<p class="falta">lendo…</p>'; return; }
  var d = trn.dados;
  if (d.estado !== "ok") { corpo.innerHTML = '<p class="falta">' + esc(SEM_FALA[d.estado] || d.motivo || "") + "</p>"; return; }
  corpo.innerHTML = d.blocos.map(function (b) {
    var cab = b.de === "som sincronizado" ? "Som sincronizado: " + esc(b.som) + (b.item && b.item !== d.nome ? " · item " + esc(b.item) : "")
      : b.de === "o som da própria câmera" ? "O som da própria câmera" : "Este som";
    var avisos = (b.avisos || []).map(function (a) { return '<p class="aviso-trn">⚠️ ' + esc(a) + "</p>"; }).join("");
    if (b.estado !== "ok") { return '<section class="bloco-trn"><h4 class="sub-titulo">' + cab + '</h4><p class="falta">' + esc(SEM_FALA[b.estado] || "") + "</p></section>"; }
    var linhas = b.frases.map(function (f) {
      return '<li' + (f.antes ? ' title="a frase começou antes de a câmera rodar"' : "") + '><code class="tc-trn">' + esc(f.tc || f.relogio) + (f.antes ? "…" : "") +
        "</code><span>" + esc(f.texto) + "</span></li>";
    }).join("");
    var sync = b.sync && b.sync.fonte ? " · sync: " + esc(b.sync.fonte) + (b.sync.medida ? " (" + esc(b.sync.medida) + ")" : "") : "";
    var mais = b.camadas > 1 ? " · " + b.camadas + " transcrições desta mídia; mostrando a mais nova" : "";
    var fora = b.fora ? " · " + b.fora + " frases do som fora do trecho da câmera" : "";
    return '<section class="bloco-trn"><h4 class="sub-titulo">' + cab + "</h4>" + avisos +
      (linhas ? '<ol class="frases-trn">' + linhas + "</ol>" : '<p class="falta">Sem fala neste trecho.</p>') +
      '<p class="rodape-trn">' + esc(b.gerador || "") + (b.ouvido ? " · ouvido: " + esc(b.ouvido) : "") + sync + fora + mais + "</p></section>";
  }).join("") + (d.cortadas ? '<p class="falta">' + d.cortadas + " frases a mais não aparecem (o teto da aba).</p>" : "");
}

/* ── a aba Análise visual (C3): a nota da decupagem da linha (no sincronizado, a da imagem dele) ── */
var vis = { chave: "", dados: null, erro: "" };
function desenharVisual(sel) {
  var corpo = $("abaCorpo");
  if (sel.length !== 1) { corpo.innerHTML = '<p class="falta">' + sel.length + " selecionadas: a análise visual é de uma linha por vez.</p>"; return; }
  var chave = chaveDaSelecao();
  if (vis.chave !== chave) {
    vis = { chave: chave, dados: null, erro: "" };
    postar("/carta/nav/visual", { caminho: binAtual.caminho, ids: idsSelecionados() }).then(function (d) {
      if (vis.chave !== chave) { return; }
      if (!d.ok) { vis.erro = d.motivo || "não consegui ler"; } else { vis.dados = d; }
      if (abaDoPainel === "Análise visual") { desenharPainel(); }
    }, function () { if (vis.chave === chave) { vis.erro = "Não consegui falar com o serviço do Ciclo Assist."; desenharPainel(); } });
  }
  if (vis.erro) { corpo.innerHTML = '<p class="falta txt-err">' + esc(vis.erro) + "</p>"; return; }
  if (!vis.dados) { corpo.innerHTML = '<p class="falta">lendo…</p>'; return; }
  var d = vis.dados;
  if (d.estado !== "ok") { corpo.innerHTML = '<p class="falta">' + esc(d.motivo || "") + "</p>"; return; }
  var n = d.nota || {}, cl = n.claquete || {};
  var campos = [["Enquadramento", n.enquadramento], ["Ângulo", n.angulo], ["Câmera", n.camera], ["Local", n.local], ["Momento", n.momento],
    ["Claquete", cl.legivel ? [cl.cena && "cena " + cl.cena, cl.take && "take " + cl.take, (cl.rolo || []).join(", ")].filter(Boolean).join(" · ") : "ilegível ou sem claquete"],
    ["Na claquete", cl.legivel ? cl.texto : ""]]
    .filter(function (x) { return x[1]; }).map(function (x) { return "<dt>" + x[0] + "</dt><dd>" + esc(x[1]) + "</dd>"; }).join("");
  corpo.innerHTML = '<div class="visual-trn">' + (d.de_item ? '<h4 class="sub-titulo">A imagem deste sincronizado</h4>' : "") +
    '<p class="desc">' + esc(n.descricao || "") + "</p>" +
    ((n.etiquetas || []).length ? '<ul class="etiquetas">' + n.etiquetas.map(function (e) { return "<li>" + esc(e) + "</li>"; }).join("") + "</ul>" : "") +
    "<dl>" + campos + "</dl>" +
    '<p class="rodape-trn">' + esc(d.gerador || "") + (d.camadas > 1 ? " · " + d.camadas + " análises desta mídia; mostrando a mais nova" : "") + "</p>" +
    '<button type="button" class="botao" id="parecidos" data-id="' + esc(sel[0].id) + '" data-nome="' + esc(sel[0].nome) + '">Parecidos com esta imagem</button></div>';
}

/* ── a BUSCA por palavra (C3): na Carta aberta inteira; o clique leva à bin, seleciona e abre a aba do achado ── */
var buscaVez = 0, buscaDepois = null, ultimaBusca = null, modoImagem = false;
function procurarNaCarta(termo) {
  var caixa = $("resultadosBusca");
  termo = (termo || "").trim();
  if (!termo) { caixa.hidden = true; return; }
  if (!projeto) { caixa.innerHTML = '<p class="falta">Abra uma Carta para procurar nela.</p>'; caixa.hidden = false; return; }
  if (modoImagem) { procurarFrase(termo); return; }
  var vez = ++buscaVez;
  caixa.innerHTML = '<p class="falta">procurando…</p>'; caixa.hidden = false;
  postar("/carta/procurar", { caminho: projeto.raiz, busca: termo }).then(function (d) {
    if (vez !== buscaVez) { return; }
    if (!d.ok) { caixa.innerHTML = '<p class="falta txt-err">' + esc(d.motivo || "não consegui procurar") + "</p>"; return; }
    ultimaBusca = d;
    var cab = '<div class="rb-cabeca">' + (d.total ? d.total + (d.total === 1 ? " clipe" : " clipes") : "Nada") + " com “" + esc(d.busca) + "” na fala ou na imagem" +
      (d.cortados ? " · mostrando " + d.resultados.length : "") + " · " + d.ms + " ms</div>";
    caixa.innerHTML = cab + d.resultados.map(function (r, i) {
      return '<div class="rb-clipe" role="option" data-rb="' + i + '"><span class="rb-nome">' + esc(r.nome) + '</span><span class="rb-onde">' +
        esc(r.oculta ? "fora da vista" : caminhoLegivel((r.mora || "").replace(/\.cartabin$/i, ""))) + "</span>" +
        r.achados.map(function (a) {
          return '<div class="rb-achado" data-camada="' + a.camada + '"><span class="rb-camada">' + (a.camada === "fala" ? "fala" : "imagem") +
            '</span><span class="rb-tc">' + esc(a.tc || "") + "</span><span>" + esc(a.trecho) + (a.aviso ? " ⚠️" : "") + "</span></div>";
        }).join("") + (r.mais ? '<div class="rb-mais">e mais ' + r.mais + "</div>" : "") + "</div>";
    }).join("");
  }, function () { if (vez === buscaVez) { caixa.innerHTML = '<p class="falta txt-err">Não consegui falar com o serviço do Ciclo Assist.</p>'; } });
}
/* a busca por FRASE na imagem (C4): o melhor quadro de cada clipe, com a miniatura dele e o TC */
var COMO = { "nesta máquina": "frase feita nesta máquina", guardada: "frase já guardada na Carta", servidor: "frase feita no servidor",
  "vocabulário": "APROXIMADA, pelo vocabulário da Carta", "sem modelo": "sem modelo", dado: "" };
function procurarFrase(frase) {
  pedirImagens("/carta/procurar-frase", { caminho: projeto.raiz, frase: frase }, "“" + frase + "” na imagem");
}
/* "parecidos com esta imagem" (C4.1): a média dos quadros do clipe contra os outros, sem modelo nenhum */
function procurarParecidos(id, nome) {
  if (!projeto || !binAtual) { return; }
  pedirImagens("/carta/procurar-parecidos", { caminho: binAtual.caminho, id: id }, "a imagem de " + nome);
}
function pedirImagens(rota, corpo, titulo) {
  var caixa = $("resultadosBusca"), vez = ++buscaVez;
  caixa.innerHTML = '<p class="falta">procurando nas imagens…</p>'; caixa.hidden = false;
  postar(rota, corpo).then(function (d) {
    if (vez !== buscaVez) { return; }
    if (!d.ok) { caixa.innerHTML = '<p class="falta txt-err">' + esc(d.motivo || "não consegui procurar") + "</p>"; return; }
    if (d.estado !== "ok") { caixa.innerHTML = '<p class="falta">' + esc(d.motivo || (d.estado === "sem_vetores" ? "Esta Carta ainda não tem as imagens analisadas pelo SigLIP." : "")) + "</p>"; return; }
    d.resultados.forEach(function (r) { r.achados = [{ camada: "visual" }]; });
    ultimaBusca = d;
    caixa.innerHTML = '<div class="rb-cabeca">Os ' + d.resultados.length + " clipes mais parecidos com " + esc(titulo) + " · " +
      d.quadros + " quadros · " + d.ms + " ms" + (COMO[d.como] ? " · " + esc(COMO[d.como]) : "") + "</div>" +
      (d.avisos || []).map(function (a) { return '<p class="aviso-trn" style="margin:6px 12px">⚠️ ' + esc(a) + "</p>"; }).join("") +
      d.resultados.map(function (r, i) {
        return '<div class="rb-clipe rb-img" role="option" data-rb="' + i + '"><img alt="" loading="lazy" src="/carta/miniatura?raiz=' +
          encodeURIComponent(projeto.raiz) + "&id=" + encodeURIComponent(r.id) + (r.q != null ? "&q=" + r.q : "") + '"><div><span class="rb-nome">' + esc(r.nome) +
          '</span><span class="rb-onde">' + esc(r.oculta ? "fora da vista" : caminhoLegivel((r.mora || "").replace(/\.cartabin$/i, ""))) +
          '</span><div class="rb-tc">' + esc(r.tc || "") + ' <span class="rb-nota">· parecença ' + r.nota.toFixed(3) + "</span></div></div></div>";
      }).join("");
  }, function () { if (vez === buscaVez) { caixa.innerHTML = '<p class="falta txt-err">Não consegui falar com o serviço do Ciclo Assist.</p>'; } });
}
$("modoBusca").addEventListener("click", function () {
  modoImagem = !modoImagem;
  this.setAttribute("aria-pressed", String(modoImagem));
  this.textContent = modoImagem ? "Imagem" : "Palavra";
  $("buscaCarta").placeholder = modoImagem ? "Descreva o plano: “senhora sorrindo na cozinha”" : "Procurar na Carta: o que se diz ou se vê";
  ultimaBusca = null;
  if ($("buscaCarta").value.trim()) { procurarNaCarta($("buscaCarta").value); }
});
$("buscaCarta").addEventListener("keydown", function (e) {
  e.stopPropagation();                         // as teclas da lista (Delete, setas, Esc) não valem aqui dentro
  if (e.key === "Enter") { clearTimeout(buscaDepois); procurarNaCarta(e.target.value); }
  if (e.key === "Escape") { $("resultadosBusca").hidden = true; e.target.blur(); }
});
$("buscaCarta").addEventListener("input", function (e) {
  clearTimeout(buscaDepois);
  var v = e.target.value;
  if (modoImagem) { if (!v.trim()) { $("resultadosBusca").hidden = true; } return; }   // imagem: só no Enter
  buscaDepois = setTimeout(function () { if (v.trim().length >= 2 || !v.trim()) { procurarNaCarta(v); } }, 350);
});
$("buscaCarta").addEventListener("focus", function () { if (ultimaBusca && $("buscaCarta").value.trim()) { $("resultadosBusca").hidden = false; } });
$("resultadosBusca").addEventListener("click", function (e) {
  var el = e.target.closest("[data-rb]"); if (!el || !ultimaBusca) { return; }
  var r = ultimaBusca.resultados[+el.dataset.rb], ach = e.target.closest("[data-camada]");
  var camada = ach ? ach.dataset.camada : (r.achados[0] || {}).camada;
  abaDoPainel = camada === "fala" ? "Transcrição" : "Análise visual";
  try { localStorage.setItem("carta.aba", abaDoPainel); } catch (er) { /* só não lembra */ }
  [].forEach.call(document.querySelectorAll(".rb-clipe.ativo"), function (x) { x.classList.remove("ativo"); });
  el.classList.add("ativo");
  $("resultadosBusca").hidden = true;
  irPara(r.id, r.mora, r.oculta);
});
document.addEventListener("mousedown", function (e) {
  if (!e.target.closest(".busca-carta")) { $("resultadosBusca").hidden = true; }
});

function ondeMora(l) {
  return l.revelada ? (l.mora_em === null ? "oculta (removida da vista)" : caminhoLegivel(l.mora_em)) + " · usada por " + (l.pai ? nomeDoPai(l) : caminhoLegivel(l.pasta)) : caminhoLegivel(l.pasta);
}
function nomeDoPai(l) { var p = linhasNaTela.filter(function (x) { return x.chave === l.pai; })[0]; return p ? p.nome : ""; }

/* "N de M online aqui · K offline", das formas lidas (ou "lendo…") */
function frasePresenca() {
  if (arq.erro) { return esc(arq.erro); }
  if (!arq.dados) { return "lendo…"; }
  var c = arq.dados.contas;
  return c.online + " de " + c.midias + " online aqui" + (c.offline ? ' · <b class="txt-err">' + c.offline + " offline</b>" : "") +
    (c.volta ? " (" + c.volta + " no mesmo caminho em outro volume)" : "") + (c.outra ? " · " + c.outra + " só em outra máquina" : "") +
    (c.sem_forma ? " · " + c.sem_forma + " sem arquivo conhecido" : "") + (arq.dados.completo ? "" : " · ⚠️ medido em parte (o prazo acabou)");
}

function htmlIdentidade(sel) {
  if (sel.length > 1) {
    var tipos = {};
    sel.forEach(function (l) { tipos[l.tipo] = (tipos[l.tipo] || 0) + 1; });
    return "<dl><dt>Seleção</dt><dd>" + sel.length + " linhas · " + Object.keys(tipos).map(function (t) { return tipos[t] + " " + esc(t); }).join(" · ") + "</dd>" +
      "<dt>Mídias por trás</dt><dd>" + frasePresenca() + "</dd></dl>";
  }
  var l = sel[0];
  var dl = [["Nome", esc(l.nome)], ["Tipo", esc(l.tipo)], ["TC de início", l.tc ? "<code>" + esc(l.tc) + "</code>" : ""],
            ["Duração", l.duracao ? "<code>" + esc(l.duracao) + "</code>" : ""], ["Taxa", esc(l.fps || "")], ["Codec", esc(l.codec || "")],
            ["Recorte", esc(l.como && l.tipo.indexOf("subclipe") === 0 ? l.como : "")], ["Onde mora", esc(ondeMora(l))],
            ["Status", esc(ST[emCaso(l.id) && l.status === "ok" ? "warn" : l.status] || "")],
            [l.item ? "Mídias que usa" : "Nesta máquina", frasePresenca()], ["Entrou por", esc(l.quem || "")]]
    .filter(function (x) { return x[1]; })
    .map(function (x) { return "<dt>" + x[0] + "</dt><dd>" + x[1] + "</dd>"; }).join("");
  // ⭐ "Itens referenciados" (autor, 13/11): lista simples, ícone de vídeo/áudio, vídeo antes do som; o clique leva ao item
  var refsHtml = "";
  if ((l.referenciados || []).length) {
    refsHtml = '<div><h4 class="sub-titulo">Itens referenciados</h4><ul class="referenciados">' + l.referenciados.map(function (r) {
      var clicavel = !!r.id && r.existe !== false;
      return "<li" + (clicavel ? ' class="ir" data-ir="' + esc(r.id) + '" data-mora="' + esc(r.mora_em === null || r.mora_em === undefined ? "" : r.mora_em) +
        '" data-oculta="' + (r.mora_em === null ? "1" : "") + '" title="ir para ' + esc(r.nome) + '"' : "") + ">" +
        (ICONE_PEQUENO[r.tipo] || ICONE_PEQUENO.video) + "<span>" + esc(r.nome) + "</span></li>";
    }).join("") + "</ul></div>";
  }
  return '<div class="identidade"><dl>' + dl + "</dl>" + refsHtml + "</div>";
}

/* ── a aba Arquivos: o resumo (cada número filtra) e a lista virtual, uma linha por mídia que abre nas formas ── */
var ALTURA_ARQ = 26, linhasArq = [];
function estadoDaForma(f) {
  if (f.estado === "online") { return { cls: "on", t: "online aqui" }; }
  if (f.estado === "offline" && f.volta_por) { return { cls: "volta", t: "offline · está em " + f.volta_por }; }
  if (f.estado === "offline") { return { cls: "off", t: "offline aqui" }; }
  if (f.estado === "nao_medido") { return { cls: "outra", t: "não medido (prazo)" }; }
  return { cls: "outra", t: "só em " + nomeDaMaquina(f.maquina) + (f.visto ? " · " + f.visto : "") };
}
function nomeDaMaquina(m) { return String(m || "").replace(/^[^-]*-/, "").replace(/-/g, " ").toLowerCase().replace(/\b\w/g, function (c) { return c.toUpperCase(); }) || "outra máquina"; }
function passaNoFiltro(f) {
  var est = Object.keys(filtroArq.estado), fo = Object.keys(filtroArq.forma);
  if (est.length && !filtroArq.estado[f.estado]) { return false; }
  if (fo.length && !filtroArq.forma[f.forma]) { return false; }
  return true;
}
function filtroLigado() { return Object.keys(filtroArq.estado).length + Object.keys(filtroArq.forma).length; }

/* ── as COLUNAS da aba Arquivos (autor, 2026-11-29: "assim como temos opções de colunas na área central, vamos trazer
   pra cá"). ⭐ Ficam nesta máquina (é a vista do painel, não a da bin, que vai na Carta). `flex`: a coluna que sobra
   com o espaço da janela enquanto o editor não a puxou (a tabela acompanha a largura do painel). ── */
var COLS_ARQ = [
  { id: "nome", t: "Mídia · arquivo", w: 300, fixa: true, flex: 1.4 },
  { id: "forma", t: "Tipo de mídia", w: 104 },
  { id: "codec", t: "Codec", w: 124 },
  { id: "res", t: "Resolução", w: 90 },
  { id: "tc", t: "TC inicial", w: 96 },
  { id: "duracao", t: "Duração", w: 96 },
  { id: "estado", t: "Estado", w: 170 },
  { id: "maquina", t: "Máquina", w: 150 },
  { id: "visto", t: "Visto em", w: 130 },
  { id: "por", t: "Entrou por", w: 160 },
  { id: "caminho", t: "Caminho", w: 300, flex: 2 }
];
var PADRAO_ARQ = ["forma", "codec", "res", "tc", "estado", "caminho"];
var colunasArq = PADRAO_ARQ.slice(), largurasArq = {};
try {
  var guardadas = JSON.parse(localStorage.getItem("carta.colunasArq") || "null");
  if (guardadas && guardadas.colunas) { colunasArq = guardadas.colunas; largurasArq = guardadas.larguras || {}; }
} catch (e) { /* o padrão */ }
function guardarColunasArq() {
  try { localStorage.setItem("carta.colunasArq", JSON.stringify({ colunas: colunasArq, larguras: largurasArq })); } catch (e) { /* só não lembra */ }
}
function colsArqVisiveis() { return COLS_ARQ.filter(function (c) { return c.fixa || colunasArq.indexOf(c.id) >= 0; }); }
function gradeArq() {
  var cols = colsArqVisiveis(), soma = 22 + 24;
  var partes = ["22px"].concat(cols.map(function (c) {
    var w = largurasArq[c.id] || c.w; soma += w + 8;
    return largurasArq[c.id] || !c.flex ? w + "px" : "minmax(" + w + "px, " + c.flex + "fr)";
  }));
  var v = $("virtArq"); if (!v) { return; }
  v.style.setProperty("--grade-arq", partes.join(" "));
  v.style.setProperty("--largura-arq", soma + "px");
}

/* o texto de cada coluna (a linha da mídia: o valor comum das formas, ou "(múltiplos valores)"); o mesmo texto serve à
   BUSCA e à ORDEM, então buscar e ordenar valem pelo que o editor está vendo */
var MULTIPLOS_T = "(múltiplos valores)";
function textoDaForma(f, col, m) {
  if (col === "forma") { return f.rotulo; }
  if (col === "codec") { return f.codec || "—"; }
  if (col === "res") { return f.res || "—"; }
  if (col === "tc") { return m.tc || "—"; }
  if (col === "duracao") { return m.duracao || "—"; }
  if (col === "estado") { return estadoDaForma(f).t; }
  if (col === "maquina") { return f.maquina ? nomeDaMaquina(f.maquina) : "—"; }
  if (col === "visto") { return f.visto || "—"; }
  if (col === "por") { return f.por || "—"; }
  if (col === "caminho") { return f.arquivo; }
  if (col === "nome") { return f.arquivo.split(/[\\/]/).pop(); }
  return "";
}
function textoDaMidia(m, col) {
  if (col === "nome") { return m.nome; }
  if (col === "tc") { return m.tc || "—"; }
  if (col === "duracao") { return m.duracao || "—"; }
  var fs = m.formas;
  if (!fs.length) { return col === "estado" ? "nenhum arquivo conhecido" : ""; }
  var v = textoDaForma(fs[0], col, m);
  for (var j = 1; j < fs.length; j++) { if (textoDaForma(fs[j], col, m) !== v) { return MULTIPLOS_T; } }
  return v;
}
function semAcento(t) { return String(t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase(); }
function chaveDeOrdemArq(m, col) {
  var t = textoDaMidia(m, col);
  if (t === MULTIPLOS_T || t === "—" || t === "") { return "￿"; }          // o vazio e o "múltiplos" vão para o fim
  return semAcento(t);
}

/* ── a aba Arquivos: a barra (contagem · Filtro ▾ · busca · Colunas ▾ · os botões) e a lista virtual ── */
var ROT_ESTADO = { online: "Online aqui", offline: "Offline aqui", outra: "Só em outra máquina", nao_medido: "Não medido" };
function desenharArquivos() {
  var corpo = $("abaCorpo");
  if (!arq.dados) { corpo.innerHTML = '<p class="falta">' + (arq.erro ? esc(arq.erro) : "Lendo os arquivos da seleção…") + "</p>"; return; }
  // ⛔ a barra só se refaz quando os DADOS mudam: refazê-la a cada pintura tirava o foco da busca no meio da digitação
  if ($("virtArq") && corpo.dataset.v === String(versaoArq)) { montarLinhasArq(); return; }
  corpo.dataset.v = String(versaoArq);
  corpo.innerHTML = '<div class="resumo-arq">' +
    '<span class="conta-arq" id="contaArq"></span>' +
    '<span class="arq-pop"><button type="button" class="botao pequeno" id="botaoFiltroArq" aria-haspopup="true" aria-expanded="false">Filtro ▾</button>' +
    '<div class="pop-colunas pop-arq" id="popFiltroArq" hidden></div></span>' +
    '<input type="search" class="busca-arq" id="buscaArq" placeholder="Buscar na lista (nome, codec, caminho…)" aria-label="Buscar na lista de arquivos" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" value="' + esc(buscaArq) + '">' +
    '<span class="sel-arq" id="selArq"></span>' +
    '<span class="arq-pop"><button type="button" class="botao pequeno" id="botaoColunasArq" aria-haspopup="true" aria-expanded="false" title="As colunas desta lista (ficam nesta máquina)">Colunas ▾</button>' +
    '<div class="pop-colunas pop-arq" id="popColunasArq" hidden></div></span>' +
    '<label class="pref-midia" title="Qual mídia a Carta manda aos programas: o Premiere recebe a preferida (a OP-Atom só se não houver outra); o Media Composer recebe a OP-Atom importada e, sem ela, linka a preferida. Fica nesta máquina.">Mídia ' +
    '<select class="botao pequeno" id="preferirMidia" aria-label="Mídia preferida"><option value="convertidos">convertidos</option><option value="originais">originais</option></select></label>' +
    '<button type="button" class="botao" id="relinkar" title="Religa o que está offline aqui: a forma que esta máquina usa, primeiro pelo mesmo caminho em outro volume; o resto, numa pasta que você indica. Com linhas selecionadas, só elas.">Relinkar mídia</button>' +
    '<button type="button" class="botao" id="adicionarRef" title="Acrescenta uma forma (a mídia original, a convertida, a OP-Atom) achada numa pasta. Com linhas selecionadas, só nelas.">Adicionar referência</button>' +
    '<button type="button" class="botao" id="indicarArq" disabled title="Para UMA mídia selecionada: você aponta o arquivo certo (ex.: o nome com um caractere perdido). A referência antiga fica; as provas recusam o impossível e pedem confirmação na diferença.">Indicar arquivo…</button></div>' +
    '<div class="virt-arq" id="virtArq" tabindex="0"><div class="virt-cab" id="cabArq"></div><div class="virt-corpo" id="virtCorpo"></div></div>';
  $("virtArq").addEventListener("scroll", pintarArquivos);
  $("buscaArq").addEventListener("input", function () { buscaArq = this.value; montarLinhasArq(); });
  // ⭐ a mídia preferida (autor, 2026-12-10): "preferir convertidos / originais" — é dele, nesta máquina
  postar("/carta/preferencia", {}).then(function (d) { if (d && d.ok) { $("preferirMidia").value = d.preferir; } }, function () {});
  $("preferirMidia").addEventListener("change", function () {
    var v = this.value;
    postar("/carta/preferencia", { preferir: v }).then(function (d) {
      if (!d || !d.ok) { faixa("erro", "Carta", esc((d && d.motivo) || "não consegui gravar a preferência")); return; }
      faixa("", "Carta", v === "originais"
        ? "Os programas recebem os ORIGINAIS de câmera (o Media Composer, a OP-Atom importada quando ela existe)."
        : "Os programas recebem os CONVERTIDOS (o Media Composer, a OP-Atom importada quando ela existe).");
    }, function () {});
  });
  desenharCabArq();
  montarLinhasArq();
}

function desenharCabArq() {
  gradeArq();
  $("cabArq").innerHTML = "<span></span>" + colsArqVisiveis().map(function (c) {
    var seta = ordemArq && ordemArq.col === c.id ? '<span class="seta">' + (ordemArq.dir > 0 ? "▲" : "▼") + "</span>" : "";
    return '<span class="th-arq' + (ordemArq && ordemArq.col === c.id ? " ordenada" : "") + '" data-col="' + c.id + '" title="Duplo clique: ordenar por ' + esc(c.t.toLowerCase()) + '">' +
      '<span class="t">' + esc(c.t) + "</span>" + seta + '<span class="alca-arq" title="Arraste para mudar a largura (duplo clique: volta ao padrão)"></span></span>';
  }).join("");
}

function montarLinhasArq() {
  var v = $("virtArq"); if (!v || !arq.dados) { return; }
  var termo = semAcento(buscaArq.trim()), cols = colsArqVisiveis().map(function (c) { return c.id; });
  var mids = arq.dados.midias.slice();
  if (ordemArq) {
    mids.sort(function (a, b) {
      var x = chaveDeOrdemArq(a, ordemArq.col), y = chaveDeOrdemArq(b, ordemArq.col);
      if (x === "￿" || y === "￿") { return x === y ? 0 : x === "￿" ? 1 : -1; }       // o vazio no fim, nas duas direções
      return (x < y ? -1 : x > y ? 1 : 0) * ordemArq.dir;
    });
  }
  var filtrando = filtroLigado();
  linhasArq = [];
  var vistas = 0;
  mids.forEach(function (m) {
    var fs = m.formas.filter(passaNoFiltro);
    if (!fs.length && filtrando) { return; }
    if (termo) {
      var acha = function (t) { return semAcento(t).indexOf(termo) >= 0; };
      var naMidia = cols.some(function (c) { return acha(textoDaMidia(m, c)); });
      var formasQueAcham = fs.filter(function (f) { return cols.some(function (c) { return acha(textoDaForma(f, c, m)); }); });
      if (!naMidia && !formasQueAcham.length) { return; }
      if (!naMidia) { fs = formasQueAcham; }
    }
    vistas++;
    linhasArq.push({ m: m, n: m.formas.length });
    if (abertasArq[m.id]) { fs.forEach(function (f) { linhasArq.push({ m: m, f: f, k: m.id + "#" + m.formas.indexOf(f) }); }); }
  });
  var total = arq.dados.contas.midias;
  $("contaArq").innerHTML = vistas === total ? "<b>" + total + "</b> mídia" + (total === 1 ? "" : "s") : "<b>" + vistas + "</b> de " + total + " mídias";
  var nf = filtrando;
  $("botaoFiltroArq").textContent = nf ? "Filtro (" + nf + ") ▾" : "Filtro ▾";
  $("botaoFiltroArq").classList.toggle("ligado", !!nf);
  // ⭐ sobra sempre um pedaço VAZIO embaixo da lista: é onde o clique desmarca tudo (autor, 2026-11-29)
  $("virtCorpo").style.height = (linhasArq.length * ALTURA_ARQ + ALTURA_ARQ * 3) + "px";
  pintarArquivos();
}

function desenharPopFiltroArq() {
  // ⭐ a conta de cada caixa = quantas MÍDIAS ela mostraria sozinha (a mídia com uma forma offline e outra online entra
  //   nas duas): pilotado em 29/11, "Offline aqui 15" mostrava 16 — a conta era a do resumo, por mídia toda offline
  var estados = {}, formas = {};
  arq.dados.midias.forEach(function (m) {
    var e = {}, f = {};
    m.formas.forEach(function (x) { e[x.estado] = 1; f[x.forma] = 1; });
    Object.keys(e).forEach(function (k) { estados[k] = (estados[k] || 0) + 1; });
    Object.keys(f).forEach(function (k) { formas[k] = (formas[k] || 0) + 1; });
  });
  var linha = function (grupo, k, rot, n) {
    return '<label><input type="checkbox" data-grupo="' + grupo + '" data-valor="' + esc(k) + '"' + (filtroArq[grupo][k] ? " checked" : "") + "> " +
      esc(rot) + (n !== undefined ? ' <span class="n">' + n + "</span>" : "") + "</label>";
  };
  var ests = ["online", "offline", "outra", "nao_medido"].filter(function (k) { return estados[k]; }).map(function (k) { return [k, estados[k]]; });
  $("popFiltroArq").innerHTML = "<p>Estado</p>" + ests.map(function (e) { return linha("estado", e[0], ROT_ESTADO[e[0]], e[1]); }).join("") +
    "<p>Tipo de mídia</p>" + Object.keys(formas).map(function (k) { return linha("forma", k, ROTULO_FORMA[k] || k, formas[k]); }).join("") +
    '<button type="button" id="limparFiltroArq">Mostrar tudo</button>';
}
var ROTULO_FORMA = { avid: "OP-Atom", original: "original", trabalho: "convertida" };

function desenharPopColunasArq() {
  $("popColunasArq").innerHTML = "<p>Colunas desta lista (nesta máquina)</p>" + COLS_ARQ.filter(function (c) { return !c.fixa; }).map(function (c) {
    return '<label><input type="checkbox" data-col="' + c.id + '"' + (colunasArq.indexOf(c.id) >= 0 ? " checked" : "") + "> " + esc(c.t) + "</label>";
  }).join("") + '<button type="button" id="colunasArqPadrao">Voltar ao padrão</button>';
}

/* ⭐ A LINHA DA MÍDIA traz os dados das formas (autor, 2026-11-28): com uma forma, os dela; com várias, o valor que todas
   têm em comum, ou "(múltiplos valores)". Assim a lista fechada já diz o que importa e só se abre a mídia para ver cada forma. */
var MULTIPLOS = '<span class="multiplos">(múltiplos valores)</span>';
function celulaArq(col, m, f) {
  var t = f ? textoDaForma(f, col, m) : textoDaMidia(m, col);
  if (t === MULTIPLOS_T) { return "<span>" + MULTIPLOS + "</span>"; }
  if (col === "forma") {
    var forma = f ? f.forma : m.formas[0] && m.formas[0].forma;
    return "<span>" + (t ? '<span class="forma-et ' + esc(forma) + '">' + esc(t) + "</span>" : "") + "</span>";
  }
  if (col === "estado") {
    var e = f ? estadoDaForma(f) : m.formas.length ? estadoDaForma(m.formas[0]) : { cls: "outra" };
    return '<span class="estado ' + e.cls + '">' + esc(t) + "</span>";
  }
  if (col === "tc" || col === "duracao" || col === "caminho") { return '<span class="' + (col === "caminho" ? "cam" : "") + '"><code>' + esc(t) + "</code></span>"; }
  return "<span>" + esc(t) + "</span>";
}

function pintarArquivos() {
  var v = $("virtArq"); if (!v) { return; }
  var cols = colsArqVisiveis().filter(function (c) { return c.id !== "nome"; });
  var de = Math.max(0, Math.floor(v.scrollTop / ALTURA_ARQ) - 5), ate = Math.min(linhasArq.length, de + Math.ceil(v.clientHeight / ALTURA_ARQ) + 12);
  var h = "";
  for (var i = de; i < ate; i++) {
    var r = linhasArq[i], top = i * ALTURA_ARQ;
    if (!r.f) {
      var um = r.m.formas.length === 1 ? r.m.formas[0] : null;
      h += '<div class="vl midia' + (selArq["m:" + r.m.id] ? " sel" : "") + '" style="top:' + top + 'px" data-i="' + i + '"' +
        (um ? ' data-arquivos="' + esc(JSON.stringify(um.arquivos && um.arquivos.length ? um.arquivos : [um.arquivo])) + '" title="' + esc(um.arquivo) + (um.estado === "online" ? " — duplo clique: mostrar no Finder/Explorer" : "") + '"' : "") + ">" +
        (r.n ? '<button type="button" class="seta-g" data-m="' + esc(r.m.id) + '" aria-expanded="' + !!abertasArq[r.m.id] + '" aria-label="abrir ou fechar as formas">' + SETA + "</button>" : "<span></span>") +
        '<span class="nm"' + (r.n > 1 ? ' title="' + esc(r.m.nome) + " — " + r.n + ' formas (a seta abre)"' : "") + ">" +
        (ICONE_PEQUENO[r.m.tipo === "som" ? "audio" : "video"]) + " " + esc(r.m.nome) + "</span>" +
        cols.map(function (c) { return celulaArq(c.id, r.m, null); }).join("") + "</div>";
    } else {
      var f = r.f, nome = f.arquivo.split(/[\\/]/).pop();
      h += '<div class="vl forma' + (selArq[r.k] ? " sel" : "") + '" style="top:' + top + 'px" data-i="' + i + '" data-arquivos="' + esc(JSON.stringify(f.arquivos && f.arquivos.length ? f.arquivos : [f.arquivo])) + '"' +
        ' title="' + esc(f.arquivo) + (f.estado === "online" ? " — duplo clique: mostrar no Finder/Explorer" : "") + '">' +
        '<span></span><span class="nm">' + (ICONE_PEQUENO[r.m.tipo === "som" ? "audio" : "video"]) + " " + esc(nome) + (f.n > 1 ? ' <span class="estado outra">+' + (f.n - 1) + "</span>" : "") +
        (f.por && f.por !== "entrou por aqui" && colunasArq.indexOf("por") < 0 ? ' <span class="estado outra">' + esc(f.por) + "</span>" : "") + "</span>" +
        cols.map(function (c) { return celulaArq(c.id, r.m, f); }).join("") + "</div>";
    }
  }
  $("virtCorpo").innerHTML = h;
  var esc_ = escopoDaSelecaoArq(), n = esc_ ? esc_.ids.length : 0;
  // ⛔ NADA SAI DO LUGAR ao selecionar (pilotado, 28/11): os rótulos dos botões cresciam ("Relinkar as 2 selecionadas"), a
  //    barra quebrava em duas linhas e a lista descia 29 px — o Shift+clique caía na linha de baixo. Rótulo fixo; a conta
  //    vai neste texto, que se encurta com "…" (a barra não quebra: `.resumo-arq` sem wrap).
  $("selArq").textContent = n ? n + (n === 1 ? " selecionada" : " selecionadas") : "";
  $("selArq").title = n ? "Os botões valem só para " + (n === 1 ? "ela" : "elas") + " · clique num vazio da lista (ou Esc) para desmarcar" : "";
  var c = arq.dados.contas;
  $("relinkar").disabled = !n && !(c.offline || c.outra);
  $("adicionarRef").disabled = !c.midias;
  $("indicarArq").disabled = n !== 1;
}

function desmarcarArq() {
  if (!Object.keys(selArq).length) { return false; }
  selArq = {}; ancoraArq = null; pintarArquivos();
  return true;
}

/* ⭐ O PONTUAL (5.5): as linhas selecionadas na aba Arquivos viram o escopo — a linha da MÍDIA (o programa escolhe a
   forma, como no lote) ou a de uma FORMA (vale a que o editor apontou). Sem seleção = null (o lote: a seleção da tabela). */
function escopoDaSelecaoArq() {
  var ids = [], formas = {};
  linhasArq.forEach(function (r) {
    var chave = r.f ? r.k : "m:" + r.m.id;
    if (!selArq[chave]) { return; }
    if (ids.indexOf(r.m.id) < 0) { ids.push(r.m.id); }
    if (r.f) { (formas[r.m.id] = formas[r.m.id] || []).indexOf(r.f.forma) < 0 && formas[r.m.id].push(r.f.forma); }
  });
  return ids.length ? { ids: ids, formas: formas } : null;
}

$("detalhe").addEventListener("click", function (e) {
  var aba = e.target.closest("[data-painel]");
  if (aba) {
    abaDoPainel = aba.dataset.painel;
    try { localStorage.setItem("carta.aba", abaDoPainel); } catch (er) { /* só não lembra */ }
    desenharPainel(); return;
  }
  var par = e.target.closest("#parecidos");
  if (par) { procurarParecidos(par.dataset.id, par.dataset.nome); return; }
  if (e.target.closest("#relinkar")) { relinkar({}, escopoDaSelecaoArq()); return; }
  if (e.target.closest("#adicionarRef")) { adicionarReferencia(escopoDaSelecaoArq()); return; }
  if (e.target.closest("#indicarArq")) { indicarArquivo(escopoDaSelecaoArq()); return; }
  // os dois menus da barra (Filtro ▾ e Colunas ▾): abrem e fecham como o Colunas da área central
  var bp = e.target.closest("#botaoFiltroArq, #botaoColunasArq");
  if (bp) {
    e.stopPropagation();
    var pop = $(bp.id === "botaoFiltroArq" ? "popFiltroArq" : "popColunasArq"), abrir = pop.hidden;
    fecharMenus();
    if (abrir) {
      (bp.id === "botaoFiltroArq" ? desenharPopFiltroArq : desenharPopColunasArq)(); pop.hidden = false;
      // a barra da aba corta o que transborda: o menu é FIXO, embaixo do botão (e dentro da janela)
      var r = bp.getBoundingClientRect();
      pop.style.left = Math.max(4, Math.min(r.left, innerWidth - pop.offsetWidth - 8)) + "px";
      pop.style.top = Math.min(r.bottom + 4, innerHeight - pop.offsetHeight - 8) + "px";
    }
    bp.setAttribute("aria-expanded", abrir ? "true" : "false");
    return;
  }
  if (e.target.id === "limparFiltroArq") { filtroArq = { estado: {}, forma: {} }; selArq = {}; desenharPopFiltroArq(); montarLinhasArq(); return; }
  if (e.target.id === "colunasArqPadrao") { colunasArq = PADRAO_ARQ.slice(); largurasArq = {}; guardarColunasArq(); desenharPopColunasArq(); desenharCabArq(); pintarArquivos(); return; }
  if (e.target.closest(".pop-arq")) { return; }
  var s = e.target.closest(".seta-g[data-m]");
  if (s) { abertasArq[s.dataset.m] = !abertasArq[s.dataset.m]; montarLinhasArq(); return; }
  // a seleção de linhas na aba Arquivos (clique, Shift, Cmd/Ctrl): só ACENDE (o pontual da 5.5 age sobre ela)
  var vl = e.target.closest(".vl.forma, .vl.midia");
  if (vl) {
    var i = +vl.dataset.i, k = linhasArq[i].f ? linhasArq[i].k : "m:" + linhasArq[i].m.id;
    if ((e.metaKey || e.ctrlKey) && !e.shiftKey) { if (selArq[k]) { delete selArq[k]; } else { selArq[k] = true; } ancoraArq = i; }
    else if (e.shiftKey && ancoraArq !== null) {
      if (!shiftSoma(e)) { selArq = {}; }
      for (var j = Math.min(ancoraArq, i); j <= Math.max(ancoraArq, i); j++) { selArq[linhasArq[j].f ? linhasArq[j].k : "m:" + linhasArq[j].m.id] = true; }
    } else { selArq = {}; selArq[k] = true; ancoraArq = i; }
    pintarArquivos(); return;
  }
  // ⭐ o clique num VAZIO da lista desmarca tudo (autor, 2026-11-29: "não achei uma forma de deselecionar"); sobra sempre
  //   um pedaço vazio embaixo das linhas (`montarLinhasArq`). Esc faz o mesmo.
  if (e.target.closest("#virtArq") && !e.target.closest(".virt-cab")) { desmarcarArq(); return; }
  var ir = e.target.closest("[data-ir]");
  if (ir) { irPara(ir.dataset.ir, ir.dataset.mora, ir.dataset.oculta === "1"); }
});

/* ── "Relinkar mídia" (etapa 5.4): o programa decide sozinho; o editor só responde o que é dele ──────────────────────
   (1) a forma em dúvida (nenhuma máquina daqui a usou e há mais de uma) → a pergunta em palavra de editor; (2) o que não
   voltou pelo mesmo caminho em outro volume → "procurar numa pasta…"; (3) o empate → os candidatos com o porquê, sem
   nenhum marcado (nunca por palpite). Cada passo chama o serviço de novo: o que já voltou fica online e é pulado. */
function relinkar(extra, escopo) {
  if (!binAtual) { return; }
  var corpo = { caminho: binAtual.caminho, ids: escopo ? escopo.ids : idsSelecionados() };
  if (escopo) { corpo.formas = escopo.formas; }
  Object.keys(extra || {}).forEach(function (k) { corpo[k] = extra[k]; });
  return comIndicador(postar("/carta/relink", corpo)).then(function (d) {
    if (d.cancelado) { return; }
    if (!d.ok) { faixa("erro", "Relinkar", esc(d.motivo || "não deu certo")); return; }
    lerArquivos(true);
    faixa(d.faltam.length || d.empates.length ? "warn" : "", "Relinkar", contaDoRelink(d));
    seguirRelink(d, corpo.destino, escopo);
  }, function () { faixa("erro", "Relinkar", "Não consegui falar com o serviço do Ciclo Assist."); });
}

function contaDoRelink(d) {
  var partes = [];
  var porVolume = d.religadas.filter(function (x) { return x.por.indexOf("mesmo caminho") === 0; }).length;
  if (d.religadas.length) {
    partes.push("<b>" + d.religadas.length + "</b> religada" + (d.religadas.length === 1 ? "" : "s") +
      (porVolume ? " (" + porVolume + " pelo mesmo caminho em outro volume)" : ""));
  }
  if (d.ja_online) { partes.push(d.ja_online + " já estava" + (d.ja_online === 1 ? "" : "m") + " online aqui"); }
  if (d.empates.length) { partes.push("<b>" + d.empates.length + "</b> com mais de um candidato: é sua a escolha"); }
  if (d.faltam.length) { partes.push("<b>" + d.faltam.length + "</b> ainda offline: " + nomes(d.faltam.map(function (x) { return x.nome; }))); }
  if (d.pergunta) { partes.push(d.pergunta.midias + " esperando você dizer qual forma"); }
  if (!d.completo) { partes.push("⚠️ a busca na pasta parou no prazo"); }
  return partes.join(" · ") || "Nada a relinkar: nenhuma mídia offline na seleção.";
}

function seguirRelink(d, destino, escopo) {
  if (d.pergunta) {
    dialogo("Relinkar mídia", d.pergunta.midias + (d.pergunta.midias === 1 ? " mídia tem" : " mídias têm") +
      " mais de uma forma, e esta máquina ainda não usou nenhuma delas. Qual relinkar?", "Relinkar",
      d.pergunta.opcoes.map(function (o) {
        return '<label class="opcao"><input type="radio" name="formaRelink" value="' + esc(o.forma) + '"> ' + esc(o.texto) + "</label>";
      }).join(""),
      function () {
        // ⛔ nenhuma marcada de saída (pilotado, 28/11: "os originais" vinha marcado — um palpite pelo editor)
        var r = document.querySelector('input[name="formaRelink"]:checked');
        if (!r) { return Promise.reject("escolha uma das formas"); }
        setTimeout(function () { relinkar({ destino: r.value }, escopo); }, 0);
      });
    return;
  }
  if (d.empates.length) { dialogoDosEmpates(d.empates); return; }
  var semPasta = d.faltam.filter(function (x) { return x.forma && !d.pasta; });
  if (semPasta.length) {
    var uma = semPasta.length === 1;
    dialogo("Relinkar mídia", (uma ? "1 mídia não voltou" : semPasta.length + " mídias não voltaram") +
      " pelo mesmo caminho em outro volume. Indique a pasta onde " + (uma ? "ela está" : "elas estão") + ": o programa só abre os arquivos que podem ser " +
      (uma ? "ela" : "elas") + " e casa pela identidade (nome, TC, duração, imagem).",
      "Procurar numa pasta…", "", function () {
        var extra = { procurar: true };
        if (destino) { extra.destino = destino; }
        setTimeout(function () { relinkar(extra, escopo); }, 0);
      });
  }
}

/* "Adicionar referência" (5.5): qual forma (nenhuma marcada) → a pasta (o seletor do sistema) → o que casou entra como
   forma desta máquina; nada sai. Sem linhas selecionadas na aba Arquivos, vale para todas as mídias da seleção. */
function adicionarReferencia(escopo) {
  if (!binAtual) { return; }
  var ids = escopo ? escopo.ids : idsSelecionados();
  var quantas = escopo ? ids.length + (ids.length === 1 ? " mídia selecionada" : " mídias selecionadas") : "as mídias da seleção";
  // os nomes das opções (autor, 2026-11-28): "mídia original", "mídia convertida", "mídia OP-Atom"
  var opcoes = [["original", "mídia original"], ["trabalho", "mídia convertida"], ["avid", "mídia OP-Atom"]];
  var uma = escopo && ids.length === 1;
  dialogo("Adicionar referência", "Para " + quantas + ": o que você vai indicar? Depois de Escolher a pasta, o programa só abre os arquivos que podem ser " +
    (uma ? "ela" : "elas") + " e casa pela identidade; nenhuma referência que já existe sai.",
    "Escolher a pasta…", opcoes.map(function (o) {
      return '<label class="opcao"><input type="radio" name="formaAdicionar" value="' + o[0] + '"> ' + esc(o[1]) + "</label>";
    }).join(""),
    function () {
      var r = document.querySelector('input[name="formaAdicionar"]:checked');
      if (!r) { return Promise.reject("escolha o que você vai indicar"); }
      var forma = r.value;
      setTimeout(function () {
        comIndicador(postar("/carta/referencia/adicionar", { caminho: binAtual.caminho, ids: ids, forma: forma })).then(function (d) {
          if (d.cancelado) { return; }
          if (!d.ok) { faixa("erro", "Adicionar referência", esc(d.motivo || "não deu certo")); return; }
          lerArquivos(true);
          var partes = [];
          if (d.adicionadas.length) { partes.push("<b>" + d.adicionadas.length + "</b> adicionada" + (d.adicionadas.length === 1 ? "" : "s")); }
          if (d.ja_tinham) { partes.push(d.ja_tinham + " já tinha" + (d.ja_tinham === 1 ? "" : "m") + " essa forma aqui"); }
          if (d.empates.length) { partes.push("<b>" + d.empates.length + "</b> com mais de um candidato: é sua a escolha"); }
          if (d.faltam.length) { partes.push("<b>" + d.faltam.length + "</b> sem arquivo na pasta: " + nomes(d.faltam.map(function (x) { return x.nome; }))); }
          if (!d.completo) { partes.push("⚠️ a busca na pasta parou no prazo"); }
          faixa(d.faltam.length || d.empates.length ? "warn" : "", "Adicionar referência", partes.join(" · ") || "nada a adicionar");
          if (d.empates.length) { dialogoDosEmpates(d.empates); }
        }, function () { faixa("erro", "Adicionar referência", "Não consegui falar com o serviço do Ciclo Assist."); });
      }, 0);
    });
}

/* ── "Indicar arquivo…" (5.6): o editor aponta o arquivo certo de UMA mídia. A forma (pré-marcada só quando a mídia tem uma
   forma só, ou quando ele selecionou a linha de uma forma: aí não é palpite) → o seletor de arquivo → as provas:
   RECUSA (o impossível, com o porquê), CONFIRMA (os números lado a lado e "É esta mesmo") ou ACEITA. A antiga fica. */
var FORMAS_EDITOR = [["original", "mídia original"], ["trabalho", "mídia convertida"], ["avid", "mídia OP-Atom"]];
function indicarArquivo(escopo) {
  if (!escopo || escopo.ids.length !== 1 || !binAtual || !arq.dados) { return; }
  var id = escopo.ids[0], m = arq.dados.midias.filter(function (x) { return x.id === id; })[0]; if (!m) { return; }
  var kinds = {}; m.formas.forEach(function (f) { kinds[f.forma] = true; });
  var apontada = (escopo.formas[id] || [])[0] || (Object.keys(kinds).length === 1 ? Object.keys(kinds)[0] : "");
  dialogo("Indicar arquivo", "Para " + m.nome + ": que forma é o arquivo que você vai indicar? A referência que a mídia já tem não sai; a indicada entra ao lado.",
    "Escolher o arquivo…", FORMAS_EDITOR.map(function (o) {
      return '<label class="opcao"><input type="radio" name="formaIndicar" value="' + o[0] + '"' + (o[0] === apontada ? " checked" : "") + "> " + esc(o[1]) + "</label>";
    }).join(""),
    function () {
      var r = document.querySelector('input[name="formaIndicar"]:checked');
      if (!r) { return Promise.reject("escolha a forma do arquivo"); }
      var forma = r.value;
      setTimeout(function () { pedirIndicar(m, forma, null, false); }, 0);
    });
}
function tabelaDasProvas(ps) {
  return '<table class="provas"><thead><tr><th></th><th>na mídia</th><th>no arquivo</th><th></th></tr></thead><tbody>' + ps.map(function (p) {
    var s = p.bate === true ? '<span class="ok">bate</span>' : p.bate === false ? '<span class="nao">não bate</span>' : '<span class="nm-">não medido</span>';
    return "<tr><td>" + esc(p.criterio) + "</td><td>" + esc(p.midia) + "</td><td>" + esc(p.arquivo) + "</td><td>" + s + "</td></tr>";
  }).join("") + "</tbody></table>";
}
function pedirIndicar(m, forma, arquivos, confirmar) {
  var corpo = { caminho: binAtual.caminho, midia: m.id, forma: forma, confirmar: confirmar };
  if (arquivos) { corpo.arquivos = arquivos; }
  return comIndicador(postar("/carta/referencia/indicar", corpo)).then(function (d) {
    if (d.cancelado) { return; }
    if (!d.ok) { faixa("erro", "Indicar arquivo", esc(d.motivo || "não deu certo")); return; }
    var nome = esc(d.arquivos[0].split(/[\\/]/).pop());
    if (d.nivel === "recusa") {
      faixa("erro", "Indicar arquivo", nome + " não serve para " + esc(m.nome) + ": " + esc(d.porque));
      dialogo("Indicar arquivo: recusado", nome + " não serve para " + m.nome + ": " + d.porque + ".", "Entendi", tabelaDasProvas(d.provas), function () {});
      $("dCancelar").hidden = true;
      return;
    }
    if (d.nivel === "confirma" && !d.gravada) {
      dialogo("Indicar arquivo: confira", nome + " difere de " + m.nome + ": " + d.porque, "É esta mesmo", tabelaDasProvas(d.provas), function () {
        setTimeout(function () { pedirIndicar(m, forma, d.arquivos, true); }, 0);
      });
      return;
    }
    lerArquivos(true);
    faixa(d.gravada ? "" : "warn", "Indicar arquivo", d.gravada ? nome + " indicado para " + esc(m.nome) + " (" + esc(d.por) + "); a referência antiga continua" : esc(d.porque));
  }, function () { faixa("erro", "Indicar arquivo", "Não consegui falar com o serviço do Ciclo Assist."); });
}

function dialogoDosEmpates(empates) {
  var html = empates.map(function (e, i) {
    return '<fieldset class="empate"><legend>' + esc(e.nome) + "</legend>" + e.candidatos.map(function (c, j) {
      var nome = c.arquivos[0].split(/[\\/]/).slice(-2).join("/");
      return '<label class="opcao" title="' + esc(c.arquivos.join("\n")) + '"><input type="radio" name="emp' + i + '" value="' + j + '"> <span><code>' + esc(nome) + "</code>" +
        (c.porque ? '<br><small>' + esc(c.porque) + "</small>" : "") + "</span></label>";
    }).join("") + '<label class="opcao"><input type="radio" name="emp' + i + '" value="" checked> deixar offline</label></fieldset>';
  }).join("");
  dialogo("Relinkar mídia: é sua a escolha", "Mais de um arquivo pode ser cada uma destas mídias, e nada os separou. O programa não escolhe por palpite: as que você deixar offline continuam como estão.",
    "Usar os escolhidos", '<div class="empates">' + html + "</div>", function () {
      var pedidos = [];
      empates.forEach(function (e, i) {
        var r = document.querySelector('input[name="emp' + i + '"]:checked');
        if (r && r.value !== "") {
          pedidos.push(postar("/carta/relink/escolher", { caminho: binAtual.caminho, midia: e.id, forma: e.forma, arquivos: e.candidatos[+r.value].arquivos }));
        }
      });
      return Promise.all(pedidos).then(function (rs) {
        var ruins = rs.filter(function (r) { return !r.ok; });
        lerArquivos(true);
        if (ruins.length) { return Promise.reject(ruins[0].motivo); }
        if (pedidos.length) { faixa("", "Relinkar", "<b>" + pedidos.length + "</b> religada" + (pedidos.length === 1 ? "" : "s") + " pela sua escolha"); }
      });
    });
}

/* Ir ao item referenciado: se ele já está À VISTA (na mesma bin, ou num grupo aberto), é ali; senão, a bin onde ele mora.
   Removido da vista e sem o interruptor: dito, nunca um clique que não faz nada. */
var idaAtual = 0;
function irPara(id, mora, oculta) {
  var ida = ++idaAtual;
  var la = linhasNaTela.filter(function (x) { return x.id === id; })[0];
  if (la) { selecionadas = {}; selecionar(la); marcarSelecao(); rolarAte(la.chave); return; }
  if (oculta) { faixa("", "Carta", "Esse item foi removido da vista: ligue Mostrar clipes referenciados e abra o grupo que o usa para vê-lo aqui."); return; }
  var bin = absDe(mora);
  navegar(bin).then(function () { return acharNaLista(id, bin, ida); });
}
/* ⛔ (2026-12-24) a linha pode estar além da página carregada (e, com a Carta já aberta, `navegar` nem relê a lista): o clique
   no achado da busca não fazia nada. Lê o resto até ela aparecer; uma ida nova, ou outra Carta, encerra esta. */
function acharNaLista(id, bin, ida) {
  if (ida !== idaAtual || !binAtual || binAtual.caminho !== bin) { return; }
  var alvo = linhasNaTela.filter(function (x) { return x.id === id; })[0];
  if (alvo) { selecionadas = {}; selecionar(alvo); marcarSelecao(); rolarAte(alvo.chave); return; }
  if (topo.length >= totalTopo) { faixa("", "Carta", "Esse item não está mais nesta Carta: procure de novo."); return; }
  if (lerMaisTopo.lendo) { setTimeout(function () { acharNaLista(id, bin, ida); }, 150); return; }
  var tinha = topo.length;
  return lerMaisTopo(1000).then(function () {
    if (topo.length > tinha) { return acharNaLista(id, bin, ida); }
    if (ida === idaAtual) { faixa("erro", "Carta", "Não consegui ler o resto da lista para chegar a esse item."); }
  });
}
function rolarAte(chave) {
  var i = linhasNaTela.findIndex(function (x) { return x.chave === chave; });
  var tr = document.querySelector('tr.linha[data-i="' + i + '"]');
  if (tr) { tr.scrollIntoView({ block: "nearest" }); }
}

$("linhas").addEventListener("click", function (e) {
  var seta = e.target.closest(".seta-g");
  if (seta) {
    var ch = seta.dataset.grupo, lg = linhasNaTela.filter(function (x) { return x.chave === ch; })[0];
    abertos[ch] = !(lg && lg.aberto);
    desenharLista(); return;
  }
  var mais = e.target.closest("tr.mais[data-mais]");
  if (mais) { pedirMais(mais); return; }
  var tr = e.target.closest("tr.linha"); if (!tr) { return; }
  var i = +tr.dataset.i, l = linhasNaTela[i];
  var ancora = ancoraTab && linhasNaTela.map(function (x) { return x.chave; }).indexOf(ancoraTab);
  if ((e.metaKey || e.ctrlKey) && !e.shiftKey) {
    if (selecionadas[l.chave]) { delete selecionadas[l.chave]; } else { selecionar(l); }
    ancoraTab = l.chave;
  } else if (e.shiftKey && ancora !== null && ancora >= 0) {
    if (!shiftSoma(e)) { selecionadas = {}; }
    for (var k = Math.min(ancora, i); k <= Math.max(ancora, i); k++) { selecionar(linhasNaTela[k]); }
  } else { selecionadas = {}; selecionar(l); ancoraTab = l.chave; }
  marcarSelecao();
});

/* ⭐ Shift e Cmd/Ctrl como no SISTEMA (autor, 2026-11-29): Cmd/Ctrl+clique liga e desliga uma linha (e vira a âncora);
   Shift+clique marca da âncora até a linha. No MAC (Finder) o Shift SOMA a faixa ao que já estava marcado; no WINDOWS
   (Explorer) a faixa SUBSTITUI, e Ctrl+Shift soma. A âncora da tabela é a CHAVE da linha (sobrevive a um redesenho). */
var NO_MAC = /Mac/i.test(navigator.platform || navigator.userAgent);
var ancoraTab = null;
function shiftSoma(e) { return NO_MAC || e.ctrlKey || e.metaKey; }

/* ⭐ DESMARCAR na tabela (autor, 2026-11-29): o clique num vazio da área da tabela (fora das linhas e dos títulos), como no
   Finder e na bin do Avid; sobra sempre um pedaço vazio embaixo da lista (`.tabela-caixa` com folga). Esc faz o mesmo. */
function desmarcarTabela() {
  if (!Object.keys(selecionadas).length) { return false; }
  selecionadas = {}; ancoraTab = null; marcarSelecao();
  return true;
}
$("caixa").addEventListener("click", function (e) {
  if (e.target.closest("tr, thead, .solte") || e.metaKey || e.ctrlKey || e.shiftKey) { return; }
  desmarcarTabela();
});

$("titulos").addEventListener("dblclick", function (e) {
  if (e.target.closest(".alca")) { return; }
  var th = e.target.closest("th"); if (!th || !th.dataset.col || th.dataset.col === "mini") { return; }
  ordem = ordem && ordem.col === th.dataset.col ? { col: ordem.col, dir: -ordem.dir } : { col: th.dataset.col, dir: 1 };
  desenharLista();
});

$("titulos").addEventListener("mousedown", function (e) {
  var alca = e.target.closest(".alca"); if (!alca) { return; }
  e.preventDefault();
  var th = alca.parentElement, idx = Array.prototype.indexOf.call(th.parentElement.children, th);
  var tabela = th.closest("table"), cols = tabela.querySelectorAll("col"), ths = tabela.querySelectorAll("th");
  var x0 = e.clientX, w0 = th.getBoundingClientRect().width;
  // a primeira puxada congela as larguras em px: daí cada coluna muda sozinha e a tabela cresce (rola de lado)
  cols.forEach(function (c, i) { c.style.width = ths[i].getBoundingClientRect().width + "px"; });
  tabela.style.width = "max-content";
  alca.classList.add("puxando");
  function mover(ev) { cols[idx].style.width = Math.max(36, w0 + ev.clientX - x0) + "px"; }
  function soltar() {
    alca.classList.remove("puxando"); removeEventListener("mousemove", mover); removeEventListener("mouseup", soltar);
    // ⭐ as larguras também ficam salvas na pasta da bin (com as colunas)
    cols.forEach(function (c) { largurasBin[c.dataset.col] = Math.round(parseFloat(c.style.width)); });
    gravarColunas();
  }
  addEventListener("mousemove", mover); addEventListener("mouseup", soltar);
});

// as caixas de marcar dos menus da aba Arquivos: o filtro e as colunas mudam a lista na hora, com o menu aberto
$("detalhe").addEventListener("change", function (e) {
  var x = e.target;
  if (x.dataset.grupo) {
    if (x.checked) { filtroArq[x.dataset.grupo][x.dataset.valor] = true; } else { delete filtroArq[x.dataset.grupo][x.dataset.valor]; }
    selArq = {}; ancoraArq = null; montarLinhasArq(); return;
  }
  if (x.dataset.col && x.closest("#popColunasArq")) {
    var ordemCols = COLS_ARQ.map(function (c) { return c.id; });
    colunasArq = colunasArq.filter(function (c) { return c !== x.dataset.col; });
    if (x.checked) { colunasArq.push(x.dataset.col); }
    colunasArq.sort(function (a, b) { return ordemCols.indexOf(a) - ordemCols.indexOf(b); });
    if (ordemArq && colunasArq.indexOf(ordemArq.col) < 0 && ordemArq.col !== "nome") { ordemArq = null; }
    guardarColunasArq(); desenharCabArq(); montarLinhasArq();
  }
});

// a LARGURA de cada coluna da aba Arquivos: a alça no título (duplo clique nela volta ao padrão); fica nesta máquina
$("detalhe").addEventListener("mousedown", function (e) {
  var alca = e.target.closest(".alca-arq"); if (!alca) { return; }
  e.preventDefault(); e.stopPropagation();
  var th = alca.parentElement, col = th.dataset.col, x0 = e.clientX, w0 = th.getBoundingClientRect().width;
  alca.classList.add("puxando");
  function mover(ev) { largurasArq[col] = Math.round(Math.max(48, Math.min(1200, w0 + ev.clientX - x0))); gradeArq(); }
  function soltar() { alca.classList.remove("puxando"); removeEventListener("mousemove", mover); removeEventListener("mouseup", soltar); guardarColunasArq(); }
  addEventListener("mousemove", mover); addEventListener("mouseup", soltar);
});

// duplo clique no TÍTULO de uma coluna da aba Arquivos: ordena por ela (de novo: inverte) — como na área central
$("detalhe").addEventListener("dblclick", function (e) {
  var alca = e.target.closest(".alca-arq");
  if (alca) { delete largurasArq[alca.parentElement.dataset.col]; guardarColunasArq(); gradeArq(); return; }
  var th = e.target.closest(".th-arq[data-col]"); if (!th) { return; }
  var c = th.dataset.col;
  ordemArq = ordemArq && ordemArq.col === c ? { col: c, dir: -ordemArq.dir } : { col: c, dir: 1 };
  ancoraArq = null;                                        // a seleção fica (é por mídia, não por posição)
  desenharCabArq(); montarLinhasArq();
});

// duplo clique num arquivo da aba Arquivos: a pasta no Finder/Explorer com ele marcado (o serviço confere o caminho)
$("detalhe").addEventListener("dblclick", function (e) {
  var tr = e.target.closest(".vl[data-arquivos]"); if (!tr || e.target.closest(".seta-g")) { return; }
  var li = linhasArq[+tr.dataset.i], f = li && (li.f || (li.m.formas.length === 1 ? li.m.formas[0] : null));
  if (!f || f.estado !== "online") { faixa("", "Arquivos", "Esse arquivo não está acessível nesta máquina."); return; }
  postar("/carta/revelar", comProjeto({ arquivos: JSON.parse(tr.dataset.arquivos) })).then(function (d) {
    if (!d.ok) { faixa("erro", "Não abri", esc(d.motivo)); }
  });
});

/* ── Ctrl/Cmd+A: todas as linhas à vista (autor, 13/11) ──
   ⛔ Num campo de texto o atalho é do campo (selecionar o texto), e com diálogo aberto não mexe em nada atrás dele. */

function selecionarTudo() {
  if (!$("dialogoFundo").hidden || !projeto || !binAtual) { return false; }
  selecionadas = {};
  linhasNaTela.forEach(selecionar);
  marcarSelecao();
  return true;
}
function emCampo(alvo) { return !!(alvo && alvo.closest && alvo.closest("input, textarea, select, [contenteditable]")); }

// Windows (WebView2) e navegador: a tecla chega à página.
document.addEventListener("keydown", function (e) {
  if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || String(e.key).toLowerCase() !== "a" || emCampo(e.target)) { return; }
  e.preventDefault();
  selecionarTudo();
});
// ⛔⛔ Mac (MEDIDO 2026-11-13, macOS 15.6, Tauri 2.12.5): o Cmd+A NÃO chega como tecla — o menu Edit › Select All do app o
//    pega e manda um "selecionar tudo" à webview, que só aparece como `selectstart`. Sem botão do mouse apertado, um
//    `selectstart` é esse gesto (o arrasto do mouse que seleciona texto vem com o botão apertado).
var botaoApertado = false;
document.addEventListener("mousedown", function () { botaoApertado = true; }, true);
document.addEventListener("mouseup", function () { botaoApertado = false; }, true);
document.addEventListener("selectstart", function (e) {
  if (botaoApertado || emCampo(e.target)) { return; }
  e.preventDefault();
  selecionarTudo();
}, true);

/* ── "Importar para X" (autor, 2026-11-14) ─────────────────────────────────
   X = o NLE aberto e conectado (`/conexao`), nunca "Importar" sozinho. Leva a seleção ao projeto aberto nele, para a
   bin selecionada (ou a aberta por último), DIRETO: sem resumo nem confirmação, e só o ERRO aparece (o que ficou de fora
   vai para o diário do projeto). Hoje: UMA timeline, para o Premiere (`/carta/premiere/importar`), o Baselight (pergunta
   como) e o Media Composer (pergunta EM QUAL BIN: `/carta/avid/importar`, a garantia do arrasto — a C4). */

var NOME_DO_NLE = { premiere: "o Premiere", avid: "o Media Composer", resolve: "o Resolve", baselight: "o Baselight" };
var nleConectado = "";       // "premiere" · "avid" · "resolve" · "baselight" · ""
var importando = false;
var nleImportando = "";      // o NLE da importação em curso (o botão não some enquanto ela anda)

function lerConexao() {
  if (document.hidden) { return Promise.resolve(); }
  return fetch("/conexao", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (c) {
    var n = c.premiere ? "premiere" : c.avid ? "avid" : c.resolve ? "resolve" : c.baselight ? "baselight" : "";
    if (n !== nleConectado) { nleConectado = n; desenharImportar(); }
  }, function () {});
}

/* null = pode; senão a frase que diz por que não */
function porQueNaoImporta() {
  if (!nleConectado) { return "Nenhum NLE aberto e conectado."; }
  if (nleConectado === "resolve") {
    return "Importar para " + NOME_DO_NLE[nleConectado] + " ainda não existe: hoje para o Premiere, o Media Composer e o Baselight.";
  }
  var sel = linhasSelecionadas();
  if (!sel.length) { return "Selecione uma timeline."; }
  if (sel.length > 1 || !sel[0].timeline) { return "Por enquanto vai UMA timeline por vez (mídia, subclipe e multicam ainda não)."; }
  // no MC a mídia que não está nesta máquina entra OFFLINE, à vista na bin (e dito): não impede
  if (sel[0].status === "err" && nleConectado !== "avid") { return "Esta timeline usa mídia que não está nesta máquina."; }
  return null;
}

function desenharImportar() {
  var b = $("botaoImportar");
  // com uma importação em curso o botão FICA: o MC ocupado responde "não conectado" à `/conexao` e o andamento sumia
  if (importando && nleImportando) { b.hidden = false; b.disabled = true; b.classList.add("trabalhando"); return; }
  b.hidden = !nleConectado;
  if (!nleConectado) { return; }
  var alvo = NOME_DO_NLE[nleConectado];
  b.textContent = importando ? "Importando para " + alvo + "…" : "Importar para " + alvo;
  var nao = importando ? "" : porQueNaoImporta();
  b.disabled = importando || !!nao;
  b.title = nao || (importando ? "" : "Leva a timeline selecionada ao projeto aberto, na bin selecionada (ou na aberta por último)");
  b.classList.toggle("trabalhando", importando);
}

function importar() {
  if (importando || porQueNaoImporta()) { return; }
  var l = linhasSelecionadas()[0];
  if (nleConectado === "baselight") { perguntarBaselight(l); return; }
  if (nleConectado === "avid") { perguntarAvid(l); return; }
  importando = true; desenharImportar();
  comTarefa("premiere", "Premiere", "Importando " + l.nome, function (id) {
    return postar("/carta/premiere/importar", comProjeto({ id: l.id, tarefa: id }));
  }).then(function (r) {
    importando = false; desenharImportar();
    var s = r.tarefa ? " (" + Math.round(r.tarefa.segundos) + " s)" : "";
    if (r.cancelado) { faixa("erro", "Premiere", "Cancelado: " + esc(l.nome) + " não foi importada" + (r.tarefa && r.tarefa.etapa ? " (parou em: " + esc(r.tarefa.etapa) + ")" : "") + "."); }
    else if (!r.ok) { faixa("erro", "Premiere", "Não importei " + esc(l.nome) + ": " + esc(r.motivo)); }
    else { faixa("premiere", "Premiere", "Importada " + esc(l.nome) + s + ". O que ficou de fora está no registro da Carta."); }
  }, function () {
    importando = false; desenharImportar();
    faixa("erro", "Premiere", "Não consegui falar com o serviço do Ciclo Assist.");
  });
}
$("botaoImportar").addEventListener("click", importar);

/* ── o Media Composer (a C4, plano 2026-11-27-carta-bilateral) ──────────────
   O botão é a GARANTIA do arrasto (autor): pergunta em qual bin — uma do projeto aberto (a sugerida é a que o editor
   mexeu por último) ou uma nova — e escreve lá a timeline, os masters online ocultos e os offline à vista. */
function perguntarAvid(l) {
  postar("/carta/avid/bins", {}).then(function (j) {
    if (!j.ok) { faixa("erro", "Media Composer", "Não consegui ler as bins do projeto: " + esc(j.motivo)); return; }
    var opcoes = (j.bins || []).map(function (b) {
      return '<option value="' + esc(b) + '"' + (b === j.sugerida ? " selected" : "") + ">" + esc(b.replace(/\.avb$/, "")) + "</option>";
    }).join("");
    var temBins = (j.bins || []).length > 0;
    dialogo("Levar " + l.nome + " ao Media Composer",
      "A timeline entra na bin com os masters online ocultos e os que não estão nesta máquina à vista (offline).",
      "Importar",
      '<label class="opcao"><input type="radio" name="ondeAvid" value="bin"' + (temBins ? " checked" : " disabled") + "> Numa bin do projeto</label>" +
      '<label>Bin<select id="campoBinAvid"' + (temBins ? "" : " disabled") + ">" + opcoes + "</select></label>" +
      '<label class="opcao"><input type="radio" name="ondeAvid" value="nova"' + (temBins ? "" : " checked") + "> Numa bin nova</label>" +
      '<label>Nome da bin nova<input id="campoNovaAvid" autocomplete="off" value="' + esc(l.nome) + '"></label>',
      function () {
        var onde = (document.querySelector('input[name="ondeAvid"]:checked') || {}).value;
        var corpo = { id: l.id };
        if (onde === "nova") {
          corpo.nova = $("campoNovaAvid").value.trim();
          if (!corpo.nova) { return Promise.reject("dê um nome à bin nova"); }
        } else {
          corpo.bin = $("campoBinAvid").value;
          if (!corpo.bin) { return Promise.reject("escolha a bin"); }
        }
        fecharDialogo();
        importando = true; nleImportando = "avid"; desenharImportar();
        $("botaoImportar").textContent = "Importando para o Media Composer…";
        // ⛔ em SEGUNDO PLANO: a página pergunta o andamento (esperando a resposta, a janela desistia aos ~60 s com a
        //   timeline já na bin — PRODA_CORTE, 172 s, 2026-11-27)
        return postar("/carta/avid/importar", comProjeto(corpo)).then(function (r0) {
          if (!r0.ok) { return { ok: false, motivo: r0.motivo }; }
          return new Promise(function (pronto) {
            (function perguntar() {
              postar("/carta/avid/andamento", { trabalho: r0.trabalho }).then(function (st) {
                if (st.fase === "feito") { pronto(Object.assign({ ok: true }, st.resultado)); return; }
                if (st.fase === "erro") { pronto({ ok: false, motivo: st.motivo }); return; }
                $("botaoImportar").textContent = "Importando… " + (st.etapa || "") + " (" + (st.segundos || 0) + " s)";
                setTimeout(perguntar, 2000);
              }, function () { setTimeout(perguntar, 3000); });
            })();
          });
        }).then(function (r) {
          importando = false; nleImportando = ""; desenharImportar();
          if (!r.ok) { faixa("erro", "Media Composer", "Não importei " + esc(l.nome) + ": " + esc(r.motivo)); return; }
          var PLURAL = { "efeito": "efeitos", "transição que vira dissolve": "transições que viram dissolve",
                         "título ou efeito sem mídia": "títulos ou efeitos sem mídia" };
          var fora = Object.keys(r.fora || {}).map(function (k) {
            return r.fora[k] + " " + esc(r.fora[k] > 1 && PLURAL[k] ? PLURAL[k] : k); }).join(" · ");
          faixa(r.offline_a_vista || fora ? "aviso" : "", "Media Composer",
                "“" + esc(r.nome) + "” na bin " + esc(String(r.bin || "").replace(/\.avb$/, "")) + ": " + (r.planos || 0) + " planos" +
                (r.offline_a_vista ? " · " + r.offline_a_vista + " mídias offline à vista" : "") +
                (fora ? ' <span class="detalhes">— fora: ' + fora + "</span>" : ""));
        }, function () {
          importando = false; nleImportando = ""; desenharImportar();
          faixa("erro", "Media Composer", "Não consegui falar com o serviço do Ciclo Assist.");
        });
      });
    // escolher na lista ou digitar o nome marca a opção certa
    $("campoBinAvid").addEventListener("change", function () { document.querySelector('input[name="ondeAvid"][value="bin"]').checked = true; });
    $("campoNovaAvid").addEventListener("input", function () { document.querySelector('input[name="ondeAvid"][value="nova"]').checked = true; });
  }, function () { faixa("erro", "Media Composer", "Não consegui falar com o serviço do Ciclo Assist."); });
}

/* ── o Baselight (proposta 2026-11-22-baselight-no-app, etapa 3) ──────────
   O Baselight só RECEBE, então o Importar pergunta (autor): "Importar timeline" (as mídias da Carta, sem casar: a Carta
   não é conform) ou "Conformar com De Lá Pra Cá" (casa com os originais e confere — o app abre a aba Conformar com a
   timeline carregada; lá o colorista aponta as pastas dos originais e o vid ref). O job é o da PRODUÇÃO: o nome do
   projeto da Carta, ou outro da lista; cada importação é uma scene nova ("… · import 02"), nunca por cima. */
function perguntarBaselight(l) {
  postar("/carta/baselight/jobs", comProjeto({})).then(function (j) {
    var lista = (j.jobs || []).map(function (x) { return '<option value="' + esc(x) + '"></option>'; }).join("");
    // a etapa 4 (autor): com uma scene ABERTA no Baselight num job que não é o da produção, pergunta em qual importar,
    // com "não perguntar novamente" (lembrado nesta máquina)
    var aberto = j.aberto && j.aberto.job && j.aberto.job !== j.sugerido ? j.aberto : null;
    var lembrado = localStorage.getItem("carta.baselight.semPerguntarJob");
    var perguntaJob = aberto && !lembrado
      ? '<p class="nota-job">O Baselight está com o job “' + esc(aberto.job) + '” aberto (scene “' + esc(aberto.scene) + '”).</p>' +
        '<label class="opcao"><input type="radio" name="qualJobBl" value="aberto"> No job aberto (' + esc(aberto.job) + ")</label>" +
        '<label class="opcao"><input type="radio" name="qualJobBl" value="meu" checked> No job da produção, abaixo</label>' +
        '<label class="opcao"><input type="checkbox" id="campoSemPerguntaBl"> Não perguntar novamente</label>'
      : "";
    var sugerido = aberto && lembrado === "aberto" ? aberto.job : (j.sugerido || "");
    dialogo("Levar " + l.nome + " ao Baselight",
      (j.disponivel === false ? j.motivo + ". " : "") + "Importar leva a timeline como está, com as mídias da Carta. " +
      "Conformar abre o De Lá Pra Cá: ele casa cada plano com o original de câmera e confere.",
      "Continuar",
      '<label class="opcao"><input type="radio" name="comoBl" value="importar" checked> Importar timeline</label>' +
      '<label class="opcao"><input type="radio" name="comoBl" value="conformar"> Conformar com De Lá Pra Cá</label>' +
      perguntaJob +
      '<label>Job da produção<input id="campoJobBl" list="listaJobsBl" autocomplete="off" value="' +
      esc(sugerido) + '"><datalist id="listaJobsBl">' + lista + "</datalist></label>" +
      '<label class="opcao"><input type="checkbox" id="campoMarkersBl" checked> Marcar os planos com problema</label>',
      function () {
        var como = (document.querySelector('input[name="comoBl"]:checked') || {}).value;
        var job = $("campoJobBl").value.trim();
        var qual = (document.querySelector('input[name="qualJobBl"]:checked') || {}).value;
        if (qual === "aberto") { job = aberto.job; }
        if (qual && $("campoSemPerguntaBl").checked) {
          try { localStorage.setItem("carta.baselight.semPerguntarJob", qual); } catch (e) { /* segue */ }
        }
        if (como === "conformar") {
          return postar("/carta/baselight/conformar", comProjeto({ id: l.id, job: job })).then(function (r) {
            if (!r.ok) { return Promise.reject(r.motivo); }
            faixa("", "Baselight", esc(r.nome) + " foi para o De Lá Pra Cá (aba Conformar): aponte as pastas dos originais e leia a timeline.");
          });
        }
        fecharDialogo();
        importando = true; desenharImportar();
        return postar("/carta/baselight/importar", comProjeto({ id: l.id, job: job,
                                                               markers: $("campoMarkersBl").checked })).then(function (r) {
          importando = false; desenharImportar();
          if (!r.ok) { faixa("erro", "Baselight", "Não importei " + esc(l.nome) + ": " + esc(r.motivo)); return; }
          var c = r.contagem || {}, prob = (r.problemas || []).length;
          faixa(prob ? "aviso" : "", "Baselight", "“" + esc(r.scene) + "” no job " + esc(r.job) + ": " + (c.ok || 0) + " de " +
                r.planos + " planos certos" + (r.trocados ? " · " + r.trocados + " corrigidos" : "") +
                (prob ? " · " + prob + " a conferir" + (r.markers ? " (marker [Ciclo] em cada um)" : "") : "") +
                (prob ? ' <span class="detalhes">— ' + (r.problemas || []).slice(0, 6).map(function (x) {
                  return esc(x.arquivo) + ": " + esc(x.motivo); }).join(" · ") + "</span>" : ""));
        }, function () {
          importando = false; desenharImportar();
          faixa("erro", "Baselight", "Não consegui falar com o serviço do Ciclo Assist.");
        });
      });
  });
}

/* ── a faixa: a conta do que aconteceu ─────────────────────────────────── */

function faixa(classe, origem, html) {
  var f = $("faixa");
  f.className = "faixa " + (classe || "");
  f.querySelector(".origem").textContent = origem;
  f.querySelector(".conta").innerHTML = html;
  f.hidden = false;
}
$("fecharFaixa").addEventListener("click", function () { $("faixa").hidden = true; });

/* ── a TAREFA: a barra e o pânico (autor, 2026-11-29) ───────────────────────
   O pedido leva um `tarefa` (o id daqui); enquanto ele não volta, a janela pergunta o andamento (`/carta/tarefa`) e
   pinta a etapa, "N de M" com a barra (sem total: só o relógio — nada de 0 % parado), e "sem avançar há N s" em âmbar
   depois de 10 s parada. Cancelar = `/carta/tarefa/cancelar`: para no próximo ponto seguro; o que já entrou fica. */
var PARADA_S = 10;
function idDeTarefa() { return "t" + Date.now().toString(36) + Math.random().toString(36).slice(2, 10); }
function pintarTarefa(classe, origem, titulo, t) {
  var parada = t && t.estado === "andando" && t.parada_ha > PARADA_S;
  var partes = [esc(titulo)];
  if (t && t.etapa) { partes.push(esc(t.etapa) + (t.de > 1 ? " " + t.feito + " de " + t.de : "")); }
  if (t && t.estado === "cancelando") { partes.push("<em>cancelando: esperando o passo em andamento terminar</em>"); }
  else if (parada) { partes.push("<em>sem avançar há " + Math.round(t.parada_ha) + " s</em>"); }
  faixa(classe + (parada ? " parada" : ""), origem, partes.join(" · ") +
    ' <span class="relogio">' + (t ? Math.round(t.segundos) : 0) + " s</span>");
  var tr = $("faixaTrilho");
  tr.hidden = !(t && t.de > 1);
  if (!tr.hidden) { tr.firstChild.style.width = Math.max(2, Math.round(t.fracao * 100)) + "%"; }
}
function comTarefa(classe, origem, titulo, pedir) {
  var id = idDeTarefa(), vivo = true, cancelar = $("faixaCancelar");
  pintarTarefa(classe, origem, titulo, null);
  cancelar.hidden = false; cancelar.disabled = false; cancelar.textContent = "Cancelar";
  cancelar.onclick = function () {
    cancelar.disabled = true; cancelar.textContent = "Cancelando…";
    postar("/carta/tarefa/cancelar", { id: id }).catch(function () {});
  };
  (function perguntar() {
    if (!vivo) { return; }
    postar("/carta/tarefa", { id: id }).then(function (r) {
      if (vivo && r.ok) { pintarTarefa(classe, origem, titulo, r.tarefa); }
    }, function () {}).then(function () { if (vivo) { setTimeout(perguntar, 400); } });
  })();
  function fim(r) {
    vivo = false; cancelar.hidden = true; cancelar.onclick = null; $("faixaTrilho").hidden = true;
    return r;
  }
  return pedir(id).then(fim, function (e) { fim(); throw e; });
}

function nomes(lista) { return lista.slice(0, 6).map(esc).join(", ") + (lista.length > 6 ? " e mais " + (lista.length - 6) : ""); }
function contaDoMandar(d, pasta) {
  var c = d.conta || {}, it = d.itens || {};
  var partes = [], depois = [];
  function n(x) { return (x || []).length; }
  if (n(c.novas)) { partes.push(n(c.novas) + (n(c.novas) === 1 ? " nova" : " novas")); }
  if (n(c.ja_estavam)) { partes.push(n(c.ja_estavam) + " já estava" + (n(c.ja_estavam) === 1 ? "" : "m")); }
  if (n(it.novos)) { partes.push(n(it.novos) + (n(it.novos) === 1 ? " item novo" : " itens novos")); }
  if (n(it.ja_estavam)) { partes.push(n(it.ja_estavam) + (n(it.ja_estavam) === 1 ? " item já estava" : " itens já estavam")); }
  if (n(it.angulos)) { partes.push("ângulo atualizado em " + nomes(it.angulos)); }
  if (Object.keys(it.repetidas || {}).length) { partes.push(Object.keys(it.repetidas).length + (Object.keys(it.repetidas).length === 1 ? " timeline já salva, igual" : " timelines já salvas, iguais")); }
  var decidir = Object.keys(c.empates || {}).length + Object.keys(c.homonimos || {}).length + Object.keys(it.a_decidir || {}).length;
  if (decidir) { partes.push("<em>" + decidir + " a decidir</em>"); }
  Object.keys(c.homonimos || {}).forEach(function (k) { depois.push(esc(k) + ": " + esc(c.homonimos[k])); });
  Object.keys(c.empates || {}).forEach(function (k) { depois.push(esc(k) + ": mais de um arquivo serve (" + (c.empates[k] || []).length + ")"); });
  Object.keys(c.ilegiveis || {}).forEach(function (k) { depois.push(esc(k) + ": " + esc(c.ilegiveis[k])); });
  Object.keys(it.recusados || {}).forEach(function (k) { depois.push(esc(k) + ": " + esc(it.recusados[k])); });
  Object.keys(it.avisos || {}).forEach(function (k) { depois.push(esc(k) + ": " + esc(it.avisos[k])); });
  Object.keys(it.repetidas || {}).forEach(function (k) { depois.push(esc(k) + ": " + esc(it.repetidas[k])); });
  Object.keys(it.a_decidir || {}).forEach(function (k) { depois.push(esc(k) + ": " + esc(it.a_decidir[k])); });
  Object.keys(it.sem_referencia || {}).forEach(function (k) { depois.push(esc(k) + ": a mídia dele não está no projeto"); });
  (d.sem_arquivo || []).forEach(function (k) { depois.push(esc(k) + ": ficou de fora (não é uma mídia)"); });
  var hora = new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  return "Mandado para " + esc(nomeDaPasta(pasta)) + " às " + hora + ": " + (partes.join(" · ") || "nada novo") +
    (depois.length ? ' <span class="detalhes">— ' + depois.join(" · ") + "</span>" : "");
}

/* ── o arrasto do NLE (o Rust avisa: sobre, soltou, saiu) ──────────────── */

var ORIGEM = { avid: "Media Composer", premiere: "Premiere", premiere_item: "Premiere" };

/* o alvo de soltar: uma bin DA CARTA ABERTA nas colunas, ou a lista (a bin aberta) */
function destinoEm(x, y) {
  var el = document.elementFromPoint(x, y);
  var p = el && el.closest(".pasta-c[data-rel][data-bin]");
  if (p) { return { pasta: p.dataset.rel, el: p }; }
  if (el && el.closest(".direita") && !el.closest(".colunas, .barra-caminho") && binAtual) { return { pasta: binAtual.rel, lista: true }; }
  return null;
}

/* o cadeado do alvo de soltar, se for de OUTRA pessoa (a bin aberta: o da tela; uma bin nas colunas: o da coluna) */
function cadeadoDoDestino(d) {
  var c = null;
  if (d.lista) { c = cadeadoAtual; }
  else if (d.el) {
    colunasNav.forEach(function (col) { (col.pastas || []).forEach(function (p) { if (p.caminho === d.el.dataset.ir) { c = p.cadeado; } }); });
  }
  return c && (c.estado === "de_outro" || c.estado === "parado") ? c : null;
}

function apagarRealce() {
  document.querySelectorAll(".pasta-c.alvo, .pasta-c.alvo-preso").forEach(function (p) { p.classList.remove("alvo", "alvo-preso"); });
  $("solte").hidden = true;
}

function mobIdsDe(n) {
  if (n.mob_ids && n.mob_ids.length) { return n.mob_ids; }
  try {                                                // Windows: o MIME do MC, `[{id, type, …}]`
    var lista = JSON.parse(n.dados || "[]");
    return (Array.isArray(lista) ? lista : []).map(function (x) { return x && x.id; }).filter(Boolean);
  } catch (e) { return []; }
}

window.cartaArrasto = function (n) {
  if (!n || n.fase === "saiu") { apagarRealce(); return; }
  var origem = ORIGEM[n.tipo];
  var d = projeto ? destinoEm(n.x, n.y) : null;
  var preso = d ? cadeadoDoDestino(d) : null;
  if (n.fase === "sobre") {
    apagarRealce();
    if (!origem || !d) { return; }
    if (preso) {                                         // ⭐ (autor, 29/11) a Carta de outra pessoa diz ANTES de soltar
      if (d.el) { d.el.classList.add("alvo-preso"); }
      var sp = $("solte"); sp.hidden = false; sp.className = "solte preso";
      sp.innerHTML = CAD_SVG[preso.estado] + "<b>Só leitura</b><br><small>aberta por " + esc(preso.quem || "outra pessoa") +
        (preso.maquina ? " (" + esc(preso.maquina) + ")" : "") + "</small>";
      return;
    }
    if (d.el) { d.el.classList.add("alvo"); return; }
    var s = $("solte"); s.hidden = false; s.className = "solte" + (n.tipo === "avid" ? "" : " externo");
    s.innerHTML = "Solte para mandar para <b>&nbsp;" + esc(nomeDaPasta(d.pasta)) + "</b><br><small>do " + origem + "</small>";
    return;
  }
  if (n.fase !== "soltou") { return; }
  apagarRealce();
  if (!projeto) { return; }
  // ⛔ (2026-12-01) do MC sem MIME de identidade nenhum (nem o da MC API, nem o `extended` que o 2021 traz): o alvo nativo
  //   não pede o arquivo (o MC exportaria e travava)
  if (n.tipo === "avid_antigo") { faixa("erro", "Media Composer", "O arrasto deste Media Composer não disse quais clipes são, e a Carta não pede o arquivo (o Media Composer exportaria). Arraste da bin, não do painel de bins."); return; }
  if (n.tipo === "arquivos") { faixa("erro", "Finder", "A Carta Aberta recebe da bin do Media Composer ou do Premiere; arquivo solto do Finder/Explorer não entra por aqui."); return; }
  if (!origem || !d) { return; }
  if (preso) {
    faixa("erro", origem, "Não entrou: a Carta " + esc(nomeDaPasta(d.pasta)) + " está com " + esc(preso.quem || "outra pessoa") + ". " +
      '<button type="button" class="botao" data-pedir="' + esc(absDe(d.pasta)) + '">Pedir para editar</button>');
    return;
  }
  var corpo = comProjeto({ pasta: d.pasta, nle: n.tipo === "avid" ? "avid" : "premiere" });
  if (n.tipo === "avid") {
    corpo.mob_ids = mobIdsDe(n);
    if (!corpo.mob_ids.length) { faixa("erro", origem, "O arrasto do Media Composer chegou sem nenhum clipe."); return; }
  }
  var classe = n.tipo === "avid" ? "avid" : "premiere";
  comTarefa(classe, origem, "Mandando para " + nomeDaPasta(d.pasta), function (id) {
    corpo.tarefa = id;
    return postar("/carta/mandar", corpo);
  }).then(function (r) {
    if (!r.ok) { faixa("erro", origem, esc(r.motivo) + (r.sem_arquivo && r.sem_arquivo.length ? " (" + nomes(r.sem_arquivo) + ")" : "")); return; }
    faixa(classe, origem, (r.cancelado ? "<em>Cancelado.</em> O que já tinha entrado ficou: " : "") + contaDoMandar(r, d.pasta));
    /* a timeline com o mesmo nome e outro conteúdo PERGUNTA: a gaveta abre sozinha (autor, 2026-11-20) */
    var pergunta = r.itens && Object.keys(r.itens.a_decidir || {}).length;
    depoisDoGesto("").then(lerDecidir).then(function () {
      if (pergunta && casos.length) { desenharCasos(); $("gaveta").hidden = false; }
    });
  }, function () { faixa("erro", origem, "Não consegui falar com o serviço do Ciclo Assist."); });
};

/* ── menus e diálogos ──────────────────────────────────────────────────── */

function fecharMenus() {
  ["menuProjeto", "menuContexto", "popColunas", "menuNav"].forEach(function (m) { $(m).hidden = true; });
  document.querySelectorAll(".pop-arq").forEach(function (p) { p.hidden = true; });
  $("botaoColunas").setAttribute("aria-expanded", "false");
  $("abaNav").setAttribute("aria-expanded", "false");
}

function desenharMenuProjeto() {
  // ⭐ (autor, 2026-11-28) o menu LIMPO: só as ações, sem as explicações nem os Recentes (o que estava na tela sobe pelos
  //   Favoritos e pelas colunas); a explicação fica no título de cada uma, para quem pousa o mouse
  $("menuProjeto").innerHTML =
    '<button type="button" data-acao="novo" title="Nome e taxa; o local você escolhe">Novo projeto…</button>' +
    '<button type="button" data-acao="abrir" title="Aponte a pasta de um projeto que existe">Abrir projeto…</button><hr>' +
    '<button type="button" data-acao="importar" disabled title="Em breve. Hoje: arraste da bin do Media Composer ou do Premiere">Importar mídias…</button>' +
    '<button type="button" data-acao="exportar" disabled title="Em breve. Hoje: “Importar para” leva a seleção ao NLE aberto">Exportar mídias…</button><hr>' +
    '<button type="button" data-acao="ajustes" title="As configurações do Ciclo Assist (a seção Carta Aberta vem depois)">Configurações…</button>';
}

$("botaoProjeto").addEventListener("click", function (e) {
  e.stopPropagation();
  var m = $("menuProjeto"), estava = m.hidden;
  fecharMenus();
  if (!estava) { return; }
  desenharMenuProjeto(); m.hidden = false;
});
$("menuProjeto").addEventListener("click", function (e) {
  var b = e.target.closest("button"); if (!b) { return; }
  fecharMenus();
  if (b.dataset.acao === "novo") { dialogoNovo(); }
  else if (b.dataset.acao === "abrir") { pedirAbrir(); }
  else if (b.dataset.acao === "ajustes") {
    postar("/app/ajustes", { secao: "carta" }).then(function (d) {
      if (!d.janela) { faixa("erro", "Configurações", "As configurações abrem pela janela do Ciclo Assist (aqui o app não está aberto)."); }
    }, function () {});
  }
  else if (b.dataset.raiz) {
    var p = recentes.filter(function (x) { return x.raiz === b.dataset.raiz; })[0];
    if (p) { abrirProjeto(p); }
  }
});
document.addEventListener("click", function (e) { if (!e.target.closest(".menu, .pop-colunas, .pop-arq")) { fecharMenus(); } });
document.addEventListener("keydown", function (e) {
  if (e.key !== "Escape") { return; }
  var algoAberto = !$("dialogoFundo").hidden || !!document.querySelector(".menu:not([hidden]), .pop-colunas:not([hidden])");
  fecharMenus(); fecharDialogo();
  // ⭐ sem menu nem diálogo aberto, o Esc DESMARCA (autor, 2026-11-29): primeiro a aba Arquivos, depois a tabela
  if (algoAberto || emCampo(e.target)) { return; }
  if (!desmarcarArq()) { desmarcarTabela(); }
});

var aoConfirmar = null;
function dialogo(titulo, texto, ok, campos, confirmar) {
  $("dCancelar").textContent = "Cancelar"; delete $("dCancelar").dataset.pedido; pedidoNoDialogo = null;
  $("dTitulo").textContent = titulo; $("dTexto").textContent = texto; $("dOk").textContent = ok; $("dOk").className = "botao principal";
  $("dCampos").innerHTML = campos || "";
  $("dErro").hidden = true;
  $("dCancelar").hidden = false;
  $("dOk").disabled = false;                 // o diálogo ANTERIOR pode ainda estar esperando (abaixo): este nasce clicável
  $("dialogoFundo").hidden = false;
  aoConfirmar = confirmar;
  var primeiro = $("dCampos").querySelector("input");
  if (primeiro) { primeiro.focus(); } else { $("dOk").focus(); }
}
function fecharDialogo() { $("dialogoFundo").hidden = true; aoConfirmar = null; }
function erroNoDialogo(t) { $("dErro").textContent = t; $("dErro").hidden = false; $("dOk").disabled = false; }
$("dCancelar").addEventListener("click", fecharDialogo);
$("dialogo").addEventListener("submit", function (e) {
  e.preventDefault();
  if (!aoConfirmar) { fecharDialogo(); return; }
  $("dOk").disabled = true;
  // ⛔ (2026-12-24) a resposta só mexe no diálogo que a PEDIU: o Importar fecha o dele e segue por minutos, e o fim dele
  //   fechava o diálogo que o editor tinha aberto depois (o nome digitado sumia) — e até lá o OK desse outro não atendia.
  var meu = aoConfirmar;
  Promise.resolve(meu()).then(function (fechar) {
    if (aoConfirmar !== meu) { return; }
    $("dOk").disabled = false; if (fechar !== false) { fecharDialogo(); }
  }, function (t) { if (aoConfirmar === meu) { erroNoDialogo(String(t || "não deu certo")); } });
});

function dialogoNovo() {
  var opcoes = TAXAS.map(function (t) { return '<option value="' + t[0] + '">' + t[1] + "</option>"; }).join("");
  dialogo("Novo projeto", "Depois de Criar, escolha a pasta (em rede) que vai ser o projeto. O programa não cria pastas sozinho: ele só acrescenta a .carta dentro da que você escolher.",
    "Criar e escolher a pasta…",
    '<label>Nome<input id="campoNome" required autocomplete="off"></label><label>Taxa<select id="campoTaxa">' + opcoes + "</select></label>",
    function () {
      var nome = $("campoNome").value.trim();
      if (!nome) { return Promise.reject("o projeto precisa de um nome"); }
      return postar("/carta/novo", { nome: nome, taxa: $("campoTaxa").value }).then(function (d) {
        if (d.cancelado) { return false; }
        if (!d.ok) { return Promise.reject(d.motivo); }
        return abrirProjeto(d.projeto);
      });
    });
}

function pedirAbrir() {
  postar("/carta/abrir", {}).then(function (d) {
    if (d.cancelado) { return; }
    if (!d.ok) { faixa("erro", "Abrir", esc(d.motivo)); return; }
    abrirProjeto(d.projeto);
  });
}
$("vazioNovo").addEventListener("click", dialogoNovo);
$("novoProjetoIc").addEventListener("click", dialogoNovo);
$("vazioAbrir").addEventListener("click", pedirAbrir);

$("novaPasta").addEventListener("click", function () {
  if (pastaAqui !== null) { dialogoNovaPasta(pastaAqui); }
});
$("novaBin").addEventListener("click", function () {
  if (pastaAqui === null) { return; }
  var dentro = pastaAqui;
  dialogo("Nova Carta", "Dentro de " + nomeDaPasta(dentro) + ". A Carta é um arquivo só, com as mídias, os itens e as timelines; quem a abre primeiro edita.", "Criar",
    '<label>Nome<input id="campoPasta" required autocomplete="off"></label>',
    function () {
      return postar("/carta/bin", comProjeto({ dentro: dentro, nome: $("campoPasta").value })).then(function (d) {
        if (!d.ok) { return Promise.reject(d.motivo); }
        colunaGuardada = {};
        return lerArvore(false).then(function () { return navegar(d.caminho); });
      });
    });
});

/* ── C2 parte 2: Selecionar ›, remover, mover, as pastas (decisões do autor de 2026-11-13, no plano) ── */

try { $("mostrarReferenciados").checked = localStorage.getItem("carta.referenciados") === "1"; } catch (e) { /* sem armazenamento */ }

// ⭐ Recolher o detalhe (autor, 2026-11-14): a lista ganha a altura toda; o estado fica lembrado entre aberturas.
function detalheAberto(aberto) {
  $("detalhe").hidden = !aberto;
  $("abaDetalhe").setAttribute("aria-expanded", aberto ? "true" : "false");
  $("abaDetalhe").textContent = aberto ? "Ocultar detalhes" : "Mostrar detalhes";
  try { localStorage.setItem("carta.detalhe", aberto ? "1" : "0"); } catch (e) { /* só não lembra */ }
}
try { detalheAberto(localStorage.getItem("carta.detalhe") !== "0"); } catch (e) { detalheAberto(true); }
$("abaDetalhe").addEventListener("click", function () { detalheAberto($("detalhe").hidden); });

// ⭐ Recolher a NAVEGAÇÃO (autor, 2026-11-28): as colunas de pastas (e o divisor delas) somem, a Carta aberta fica com a
//    altura toda e o layout menos tumultuado; o caminho segue na barra de cima. Lembrado nesta máquina, como o detalhe.
// ⛔ O espaço que a navegação libera é da TABELA, nunca do detalhe (autor, 2026-11-28). O detalhe tem a altura guardada
//    do último arrasto e, com a navegação à vista, a janela costuma encolhê-lo abaixo dela; sem a navegação ele voltava a
//    ela e comia o espaço. Ao ocultar, o detalhe fica com a altura que TINHA NA TELA (só para esta vista, nada se grava);
//    ao mostrar, volta o tamanho guardado.
function navAberta(aberta) {
  if (!aberta) {
    $("colunas").hidden = false; $("divColunas").hidden = false;           // medir como estava, com a navegação
    var h = $("detalhe").hidden ? 0 : $("detalhe").getBoundingClientRect().height;
    if (h) { $("janela").style.setProperty("--h-detalhe", Math.round(h) + "px"); }
  }
  $("colunas").hidden = !aberta;
  $("divColunas").hidden = !aberta;
  if (aberta) {
    $("janela").style.removeProperty("--h-detalhe");
    aplicarTamanhos();
  }
  $("abaNav").setAttribute("aria-pressed", aberta ? "true" : "false");      // o ícone cheio = a navegação à vista
  try { localStorage.setItem("carta.navegacao", aberta ? "1" : "0"); } catch (e) { /* só não lembra */ }
}
try { navAberta(localStorage.getItem("carta.navegacao") !== "0"); } catch (e) { navAberta(true); }

/* ⭐ O MENU DA NAVEGAÇÃO (autor, 2026-11-29): o ícone abre um menu pequeno, como o "Agrupar/Ordenar" do Finder — ocultar
   a navegação e a ORDEM das pastas nas colunas. A ordem vale para todas as colunas e para as setas do teclado, e fica
   lembrada nesta máquina. Data = a mais recente primeiro (como no Finder). */
var ORDENS_DE_PASTA = [["nome", "Nome (A–Z)"], ["nome-desc", "Nome (Z–A)"], ["mod", "Data de modificação"], ["criado", "Data de criação"]];
function desenharMenuNav() {
  $("menuNav").innerHTML = '<button type="button" role="menuitem" data-nav="alternar">' + ($("colunas").hidden ? "Mostrar navegação" : "Ocultar navegação") + "</button><hr>" +
    '<div class="rot">Ordenar pastas por</div>' + ORDENS_DE_PASTA.map(function (o) {
      return '<button type="button" role="menuitemradio" aria-checked="' + (ordemPastas === o[0]) + '" data-ordem="' + o[0] + '"><span class="marca">' +
        (ordemPastas === o[0] ? "✓" : "") + "</span>" + o[1] + "</button>";
    }).join("");
}
$("abaNav").addEventListener("click", function (e) {
  e.stopPropagation();
  var abrir = $("menuNav").hidden;
  fecharMenus();
  if (abrir) { desenharMenuNav(); $("menuNav").hidden = false; }
  $("abaNav").setAttribute("aria-expanded", abrir ? "true" : "false");
});
$("menuNav").addEventListener("click", function (e) {
  var b = e.target.closest("button"); if (!b) { return; }
  if (b.dataset.nav === "alternar") { navAberta($("colunas").hidden); fecharMenus(); return; }
  if (b.dataset.ordem) {
    ordemPastas = b.dataset.ordem;
    try { localStorage.setItem("carta.ordemPastas", ordemPastas); } catch (er) { /* só não lembra */ }
    Object.keys(colunaGuardada).forEach(function (k) { ordenarPastas(colunaGuardada[k]); });
    colunasNav.forEach(ordenarPastas);
    trazerAVista = true;                        // reordenada, cada coluna rola até a pasta do caminho (ela mudou de lugar)
    desenharColunas();
    fecharMenus();
  }
});
$("mostrarReferenciados").addEventListener("change", function () {
  try { localStorage.setItem("carta.referenciados", this.checked ? "1" : "0"); } catch (e) { /* só não lembra */ }
  // ⭐ o indicador de carregamento enquanto a Carta monta a vista (autor, 2026-11-28): `comIndicador` o acende em todo
  //   pedido da lista (a página, o grupo que abre)
  grupos = {}; ultimaLista = "";
  lerConteudo(true);
});

/* marca as linhas À VISTA com estes ids (a mesma mídia debaixo de dois grupos acende nos dois) */
function marcar(ids) {
  var quer = {}; ids.forEach(function (i) { quer[i] = true; });
  selecionadas = {};
  linhasNaTela.forEach(function (l) { if (quer[l.id]) { selecionar(l); } });
  marcarSelecao();
}
function idsMarcados() { var s = {}; idsSelecionados().forEach(function (i) { s[i] = true; }); return s; }

/* O "Select Relatives" do Avid: entre as linhas VISÍVEIS, o que compõe as selecionadas — só o PRIMEIRO nível (autor). */
var SELECIONAR = {
  tudo: function () { return linhasNaTela.map(function (l) { return l.id; }); },
  nenhum: function () { return []; },
  inverter: function () { return linhasNaTela.filter(function (l) { return !selecionadas[l.chave]; }).map(function (l) { return l.id; }); },
  sem_midia: function () { return linhasNaTela.filter(function (l) { return l.status === "err"; }).map(function (l) { return l.id; }); },
  referenciados: function () {
    var quer = {};
    linhasSelecionadas().forEach(function (l) { (l.partes || []).forEach(function (p) { quer[p] = true; }); });
    var visiveis = linhasNaTela.filter(function (l) { return quer[l.id]; }).map(function (l) { return l.id; });
    var fora = Object.keys(quer).filter(function (p) { return visiveis.indexOf(p) < 0; }).length;
    if (fora) { faixa("", "Selecionar", fora + " referenciado(s) não estão à vista" + ($("mostrarReferenciados").checked ? ": abra o grupo para vê-los" : ": ligue Mostrar clipes referenciados para vê-los")); }
    return visiveis;
  },
  quem_usa: function () {
    var marcados = idsMarcados();
    return linhasNaTela.filter(function (l) {
      return (l.partes || []).some(function (p) { return marcados[p]; });
    }).map(function (l) { return l.id; });
  }
};

function abrirMenuEm(menu, ev, html) {
  var j = $("janela").getBoundingClientRect();
  menu.innerHTML = html; menu.hidden = false;
  var w = menu.offsetWidth, h = menu.offsetHeight;
  menu.style.left = Math.max(4, Math.min(ev.clientX - j.left, j.width - w - 230)) + "px";
  menu.style.top = Math.max(4, Math.min(ev.clientY - j.top, j.height - h - 4)) + "px";
}

$("linhas").addEventListener("contextmenu", function (e) {
  var tr = e.target.closest("tr.linha"); if (!tr) { return; }
  e.preventDefault();
  var l = linhasNaTela[+tr.dataset.i];
  if (!selecionadas[l.chave]) { selecionadas = {}; selecionar(l); marcarSelecao(); }
  var n = idsSelecionados().length;
  var temItem = linhasSelecionadas().some(function (x) { return x.item; });
  abrirMenuEm($("menuContexto"), e, '<div class="rot">' + (n === 1 ? esc(l.nome) : n + " selecionadas") + "</div>" +
    '<div class="sub"><button type="button">Selecionar</button><div class="menu">' +
      '<button type="button" data-sel="tudo">Tudo</button><button type="button" data-sel="nenhum">Nenhum</button>' +
      '<button type="button" data-sel="inverter">Inverter</button><button type="button" data-sel="sem_midia">Sem mídia nesta máquina</button><hr>' +
      '<button type="button" data-sel="referenciados"' + (temItem ? "" : " disabled") + '>Referenciados<small>o que compõe o selecionado (um nível)</small></button>' +
      '<button type="button" data-sel="quem_usa">Quem usa<small>os subclipes, multicams e nests que usam o selecionado</small></button>' +
    "</div></div>" +
    (nleConectado ? '<button type="button" data-acao="importar"' + (porQueNaoImporta() ? " disabled" : "") + ">Importar para " + NOME_DO_NLE[nleConectado] +
      "<small>" + esc(porQueNaoImporta() || "na bin selecionada, ou na aberta por último") + "</small></button><hr>" : "") +
    '<button type="button" data-acao="mover">Mover para…<small>ou puxe para uma Carta nas colunas</small></button><hr>' +
    '<button type="button" class="perigo" data-acao="remover"' + (idsRemoviveis().length ? "" : " disabled") +
    '>Remover da vista<small>' + (idsRemoviveis().length ? "Delete · nenhum arquivo é tocado; quem usa continua usando" : "referenciado: mora em outro lugar, não se remove daqui") + "</small></button>");
});

/* o botão direito numa pasta das colunas: os favoritos sempre; numa bin da Carta aberta, também os gestos de pasta */
$("colunas").addEventListener("contextmenu", function (e) {
  var b = e.target.closest(".pasta-c"); if (!b) { return; }
  e.preventDefault();
  var abs = b.dataset.ir, c = b.dataset.rel, naCarta = c !== undefined, eBinAqui = !!b.dataset.bin;
  var nome = b.querySelector(".n").textContent;
  var fav = eFavorito(abs);
  abrirMenuEm($("menuContexto"), e, '<div class="rot">' + esc(nome) + "</div>" +
    '<button type="button" data-favorito="' + esc(abs) + '" data-guardar="' + (fav ? "" : "1") + '">' + (fav ? "Tirar dos favoritos" : "Adicionar aos favoritos<small>um atalho na lateral</small>") + "</button>" +
    (naCarta && !eBinAqui ? "<hr>" + '<button type="button" data-pasta="nova" data-caminho="' + esc(c) + '">Nova pasta dentro…</button>' : "") +
    (naCarta && c ? '<button type="button" data-pasta="renomear" data-caminho="' + esc(c) + '">Renomear…</button>' +
         '<button type="button" data-pasta="mover" data-caminho="' + esc(c) + '">Mover para…<small>ou puxe para outra pasta</small></button><hr>' +
         '<button type="button" class="perigo" data-pasta="remover" data-caminho="' + esc(c) + '">' + (eBinAqui
           ? "Remover Carta<small>a Carta vai para a Quarentena; nada se apaga</small>"
           : "Remover pasta<small>a pasta e as Cartas de dentro vão para a Quarentena; nada se apaga</small>") + "</button>" : ""));
});
$("favoritos").addEventListener("contextmenu", function (e) {
  var b = e.target.closest("[data-favorito]"); if (!b) { return; }
  e.preventDefault();
  abrirMenuEm($("menuContexto"), e, '<div class="rot">' + esc(b.textContent) + "</div>" +
    '<button type="button" data-favorito="' + esc(b.dataset.favorito) + '" data-guardar="">Tirar dos favoritos</button>');
});

$("menuContexto").addEventListener("click", function (e) {
  var b = e.target.closest("button"); if (!b || b.disabled) { return; }
  if (b.parentElement.classList.contains("sub")) { b.parentElement.classList.toggle("aberta"); return; }
  fecharMenus();
  if (b.dataset.sel) { marcar(SELECIONAR[b.dataset.sel]()); return; }
  if (b.dataset.acao === "remover") { removerSelecao(); return; }
  if (b.dataset.acao === "mover") { pedirMover(idsSelecionados()); return; }
  if (b.dataset.acao === "importar") { importar(); return; }
  if (b.dataset.favorito !== undefined) { mudarFavorito(b.dataset.favorito, !!b.dataset.guardar); return; }
  var c = b.dataset.caminho;
  if (b.dataset.pasta === "nova") { dialogoNovaPasta(c); }
  else if (b.dataset.pasta === "renomear") { dialogoRenomearPasta(c); }
  else if (b.dataset.pasta === "mover") { dialogoMoverPasta(c); }
  else if (b.dataset.pasta === "remover") { dialogoRemoverPasta(c); }
});

/* depois de mandar, mover, remover ou mexer numa pasta: as bins (nomes e contas nas colunas) e a lista */
function depoisDoGesto(texto) {
  if (texto) { faixa("", "Carta", texto); }
  return lerArvore(false).then(refrescarColunas).then(function () { return lerConteudo(); });
}
function refrescarColunas() {
  if (!degraus.length) { return Promise.resolve(); }
  return Promise.all(degraus.map(function (g) { return lerColuna(g.caminho, true).catch(function () { return null; }); })).then(function (cols) {
    if (cols.some(function (c) { return !c; })) { return; }
    colunasNav = cols; desenharColunas();
  });
}

/* ⭐ (autor, 2026-11-29) a EXCLUSÃO pode acontecer — pelo Delete também —, menos a dos REFERENCIADOS (as linhas que o
   "Mostrar clipes referenciados" revela): eles moram em outra Carta ou no fecho, e quem usa continua usando. */
function idsRemoviveis() {
  var vistos = {};
  linhasSelecionadas().forEach(function (l) { if (!l.revelada && l.nivel === 0) { vistos[l.id] = true; } });
  return Object.keys(vistos);
}
function removerSelecao() {
  var ids = idsRemoviveis(), todas = idsSelecionados().length;
  if (!todas) { return; }
  if (!ids.length) { faixa("erro", "Carta", "Referenciados não se removem daqui: eles moram em outro lugar e quem os usa continua usando. Remova na Carta onde eles moram."); return; }
  if (ids.length < todas) { faixa("", "Carta", (todas - ids.length) + " referenciado(s) da seleção ficam: só sai o que mora nesta Carta."); }
  pedirRemover(ids);
}
document.addEventListener("keydown", function (e) {
  if ((e.key !== "Delete" && e.key !== "Backspace") || areaAtiva !== "tabela" || emCampo(e.target) || !$("dialogoFundo").hidden) { return; }
  if (e.target.closest && e.target.closest("#detalhe")) { return; }     // a aba Arquivos não remove nada pelo teclado
  e.preventDefault();
  removerSelecao();
});

function pedirRemover(ids) {
  if (!ids.length) { return; }
  dialogo("Remover da vista?", ids.length + " item(ns) saem da vista. Nenhum arquivo do disco é tocado, e o que usa estes itens continua usando: com Mostrar clipes referenciados ligado, eles aparecem. Para trazer de volta, mande de novo ou mova a linha revelada para uma pasta.",
    "Remover", "", function () {
      return postar("/carta/remover", comProjeto({ ids: ids })).then(function (d) {
        if (!d.ok) { return Promise.reject(d.motivo); }
        selecionadas = {};
        return depoisDoGesto("Removidos da vista: " + nomes(d.removidos));
      });
    });
  $("dOk").className = "botao perigo";
}

function opcoesDePasta(menos) {
  return pastas.filter(function (p) { return !menos || (p.caminho !== menos && p.caminho.indexOf(menos + "/") !== 0); })
    .map(function (p) { return '<option value="' + esc(p.caminho) + '">' + "  ".repeat(p.nivel) + esc(p.nome) + "</option>"; }).join("");
}

function mover(ids, pasta) {
  return postar("/carta/mover", comProjeto({ ids: ids, pasta: pasta })).then(function (d) {
    if (!d.ok) { return Promise.reject(d.motivo); }
    return depoisDoGesto(d.movidos.length ? "Movidos para " + esc(nomeDaPasta(pasta)) + ": " + nomes(d.movidos) : "Já estavam em " + esc(nomeDaPasta(pasta)));
  });
}

function pedirMover(ids) {
  if (!ids.length) { return; }
  dialogo("Mover para…", "As referências mudam de pasta; a mídia no disco não muda de lugar.", "Mover",
    '<label>Pasta<select id="campoDestino">' + opcoesDePasta() + "</select></label>",
    function () { return mover(ids, $("campoDestino").value); });
}

/* onde se está, dentro do projeto: a Carta aberta ou, sem ela, a pasta escolhida nas colunas (null = fora do projeto) */
function relAtual() { return binAtual ? binAtual.rel : relDe(caminhoAtual); }

/* a bin aberta, ou a PASTA escolhida (ou a de cima delas), mudou de nome ou de lugar: as colunas seguem para o caminho
   novo. ⛔ (2026-12-24) só com a bin, renomear a pasta em que se estava voltava ao caminho velho: "essa pasta não existe" */
function trocarCaminho(velho, novo) {
  colunaGuardada = {};
  var c = relAtual();
  if (c === null) { return; }
  var troca = c === velho ? novo : c.indexOf(velho + "/") === 0 ? novo + c.slice(velho.length) : null;
  if (troca === null) { return; }
  caminhoAtual = absDe(troca);
  if (binAtual) { binAtual = { caminho: caminhoAtual, rel: troca }; }
}

function dialogoNovaPasta(dentro) {
  dialogo("Nova pasta", "Dentro de " + nomeDaPasta(dentro) + ". O nome é seu; o programa só confere que fica dentro do projeto.", "Criar",
    '<label>Nome<input id="campoPasta" required autocomplete="off"></label>',
    function () {
      return postar("/carta/pasta", comProjeto({ dentro: dentro, nome: $("campoPasta").value })).then(function (d) {
        if (!d.ok) { return Promise.reject(d.motivo); }
        colunaGuardada = {};
        return lerArvore(false).then(function () { return navegar(absDe(d.pasta)); });
      });
    });
}

function dialogoRenomearPasta(c) {
  dialogo("Renomear pasta", "Só a pasta da Carta muda de nome; a mídia e os programas não são tocados.", "Renomear",
    '<label>Nome<input id="campoPasta" required autocomplete="off" value="' + esc(nomeDaPasta(c)) + '"></label>',
    function () {
      return postar("/carta/pasta/renomear", comProjeto({ pasta: c, nome: $("campoPasta").value })).then(function (d) {
        if (!d.ok) { return Promise.reject(d.motivo); }
        trocarCaminho(c, d.pasta);
        return lerArvore(false).then(function () { return navegar(caminhoAtual); });
      });
    });
  var campo = $("campoPasta"); if (campo) { campo.select(); }
}

function moverPasta(c, para) {
  return postar("/carta/pasta/mover", comProjeto({ pasta: c, para: para })).then(function (d) {
    if (!d.ok) { return Promise.reject(d.motivo); }
    trocarCaminho(c, d.pasta);
    colunaGuardada = {};
    return lerArvore(false).then(function () { return navegar(caminhoAtual); });
  });
}

function dialogoMoverPasta(c) {
  dialogo("Mover pasta para…", "A pasta vai com tudo o que tem dentro.", "Mover",
    '<label>Para dentro de<select id="campoDestino">' + opcoesDePasta(c) + "</select></label>",
    function () { return moverPasta(c, $("campoDestino").value); });
}

function dialogoRemoverPasta(c) {
  dialogo("Remover a pasta " + nomeDaPasta(c) + "?", "O que ela mostra (e as pastas de dentro) sai da vista, e quem usa continua usando. A pasta vai para a Quarentena do projeto; nenhum arquivo de mídia é tocado.",
    "Remover", "", function () {
      return postar("/carta/pasta/remover", comProjeto({ pasta: c })).then(function (d) {
        if (!d.ok) { return Promise.reject(d.motivo); }
        colunaGuardada = {};
        var aqui = relAtual();
        if (aqui !== null && (aqui === c || aqui.indexOf(c + "/") === 0)) {
          var pai = c.split("/").slice(0, -1).join("/");
          faixa("", "Carta", "Pasta removida: " + esc(nomeDaPasta(c)) + (d.removidos.length ? " · fora da vista: " + nomes(d.removidos) : ""));
          return lerArvore(false).then(function () { return navegar(absDe(pai)); });
        }
        return depoisDoGesto("Pasta removida: " + esc(nomeDaPasta(c)) + (d.removidos.length ? " · fora da vista: " + nomes(d.removidos) : ""));
      });
    });
  $("dOk").className = "botao perigo";
}

/* ── puxar uma LINHA ou uma BIN até uma bin das colunas: movimento do mouse DENTRO da página (nunca o arrasto HTML,
      que no Mac passaria pelo alvo do sistema que recebe o Premiere) ── */
var puxe = null, acabouDePuxar = false;
document.addEventListener("mousedown", function (e) {
  if (e.button !== 0 || e.shiftKey || e.metaKey || e.ctrlKey || !projeto) { return; }
  var tr = e.target.closest("tr.linha"), b = e.target.closest(".pasta-c[data-rel]");
  if (tr && !e.target.closest(".seta-g")) { puxe = { tipo: "linhas", i: +tr.dataset.i, x: e.clientX, y: e.clientY, ativo: false }; }
  else if (b && b.dataset.rel) { puxe = { tipo: "pasta", caminho: b.dataset.rel, x: e.clientX, y: e.clientY, ativo: false }; }
});
/* ⛔ o "soltar" que nunca chega (autor, 2026-11-29): o mesmo aperto na linha da TIMELINE arma o arrasto PARA FORA; o
   botão sobe no Premiere, a página não recebe o mouseup, e o fantasma + a mão fechada seguiam o mouse até um clique.
   Desfaz quando o arrasto nativo termina (`cartaArrastoSoltou`) e quando o mouse anda SEM botão apertado. */
function cancelarPuxe() {
  puxe = null;
  var fan = $("fantasma"); if (fan) { fan.remove(); }
  document.body.classList.remove("puxando");
  document.querySelectorAll(".pasta-c.alvo").forEach(function (x) { x.classList.remove("alvo"); });
}
document.addEventListener("mousemove", function (e) {
  if (!puxe) { return; }
  if (e.buttons === 0) { cancelarPuxe(); return; }
  if (!puxe.ativo) {
    if (Math.abs(e.clientX - puxe.x) + Math.abs(e.clientY - puxe.y) < 6) { return; }
    puxe.ativo = true;
    if (puxe.tipo === "linhas") {
      var l = linhasNaTela[puxe.i];
      if (!selecionadas[l.chave]) { selecionadas = {}; selecionar(l); marcarSelecao(); }
      puxe.ids = idsSelecionados();
      puxe.rotulo = puxe.ids.length === 1 ? l.nome : puxe.ids.length + " itens";
    } else { puxe.rotulo = nomeDaPasta(puxe.caminho); }
    var g = document.createElement("div"); g.className = "fantasma"; g.id = "fantasma"; g.textContent = puxe.rotulo;
    document.body.appendChild(g); document.body.classList.add("puxando");
  }
  var fan = $("fantasma"); fan.style.left = (e.clientX + 12) + "px"; fan.style.top = (e.clientY + 10) + "px";
  document.querySelectorAll(".pasta-c.alvo").forEach(function (p) { p.classList.remove("alvo"); });
  var alvo = document.elementFromPoint(e.clientX, e.clientY);
  var pasta = alvo && alvo.closest(".pasta-c[data-rel]");
  if (pasta && (puxe.tipo === "linhas") !== !!pasta.dataset.bin) { pasta = null; }   // linhas vão a uma BIN; bins e pastas, a uma PASTA
  if (pasta && !(puxe.tipo === "pasta" && (pasta.dataset.rel === puxe.caminho || pasta.dataset.rel.indexOf(puxe.caminho + "/") === 0))) {
    pasta.classList.add("alvo"); puxe.destino = pasta.dataset.rel;
  } else { puxe.destino = null; }
});
document.addEventListener("mouseup", function () {
  if (!puxe) { return; }
  var p = puxe; puxe = null;
  if (!p.ativo) { return; }
  acabouDePuxar = true; setTimeout(function () { acabouDePuxar = false; }, 0);
  var fan = $("fantasma"); if (fan) { fan.remove(); }
  document.body.classList.remove("puxando");
  document.querySelectorAll(".pasta-c.alvo").forEach(function (x) { x.classList.remove("alvo"); });
  if (p.destino === null || p.destino === undefined) { return; }
  var feito = p.tipo === "linhas" ? mover(p.ids, p.destino) : moverPasta(p.caminho, p.destino);
  feito.catch(function (m) { faixa("erro", "Mover", esc(m)); });
});
// o clique que encerra um puxão não é um clique de seleção
document.addEventListener("click", function (e) { if (acabouDePuxar) { e.stopPropagation(); e.preventDefault(); } }, true);

/* sem miniatura (nada alcança a mídia nesta máquina): a célula fica vazia, sem o ícone de imagem quebrada */
/* ⛔ antes a imagem quebrada SAÍA da célula: a linha nascia alta (o espaço da imagem) e encolhia — a cada redesenho (abrir
   um grupo), numa bin de mídia sem quadro (a sintética), a lista inteira "pulsava" (autor, 2026-11-28). Agora fica a
   caixa vazia do MESMO tamanho, e a mídia fica lembrada: o próximo redesenho já nasce com a caixa, sem pedir de novo. */
var semMini = {};
document.addEventListener("error", function (e) {
  var img = e.target;
  if (!img || !img.classList || !img.classList.contains("mini-q")) { return; }
  var tr = img.closest("tr[data-id]"); if (tr) { semMini[tr.dataset.id] = true; }
  var vazia = document.createElement("span"); vazia.className = "mini-q mini-vazia"; vazia.setAttribute("aria-hidden", "true");
  img.replaceWith(vazia);
}, true);

/* ── A DECIDIR: empates e homônimos guardados no projeto (`carta/decidir.py`); os outros editores também veem ── */

var casos = [];
function lerDecidir() {
  if (!projeto) { return Promise.resolve(); }
  return postar("/carta/decidir", comProjeto({})).then(function (d) {
    var novos = JSON.stringify(d.ok ? d.casos : []);
    if (novos === ultimosCasos) { return; }
    ultimosCasos = novos;
    casos = d.ok ? d.casos : [];
    $("botaoDecidir").hidden = !casos.length;
    $("nDecidir").textContent = casos.length;
    if (!$("gaveta").hidden) { desenharCasos(); }
    if (binAtual) { desenharLista(); }
  }, function () {});
}
/* as referências envolvidas num caso: a bolinha âmbar e a pílula "a decidir" na lista */
function emCaso(id) { return casos.some(function (c) { return (c.candidatos || []).some(function (x) { return x.id === id; }); }); }

function desenharCasos() {
  $("casos").innerHTML = casos.length
    ? "<p>Casos em que o programa não decide sozinho. Ficam guardados no projeto até alguém responder; os outros editores também veem esta lista.</p>" +
      casos.map(function (c) {
        if (c.caso === "timeline") { return casoDeTimeline(c); }
        var cands = (c.candidatos || []).map(function (x) {
          return '<div class="cand">já no projeto: ' + esc(x.nome) + (x.medida !== null && x.medida !== undefined ? " (" + (x.medida > 0 ? "+" : "") + x.medida + ")" : "") + "</div>";
        }).join("");
        var botoes = (c.candidatos || []).map(function (x, k) {
          return '<button type="button" class="botao' + (k === 0 ? " principal" : "") + '" data-caso="' + esc(c.id) + '" data-r="' + esc(x.id) + '">' +
            ((c.candidatos.length === 1) ? "É a mesma" : "É a mesma que " + esc(x.nome)) + "</button>";
        }).join("") + '<button type="button" class="botao" data-caso="' + esc(c.id) + '" data-r="outra">É outra</button>';
        return '<div class="caso"><h4>' + esc(c.nome) + "</h4>" +
          '<div class="porque">' + esc(c.porque) + "</div>" + cands +
          '<div class="cand">chegou: ' + esc(c.arquivo) + "</div>" +
          '<div class="quem">' + esc(c.maquina || "") + " · " + esc((c.ts || "").slice(0, 16).replace("T", " ")) + " · pasta " + esc(caminhoLegivel(c.pasta)) + "</div>" +
          '<div class="acoes">' + botoes + "</div></div>";
      }).join("")
    : "<p>Nada a decidir.</p>";
}

/* a timeline com o mesmo nome e outro conteúdo: atualizar, versionar ou cancelar (`decidir._responder_timeline`) */
function resumoDeTimeline(r) {
  if (!r) { return ""; }
  return r.trilhas + (r.trilhas === 1 ? " trilha · " : " trilhas · ") + r.clipes + (r.clipes === 1 ? " clipe" : " clipes") +
    (r.duracao_q ? " · " + r.duracao_q + " quadros" : "");
}
function casoDeTimeline(c) {
  var b = function (r, rotulo, principal) {
    return '<button type="button" class="botao' + (principal ? " principal" : "") + '" data-caso="' + esc(c.id) + '" data-r="' + r + '">' + rotulo + "</button>";
  };
  return '<div class="caso"><h4>' + esc(c.nome) + "</h4>" +
    '<div class="porque">' + esc(c.porque) + "</div>" +
    '<div class="cand">na Carta (' + esc(c.onde || "") + "): " + esc(resumoDeTimeline(c.antes)) + "</div>" +
    '<div class="cand">chegou: ' + esc(resumoDeTimeline(c.agora)) + "</div>" +
    '<div class="quem">' + esc(c.maquina || "") + " · " + esc((c.ts || "").slice(0, 16).replace("T", " ")) + "</div>" +
    '<div class="acoes">' + b("atualizar", "Atualizar", true) + b("versionar", "Versionar como " + esc(c.versao || "nova versão")) +
    b("cancelar", "Cancelar") + "</div></div>";
}

$("botaoDecidir").addEventListener("click", function () { desenharCasos(); $("gaveta").hidden = false; });
$("fecharGaveta").addEventListener("click", function () { $("gaveta").hidden = true; });
$("casos").addEventListener("click", function (e) {
  var b = e.target.closest("button[data-caso]"); if (!b) { return; }
  b.disabled = true;
  postar("/carta/decidir/responder", comProjeto({ pendente: b.dataset.caso, resposta: b.dataset.r })).then(function (d) {
    if (!d.ok) { b.disabled = false; faixa("erro", "A decidir", esc(d.motivo)); return; }
    faixa("", "A decidir", d.mensagem ? esc(d.mensagem)
      : esc(d.nome) + (d.resposta === "outra" ? ": registrada como outra mídia" : ": ligada à referência que já existia"));
    return depoisDoGesto("").then(lerDecidir);
  });
});

/* ── o relógio: reler ao voltar à janela e a cada ~10 s com ela à vista (o outro editor manda pela rede) ── */

/* o relógio: os volumes (um HD que entrou ou saiu), a pasta aberta (uma bin nova de outro editor) e a lista */
function atualizar() {
  if (document.hidden) { return; }
  lerLocais();
  if (caminhoAtual) {
    lerColuna(caminhoAtual, true).then(function (c) {
      var k = colunasNav.length - 1;
      if (k >= 0 && degraus[k] && degraus[k].caminho === c.caminho && JSON.stringify(colunasNav[k]) !== JSON.stringify(c)) {
        colunasNav[k] = c; desenharColunas();
      }
    }, function () {});
  }
  if (!projeto || !binAtual) { return; }
  lerArvore(false).then(function () { return lerConteudo(); }).then(lerDecidir, function () {});
}
setInterval(atualizar, ATUALIZAR_MS);
setInterval(lerConexao, 5000);
lerConexao();
window.addEventListener("focus", atualizar);

/* ── a partida ─────────────────────────────────────────────────────────── */

fetch("/saude", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (s) {
  if (!s.versao) { return; }
  $("versao").textContent = "v" + s.versao;
  // "Carta Aberta vX.Y": segue a versão do Ciclo Assist (autor, 2026-11-28)
  $("botaoProjeto").textContent = "Carta Aberta v" + String(s.versao).split(".").slice(0, 2).join(".") + " ▾";
}, function () {});
/* a partida: a pasta aberta da última vez; senão a última Carta; senão a primeira recente; senão o 1º volume */
Promise.all([lerLocais(), carregarRecentes()]).then(function () {
  var ultimo = null, raiz = null;
  try { ultimo = localStorage.getItem("carta.caminho"); raiz = localStorage.getItem("carta.raiz"); } catch (e) { /* sem armazenamento */ }
  var p = recentes.filter(function (x) { return x.raiz === raiz && !x.erro; })[0] || recentes.filter(function (x) { return !x.erro; })[0];
  var vol = locaisDados.volumes.filter(function (v) { return !v.sistema; })[0] || locaisDados.volumes[0];
  var tentativas = [ultimo, p && p.raiz, vol && vol.caminho].filter(Boolean);
  (function tentar() {
    var c = tentativas.shift();
    if (!c) { sairDaCarta(); return; }
    postar("/carta/nav/caminho", { caminho: c }).then(function (d) { if (d.ok) { navegar(c); } else { tentar(); } }, tentar);
  })();
});


// ── ARRASTAR uma timeline para a bin do Media Composer (o AAF como ENVELOPE, `carta/arrasto_saida.py`) ──────────────
// A página não inicia o arrasto (o WebKit não entrega `file://` de página http como ARQUIVO — medido 2026-11-27): ela
// ARMA o envelope no botão apertado e o deixa em `window.cartaArrastoSaida`; a janela nativa (`arrasto_saida_mac.rs`)
// o lê no movimento e arrasta o arquivo. Ao soltar num alvo que aceitou, ela chama `cartaArrastoSoltou(operação)`.
window.cartaArrastoSaida = "";
function avisoArrasto(t) { $("avisoArrasto").textContent = t || ""; }
// ⚠️ Armar leva até ~1 s (medido): ele começa quando o mouse PASSA sobre a timeline, e o botão só confirma.
var envelopePronto = null;          // {id, arquivo, t}
function armarEnvelope(l, confirmar) {
  // ⛔ envelope pronto (< 20 s; o serviço o guarda 30 s): só confirma. Armar OUTRO trocaria a senha que o serviço procura
  //    enquanto o arrasto leva o arquivo antigo.
  if (envelopePronto && envelopePronto.id === l.id && Date.now() - envelopePronto.t < 20000) {
    if (confirmar) { window.cartaArrastoSaida = envelopePronto.arquivo; }
    return;
  }
  // ⛔ um pedido por timeline: o do PASSAR o mouse ainda a caminho serve ao APERTAR (a resposta confere o botão);
  //    um 2º pedido escrevia outro envelope e trocava a senha que o serviço procura (Windows, 2026-11-30)
  if (armandoId === l.id) { return; }
  armandoId = l.id;
  postar("/carta/arrasto/armar", comProjeto({ ids: [l.id], nome: l.nome })).then(function (r) {
    armandoId = null;
    if (!r || !r.ok) { return; }
    envelopePronto = { id: l.id, arquivo: r.arquivo, t: Date.now() };
    // só com o botão AINDA apertado nesta linha: a resposta chega até ~1 s depois, e um clique já solto ficava armado
    if (botaoNaLinha === l.id) { window.cartaArrastoSaida = r.arquivo; }
  }, function () { armandoId = null; });
}
var armandoId = null;
var botaoNaLinha = null;
function linhaDaTimeline(e) {
  var tr = e.target.closest && e.target.closest("tr.linha"); if (!tr || !projeto) { return null; }
  var l = linhasNaTela[+tr.dataset.i]; return l && l.timeline ? l : null;
}
$("linhas").addEventListener("mouseover", function (e) { var l = linhaDaTimeline(e); if (l) { armarEnvelope(l, false); } });
$("linhas").addEventListener("mousedown", function (e) {
  if (e.button !== 0) { return; }
  var l = linhaDaTimeline(e); if (!l) { return; }
  window.cartaArrastoSaida = ""; botaoNaLinha = l.id;
  armarEnvelope(l, true);
});
// ⛔⛔ DESARMAR (pilotado, 2026-11-28): um clique SIMPLES na timeline (só para selecioná-la) deixava o envelope armado
//    até o próximo clique numa timeline — e QUALQUER arrasto depois, em qualquer lugar da janela (a barra de rolagem da
//    aba Arquivos, o divisor do painel, a alça de uma coluna), virava "levar a timeline para fora" (`arrasto_saida_mac.rs`
//    só olha a variável e o botão apertado). Desarma ao soltar o botão e em todo clique fora da linha de uma timeline.
document.addEventListener("mouseup", function () { botaoNaLinha = null; window.cartaArrastoSaida = ""; }, true);
document.addEventListener("mousedown", function (e) { if (!linhaDaTimeline(e)) { window.cartaArrastoSaida = ""; botaoNaLinha = null; } }, true);
window.cartaArrastoSoltou = function (operacao) {
  window.cartaArrastoSaida = "";
  cancelarPuxe();
  if (!operacao) { return; }
  avisoArrasto("Levando a timeline para a bin…");
  postar("/carta/arrasto/soltou", {}).then(function (r) {
    if (!r || !r.ok) { avisoArrasto((r && r.motivo) || "o arrasto não foi"); return; }
    var t0 = Date.now();
    (function perguntar() {
      fetch("/carta/arrasto/estado", { cache: "no-store" }).then(function (x) { return x.json(); }).then(function (st) {
        if (st.fase === "feito" && st.nle === "premiere") {
          avisoArrasto("No Premiere, na bin " + st.bin + ": a timeline com " + (st.clipes || 0) + " clipe(s), " + (st.merged || 0) + " merged, " + (st.subclipes || 0) + " subclipe(s) · " + st.segundos + " s");
          return;
        }
        if (st.fase === "feito") { avisoArrasto("Na bin " + String(st.bin).replace(/\.avb$/, "") + ": " + st.sequencias + " timeline(s), " + st.masters + " master(s), " + st.ocultos + " oculto(s)."); return; }
        if (st.fase === "erro") { avisoArrasto("⚠️ " + st.motivo); return; }
        // o prazo de 90 s é para o MC PEGAR o envelope; montando e completando, o serviço tem o prazo dele (a PRODA_CORTE
        // levou ~3 min) — a página segue perguntando, com a etapa à vista
        if (st.fase === "montando" || st.fase === "completando") {
          avisoArrasto((st.nle === "premiere" ? "Levando a timeline para o Premiere… (" + (st.etapa || st.fase) + ")" : "Levando a timeline para a bin… (" + st.fase + ")"));
          if (Date.now() - t0 < 2400000) { setTimeout(perguntar, 1500); return; }
        }
        if (Date.now() - t0 < 90000) { setTimeout(perguntar, 700); } else { avisoArrasto("⚠️ nenhum NLE pegou a timeline arrastada"); }
      }, function () { setTimeout(perguntar, 1000); });
    })();
  });
};

// o "Pedir para editar" de dentro da faixa (o soltar recusado): pede a Carta de quem está com ela
document.addEventListener("click", function (e) {
  var b = e.target.closest("[data-pedir]"); if (!b) { return; }
  postar("/carta/nav/bin/pedir", { caminho: b.dataset.pedir }).then(function (d) {
    if (!d.ok) { faixa("erro", "Carta", esc(d.motivo)); return; }
    faixa("", "Carta", "Pedido enviado. A Carta fica com você quando " + esc((d.cadeado && d.cadeado.quem) || "quem está com ela") + " liberar.");
    if (binAtual && binAtual.caminho === b.dataset.pedir) { cadeadoAtual = d.cadeado; desenharCadeado(); }
  }, function () {});
});

/* ⭐ O PINO da Carta (autor, 2026-11-29: "ajudando em locais onde só temos uma tela"): a janela fica na frente do MC e do
   Premiere, para arrastar da bin para a Carta sem ela sumir atrás deles. É DELA (separado do pino da janela principal)
   e fica lembrado nesta máquina: a janela nasce solta e a página reaplica. Sem o app (no navegador), não aparece. */
function marcarPinoCarta(sim) { $("pinoCarta").setAttribute("aria-pressed", sim ? "true" : "false"); }
function fixarCarta(sim) {
  return postar("/app/carta/fixar", { fixar: sim }).then(function (d) {
    if (d && d.janela === false) { $("pinoCarta").hidden = true; return; }
    marcarPinoCarta(sim);
    try { localStorage.setItem("carta.pino", sim ? "1" : "0"); } catch (e) { /* só não lembra */ }
  }, function () {});
}
$("pinoCarta").addEventListener("click", function () { fixarCarta($("pinoCarta").getAttribute("aria-pressed") !== "true"); });
try { if (localStorage.getItem("carta.pino") === "1") { fixarCarta(true); } } catch (e) { /* solta */ }
