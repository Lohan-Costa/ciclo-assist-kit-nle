# O cadeado da Carta — proposta v2 (2026-11-29)

Página: https://claude.ai/artifact/6dWwnJu7UEPGz1jXjb7MjC (o `index.html` ao lado). Estado: **esperando o autor**.
A v1 (só o cadeado que fica para trás) está no histórico do Git; o autor pediu (29/11) o cadeado à vista, o modo de
abrir, manter aberta, pedir a Carta ao dono e o prazo de 2 min.

## Já decidido pelo autor
- **Prazo de "parado" = 2 min** (era 30). O prazo só vale para o app que SUMIU sem avisar (caiu, máquina desligada);
  com o app aberto, a Carta nunca fica parada. Para caber em 2 min: renovar a cada 30 s (era 60), conferir a cada 5 s.
- **O cadeado à vista, como no Media Composer**: ABERTO VERDE = a Carta é sua, ler e escrever; FECHADO VERMELHO = está
  com outra pessoa, só ler. Nas colunas, ao lado do envelope da Carta (o nome anda um pouco para a direita só quando há
  cadeado). Também no título da tabela.

## 1. O cadeado na tela
| ícone | quer dizer | onde |
|---|---|---|
| aberto, verde (`--ok`) | sua: ler e escrever | colunas, título da tabela, "Abertas" |
| fechado, vermelho (`--err`) | de outra pessoa: só ler (ver, puxar para o NLE, relinkar) | colunas, título, a faixa |
| fechado, vermelho vazado | de outra pessoa, PARADA há 2 min: dá para assumir | colunas, a faixa com "Assumir" |
| nenhum | livre | — |
O ponto colorido de hoje (à direita do nome) sai.

## 2. Olhar × abrir (a Carta é vista uma por vez)
No MC várias bins ficam abertas; aqui a navegação mostra uma Carta por vez. Três jeitos:
- **A · clicar trava (hoje).** Andar pelas colunas com as setas pega e solta o cadeado de cada Carta do caminho, e quem
  só está olhando prende a Carta de quem precisa dela.
- **B · clique VÊ, duplo clique ABRE (recomendado).** O clique mostra a Carta em leitura, sem travar nada. Duplo clique
  (ou Enter) abre para escrever: pega o cadeado se estiver livre. Um gesto que escreve numa Carta só vista (soltar do
  NLE, renomear, relinkar) abre sozinho se ela estiver livre; se for de outra pessoa, a faixa diz e nada muda.
- **C · trava no primeiro gesto que escreve.** Ninguém percebe quando a Carta passou a ser sua.

**O modo leitura nunca é surpresa** (com B; pergunta do autor no comentário da página, 29/11: o clique simples, a
pessoa acha que pode escrever e arrasta uma timeline do NLE): (1) a Carta só vista mostra no título "vendo · duplo clique
para editar"; (2) arrastando sobre a Carta de OUTRA pessoa: cursor de proibido, a tabela não acende, etiqueta "Só leitura
· aberta por X" junto ao ponteiro — antes de soltar; (3) sobre a Carta LIVRE só vista: acende, com "Soltar abre a Carta
para você"; (4) se mesmo assim não entrar: a faixa âmbar "Não entrou: a Carta está com X" com "Pedir para editar".
Prova: um passo "arrastar" pilotado.

**Manter aberta ao mudar de Carta** (com B): a Carta aberta continua SUA quando se navega para outra, como as bins
abertas do MC. A lateral ganha **"Abertas"** (cadeado verde em cada uma): clique leva até ela; o × fecha (solta o
cadeado). Fechar o app fecha todas.

## 3. Pedir a Carta ao dono
Quem vê o cadeado vermelho tem **"Pedir para editar"** na faixa. O pedido vai como um arquivo ao lado do cadeado
(`Montagem.cartapedido`) — nada de servidor; funciona no NAS como o cadeado. O dono, no ciclo de 5 s, vê:
"**ana (ANA-IMAC) pede a Carta Montagem.** [Liberar] [Manter]".
- Liberar: a Carta do dono vai para leitura e o cadeado passa para quem pediu (a janela dele fica verde em até 5 s).
- Manter: quem pediu vê "usuario manteve a Carta".
- Sem resposta: fica com o dono (o app dele está vivo; ele pode só ter saído da mesa). Quem pediu vê "pedido às 10:02,
  sem resposta" e pode cancelar.

## 4. Quando o app fecha ou cai (a v1)
- Fechar o app SOLTA os cadeados: pede ao serviço para sair e espera até 3 s; só então encerra à força (hoje é o
  `kill` direto, que nunca solta nada).
- Abrir retoma a SOBRA desta máquina: o cadeado guarda o processo do serviço; desta máquina com o processo morto =
  retoma na hora, com um aviso discreto e o fato no diário. Processo vivo (o Conformar gravando) = só leitura. Outra
  máquina = os 2 min + "Assumir".

## Onde entra
`carta/cadeado.py` (processo, prazos, o pedido), `carta/bins.py` (abrir × ver, Abertas, retomar a sobra),
`servico` (pedido de saída; rotas do pedido), `app/src-tauri/src/lib.rs` (sair com calma), `painel/carta.js/.css`
(ícones, duplo clique, Abertas, faixas e o diálogo do pedido).

## Como se prova (pilotando, Mac; Windows na 5.7)
Clique vê sem criar `.cartalck`; duplo clique cria e o verde aparece; navegar para outra mantém a primeira em
"Abertas"; dois "usuários" (o segundo pelo `CICLO_*` de teste) — pedir, liberar, manter; matar o serviço → reabrir
retoma; outra máquina parada → "Assumir" em 2 min; fechar o app → o `.cartalck` some.

## Decisões pendentes
1. Olhar × abrir: B (recomendado), A ou C.
2. "Abertas" na lateral, com a Carta seguindo sua ao navegar (recomendado).
3. Pedido sem resposta fica com o dono (recomendado), ou passa depois de um tempo.
4. Retomar a sobra desta máquina sozinho, com aviso (recomendado).
5. Fechar o app solta os cadeados com até 3 s de espera (recomendado).
6. A mesma pessoa noutra máquina continua "outro" (recomendado).
