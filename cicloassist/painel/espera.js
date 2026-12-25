/* A JANELA DE ESPERA (2026-11-29): pergunta a cada 400 ms a tarefa em espera (`/carta/tarefa/espera`) e pinta o título,
   a etapa com "N de M", a barra (sem total: o brilho que anda — nada de 0 % parado) e o relógio; "sem avançar há N s"
   em âmbar depois de 10 s parada. Quem a abre e fecha é o executável (`--espera`/`--espera-fim`). */
(function () {
  "use strict";
  var PARADA_S = 10;
  var $ = function (id) { return document.getElementById(id); };
  var NOTA = $("nota").textContent;

  /* ⛔ (2026-12-24) SEM tarefa por um tempo: a espera acabou e o `--espera-fim` se perdeu (ele e o `--espera` são dois
     processos, e num passo curto chegam trocados). A janela dizia "trabalhando" para sempre; agora diz que terminou.
     ⚠️ A página não consegue FECHAR a janela (sem ponte com o Tauri): quem fecha é o executável. */
  var SEM_TAREFA_MS = 3000, semDesde = 0;
  function terminou() {
    document.body.classList.remove("erro", "parada");
    $("titulo").textContent = "Terminado";
    $("relogio").textContent = "";
    $("etapa").textContent = "O programa já voltou a atender.";
    $("etapa").title = "";
    $("trilho").classList.remove("sem-total");
    $("trilho").firstChild.style.width = "100%";
    $("nota").textContent = "Pode seguir trabalhando.";
  }

  function pintar(t) {
    if (!t) {
      semDesde = semDesde || Date.now();
      if (Date.now() - semDesde >= SEM_TAREFA_MS) { terminou(); }
      return;
    }
    semDesde = 0;
    // ⭐ o ERRO (`andamento.avisar_erro`, 2026-12-09): o motivo na frente do editor, sem barra; some sozinha em ~20 s
    var erro = t.estado === "erro";
    document.body.classList.toggle("erro", erro);
    if (erro) {
      $("titulo").textContent = "⚠️ " + (t.titulo_da_espera || t.titulo || "Não deu certo");
      $("relogio").textContent = "";
      $("etapa").textContent = t.motivo || "erro sem motivo";
      $("etapa").title = t.motivo || "";
      $("nota").textContent = "O que já tinha entrado ficou no projeto. O detalhe está na Carta. Esta janela some sozinha.";
      return;
    }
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
