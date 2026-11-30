# Origem, andamento e porta aberta — proposta para aprovar (2026-11-29)

Página: https://claude.ai/artifact/Xb4bTB99PRTdGzqw4Ab7QC. Três pedidos do autor depois do teste da Carta de 29/11.

## Já decidido pelo autor

- A Carta guarda o disco que o NLE de origem usou; outro disco só vale para quem não tem o de origem.
- A barra de progresso aparece em toda operação, até na quase instantânea (encher = indo; devagar = lento mas indo;
  parada = travou).
- Um botão de pânico cancela o envio travado ou em andamento.
- O Ciclo Assist inteiro tem de ser controlável por API/MCP, sem a tela; o piloto fica para simular o usuário.

## 1. O disco de origem

Hoje (desde a tarde de 29/11) o master em dois discos fica com o PRIMEIRO volume da lista; antes, com o último. Nenhum
dos dois é o que o editor usou.

Proposta:
- Ao mandar, a Carta grava TODAS as cópias que o NLE enxerga e marca a que o NLE de origem usava ("origem").
- Ao puxar ou religar, em cada máquina: 1) a cópia de origem, se o volume dela estiver montado; 2) outra cópia
  registrada; 3) o relink de sempre. Ex.: quem tem X e A recebe X; quem só tem A recebe A; quem não tem nenhum, offline.
- Como saber o disco do NLE: Premiere, Resolve e a mídia linkada do MC dizem o caminho (certo). A mídia GERENCIADA do
  MC precisa de medida: a coluna Drive pela API (`GetMobInfo` com as colunas ocultas; hoje a listagem pela API voltou
  vazia com a bin aberta), depois o `.mdb`/`.pmr` de cada pasta, depois o REA.
- Conserto que já vale, sem decisão: varrer só `Avid MediaFiles/MXF` e `/UME` (banco `msm/pmr-fmid.md`). Hoje a
  `MXF-producaoa-tbm` do V-001 entra no acervo e dobra as trilhas do mesmo master.

## 2. A barra e o pânico

- Toda operação longa vira uma TAREFA com andamento: mandar para a Carta, importar para Premiere/MC/Baselight,
  relinkar, adicionar referência. A página pergunta o andamento (como o "Importar para o MC" já faz).
- A fração vem de passos reais (masters N de M, itens, os passos do import). Três estados: andando; parada há N s (sem
  avançar por 10 s, âmbar); erro. Sem 0 % parado (regra do app).
- Pânico: "Cancelar" na barra. Para num ponto seguro (entre um master e outro, antes de gravar a Carta); o que já
  entrou fica e é dito ("12 de 30 entraram; cancelado"). O passo que roda DENTRO do NLE (o `importSequences`) não se
  interrompe: o cancelamento vale no passo seguinte, e a barra diz "cancelando: esperando o Premiere terminar".

## 3. A porta para agentes

Hoje: 61 rotas da Carta, mas o porteiro só aceita a própria janela (`Sec-Fetch-Site: same-origin`, que protege do
navegador); um agente de fora tem de imitar a janela. O MCP do app é só do chat interno e não tem a Carta. Nesta
sessão, a Carta nova foi criada com cliques e fotos, existindo a rota `/carta/bin`.

Proposta:
- (a) Porta com chave: as mesmas rotas aceitam uma chave local (arquivo na pasta de dados do app, só 127.0.0.1), sem
  imitar a janela.
- (b) MCP da Carta para agentes de fora (Claude Code e outros): as ferramentas espelham os botões — projetos, Cartas,
  abrir/fechar (cadeado), mandar (MobIDs ou a seleção do NLE), importar para o NLE, relinkar, tarefas e cancelar.
  As de escrita seguem a regra `escreve=`.
- (c) Catálogo `/api`, gerado das rotas.
- (d) Regra: botão novo = rota + ferramenta (teste-guarda), e a sessão de desenvolvimento opera o app pela porta. O
  piloto fica para provar a TELA (arrasto, desenho, o que o usuário vê). Referência: a FLAPI do Baselight.

## Ordem proposta

1. Varrer só MXF/UME + medir de que disco o MC toca a mídia gerenciada.
2. A porta com chave + o MCP da Carta + o catálogo (o resto já se testa por ela).
3. Tarefas, barra e pânico (mandar primeiro; depois os importar).
4. O disco de origem (depende da medida do passo 1).

## Decisões pendentes

- D1. Sem o disco dito pelo MC (mídia gerenciada): recomendado: a VIZINHANÇA (o disco onde estão as outras mídias da
  mesma bin/timeline); ou perguntar ao editor; ou o primeiro volume.
- D2. Cancelar: recomendado só a tarefa da barra; ou também um "Parar tudo" no menu.
- D3. Escopo da porta: recomendado a Carta primeiro, depois o resto do app (Assistir, Conformar, Sincronizar) pela
  mesma regra.
- D4. A ordem acima.
