# C3 — a timeline do Premiere na Carta (proposta, 2026-12-10)

Página: ver o link no handoff. Plano-mãe: `docs/plano/2026-11-27-carta-bilateral/plano.md` (a linha do Premiere).

## Hoje

Arrastar uma sequência comum do Premiere para a Carta é recusado (`itens.do_premiere`: só merged, multicâmera e
subclipe). A timeline do Media Composer entra (`timeline.do_avid`) e sai para o Premiere e para o MC.

## A proposta: nenhum leitor novo

1. **Ler** a sequência com o leitor do Conformar (`modulos/conformar/motor/prproj/leitura.py::Leitor`), o mesmo da
   rota Premiere → Avid (`tools/prproj_para_drt.analisar`). Ele já desce até o arquivo, atravessando nest e
   multicâmera, e lê velocidade (inclusive dentro de nest), transições, volume, Motion, Lumetri e títulos.
2. **Traduzir** com `timeline.trilhas_de_segmentos`, o mesmo do MC e do AAF ("um leitor, um escritor", 2026-11-26).
   O item sai igual ao do MC: `tipo: sequencia`, `timeline: true`, `fps`, `tc_inicio_q`, `duracao_q`, trilhas.
3. **Ligar à Carta:** cada arquivo vira a referência pelo diário desta máquina (como os merged de hoje); cada merged
   vira o `sincronizado` que a Carta já tem, pelo `uid` da sequência (Decisão 1).
4. **Registrar** em `itens.do_premiere`, no lugar da recusa.

## Medido na "cena 04" (`teste import carta.prproj`, Premiere 26.0, 2026-12-10)

- 23,976 qps, TC 01:00:00:00, 1920×1080; 30 segmentos; trilhas V1 e A1–A5 (a numeração do MC: som a partir de 1000).
- V1: 5 planos — 1 câmera solta (`a001_03170214_C001`) e **4 merged** (C002–C005 com o som da C4 P1/P2).
- A1–A5: 25 trechos, um MXF por canal (OP-Atom).
- Motion em todo plano, **neutro** (escala 1, posição 0): sai, para não virar "efeito" na volta.
- Sem transição, velocidade ou volume nesta cena: a prova desses fica para outra sequência.
- ⚠️ O leitor ACHATA o merged nos arquivos (`via` vazio): a camada tem de ser anotada nele (`eh_merged` já existe).

## Decisões pendentes

1. **O merged na timeline.** (A, recomendada) o plano aponta para o `sincronizado` da Carta, como o subclipe do MC
   aponta para o item dele: a volta ao Premiere refaz o merged e o MC recebe o sincronizado. (B) achatado nos
   arquivos: mais simples, mas a volta chega com vídeo e som soltos.
2. **O que vai além dos cortes.** (recomendada) tudo o que o leitor já lê — velocidade, transições, volume e ganho,
   enquadramento quando muda algo, os efeitos guardados como dado —, a regra "guardar tudo" da timeline do MC
   (2026-11-13): quem decide o que dá para levar é a entrega, e ela diz o que ficou de fora. (alternativa) só cortes e
   canais na v1.
3. **O merged que ainda não está na Carta.** (recomendada) entra junto, oculto, como o subclipe do MC. (alternativa)
   recusar e dizer qual mandar antes.

## A prova

"cena 04": Premiere → Carta → Premiere (projeto NOVO, versionado — nunca sobrescrever), os mesmos cortes, conferidos
segmento a segmento pelo mesmo leitor dos dois lados (TC, entrada, saída, canal). Depois Carta → MC. Carta de teste:
`MIDIAS DE TESTES/9 SAIDAS DOS APPS/_CICLO ASSIST/CICLO - CARTA ABERTA` (bins CORTE 01 e CENA 04).

## Fora desta etapa

Time Remapping em nest (o leitor avisa e não traduz), Lumetri e Fusion só como dado, a C5 (transcrição no Premiere).
