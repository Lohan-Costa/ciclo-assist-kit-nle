/* A JANELA DE ESPERA (2026-11-29): pergunta a cada 400 ms a tarefa em espera (`/carta/tarefa/espera`) e pinta o título,
   a etapa com "N de M", a barra (sem total: o brilho que anda — nada de 0 % parado) e o relógio; "sem avançar há N s"
   em âmbar depois de 10 s parada. Quem a abre e fecha é o executável (`--espera`/`--espera-fim`). */
(function () {
  "use strict";
  var PARADA_S = 10;
  var $ = function (id) { return document.getElementById(id); };
  var NOTA = $("nota").textContent;

  function pintar(t) {
    if (!t) { return; }
    var parada = t.estado === "andando" && t.parada_ha > PARADA_S;
    document.body.classList.toggle("parada", parada);
    $("titulo").textContent = t.titulo_da_espera || t.titulo || "A Carta está trabalhando";
    $("relogio").textContent = Math.round(t.segundos) + " s";
    var etapa = $("etapa");
    etapa.textContent = t.etapa || "trabalhando…";
    if (t.de > 1) {
      var b = document.createElement("b");
      b.textContent = " " + t.feito + " de " + t.de;
      etapa.appendChild(b);
    }
    var tr = $("trilho"), com = t.de > 1 && t.fracao != null;
    tr.classList.toggle("sem-total", !com);
    tr.firstChild.style.width = com ? Math.max(2, Math.round(t.fracao * 100)) + "%" : "";
    $("nota").textContent = parada ? "sem avançar há " + Math.round(t.parada_ha) + " s — o Premiere pode estar com um diálogo aberto"
                                   : NOTA;
  }

  function perguntar() {
    fetch("/carta/tarefa/espera", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
      .then(function (r) { return r.json(); })
      .then(function (r) { if (r && r.ok) { pintar(r.tarefa); } }, function () {})
      .then(function () { setTimeout(perguntar, 400); });
  }
  perguntar();
})();
