# O navegador da Carta: os esboços (etapa 5, 2026-11-28)

Página: https://claude.ai/artifact/4QH12WGy3wYjWKs9XftnoQ (cópia aqui: `index.html`, abre no navegador com os dados ao lado).
Plano de origem: `../2026-11-26-carta-registro-da-producao.md` (§3 o navegador no molde do Job Manager; "Em aberto": a
tabela de metadados).

## Os três esboços (a mesma moldura: Locais, colunas, barra de caminho)

- **A** — a bin vira tabela: colunas escolhidas e salvas por bin, como a bin do MC.
- **B** — lista enxuta; o detalhe embaixo, em abas (Identidade · Arquivos · Metadados · Markers · Histórico — os nomes do autor, 2026-11-28: Câmera → Metadados, um nome só para imagem, vídeo e som; Editorial → Markers, ou Notas se comentários e continuidade não virarem marker; Formas → Arquivos; Relações → Referências).
- **C** — os dois.

## Pedidos do autor que entram em qualquer um (2026-11-28)

- **Os referenciados agrupados:** com "Mostrar clipes referenciados" ligado, timeline/subclipe/multicam/nest viram um
  GRUPO que abre e fecha; o que eles usam aparece logo abaixo, com RECUO (20 px por nível, guia vertical). Não mistura
  arquivos de origens diferentes sem saber quem é de quem. A mesma mídia aparece debaixo de cada um que a usa.
- **O indicador de carregamento** ao lado do interruptor enquanto a vista é montada.
- **Selecionar só marca a linha** (feito na janela atual em `2fa58e8`: o clique redesenhava a tabela).

## Decisões pendentes

1. A, B ou C (ou mistura).
2. As colunas de partida da tabela.
3. Os grupos ao abrir a bin (a timeline aberta e os subclipes fechados, ou tudo fechado).
4. As abas Metadados e Markers antes das etapas 6 e 7; e Markers × Notas.

Dados: a Carta "PRODUCAO-A timeline original" (bin Montagem: a PRODA_CORTE.00.2 e os 154 itens que ela usa; 80
miniaturas reais). As colunas são as pastas reais do SSD; o sub-projeto "Cor" é exemplo.

## Sem a aba Referências (autor, 2026-11-28)

"Onde a mídia foi usada" só se sabe num fluxo 100 % pela Carta; o que o editor importa por fora não aparece, e a aba daria
uma resposta incompleta com cara de completa. O "usa" (o que a timeline e o subclipe referenciam) já está na lista, no
grupo com recuo. O Recorte do subclipe passou para a Identidade.

## Identidade, Arquivos e o "Relinkar mídia" (autor, 2026-11-28)

- **Identidade** = o resumo do selecionado (nome, tipo, TC, duração, taxa, recorte) e quantas mídias estão online aqui.
- **Arquivos** = os arquivos que compõem o item ou a seleção: as formas de cada mídia (original, convertido, gerenciada do
  MC) com codec, resolução, TC inicial, estado e caminho; online/offline medidos AQUI, na hora; as outras máquinas pelo
  diário delas ("Windows · 18/11"). Botões **Relinkar mídia** e **Adicionar referência**, sempre em lote.
- **O relink decide sozinho** (o editor só vê o botão): (1) só o offline aqui; (2) só a forma que esta máquina usa —
  a que ela já teve (diário da máquina), senão a dos vizinhos da seleção, senão o destino (NLE do editor = convertido;
  sessão do colorista = original); só no empate pergunta, em palavras de editor; (3) o MESMO caminho em outro volume
  antes de qualquer busca (a Carta guarda volume + caminho relativo: só `stat`); (4) o resto, a busca numa pasta que só
  abre os arquivos que podem ser aquela forma (extensão, tamanho) e casa pela identidade, como o Conformar.
- **Medido na Carta da PRODA (este Mac):** das 22 mídias offline, 20 voltam pelo passo 3 (`nas` → `SSD`);
  sobram 2 para a pasta.
- **A escala:** o resumo antes da lista (cada número filtra), uma linha por mídia que abre nas formas, a lista desenha
  só o que está à vista e o serviço manda em páginas (a timeline da PRODA: 110 mídias, 115 formas).
- Decisão pendente nova: religar direto o que voltou pelo outro volume, sem perguntar.
