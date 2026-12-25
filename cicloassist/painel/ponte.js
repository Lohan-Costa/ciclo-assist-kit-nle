/* A ponte do Premiere (`ponte.html`), aberta pela extensão invisível. Ver o cabeçalho da página.
 *
 * O ExtendScript (`host.jsx`) vem do SERVIÇO e é avaliado ao abrir e depois de cada queda do serviço: o script
 * fica no Premiere, não no serviço, e um serviço novo com funções novas conversaria com o script velho — o erro
 * sairia como "EvalScript error" numa ferramenta que existe.
 *
 * ⛔ CAD-1 (2026-12-24): nada que venha da porta é avaliado sem PROVA. Esta página fica viva quando o serviço cai, e
 * quem ocupasse a 7824 depois era obedecido. A cada recomeço o token é relido do disco; o host E CADA PEDIDO vêm
 * assinados (`ponte_prova.js`). Conferir só no recomeço deixaria aberta a troca de dono entre um pedido e outro. */
"use strict";
var CEP = window.__adobe_cep__ || null;

/* ⚠️ Com PRAZO: a extensão sobe JUNTO com o Premiere, e um evalScript que nunca responde não pode travar o laço
 * (De Lá Pra Cá, 2026-10-19). Sem prazo no pedido normal: quem tem prazo ali é o serviço (`ponte.PRAZO_S`). */
function noPremiere(expr, prazo) {
  return new Promise(function (ok) {
    var feito = false;
    function fim(r) { if (!feito) { feito = true; ok(r); } }
    if (prazo) { setTimeout(function () { fim("EvalScript error. sem resposta"); }, prazo); }
    try { CEP.evalScript(expr, fim); } catch (e) { fim("EvalScript error. " + e); }
  });
}

var token = "";

function carregarOHost() {
  return CicloProva.lerToken(CEP)
    .then(function (t) {
      token = t;
      return CicloProva.buscarAssinado("/premiere/host.jsx", token);
    })
    .then(function (t) { return noPremiere(t, 10000); })
    .then(function (r) {
      if (String(r).indexOf("EvalScript error") === 0) { throw new Error("o host não carregou: " + r); }
    });
}

function atender() {
  CicloProva.buscarAssinado("/premiere/pedido", token)
    .then(function (t) {
      var p = JSON.parse(t);
      if (!p || !p.expr) { return null; }
      return noPremiere(p.expr).then(function (r) {
        return fetch("/premiere/resposta", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: p.id, r: r })
        });
      });
    })
    .then(atender, function (e) { recusar(e); setTimeout(comecar, 2000); });
}

/* O motivo de não conectar, para o app mostrar (⚙ › Integrações). Só o motivo: nada do token. */
function recusar(e) {
  if (!e || !e.motivo) { return; }
  console.warn("Ciclo Assist: " + e.message);
  fetch("/premiere/ponte/recusou", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ motivo: e.motivo, codigo: e.codigo }) }).catch(function () {});
}

function comecar() {
  carregarOHost().then(atender, function (e) { recusar(e); setTimeout(comecar, 3000); });
}

if (CEP) { comecar(); }
