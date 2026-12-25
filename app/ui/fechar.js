/* A pergunta ao fechar com trabalho em andamento. O Rust diz o que está rodando; aqui só se mostra e se escolhe. */
"use strict";
var el = function (id) { return document.getElementById(id); };
var ponte = window.__TAURI__ && window.__TAURI__.core;

function escolher(fechar) {
  el("fechar").disabled = el("ficar").disabled = true;
  ponte.invoke("fechar_escolha", { fechar: fechar });
}
el("fechar").addEventListener("click", function () { escolher(true); });
el("ficar").addEventListener("click", function () { escolher(false); });
document.addEventListener("keydown", function (e) { if (e.key === "Escape") escolher(false); });

function pintar(trabalhos) {
  var lista = el("lista");
  lista.textContent = "";
  trabalhos.forEach(function (t) {
    var li = document.createElement("li");
    li.textContent = t;
    lista.appendChild(li);
  });
  var acabou = !trabalhos.length;
  el("titulo").textContent = acabou ? "O trabalho terminou" : "Há trabalho em andamento";
  el("detalhe").textContent = acabou ? "Já pode fechar sem perder nada."
    : "Fechar agora interrompe, e o que ainda não terminou se perde.";
  el("fechar").textContent = acabou ? "Fechar" : "Fechar assim mesmo";
}

function perguntar() {
  ponte.invoke("fechar_trabalhos").then(pintar).catch(function () {})
    .finally(function () { setTimeout(perguntar, 2000); });
}
perguntar();
