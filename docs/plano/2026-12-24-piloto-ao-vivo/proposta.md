# Piloto ao vivo: linha de pesquisa (24/12/2026)

Só investigação: o `piloto/` não foi alterado. Página: `index.html` (a mesma, publicada).

## Conclusão
A demora do piloto está no turno do modelo, não nas mãos. O ganho vem de tirar o modelo do laço: um olho contínuo local
(sem token) que percebe a mudança, espera a tela assentar, lê o texto e age só no que é conhecido. O Claude planeja e
entra na exceção. Modelo local é apoio para ícone sem texto, não motorista.

## Medido (Mac M4 16 GB, macOS 15.6.1, 24/12; `sondas/`)
- Feed (ScreenCaptureKit, 1920×1080, 30 fps pedidos, 8 s): 252 quadros; comparar com o anterior 0,7 ms por quadro;
  2,4 % de um núcleo no processo da sonda (o custo do serviço de captura do sistema não entra nessa conta). O atraso
  da captura NÃO foi medido (o número saiu negativo: relógio de exibição).
- OCR do sistema (Vision, preciso, já aquecido), em fotos do MC guardadas pelo piloto: diálogos 25–70 ms, tela inteira
  230–260 ms. 1ª chamada 6,8 s (carga): aquecer antes. Modo rápido: 4–40 ms, com mais erro de leitura.
- Achou "Don't warn me again" em (342,199), menus, nomes de bin. A 1× FALHOU (a 2× acertou, ver P1): o "Leave" da foto do Mac (298×215) saiu
  ilegível; "OK" saiu "Or"; "Quit" e "Continue" vieram colados. Por isso o catálogo por foto continua e texto sozinho não clica.
- Já medido antes: localizador do Ciclo (`claude -p`) 3–6 s e US$ 0,01–0,02 por pergunta (Windows, 01/11); abrir o Resolve e
  criar projeto ~15 s num comando × ~1 min passo a passo.

## Skydive (OpenAI, 14/12)
Vídeo contínuo da tela na nuvem. 17×/26× na reação (número da OpenAI), OSWorld 2.1 de ~11 para ~2 min por tarefa.
Taxa de quadros, resolução e atraso absoluto não publicados. Gasta cota: 5 h/semana no Pro 100.

## Abertos
- AOI (arXiv 2606.29472, MIT): olho a ~3 Hz com portão de mudança; 0–5 quadros por passo; +17 a +48 pontos em tarefas dinâmicas.
- swoop (FSQ-Lab, MIT): 4 fps, espera assentar, executa a ação enquanto o modelo escreve; ~3 s até a 1ª ação.
- OpenSkydive-9B: 112–130 ms/passo numa RTX PRO 6000; 40 % em 60 tarefas; pede 24 GB (não cabe na 5060 Ti de 16 GB).
- Holo-3.1-4B (Apache) e GUI-Owl-1.5-4B (MIT) cabem em 16 GB: ~0,5–0,7 s por passo na mesma RTX PRO 6000, 8–10 % das
  tarefas completas, ~46–51 % no teste de achar elemento. Nenhum medido em 5060 Ti nem em tela de MC.

## Desenho
1. Reflexo (local, sem modelo): feed → mudou? → assentou? → catálogo/OCR → age no passo previsto, confere, segue.
2. Apoio local (opcional): modelo de 4B no servidor, só propõe um ponto. Nunca no notebook.
3. Claude: escreve o plano com condições ("quando aparecer X, faça Y; prazo Z") e recebe só a exceção, com os quadros-chave.

Regras que não mudam: diálogo desconhecido = foto e parar; só age com mandato; F12; um piloto por vez; valor por teclado.

## P1: resultado (24/12, Mac)
Acervo: 2.342 fotos (619 de janela, lidas a 2×; 1.723 de tela, a 1×). Regra em `sondas/olho.py`: corpo do aviso nos dois sentidos
+ rótulo do botão + geometria da referência; dois lugares possíveis = não age.
- 79 botões apontados (72 em janela, 7 em tela inteira), nenhum errado. Janela: 67 iguais ao catálogo por foto; 5 "Leave" que
  a foto não resolve por posição, vistos na imagem ou da mesma variante de uma vista. Tela: os 7 vistos na imagem.
- Calou em 4 fotos de avisos conhecidos: AAF Export Log (3) e layout de teclado, 1ª variante (1). Também não cobre o × do
  Premiere (sem texto) nem "ativação/trial" (o rótulo Continue não casa com a ação "ENTER"). Os "esperar" ficam com a foto.
- Tempo: janela 41 ms mediana (p95 130); tela 308 ms (p95 469, com 3 leituras em paralelo), ~1 núcleo por processo. Regra: 6–12 ms.
- ⛔ Defeito no piloto ATUAL: `vigia_comum.reconhecer` casou "Effect does not apply. [OK]" (249×141) com "sair do MC" (203×113,
  escala 1,23); 2 arquivos da mesma cena. Só vale no contexto `fechar`. ✅ CORRIGIDO em 24/12 (ok do autor), só com a foto e nos dois sistemas:
  correlação do desenho (letras e botões, sem o fundo) ≥ 0,85. Nas 619 fotos só as 2 do engano mudaram.
- Limites: a regra foi ajustada uma vez depois da 1ª rodada ("agaln" = "again"); muitas fotos são da mesma cena; o Resolve não
  tem catálogo. 79 acertos não provam erro zero: a P3 (sombra) continua necessária.

## P2: resultado (24/12, Windows 11 26300, notebook)
`p2_windows.ps1` rodou sem conserto, em 8 s. MC 24.6 aberto na Select Project (sem projeto carregado); 1920×1080.
| | Mac M4 | Windows |
|---|---|---|
| ler um diálogo a 2× (mediana) | 41 ms (619 fotos) | 13,5 ms (20 fotos do catálogo; máx. 61) |
| ler a tela inteira | 308 ms (3 leituras em paralelo) | 35 ms (máx. 41) |
| fotografar a tela | não medido em separado | 21 ms |
| botões apontados no mesmo catálogo | 12, nenhum errado | 12, nenhum errado |
- O OCR do Windows lê "OK" como "0K": sem normalizar eram 10 e dois silêncios. Corrigido em `sondas/olho.py` DEPOIS de ver o resultado.
- Sonda: 244 MB de pico, 31 % de um núcleo no processo dela.
- Limites: só 20 fotos (o acervo do Mac tem 2.342); a tela lida estava quase vazia; o tempo é só do reconhecimento.
- Com o `LAB_WINDOWS` aberto (`resumo_com_projeto.json`): tela 46 ms (máx. 55), foto 23 ms, diálogo 14,5 ms; 681 MB de RAM livre na máquina.

## P3: resultado (24/12, Windows, MC 24.6, projeto `LAB_WINDOWS`)
O app abriu e fechou o MC de verdade; o olho, noutro processo, só leu a tela (`sondas/p3_sombra.py`, `p3_olho.ps1`). 4 rodadas de ~60 s.
- Rodada 4 (a que não serviu de ajuste): 3 avisos, 3 apontados na janela certa; nos 2 respondidos por clique, a 1 e 0 px do clique do app; no
  "Leave" (o app usa ENTER) o ponto caiu dentro da janela. Nenhum apontamento sem aviso. Rodadas 2 e 3, relidas com a mesma regra: igual.
- ⛔ A rodada 1 não viu nada: os avisos abriram no 2º monitor e o olho só lia o principal. Agora lê todos, em pixels reais.
- ⛔ Com o catálogo do piloto sozinho o olho acertava 1 de 3: o trial não tem botão no texto do catálogo, e a licença veio com OUTRA frase ("In order to
  continue, you must connect to the internet to maintain your license"). As duas entradas (`EXTRAS`) existem só na sonda.
- **O olho chega DEPOIS do app:** a leitura fica pronta 0,3 a 1,5 s depois da resposta do app. Da mudança à leitura: 0,51 s de mediana, 1,6 s no pior.
- Custo: ~55 % de um núcleo e 370 MB com dois monitores (1 GB antes de soltar a memória a cada leitura).
- Ele lê TUDO o que está na tela, de qualquer programa: num produto, só a janela do programa pilotado.
- Limites: 3 avisos diferentes, um programa, uma máquina; não houve aviso coberto por outra janela nem aviso desconhecido.

**Leitura:** para aviso conhecido, a foto da janela que o app já usa é mais rápida e funciona coberta: o olho não a substitui. O lugar dele é o
que a foto não resolve: dizer O QUE está escrito num aviso desconhecido (hoje uma pergunta ao modelo, 3–6 s) e notar que nada mudou.

## Provas
- P1 Olho em replay: OCR + catálogo sobre as fotos guardadas do MC/Premiere/Resolve. Régua: zero ponto errado sem aviso.
- P2 Windows: captura e OCR do próprio Windows, com o MC aberto: tempo, CPU, RAM.
- P3 Sombra: o olho roda junto numa pilotagem real, sem agir; compara o que faria com o que foi feito.
- P4 Apoio local: 50 alvos do MC, Holo × GUI-Owl × Claude: acerto, tempo, erro calado.
- P5 Sessão viva: `claude` mantido aberto × um processo por pergunta (como é hoje no localizador).

## Decisões pendentes
1. ✅ O engano do `reconhecer` foi corrigido; P2 e P3 feitas. 2. ✅ Feito em 24/12 (`cicloassist/piloto/leitura.py`): a frase do aviso desconhecido, lida da foto da janela, dita ao editor sem clicar; 0,4 s em 9 fotos reais. Falta o Mac e a prova ao vivo.
3. Placa do servidor: não trocar os 16 GB por causa disto enquanto P4 não existir.

## Fontes
https://openai.com/pt-BR/index/meet-skydive/ · https://github.com/19PINE-AI/aoi · https://github.com/FSQ-lab/swoop ·
https://openskydive.ai/benchmarks/ · https://openskydive.ai/ecosystem/ · https://huggingface.co/Hcompany/Holo-3.1-4B ·
https://huggingface.co/mPLUG/GUI-Owl-1.5-4B-Instruct
