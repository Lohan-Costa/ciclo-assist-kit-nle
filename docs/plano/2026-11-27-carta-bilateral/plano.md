# A Carta bilateral: os três NLEs mandam e recebem (plano, 2026-11-27)

Página: `index.html` desta pasta (publicada; o endereço no handoff).

## O pedido (autor, 2026-11-27)

> "Precisamos que a Carta comece a funcionar bilateralmente. Não deve importar quem envia ou quem recebe: os 3 NLEs devem
> conseguir importar e exportar para ela livremente. A exceção é o Baselight, que só recebe dela, não precisa, por
> hora, exportar para a Carta."

## Onde está hoje

| | mandar PARA a Carta | receber DA Carta |
|---|---|---|
| Media Composer | ✅ mídia (por master, `anexar.mandar_do_avid`) e timeline (item `sequencia` da bin) | ⬜ **C4**: `/carta/entregar` recusa o MC |
| Premiere | ✅ mídia, merged, multicâmera, subclipe (`/carta/mandar` + o `.prproj` salvo) · ✅ **timeline** (C3, 2026-12-10: Premiere → Carta → Premiere 27/27 na "cena 04", `28bec003`; ✅ a perna Carta → MC 27/27 em 10/12 (`95333b70`); ⬜ o arrasto da bin; plano `docs/plano/2026-12-10-c3-timeline-do-premiere/`) | ✅ `entrega_prproj` / `importar_premiere` |
| Resolve | ⬜ | ⬜ (o Magic Link do Conformar, `*.carta.json`, é outro formato: MC → Resolve sem a Carta Aberta) |
| Baselight | — (não precisa, decisão do autor) | ✅ `entrega_baselight` |

## O desenho: a Carta usa os escritores e leitores que o Conformar já tem

A entrega ao Premiere já é assim: o item `sequencia` da Carta vira a lista de segmentos (`timeline.trilhas_de_segmentos`)
e o escritor escreve. O Conformar sabe ESCREVER bin do MC (`avb_export`, a rota Premiere → Avid `prproj_avid.montar`) e
DRT do Resolve (`motor/drp/writer.py`), e LER bin, AAF, `.prproj`. Falta o leitor do Resolve para a Carta.

- **Carta → MC (C4).** A sequência da Carta → segmentos → a montagem da rota Premiere → Avid (masters linkados pelo
  MC, "linka o primeiro, injeta os irmãos"; o não achado OFFLINE à vista), com a forma pedida (OP-Atom quando a Carta a
  tem nesta máquina; senão o original/convertido linkado). Velocidade, rampa, congelado, transição, Resize/PIP e o som
  pelo que a rota prproj já traduz.
- **Carta → Resolve.** Segmentos → DRT (o escritor do Conformar, que já leva rampa, cor do MC, títulos) → `ImportTimeline`
  pela API, com a mídia no Media Pool antes ("mídia primeiro, timeline depois", banco `resolve-scripting`).
- **Resolve → Carta.** A timeline aberta lida pela API (itens, entradas, velocidade, sizing) ou por um DRT/AAF
  exportado pela API — medir qual dá mais fiel; a mídia pelos caminhos do Media Pool (`arquivos_do_pool`).
- Os vínculos (forma `original`/`trabalho`/`avid`), a relação e o mapa valem igual nos três.

## A ordem (cada etapa útil sozinha)

1. **C4 — Carta → MC**, provada com a C07 do Premiere ("abre no MC online, corte a corte") e com os casos do
   laboratório (B30 cortes e som, B32 velocidade, B34 rampas, os dissolves).
2. **Carta → Resolve**, os mesmos casos.
3. **Resolve → Carta**, os mesmos casos, e a volta: Resolve → Carta → MC e → Premiere idênticos.
4. **A matriz completa**: cada sentido × caso na matriz de cobertura do quadro; Windows depois.
5. **As tarjas** (`docs/plano/2026-11-27-tarjas/`) correm por cima: o tráfego de lá passa a ser pela Carta nos dois
   sentidos.

## Como o editor recebe (autor, 2026-11-27, noite)

> "O usuário consegue puxar do painel da Carta Aberta para dentro de uma bin? Esse seria o ideal. Deixamos a opção
> 'Importar para o Media Composer': um pop-up perguntando se quer alguma bin específica ou uma nova."

- **O ideal: ARRASTAR da janela da Carta para a bin do MC.** Hoje a janela só RECEBE arrasto (`arrasto_mac.rs`,
  `arrasto_win.rs`); nunca iniciou um. Medido no banco: arquivo do Finder solto na bin = link AMA ✅; o que o MC põe no
  próprio arrasto (o MobID num XML `application/x-dnditemdata`, `local="true"`; no Windows os MIME viram formatos OLE) —
  `plugins/avid-panel-sdk/arrastar.md`. O sentido janela → bin: **nunca medido**. Spike (Mac primeiro, MC 25.12):
  - **S1** — o payload do PRÓPRIO MC: a sequência escrita por nós numa bin oculta aberta pela API, e o arrasto com o XML
    do MobID dela solto na bin de destino. Se o MC tratar como arrasto entre bins, ele COPIA a sequência para lá — o mais
    nativo de todos.
  - **S2** — um ARQUIVO `.avb` (a entrega pronta) solto na bin: o que o MC faz (abre a bin? copia o conteúdo? recusa?).
  - **S3** — um AAF solto na bin (importa; risco do modal que congela a API).
  Vale o primeiro que funcionar, nos dois sistemas.
  **MEDIDO (2026-11-27, Mac, MC 25.12; `spikes/arrasto_para_bin/`; banco `arrastar.md`):** S1 ❌ (o XML do MobID vindo
  de outro processo é recusado; os JSON nem saem, o UTI com "+" é inválido); S2 ❌ (o `.avb` é aceito no gesto e
  ignorado); **S3 ✅ (o AAF entra PARA DENTRO da bin onde se soltou, sequência + masters, sem modal)**. ⇒ o arrasto da
  Carta para a bin é um AAF escrito na hora; depois do soltar, esconder os masters online (a regra da bin). E a API tem
  `CopyBinItems`/`MoveBinItems` — o botão pode escrever numa bin nossa e COPIAR para a escolhida, sem fechar a do editor.
  ✅ **O AAF como ENVELOPE (decisão do autor; PROVADO no MC 25.12 Mac, `spikes/arrasto_para_bin/envelope.py`):** o AAF
  mínimo (sequência vazia com um nome-senha) solto na bin → acha-se a bin pelo NOME (o MC dá MobID novo) → `CopyBinItems`
  da sequência completa e dos masters → `MoveBinItems` do envelope para a bin do app → `SetMobInfo` tira o ".Copy.01" →
  `CloseBin`/`user_placed=False`/`OpenBin` esconde os masters online. Na Record: online, com o Resize. ⛔ `mob_id` em LISTA
  (texto solto = "Completed" sem fazer nada).
- **A garantia: o botão "Importar para o Media Composer"** com um pop-up: **uma bin do projeto** (a lista vem da API,
  `bins()`) **ou uma bin nova** (nome sugerido = o da timeline). Bin existente: CloseBin → escrever ao lado → OpenBin (a
  regra das bins do editor, UID preservado). O mesmo par (arrastar / botão com a escolha da bin) para o Premiere (bin do
  projeto) e o Resolve (bin do Media Pool).

## O que fica à vista na bin (autor, 2026-11-27, noite)

| o que chega | Media Composer | Premiere | Resolve |
|---|---|---|---|
| **timeline** | a sequência à vista; os masters na MESMA bin, OCULTOS os online e À VISTA só os offline | igual, os masters numa PASTA oculta junto da timeline (o Premiere tem "oculto" na bin) | tudo à vista (não há oculto); as mídias numa SUBPASTA, para organizar |
| **mídia solta** (o editor arrastou mídias) | todas à vista | todas à vista | todas à vista |
| **item composto** (subclipe, multicâmera, group, merged) | só o item à vista; as mídias que o compõem ocultas | idem | o item à vista; as mídias na subpasta |

- MC: o oculto da bin já é usado pelo Conformar (a `_SEQ` com os masters ocultos; banco `avb/escrita.md`).
- ⬜ Premiere: **a medir** — o que o `.prproj` grava num item oculto e se a API (ExtendScript/QE) o liga; o banco não
  tem nada sobre isso.
- Resolve: sem oculto, confirmar pela API do 21 (`get_whats_new`) antes de dar por certo.

## Em aberto

- (nada pendente do autor neste plano)
