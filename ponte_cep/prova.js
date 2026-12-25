/* A PROVA de que quem atende a 7824 é o Ciclo Assist (CAD-1, 2026-12-24).
 *
 * ⛔ A ponte obedecia a QUALQUER programa que ocupasse a porta: navegava para a página dele, e o texto dele ia para o
 * `evalScript`. Agora só vale quem sabe o `plugin-token` (0600, sorteado a cada arranque do serviço), lido do DISCO
 * aqui dentro. ⛔ O caminho do token nunca vem do serviço: um impostor apontaria para um arquivo dele.
 *
 * ⚠️ DUAS CÓPIAS IGUAIS: `ponte_cep/prova.js` (a extensão, no disco) e `cicloassist/painel/ponte_prova.js` (a página
 * servida). O loader não pode buscar isto no serviço que ele ainda não conferiu. Um teste confere a igualdade.
 * SHA-256 em JS puro: um caminho só, sem depender de o `crypto.subtle` existir em cada origem e versão do CEP. */
"use strict";
var CicloProva = (function () {
  var K = [], H0 = [];
  (function () {
    function frac(x) { return ((x - Math.floor(x)) * 4294967296) | 0; }
    for (var n = 2; K.length < 64; n++) {
      var primo = true;
      for (var d = 2; d * d <= n; d++) { if (n % d === 0) { primo = false; break; } }
      if (!primo) { continue; }
      if (H0.length < 8) { H0.push(frac(Math.pow(n, 1 / 2))); }
      K.push(frac(Math.pow(n, 1 / 3)));
    }
  })();

  function bytes(x) { return typeof x === "string" ? new TextEncoder().encode(x) : new Uint8Array(x); }

  function sha256(entrada) {
    var b = bytes(entrada), n = b.length, total = ((n + 9 + 63) >> 6) << 6;
    var m = new Uint8Array(total), v = new DataView(m.buffer), w = new Int32Array(64), h = H0.slice();
    m.set(b);
    m[n] = 0x80;
    v.setUint32(total - 8, Math.floor(n / 536870912));
    v.setUint32(total - 4, (n << 3) >>> 0);
    for (var p = 0; p < total; p += 64) {
      var i, a = h[0], c1 = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], q = h[7];
      for (i = 0; i < 64; i++) {
        if (i < 16) { w[i] = v.getInt32(p + i * 4); } else {
          var x = w[i - 15], y = w[i - 2];
          w[i] = (w[i - 16] + w[i - 7] + ((x >>> 7 | x << 25) ^ (x >>> 18 | x << 14) ^ (x >>> 3))
                  + ((y >>> 17 | y << 15) ^ (y >>> 19 | y << 13) ^ (y >>> 10))) | 0;
        }
        var t1 = (q + ((e >>> 6 | e << 26) ^ (e >>> 11 | e << 21) ^ (e >>> 25 | e << 7)) + ((e & f) ^ (~e & g))
                  + K[i] + w[i]) | 0;
        var t2 = (((a >>> 2 | a << 30) ^ (a >>> 13 | a << 19) ^ (a >>> 22 | a << 10))
                  + ((a & c1) ^ (a & c) ^ (c1 & c))) | 0;
        q = g; g = f; f = e; e = (d + t1) | 0; d = c; c = c1; c1 = a; a = (t1 + t2) | 0;
      }
      h[0] = (h[0] + a) | 0; h[1] = (h[1] + c1) | 0; h[2] = (h[2] + c) | 0; h[3] = (h[3] + d) | 0;
      h[4] = (h[4] + e) | 0; h[5] = (h[5] + f) | 0; h[6] = (h[6] + g) | 0; h[7] = (h[7] + q) | 0;
    }
    var r = new Uint8Array(32), rv = new DataView(r.buffer);
    for (var j = 0; j < 8; j++) { rv.setInt32(j * 4, h[j]); }
    return r;
  }

  function hex(b) {
    var s = "";
    for (var i = 0; i < b.length; i++) { s += (b[i] < 16 ? "0" : "") + b[i].toString(16); }
    return s;
  }

  function hmac(chave, texto) {
    var k = bytes(chave), t = bytes(texto);
    if (k.length > 64) { k = sha256(k); }
    var dentro = new Uint8Array(64 + t.length), fora = new Uint8Array(96);
    for (var i = 0; i < 64; i++) { dentro[i] = (k[i] || 0) ^ 0x36; fora[i] = (k[i] || 0) ^ 0x5c; }
    dentro.set(t, 64);
    fora.set(sha256(dentro), 64);
    return hex(sha256(fora));
  }

  function desafio() { return hex(crypto.getRandomValues(new Uint8Array(16))); }

  /* `getSystemPath("userData")` → o arquivo do token. Mac: `~/Library/Application Support`. Windows: `AppData/Roaming`,
   * e a pasta de dados do app mora em `AppData/Local` (`servico/config.pasta`). */
  function caminhoDoToken(cep) {
    var p = String(cep.getSystemPath("userData") || "");
    try { p = decodeURI(p); } catch (e) { /* veio sem codificar */ }
    p = p.replace(/^file:\/\//, "").replace(/\\/g, "/").replace(/\/+$/, "");
    if (/^\/?[A-Za-z]:\//.test(p)) {
      p = p.replace(/^\//, "");
      if (!/\/Roaming$/i.test(p)) { return ""; }
      p = p.replace(/\/Roaming$/i, "/Local");
    }
    return p.charAt(0) === "/" || /^[A-Za-z]:\//.test(p) ? p + "/CicloAssist/plugin-token" : "";
  }

  /* A reserva: o ExtendScript lê o mesmo arquivo. ⚠️ O `window.cep` na página NAVEGADA nunca foi medido (o
   * `__adobe_cep__` foi: banco, painel-servido-e-identidade.md §2), e o `%LOCALAPPDATA%` pode ter sido mudado de lugar.
   * O texto é NOSSO e fixo: nada do serviço entra nele. */
  var LER_NO_HOST = '(function(){try{var w=$.os.indexOf("Windows")===0;'
    + 'var p=w?$.getenv("LOCALAPPDATA"):Folder.userData.fsName;if(!p){return "";}'
    + 'var f=new File(p+"/CicloAssist/plugin-token");f.encoding="UTF-8";if(!f.open("r")){return "";}'
    + 'var t=f.read();f.close();return t;}catch(e){return "";}})()';

  function limpo(t) { t = String(t || "").trim(); return /^[0-9a-f]{64}$/.test(t) ? t : ""; }

  function recusa(motivo, texto, codigo) {
    var e = new Error(texto);
    e.motivo = motivo;
    e.codigo = codigo || 0;
    return e;
  }

  /* O token, relido do disco a cada vez (o serviço sorteia outro a cada arranque). Sem ele a promessa FALHA com o
   * motivo; nunca devolve vazio, para ninguém seguir sem prova. `codigo`: o erro do `cep.fs` (-1 = não há `cep.fs`). */
  function lerToken(cep) {
    var codigo = -1, t = "";
    try {
      var fs = window.cep && window.cep.fs, c = caminhoDoToken(cep);
      if (fs && c) {
        var r = fs.readFile(c);
        codigo = r.err;
        t = r.err === 0 ? limpo(r.data) : "";
      }
    } catch (e) { codigo = -2; }
    if (t) { return Promise.resolve(t); }
    return new Promise(function (ok, falhou) {
      function fim(r) {
        var lido = limpo(r);
        if (lido) { ok(lido); } else {
          falhou(recusa("token", "não consegui ler o plugin-token do Ciclo Assist (cep.fs: " + codigo + ")", codigo));
        }
      }
      setTimeout(function () { fim(""); }, 10000);
      try { cep.evalScript(LER_NO_HOST, fim); } catch (e) { fim(""); }
    });
  }

  /* Uma resposta ASSINADA do serviço: devolve o texto, ou falha ANTES de alguém o avaliar. O desafio é novo a cada
   * pedido, então resposta guardada não serve de novo; e a assinatura cobre o caminho e o corpo inteiro. */
  function buscarAssinado(caminho, token) {
    var d = desafio();
    return fetch(caminho + "?desafio=" + d, { cache: "no-store" }).then(function (r) {
      if (!r.ok) { throw new Error("HTTP " + r.status); }
      return r.arrayBuffer().then(function (corpo) {
        if (r.headers.get("X-Ciclo-Prova") !== hmac(token, "ponte\n" + caminho + "\n" + d + "\n" + hex(sha256(corpo)))) {
          throw recusa("prova", "quem atende a porta não provou ser o Ciclo Assist");
        }
        return new TextDecoder("utf-8").decode(corpo);
      });
    });
  }

  return { sha256: function (x) { return hex(sha256(x)); }, hmac: hmac, desafio: desafio, recusa: recusa,
           caminhoDoToken: caminhoDoToken, lerToken: lerToken, buscarAssinado: buscarAssinado };
})();
