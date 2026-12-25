# As três versões da mesma mídia, e cada NLE no arquivo certo (proposta, 2026-12-10)

Pedido do autor (10/12): a Carta conhece o original de câmera (BRAW + WAV), o convertido simples (MP4 + WAV) e a
OP-Atom da Avid MediaFiles de cada mídia, e na troca de programas manda cada um ao arquivo mais indicado — o Premiere lê
o convertido e os WAV, não a OP-Atom; o MC recebe a OP-Atom IMPORTADA (pelo master) e, sem ela, linka o arquivo do Premiere.

## O que já existe (medido)

- As formas `avid` · `trabalho` · `original` por mídia (`carta/anexar.py`) e o `anexar`, que varre uma pasta e casa pelo
  UMID, depois nome + taxa + TC + quadros, com o conteúdo desempatando; empate é do editor.
- Medido numa CÓPIA da Carta de teste com `V-001/47_PRODUCAO-A` (D02, a diária da cena 04): convertidos 25/25 casados
  em 5 s, originais (BRAW incluído) 25/25 em 6 s, 0 empate; os 25 "sem par" de cada lado são takes fora da Carta.
- MC: desde `95333b70` a OP-Atom da Avid MediaFiles entra pelo master (importada), nunca linkada; o resto, pelo link.

## ✅ PLANO CONCLUÍDO (2026-12-10, fim da tarde)

Etapa A (a ordem por destino), etapa B (o merged sobre MP4 + WAV), o MC sem OP-Atom (linkado, com o nome da Carta) e o
item 3 resolvido pelos gestos que já existem ("Relinkar mídia" e "Adicionar referência", decisão do autor de 10/12).
Fica com o autor: ouvir os 5 canais dos merged do v08. Falta o Windows (a suíte e uma ida e volta lá).

## O que falta

1. **A forma pelo destino.** Hoje a ida ao Premiere pede `avid` primeiro (`ORDEM_DAS_FORMAS["avid"]`): o Premiere recebe
   a OP-Atom. Proposta: Premiere → `trabalho`, `original`, `avid`; MC → `avid` (importada), `trabalho`, `original` (link).
2. **O merged no Premiere com MP4 + WAV polifônico.** Hoje o merged só é escrito com OP-Atom (um MXF por canal); com o
   convertido ele cairia em "mídia nativa" (imagem e som soltos). O builder do Sincronizar já escreve merged com WAV de N
   canais (banco `prproj/estruturas.md` §6: 2 + N MasterClips) — reaproveitar.
3. **O gesto de apresentar a produção.** O editor aponta a pasta da produção uma vez; a Carta propõe a forma de cada
   subpasta e o editor confirma (Decisão 3).

## Decisões pendentes

1. Premiere sem convertido: cair no original (BRAW) e depois na OP-Atom, avisando? (recomendado) — ou só convertido.
2. MC sem OP-Atom: linkar o convertido (recomendado: leve) ou o original BRAW (pesado no MC)?
3. Como a Carta aprende as pastas: (A, recomendado) o editor aponta a pasta da produção e confirma a forma proposta para
   cada subpasta (câmera RAW → original; "Avid MediaFiles" → avid; o resto → trabalho); (B) arrastar cada pasta dizendo a
   forma.

## A prova

A cena 04: Carta → Premiere com o MP4 e os WAV (o merged refeito com o WAV polifônico, 27/27 cortes pelo mesmo leitor) e
Carta → MC pela OP-Atom importada; depois tirar a OP-Atom de uma mídia (só no teste) e ver o MC linkar o convertido.

## Etapa A — feita (2026-12-10, `4f457f93`)

"Preferir convertidos / originais" (`carta/preferencia.py`, rota `/carta/preferencia`, seletor na aba Arquivos); a forma
pelo LUGAR (`diario.formas`). Provas da cena 04: Carta → Premiere com MP4 + WAV 27/27 (nada da Avid MediaFiles);
Carta → MC com 9 masters pelo MobID, 0 offline.

## MC sem a OP-Atom → o convertido LINKADO — ✅ provado (2026-12-10 tarde)

- Carta de prova (cópia): `9 SAIDAS DOS APPS/_CICLO ASSIST/CICLO - CARTA ABERTA prova sem OP-Atom`; no plano 04-01-01 as
  formas foram TIRADAS pelo diário e o convertido apontado para CÓPIAS no kit `carta_aberta/mc-sem-opatom/` (o V-001 só
  foi lido). Carta → MC (`C3 PROVA`, bin `CENA 04 sem OP-Atom`): 27 planos, 0 offline, 0 falhas, 7 masters pelo MobID +
  2 linkados (o MP4 e o WAV). Contra a bin da OP-Atom (`CENA 04 C3 v3`): 27/27 peças com a mesma trilha, posição,
  duração e entrada; o WAV de 5 canais nas trilhas A1–A5 pelos canais 1–5. Nada escrito ao lado das cópias nem nas
  Avid MediaFiles. Nenhum código mudou: a ordem da etapa A bastou.
- ⚠️ O master do WAV linkado se chama `PRODUCAO-A - 05-04/001` (o MC usa CENA/TAKE do BWF — banco
  `protocolos/avb/estruturas.md`), não o nome da Carta. ✅ Autor (10/12): RENOMEAR para o nome da Carta — feito: a Carta
  manda `nomes_dos_masters`, a montagem renomeia o autorado (o WAV) e devolve `nomes_api`, o `completar` renomeia pela API
  o que o MC criou no LinkFile (o MP4). Bin `CENA 04 sem OP-Atom v3`: 27/27 idênticas à da OP-Atom, nomes incluídos.

## Etapa B — ✅ FEITA (2026-12-10 tarde): a hipótese barata valeu

- O v07 já tinha os 5 `Media` mono por WAV (StreamNumber) — nada de estrutura nova. `merged_prproj`: `clipe_vivo` +
  `_diagonal`; `escrever(..., vivos=)`; `merged_existentes` lê o clipe vivo. `entrega_prproj._os_merged`: a câmera pelo
  `V1` ou o arquivo inteiro (MP4), o som OP-Atom (um master por canal) OU o WAV polifônico (o mesmo master, canal k vivo).
- Prova: cena 04 Carta → Premiere 26.0.2 Mac, `C3 PROVA/c3 prova v08 merged wav.prproj`: 4 merged, 0 de fora, 27/27 lidos
  pelo Premiere; regravado por ele, 20/20 peças A`k` → canal `k` do WAV (`tests/test_merged_wav_polifonico.py`, kit).
- ⬜ Falta: a conferência de OUVIDO (solo A1…A5 num merged) — a timeline não desenhou a forma de onda nesta sessão.

## Etapa B — o desenho (o que foi seguido)

- O merged do Premiere tem UM MasterClip POR CANAL com o grupo de canais em DIAGONAL (`prproj/estruturas.md` §6); com
  OP-Atom cada um aponta um MXF mono — é o que `merged_prproj.escrever(..., canais_mc=[um MasterClip por canal])` faz.
- Com o WAV polifônico, cada canal tem de ser uma MÍDIA MONO do mesmo arquivo, selecionada por `StreamNumber`
  (`prproj/escrita.md` §7.1: um `Media` por canal, mesmo `FileKey`, layout mono; o MasterClip do WAV com N `AudioClip`).
  Referência que funciona: `modulos/sincronizar/motor/prproj/builder.py` — `_make_merged_per_channel_masterclip`
  (l. ~1900), `_make_extra_wav_ams` (l. ~1874, e o bug que ela custou), `_make_clip_channel_group_diagonal` (l. ~587).
- ⭐ HIPÓTESE A TESTAR PRIMEIRO (barata): ao IMPORTAR o WAV, o próprio Premiere já o grava no formato do §7.1 (N `Media`
  mono). Se o projeto do editor já tiver isso, `_os_merged` só precisa mapear `A{k}` → o canal k do WAV (hoje o mapa da
  forma convertida é `{"V1", "*"}`) e passar os N componentes ao `escrever` — sem estrutura nova. Conferir lendo o
  `.prproj` salvo depois do import do v07 (`C3 PROVA/c3 prova v07 convertidos.prproj`): quantos `Media` com o caminho do
  WAV e com que `StreamNumber`.
- Se não: criar os N `Media` mono como o `_make_extra_wav_ams` (UM leitor de canais — não uma segunda implementação).
- Prova: a cena 04 com os 4 merged refeitos sobre MP4 + WAV; 27/27 pelo mesmo leitor; abrir no Premiere e conferir os
  canais na ordem [A1][A2][A3][A4][A5] (o sintoma do erro é o passo 2: [A1][A3][A5]…).
