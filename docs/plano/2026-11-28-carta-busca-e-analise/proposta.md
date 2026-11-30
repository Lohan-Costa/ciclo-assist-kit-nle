# A busca e a análise pela Carta (proposta, 2026-11-28; reescrita no mesmo dia)

Página: https://claude.ai/artifact/X5ozGji9XN4uwPQCTe3XE3. Depende da bin com cadeado
(`../2026-11-28-bin-com-cadeado/proposta.md`, em construção). Nada de código até o autor aprovar.

**O que mudou na reescrita** (conversa com o autor, 2026-11-28): a análise inteira mora na Carta — texto, vetores e a
impressão de conteúdo —, para a máquina que acabou de chegar na rede não reprocessar nada; a análise é reconhecida pela
IDENTIDADE do material, entre bins e entre Cartas; a busca alcança todas as Cartas abaixo da pasta; quadros só os que
servem à confirmação, pequenos; e "unir mídias" para a mesma mídia que entrou duas vezes.

## A ideia (continua)

- **Dois escopos.** O Assist (painel Assistir) segue buscando no projeto aberto no NLE. A Carta busca pela **pasta
  onde o navegador está**: dentro de uma produção, só nela; numa pasta com 3 produções, nas 3.
- **Uma análise por mídia, não por arquivo**, feita uma vez na forma melhor para a IA e valendo para as outras formas e
  para todo subclipe, group clip e timeline que use a mídia.
- **Nada de análise automática** e **nunca reanalisar sem querer** (decisões do autor, abaixo).

## 1. Onde a análise mora: na Carta, num diário de análise por máquina

A bin fica LEVE (ela é lida e gravada a cada gesto; 8,5 KB de texto × 5.000 mídias = 42 MB numa bin que hoje tem 4 MB).
A análise não vai dentro da bin: vai para `.carta/analise/`, com a mesma regra do diário — **cada máquina escreve só
no seu arquivo e só acrescenta**, sem cadeado:

```
.carta/analise/
├─ MAQUINA-1.jsonl            texto: transcrição, falantes, decupagem, claquete — uma linha por camada de uma mídia
└─ MAQUINA-1.vetores.f16      vetores em blocos (o .jsonl diz a mídia, o modelo e as linhas de cada um)
```

- Quem analisou grava; **todos leem**. A máquina nova lê poucos arquivos grandes (no NAS, um arquivo de 100 MB sai
  em ~1,2 s; o que não se faz é abrir milhares de pequenos).
- Cada camada leva o seu **gerador** (modelo, versão/ano, máquina, data) e o esquema (decisão 4 do autor). Duas
  análises da mesma camada ficam as duas; vale a preferência do editor.
- O cache local de cada máquina vira só ACELERADOR: apagado, volta a ler da Carta.
- **Peso por mídia** (medido no cache de hoje): texto ~10 KB; vetores MobileNet 48 KB em float32 → 24 KB em float16 (a
  medir que a busca não muda); a impressão de conteúdo 5 KB; um quadro de confirmação 2,4 KB. **~40 KB por mídia,
  ~400 MB em 10.000** (antes, com os 12 quadros dos vetores: ~430 KB por mídia, 4,3 GB).

## 2. A identidade: como a análise acha a mídia, em qualquer bin e em qualquer Carta

Dentro de uma Carta a mesma mídia já é UMA (`id`), venha de que bin vier (o "mandar" procura no projeto inteiro: UMID,
senão a régua nome + TC + taxa + quadros, conferida pelo conteúdo). Entre Cartas, cada projeto tem os seus `id`s — e a
mesma diária usada em 3 produções seria analisada 3 vezes. Por isso:

- **A análise é reconhecida pela identidade do material**, não pelo `id` da Carta: o UMID quando há; senão a régua
  confirmada pela **impressão de conteúdo** (abaixo).
- **Adotar, não reprocessar:** a mídia que entra numa Carta procura análise já feita — no cache local e nas Cartas que
  esta máquina já viu — e, confirmada, a **copia** para o diário de análise desta Carta (com `copiada_de`). Cada Carta
  continua completa sozinha: copiar a pasta leva tudo.
- O cache de hoje (pelo UMID do master) é adotado do mesmo jeito.

## 3. A impressão de conteúdo: números que dizem "é o MESMO material"

A conferência que o app já usa para casar formas (`midia/identidade.py`) compara **5 quadros exatos em 32×32 cinza**
(verdadeiros 1,000 e 0,992; impostor do take vizinho −0,07 e 0,52; piso 0,95) e, no som, a onda canal a canal. Hoje ela
precisa dos dois ARQUIVOS. Guardando os 5 quadros de 32×32 (**5 KB**, números, não imagem para olhar) na Carta, a
conferência funciona **com a mídia offline**: a forma nova se compara com a impressão guardada.

- Calculada quando a mídia entra na Carta com um arquivo acessível, ou na análise.
- Som: a impressão da onda (o formato e o peso a medir — a onda inteira não cabe).

### E o SigLIP (e o MobileNet): servem para casar mídias?

**Para achar candidatos, sim; para decidir, não.** Os vetores do SigLIP e do MobileNet medem "parecido": dois takes
do mesmo plano, mesmo enquadramento, saem quase iguais (medido: o MobileNet deu **0,909 a um impostor**, banco
`busca-visual-no-acervo.md`; a regra do app: "o embedding não serve de juiz"). A pergunta do casamento é "o mesmo".

O par certo:
1. **Vetor** → os candidatos ("este MP4 sem nome se parece com estas 3 mídias"), quando os metadados falharam;
2. **impressão de conteúdo** → a decisão (o mesmo quadro N, pixel a pixel em miniatura);
3. empate → o editor, com os quadros de confirmação lado a lado.

## 4. Quadros: só os de confirmação, pequenos

Os 12 quadros que os vetores usam (~375 KB por mídia) **não vão à Carta**: ficam no cache local e se refazem do arquivo.
Na Carta fica **um quadro de confirmação por mídia** (o do meio, como a miniatura da lista: 124 px = **2,4 KB** medido),
para o olho do editor resolver um empate mesmo com a mídia offline (regra do autor: empate só com confirmação visual).
Um quadro maior (480 px = 18 KB) só quando a mídia vai para "A decidir".

## 5. Unir mídias

Se o convertido perdeu o nome do material ou o TC, a régua não acha nada e a Carta cria OUTRA mídia — calada. A análise
de uma não vale para a outra, e hoje não há como juntar.
- Ao mandar, a conta diz quando nasceu mídia nova **que lembra** uma que já existe (vetor parecido, mesma duração).
- **"Unir mídias"**: a Carta propõe com a impressão de conteúdo e os quadros; **o editor confirma**. A mídia que fica
  leva as formas e a análise das duas; o `id` antigo passa a apontar o novo (um fato no diário; nada se apaga).

## 6. A busca em várias Cartas

- O escopo é a pasta do navegador: todas as Cartas abaixo dela (o navegador já acha: a raiz do SSD, 23 Cartas em 6 s).
- **Na rede, achar as Cartas custa** se os originais de câmera moram dentro da pasta (milhares de arquivos listados à
  toa). ⇒ a lista das Cartas achadas fica guardada e é conferida pela data das pastas (o mesmo truque das bins); uma
  Carta nova aparece no ciclo seguinte.
- A busca lê os diários de análise das Cartas do escopo (poucos arquivos por Carta) e junta pela identidade: a mesma
  mídia em 3 produções aparece uma vez, dizendo em quais está.

## O modelo no tempo (continua)

1. O tempo comum é o da MÍDIA; cada forma converte pela relação medida (fato `relacao`). Forma sem relação não herda.
2. Os itens herdam pelo que usam (subclipe pelo recorte, group clip pelos ângulos, timeline pelos planos).
3. A forma de análise: H.264 a 720p, descartável (decisão 2 do autor).
4. O hardware: modelo nenhum no notebook; vetores e frase pelo Mac mini; decupagem pelo Claude da assinatura.

## As etapas (depois da bin com cadeado)

| # | etapa | entrega | prova |
|---|---|---|---|
| B1 | **A identidade da análise e a impressão de conteúdo**: a impressão guardada; a análise reconhecida pela identidade; adotar o cache de hoje | nada reprocessado | a PRODA: o que já tem transcrição, vetor e decupagem, contado antes e depois; a conferência com a mídia offline |
| B2 | **O diário de análise na Carta** (texto e vetores por máquina) e a cópia entre Cartas | a máquina nova não reprocessa | uma 2ª Carta com a mesma diária: a análise copiada, nenhum modelo rodado |
| B3 | **Unir mídias**: o aviso ao mandar e a união confirmada pelo editor | uma mídia por material | o MP4 sem nome do lab casado pelo vetor + impressão, unido pelo editor |
| B4 | **A herança no tempo** (forma → mídia pela relação; item → mídia) | uma análise, todas as formas | proxy com TC deslocado e taxa diferente: a fala no quadro certo |
| B5 | **A busca pela pasta**, com a lista das Cartas guardada | buscar numa produção ou em várias | PRODUCAO-A e o PRODC: a busca na pasta de cima acha nos dois |
| B6 | **A fila de análise pela seleção** + a forma de análise; vetores e frase pelo Mac mini | escolher o que analisar | 3 mídias analisadas pelo Mac mini; o notebook sem modelo |
| B7 | **O fluxo orquestrado e o Windows** | a análise como passo do fluxo | o fluxo numa diária do lab; a suíte no Windows |

## Decidido (autor, 2026-11-28)

1. **O resultado mora na Carta** — um computador faz o trabalho pesado e serve aos outros; nada se reprocessa.
   ⚠️ Reaberto nesta reescrita SÓ quanto aos 12 quadros dos vetores (o autor levantou o peso): eles ficam no cache local;
   na Carta, o quadro de confirmação (§4). ⬜ Fixar os vetores no disco local ("pinar"): medir numa produção real.
2. **A forma de análise sempre**, H.264 a 720p.
3. **Nada de análise automática** (num fluxo, "sempre analisar" é ação consciente de quem o montou).
4. **A análise diz o modelo e o ano dele**; a preferência é do editor, por camada.
5. **Nunca reanalisar sem querer.**

⭐ Princípio: sem compromisso com os modelos de hoje — cada camada guarda o seu gerador e o seu esquema; ler nunca
depende do modelo instalado; trocar é ação do editor; a produção pode fixar os modelos.

## Decididas também (autor, 2026-11-28, "concordo com as 5 propostas")

6. **Quadros na Carta:** um de confirmação por mídia, 124 px; o de 480 px só no "A decidir".
7. **Vetores em float16** — medir que a busca não muda antes de adotar.
8. **A impressão de conteúdo** é calculada quando a mídia entra na Carta com arquivo acessível.
9. **A análise de outra Carta é adotada sem perguntar** quando a identidade é provada (UMID ou impressão).
10. **Unir mídias: o editor confirma sempre**, nunca automática, nem com a impressão em 1,000.

Falta medir: a impressão do SOM (formato e peso).
