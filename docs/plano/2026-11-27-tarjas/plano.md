# Tarjas: o mesmo original em duas conversões, trafegando entre os NLEs (plano, 2026-11-27)

Página: `index.html` desta pasta (publicada; o endereço no handoff).

## O pedido (autor, 2026-11-27)

> "Muitas produções usam o 16:9 com tarja para edição e depois, no online, conectam na mídia original, sem tarja e em
> um aspect ratio diferente." Gerar originais que pedem **pillarbox (4:3)** e **letterbox (2,35:1)**, cada um convertido
> de **dois jeitos**: FullHD 16:9 **com** tarja e FullHD **na proporção original, sem** tarja. Cenário: a mídia original é
> 4K; no MC a OP-Atom foi convertida para FullHD 16:9 com tarjas; para o Premiere, FullHD na proporção original, sem
> tarjas. As duas mídias precisam trafegar entre os dois NLEs.

E duas decisões do mesmo dia:

- **A escala "digitada para outra mídia" (o R04) com a relação da Carta: aplica direto, com marcador.** Hoje o Conformar
  adivinha o fator (o menor zoom) e só OFERECE; quando a Carta tem a relação proxy → original, o fator é fato.
- (pergunta) **Premiere → MC sem OP-Atom** — respondida abaixo.

## O que já se sabe (banco)

- **O fator certo é a escala do CONTEÚDO**, não a razão das larguras: `min` das razões no fit (tarja), `max` no fill,
  as duas no stretch (`prproj/relink-e-geometria.md` §6.2, B11/B12 — Premiere 23.2 Windows). Scope 2,39 e 4:3 com tarja
  acertaram pelo fator do conteúdo.
- **O Crop do Premiere é da FONTE** e precisa ser remapeado quando o convertido perdeu parte do original (B13).
- **MC: Resize/Position são do quadro ENCAIXADO** (medido hoje, 25.12 Mac: proxy 960×540 → original 1920×1080 pelo mapa,
  o mesmo quadro). Com proporção DIFERENTE (a tarja), o encaixe é o Reformat do segmento — **não medido**.
- O laboratório já gera convertido `fit` (tarja), `fill` e `stretch` sobre o quadro sintético com grade
  (`lab/convertido.py`; receitas B11/B12, com SCOPE_TARJA 4096×1716 e QUATRO3_PILAR 1440×1080).

## Premiere → MC sem OP-Atom (a pergunta)

- **Pela Carta: não existe.** `/carta/entregar` recusa o MC ("levar timeline ao Media Composer ainda não existe (C4)").
  A Carta leva Avid → Premiere e → Baselight.
- **Pelo Conformar (rota `prproj`, Premiere → Avid): entra LINKADO.** Cada arquivo do `.prproj` vira um master que o MC
  LINKA (AMA/UME: "linka o primeiro, injeta os irmãos" — ProRes, MOV e MP4 H.264 iguais ao link do próprio MC, medido no
  24.6 Windows; ProRes nos testes B30–B33 no 25.12 Mac). O que não é achado entra como master **OFFLINE**, à vista na
  `_MIDIAS`. Nenhuma OP-Atom é gerada: transcodificar/consolidar fica com o editor.

## As mídias (receita nova do laboratório, `B35_TARJAS`)

| | original (4K, ProRes) | C1: FullHD 16:9 COM tarja | C2: FullHD na proporção original, SEM tarja |
|---|---|---|---|
| O1 4:3 | 2880×2160 | 1920×1080, pillarbox (1440 de imagem) | 1440×1080 |
| O2 2,35:1 | 3840×1634 | 1920×1080, letterbox (817 de imagem) | 1920×818 |
| O3 16:9 (controle) | 3840×2160 | 1920×1080 | 1920×1080 |

O quadro sintético do laboratório (grade, cantos, cruz, círculo, código de barras do quadro) mede escala, recorte e
deslocamento pela imagem. Cada conversão grava o manifesto `ciclo-conversao.json` com a ÁREA da imagem dentro do quadro.

## A ordem

0. **O R04 pela relação (decidido).** Na rota `prproj` do Conformar (e no Resolve), o fator da escala de outra mídia vem
   da relação da Carta quando houver; aplica direto + marcador amarelo "escala × f pela Carta (proxy → original)". Sem
   relação, a oferta de hoje. Testes.
1. **A relação com a ÁREA.** `relacoes.transformacao` hoje marca letterbox/pillarbox pela proporção e deixa `area` vazia
   — com a tarja queimada, a área ativa é o que diz onde a imagem está. O conversor que fez a tarja a escreve; pelas
   sondas, só a proporção (e a imagem, se preciso). Testes.
2. **A receita B35_TARJAS** (laboratório, ffmpeg): O1–O3, C1 e C2 de cada, com o manifesto. A verdade de cada par.
3. **Os conversores do app** nas mesmas mídias: (a) OP-Atom 16:9 com tarja pelo Resolve (hoje o conversor recusa raster
   fora dos do MC); (b) proxy "FullHD na proporção original" (hoje o proxy fixa a ALTURA 1080: o 2,35 sairia 2538×1080).
   Comparar com a C1/C2 do laboratório pela imagem.
4. **As montagens**: MC sobre a C1 (OP-Atom com tarja), com Resize e Reposition em alguns planos (gesto do autor pelo
   piloto); Premiere sobre a C2, com Scale/Position. Um plano de cada original, mais um com zoom e deslocamento.
5. **O tráfego**, medido pela imagem: MC (C1) → Premiere (C2) pela Carta e pelo Conformar; Premiere (C2) → MC (C1) pelo
   Conformar. O quadro do outro lado tem de ser o mesmo (a tarja vira a borda do quadro).
6. **O online nos originais 4K**: MC (conform pelo mapa + o Reformat), Premiere (cópia relinkada), Resolve (DRT),
   Baselight. Mede-se o Reformat do MC com o original 2,35/4:3 num projeto 1080 (Pillarbox/Letterbox × Keep Size).
7. **Registro**: banco (`avb/estruturas.md`, `prproj/relink-e-geometria.md`, matriz de plataforma se for o caso) e a matriz
   de cobertura do quadro (cada sentido × tarja).

## Decisões (autor, 2026-11-27, noite)

1. **Rasters:** 4:3 = 2880×2160; 2,35 = 3840×1634 (a sugestão).
2. **A Carta tem de funcionar nos dois sentidos para os três NLEs** (o Baselight só recebe) — plano próprio:
   `docs/plano/2026-11-27-carta-bilateral/`. O tráfego da etapa 5 passa a ser pela Carta nos dois sentidos.
3. **Proxy na proporção original:** no primeiro teste, FullHD pela LARGURA (1920×818). ⏸ Para outro momento: o proxy
   do PREMIERE em proporção distorcida (anexado ao original ele não deforma; perdido o anexo, deforma) — teste de
   DEFESA: o nosso fluxo nunca oferece distorcer a imagem.
