# A Carta numa pasta de rede — proposta (2026-11-28)

> ⛔ SUBSTITUÍDA no mesmo dia pela bin num arquivo só, com cadeado (`../2026-11-28-bin-com-cadeado/proposta.md`,
> https://claude.ai/artifact/QLRn2es9D8aKjS2RsM2Myf): com a bin num arquivo, o índice deixa de ser necessário. As medidas daqui continuam valendo.

Página: https://claude.ai/artifact/VNAv9G7kHmrnUWxChP2Vzb. Medidas: banco `transversal/caminhos-e-storage-producao.md` §7.

## O problema, medido (NAS `nas` por SMB, Mac mini, Carta sintética de 5.000 mídias = 12.500 arquivos)

| o quê | NAS | SSD |
|---|---|---|
| abrir a Carta (ler cada `.ref.json`/`.item.json`) | **227 s**, igual na 2ª vez | 2,9 s |
| clicar num grupo da tabela | **2,4–2,9 s** | 0,13 s |
| abrir UM arquivo | 13–18 ms, sem cache | 0,02 ms |
| listar as pastas inteiras (`os.walk`, só os nomes) | 0,55 s — e cada clique faz isso várias vezes | — |
| listar com a data e o tamanho de cada arquivo | 67 s | — |
| a data das 3 pastas da Carta | 10 ms | — |
| gravar um arquivo de 3,7 MB (o tamanho do índice) · ler | 0,18 s · 0,02 s | — |

Duas causas: a Carta **abre um arquivo por mídia** a cada leitura, e **confere se algo mudou listando todas as pastas**
(`projeto.assinatura`) a cada pedido da janela. Medido também: regravar um arquivo como a Carta grava (parcial + troca)
muda a data da pasta; abrir e fechar sem mudar não muda.

## A proposta: quatro peças, e os arquivos continuam sendo a fonte

1. **O índice por máquina** — `.carta/indice/<máquina>.json`: uma cópia do conteúdo de todas as referências e itens,
   com o caminho relativo de cada um e a data de cada pasta no momento da leitura. Gravado de uma vez (parcial + troca).
   Um por máquina, sem trava (a mesma regra do diário). Ao abrir, a Carta lê o seu e os das outras máquinas e usa, para
   cada pasta, o índice cuja data bate com a da pasta agora. Máquina nova aproveita o índice de outra.
2. **Conferir pela data da pasta** — só a pasta cuja data mudou é relida: lista os nomes (0,5 s numa de 5.000) e abre
   só os arquivos de nome novo. O que outra máquina **regravou com o mesmo nome** chega pelo diário dela: cada gravação
   do app acrescenta um fato `regravou` (caminho relativo), e a Carta abre só aquele arquivo.
3. **A janela responde da memória** — a conferência roda à parte, a cada ~5 s enquanto a janela da Carta está aberta
   (~10 ms no NAS), e o que esta máquina grava entra na memória na hora. É leitura do serviço; não age na tela e morre
   com o app.
4. **O diário lido pelo fim** — guarda até que byte leu cada `.jsonl` e lê só o que foi acrescentado.

O que não muda: um arquivo por mídia e por item continua sendo a Carta Aberta. O índice é cópia descartável: apagado,
estragado ou de versão desconhecida, a Carta relê tudo e grava de novo. Outro programa que lê a Carta não precisa
dele. A quarentena não toca a `.carta/`.

## O que se espera (a medir na construção)

| | NAS hoje | NAS com o índice |
|---|---|---|
| abrir a Carta, com índice | 227 s | ~1 s |
| clicar num grupo | 2,4–2,9 s | ~0,1 s (da memória) |
| a 1ª abertura sem índice de ninguém | 227 s | 227 s, uma vez, com andamento |
| mudança feita por outra máquina aparece | no próximo clique | em até ~5 s, mais 0,5 s por pasta que mudou |

No SSD e no V-001 o abrir também cai (2,9 s e 4,0 s → menos de 0,5 s, a medir).

## Limites

- **Gravar muitas mídias de uma vez no NAS continua lento**: 76 ms por arquivo (importar 5.000 mídias = 14 min). É da
  forma da Carta; mudar isso seria mudar o formato, e não está proposto. A importação mostra o andamento.
- **Editar um `.json` à mão** (fora do app, com o mesmo nome) só é visto no "Reler a Carta inteira". Mover, renomear e
  apagar no Finder é visto (os nomes mudam).
- **Windows pelo SMB nativo**: `pendente` medir (o cache de cliente do Windows é outro).
- Duas máquinas regravando o mesmo item ao mesmo tempo: igual a hoje (vale a última troca).

## Obra Y

1. O índice: gravar depois de uma leitura completa e de cada gravação do app; ler e validar pela data da pasta.
2. O fato `regravou` no diário e a releitura só da pasta mudada.
3. O diário pelo fim.
4. A conferência à parte e a janela pela memória; "Reler a Carta inteira" no menu.
5. Medir no SSD, no V-001 e no NAS; duas máquinas na mesma pasta de rede (o Windows quando estiver aqui).

Testes: índice ausente, estragado e de outra versão; pasta mudada por fora; arquivo renomeado e apagado no Finder;
regravado por "outra máquina" (diário com outro nome); a quarentena intacta.

## Decisões pendentes

1. **Editar o `.json` à mão** só aparecer no "Reler a Carta inteira" (proposta) ou conferir a data de cada arquivo de
   vez em quando (67 s por volta no NAS).
2. **A 1ª abertura na rede** (~4 min sem índice): mostrar a bin à medida que é lida (proposta) ou esperar e mostrar
   tudo de uma vez.
3. **A ordem**: fazer o índice antes da 5.4 (proposta: é pequeno, e o relink e o resto da etapa 5 já nascem rápidos
   na rede) ou depois da etapa 5.
