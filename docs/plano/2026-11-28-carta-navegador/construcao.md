# O navegador da Carta (opção C): o plano da construção (2026-11-28)

Página: https://claude.ai/artifact/QwNegSFWCq8vtK4K32J8we. Decisão do autor: **opção C** — a tabela da bin em cima (colunas escolhidas e salvas por bin) e o painel de abas embaixo
(**Identidade · Arquivos · Metadados · Markers · Histórico**). Esboço: https://claude.ai/artifact/4QH12WGy3wYjWKs9XftnoQ
(cópia: `index.html` nesta pasta); as decisões anteriores: `plano.md`. Nada de código até o autor aprovar este plano.

## O que entra (os pedidos do autor, 26–28/11)

1. **A moldura:** Locais na lateral (volumes e favoritos), colunas que andam para a direita (no molde do Job Manager do
   Baselight e do Finder), a barra de caminho embaixo das colunas. Substitui a árvore de hoje.
2. **A tabela (C):** colunas escolhidas e salvas por bin; seleção de uma ou mais linhas (clique, Shift, Cmd/Ctrl) que
   só ACENDE as linhas (sem redesenhar: o defeito corrigido em `2fa58e8`).
3. **Os referenciados agrupados:** com "Mostrar clipes referenciados" ligado, timeline/subclipe/multicam/nest viram um
   grupo que abre e fecha; o que eles usam aparece embaixo com RECUO (20 px por nível, guia vertical); o indicador de
   carregamento ao lado do interruptor.
4. **Identidade** = o resumo do selecionado. **Arquivos** = os arquivos que compõem o item ou a seleção: as formas de
   cada mídia (original, convertido, gerenciada do MC) com codec, resolução, TC inicial, estado (aqui, medido; nas
   outras máquinas, pelo diário delas) e caminho.
5. **Relinkar mídia** e **Adicionar referência**, em LOTE (uma pasta, e o programa casa tudo, como o Conformar) — e
   também PONTUAIS: o editor seleciona uma ou mais mídias (ou formas) na aba Arquivos e a ação vale só para elas.
6. **A referência forçada:** o editor indica, para UMA mídia, o arquivo certo (ex.: os sons da PRODUCAO-A com o
   caractere perdido no nome). A referência antiga, com o nome errado, NÃO se perde: a indicada entra AO LADO, marcada
   como indicada pelo editor. As provas são cruzadas (a duração antes de todas) para o programa não aceitar uma mídia
   totalmente errada.
7. **A escala:** uma timeline traz centenas de mídias; uma produção, milhares. O resumo vem antes da lista, uma linha
   por mídia que abre nas formas, a lista desenha só o que está à vista e o serviço manda em páginas.

## O relink automático (o editor só vê o botão)

1. **Só o que está offline aqui** e faz parte da seleção (ou do item inteiro, sem seleção).
2. **Só a forma que esta máquina usa**, decidida nesta ordem: a forma que esta máquina já teve dessa mídia (o diário da
   máquina) → a forma que os vizinhos da seleção usam aqui → o destino (NLE do editor = convertido; sessão do colorista =
   original) → só no empate, uma pergunta em palavras de editor ("os originais da câmera" / "os convertidos para editar").
3. **O mesmo caminho em outro volume** antes de qualquer busca: a Carta guarda volume + caminho relativo, então um HD
   com outro nome resolve só com `stat`. Medido na PRODA: 20 das 22 offline voltam assim.
4. **O resto, a busca numa pasta** que só abre o que pode ser aquela forma (as extensões e a faixa de tamanho da forma
   procurada) e casa pela identidade com o casador do Conformar (`media/matcher_masters`: caminho, UMID, nome, reel,
   TC, duração, imagem). Empate é do editor: a janela de conflito que já existe (`2026-11-22-janela-de-conflito`).
5. **Grava** um fato `forma` novo para esta máquina (o diário só acrescenta: o caminho antigo fica no histórico).

## A referência forçada: as provas

Reaproveita `relink_manual.validar` (o Conformar) e as provas do casador (`matcher_masters._provas`, `_portao_tc`,
`_passa_na_duracao`), em três níveis:

| nível | quando | o que acontece |
|---|---|---|
| **recusa** | o impossível: o arquivo é mais curto que o trecho que as timelines da Carta usam (tolerância de 2 quadros); tipo trocado (a mídia é imagem e o arquivo não tem vídeo, ou é som e não tem áudio); falta um canal de som usado | não grava; diz o porquê e o que fazer |
| **confirma** | a divergência forte: a duração do arquivo difere da duração da mídia (a identidade) além da tolerância; o TC real difere; a taxa difere; o número de canais difere | mostra as provas lado a lado (o número de cada uma) e pede "É esta mesmo"; gravada, fica marcada "indicada com diferença" |
| **aceita** | as provas batem (ou não se sabe uma delas: "não medido" nunca é aprovação nem recusa) | grava, marcada "indicada pelo editor" |

- O fato gravado: `forma` com `por: "indicada pelo editor"`, as `provas` (cada critério: bate / não bate / não medido,
  com o número), a máquina e a hora. A forma antiga continua; a lista mostra as duas, a indicada primeiro.
- Os nomes: a mídia continua com o nome que tinha na origem (é o que os NLEs conhecem); a forma indicada mostra o nome
  do arquivo dela. Ver "Decisões pendentes".

## As etapas da construção (cada uma útil sozinha, cada uma provada)

| # | etapa | o que entrega | prova |
|---|---|---|---|
| 5.1 | **O serviço do navegador**: locais (volumes montados e favoritos salvos), colunas (pastas, com a Carta reconhecida pela `.carta/` e os sub-projetos), a lista da bin em PÁGINAS com os grupos (os filhos sob demanda, ao abrir o grupo); e "quais mídias estão abaixo desta pasta" (a pergunta da busca pela Carta, `../2026-11-28-carta-busca-e-analise/proposta.md`), num índice que se reconstrói das Cartas | as rotas novas, sem mudar a janela | testes do serviço; uma Carta sintética de 5.000 mídias do laboratório (a página e o abrir de um grupo medidos) |
| 5.2 | **A janela nova** (C): Locais, colunas, barra de caminho, a tabela com colunas por bin, a seleção que só acende, os grupos com recuo, o indicador | a janela de hoje trocada | pilotando: fotos na PRODA (a timeline aberta, um subclipe aberto, ligar e desligar os referenciados); `node --check` e os testes do painel |
| 5.3 | **O painel de abas**: Identidade (resumo) e Arquivos (resumo que filtra, uma linha por mídia com as formas, a lista virtual, a seleção de linhas); Metadados, Markers e Histórico com o que já existe | ver as formas e o estado por máquina | a PRODA: 110 mídias, 115 formas, 22 offline aqui; o estado de outra máquina pelo diário do Windows |
| 5.4 | **O relink automático em lote** (`carta/relink.py`): o escopo, a forma pela máquina, o mesmo caminho em outro volume, a busca filtrada na pasta, o casador, a janela de conflito, o fato gravado | "Relinkar mídia" sem o editor indicar nada | a PRODA: os 20 pelo outro volume sem varrer; um lab com HD "renomeado" e uma pasta com originais e convertidos misturados (só a forma certa aberta) |
| 5.5 | **O pontual**: Relinkar e Adicionar referência só para as linhas selecionadas | a ação numa mídia ou em poucas | o lab: 3 mídias escolhidas, as outras intocadas |
| 5.6 | **A referência forçada** com as provas em três níveis | os sons da PRODUCAO-A com o nome certo, sem perder a referência antiga | os sons do caractere perdido (o "Flüssigkeiten", o "Car…", o "PATÃO") indicados; um arquivo errado de propósito recusado (mais curto) e outro que pede confirmação (duração diferente) |
| 5.7 | **O Windows** | a mesma janela e o mesmo relink lá | a suíte e a janela no Windows (a matriz de plataforma: volumes por letra, rótulo do disco) |

Ordem proposta: 5.1 → 5.2 → 5.3 (a janela fica útil e trocada) → 5.4 → 5.5 → 5.6 → 5.7.

## O que se reaproveita

- `carta/vista.py` (as linhas e os referenciados), `carta/miniatura.py`, o diário por máquina (`registro/*.jsonl`,
  fato `forma` com `volume` e `relativo`), `midia/identidade.impressao` (a impressão rápida).
- O casador e a janela de conflito do Conformar; `relink_manual.validar` e `sondar`.
- O desenho do painel de hoje (cores, interruptor, cartões de importar, o pop-up do MC) — a moldura muda, o resto fica.

## Decisões pendentes

1. **Duração divergente na referência forçada:** pedir confirmação (proposta) ou recusar acima de um limite.
2. **O nome:** a mídia mantém o nome da origem e a forma indicada mostra o do arquivo (proposta), ou a mídia passa a se
   chamar pelo arquivo indicado.
3. **As colunas de cada bin:** salvas na própria pasta da bin, iguais para todas as máquinas e editores (proposta), ou
   por máquina.
4. **O relink pelo outro volume:** religar direto, sem perguntar (proposta), deixando a pergunta só para a pasta.
5. **Os grupos ao abrir a bin:** a timeline aberta e os subclipes fechados (proposta), ou tudo fechado.
6. **As abas Metadados e Markers** antes das etapas 6 e 7: mostrar já, com o aviso (proposta), ou só quando houver dado;
   e Markers × Notas.

## ✅ Decidido (autor, 2026-11-28): valem as propostas

1. Duração divergente na referência forçada: **pede confirmação** (mais curta que o trecho usado: recusa).
2. O nome: a mídia **mantém o nome da origem**; a forma indicada mostra o do arquivo.
3. As colunas de cada bin: **salvas na própria pasta da bin**, iguais em todas as máquinas.
4. O relink pelo outro volume: **religa direto**, sem perguntar; a pergunta fica só para a pasta.
5. Ao abrir a bin: **a timeline aberta e os subclipes fechados**.
6. As abas Metadados e Markers: **mostrar já, com o aviso**; o nome fica **Markers**.

## As medições (autor, 2026-11-28)

A primeira medida de cada etapa é no **SSD (SSD)**: rápida, e lento ali já é sinal vermelho. Validado, mede-se
de novo no **V-001**, o HD lento — o piso, para comparar os tempos de leitura.

## Feito (2026-11-28)

- **5.1** o serviço; **5.2** a janela nova; **5.3** o painel de abas — provados pilotando na PRODA (handoff de 28/11).
- Medidas (5.000 mídias): SSD 1ª leitura 2,9 s · V-001 4,0 s · ⛔ NAS 227 s (o SMB abre cada arquivo em ~13–18 ms, sem
  cache). A Carta numa pasta de rede pede um índice num arquivo só: decisão do autor (cartão no quadro).

## Feito: a 5.4 (2026-11-28, Mac)

`cicloassist/carta/relink.py` + "Relinkar mídia" no resumo da aba Arquivos (rotas `/carta/relink` e
`/carta/relink/escolher`). A ordem: o escopo (a forma desta máquina offline aqui) → a forma (a que esta máquina usava → a
única conhecida → a dos vizinhos online → o `destino` → a PERGUNTA, em palavra de editor) → o mesmo relativo em cada
volume (religa direto; impressão gravada tem de bater; cópias idênticas viram uma; dois diferentes = empate) → na pasta:
a cópia (tamanho + impressão), o MESMO NOME + o casador, e o casador geral só nos arquivos com a extensão e a faixa de
tamanho (0,2–5×) da forma → o fato `forma` novo (agora com `tamanho`) e o `tirar` do vínculo antigo DESTA máquina.
O casador do `anexar` virou `anexar.casar` (o mesmo para os dois). O `anexar` deixou de descer em pasta oculta.

- **Prova (cópia da PRODA com o NAS "renomeado" no diário,** `9 SAIDAS DOS APPS/_CICLO ASSIST/2026-11-28 RELINK 5.4 PRODA
  HD RENOMEADO`**):** 22 de 22 offline religadas sem varrer (20 pelo SSD, 2 pelo nas), 0,8 s (4,0 s na 1ª,
  calculando as impressões pelo SMB); a aba Arquivos depois: 109 online, 0 offline. Três com o caminho perdido de vez,
  pasta `Avid MediaFiles/MXF` (2.418 MXF): 3 de 3 pelo mesmo nome + UMID, 0,3–0,5 s.
- **Testes:** `tests/test_carta_relink.py` (13: volume, impressão que não bate, relativo de fora, a forma pela máquina, a
  pergunta e o destino, os vizinhos, dois volumes, escolher, a pasta com originais e convertidos misturados e `.sync/`,
  as rotas, o `anexar` sem pasta oculta). Suíte 2147/39.
- ✅ PILOTADO (28/11 noite; fotos 01–27 em `9 SAIDAS DOS APPS/_CICLO ASSIST/2026-11-28 RELINK 5.4 FOTOS`, na cópia
  `2026-11-28 RELINK 5.4 JANELA`): o 11-01-01 sozinho → a PERGUNTA ("os originais da câmera" / "a mídia do Media
  Composer") → 1 religada pelo outro volume → "Procurar numa pasta…" → o seletor → `Avid MediaFiles/MXF` → Online 2,
  Offline 0. A timeline: 22 religadas pelo outro volume (Online 107) → a pasta → 2 religadas → Online 109, Offline 0, o
  botão apagado. Corrigidos na hora: a pergunta vinha com uma opção MARCADA (palpite) — agora nenhuma, e Relinkar sem
  escolher diz "escolha uma das formas"; o singular ("1 mídia… onde ela está").
- ⬜ O EMPATE não foi pilotado (a PRODA não tem um empate de verdade): só pelos testes.
- ⬜ O empate do relink não fica guardado (fechou o diálogo, pede-se o relink de novo); a janela de conflito com o quadro
  ao lado (`2026-11-22-janela-de-conflito`) continua proposta.

## Feito: a 5.5 (2026-11-28, Mac)

O PONTUAL e o "Adicionar referência". Na aba Arquivos a linha da MÍDIA também se seleciona (clique, Shift, Cmd); com
linhas selecionadas os botões dizem "Relinkar as 3 selecionadas" / "Adicionar referência às 3", e só elas entram:
- **Relinkar** (`relinkar(…, formas_pedidas={mídia: [formas]})`): a linha da mídia = o programa escolhe a forma, como
  no lote; a linha de uma FORMA = vale a que o editor apontou (passa por cima da "que esta máquina usava"; nunca a
  pergunta). O escopo (ids + formas) acompanha a pergunta e o "Procurar numa pasta…" (a lista se relê no meio).
- **Adicionar referência** (`relink.adicionar`, rota `/carta/referencia/adicionar`): qual forma (nenhuma marcada) → o
  seletor de pasta → só as extensões possíveis; primeiro os arquivos com o NOME da mídia (ou o prefixo, na OP-Atom), e o
  casador do `anexar` decide; o resto da pasta só para quem sobrou. Acréscimo: nada sai. ⛔ Sem o manifesto de conversão
  aqui: ele acrescenta forma a mídias fora da seleção.
- **Prova (cópia `9 SAIDAS DOS APPS/_CICLO ASSIST/2026-11-28 PONTUAL 5.5`):** 3 de 22 offline escolhidas → 3 religadas
  em 0,12 s, e o diário das outras 107 igual ao de antes; 5 mídias sem referência, 3 escolhidas, pasta `Avid
  MediaFiles/MXF` (2.418 MXF) → 3 adicionadas pelo UMID em 0,57 s, as 2 outras seguem sem nada. Testes
  `tests/test_carta_relink.py` (17). Suíte 2152/39.
- ✅ PILOTADO (28/11 noite, fotos 01–20 em `9 SAIDAS DOS APPS/_CICLO ASSIST/2026-11-28 PONTUAL 5.5 FOTOS`): 3 mídias
  selecionadas (clique + Shift) → "3 religadas", offline 19 → 16 e o diário com exatamente 3 formas + 3 "tirar"; a
  a008 C008 (sem referência) selecionada → Adicionar referência → "a mídia do Media Composer" → `Avid MediaFiles/MXF` →
  "1 adicionada" pelo UMID, 1 linha no diário, a C010 intocada. Achados e corrigidos na hora: (1) os rótulos que cresciam
  com a seleção quebravam a barra e a lista descia 29 px (o Shift+clique caía na linha errada) — rótulo fixo, a conta num
  texto curto, a barra sem quebra; (2) ⛔ o arrasto para fora que ficava ARMADO depois de um clique simples na timeline
  (`docs/conhecimento/painel-arrasto-e-abas.md`); (3) plurais.

## Feito: a 5.6 por código (2026-11-28, Mac) — a janela ainda sem pilotar

`relink.provas` / `relink.indicar` + rota `/carta/referencia/indicar` + botão "Indicar arquivo…" na aba Arquivos (só com
UMA mídia selecionada; a forma pré-marcada só quando não é palpite). Níveis: RECUSA (tipo trocado; mais curto que o trecho
que os itens/timelines da Carta usam, `_uso_da_midia`, 2 quadros de tolerância; falta o canal usado) · CONFIRMA (duração,
TC, taxa, nº de canais; "É esta mesmo" → `confirmar`) · ACEITA. A forma entra AO LADO (nada sai), `por` = "indicada pelo
editor" / "indicada com diferença", e um fato `provas` registra os números. A indicada aparece primeiro na aba Arquivos.
- Testes (5 novos em `tests/test_carta_relink.py`): aceita com a antiga intacta; recusa o curto e o sem vídeo; confirma
  a diferença e grava com `confirmar`; recusa o som sem o canal usado; a rota. Suíte 2157/39.
- Medido nos sons reais da PRODUCAO-A (`1 PRODUCOES/PRODUCAO-A/MIDIAS/AUDIO RECRIADO DO AVID`): "69 Chemisches…
  Flüssigkeiten" e "PATÃO DRONE" → o WAV certo bate em tipo, trecho usado e duração; o TC do WAV não é lido (BWF
  `time_reference`: "não medido"). 🐞 corrigido: a OP-Atom guarda 1 canal por arquivo (`canais_de_som` = [1]) e as trilhas
  em `identidade.trilhas.audio` (2) — sem isso o WAV de 2 canais dava "não bate".
- ✅ PILOTADO (2026-11-29, Mac; fotos em `9 SAIDAS DOS APPS/_CICLO ASSIST/2026-11-28 INDICAR 5.6 FOTOS`), na cópia
  `2026-11-28 PONTUAL 5.5`, mídia "69 Chemisches…", forma "mídia original": (1) Fast_Depart = "Indicar arquivo:
  recusado" com a tabela (trecho usado 49,8 s × 5,3 s; duração e canais não batem; TC "não medido") — foto 25c;
  (2) 39 Female Breathing = "confira" só pela duração (1 min 00,7 s × 1 min 41,1 s), Cancelar — foto 27c; (3) o WAV
  certo = "indicado … (indicada pelo editor); a referência antiga continua": a mídia com as DUAS formas (Media Composer
  offline intacta + original online), contadores Online 92→93, Offline 16→15, "original 1" — fotos 29c e 30.
- 🐞 ACHADO e CONSERTADO na pilotagem: com o seletor aberto mais de 60 s a janela dizia "Não consegui falar com o
  serviço" e a escolha se perdia (o `fetch` do WKWebView desiste com o pedido ocioso há 60 s; medido: 7 s ✅, 65 s ⛔).
  Conserto para TODAS as rotas que abrem o seletor (11): `@rota(paciente=True)` manda o cabeçalho e um espaço a cada
  15 s até o JSON (`http._com_paciencia`; `tests/test_rota_paciente.py`, 4). Remedido: 65 s ✅ (foto 35c). Suíte
  2161/39. Banco: matriz de plataforma (`0ff49d5`).
- ⬜ Achados menores: (a) depois do aceite a seleção da linha cai (o "Indicar arquivo…" fica cinza até clicar de novo);
  (b) nomes com acento vieram da importação como UTF-8 lido em Latin-1 ("FlÃ¼ssigkeiten", "PATÃ\x83O DRONE") — está
  GRAVADO assim na Carta (`Montagem.cartabin`), é defeito da importação, não da janela.


## Pedidos do autor na janela (2026-11-29, Mac) — pilotados

Desmarcar (vazio ou Esc), Shift/Cmd como o sistema, a aba Arquivos (Tipo de mídia original/convertida/OP-Atom, Filtro ▾ com
caixas, busca nas colunas à vista, Colunas ▾ e larguras nesta máquina, duplo clique ordena, largura do painel) e o menu da
navegação (ocultar + ordem das pastas: nome A–Z/Z–A, modificação, criação). Fotos: `2026-11-29 ARQUIVOS E NAVEGACAO FOTOS`.
Suíte 2162/39. ⬜ Windows na 5.7.
