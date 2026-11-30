# A bin num arquivo só, com cadeado — proposta (2026-11-28)

Página: https://claude.ai/artifact/QLRn2es9D8aKjS2RsM2Myf. Substitui a proposta do índice (`../2026-11-28-carta-na-rede/proposta.md`): com a bin num
arquivo só, o índice não é mais necessário.

## Por que mudar

| | hoje: um arquivo por mídia | proposta: um arquivo por bin |
|---|---|---|
| abrir uma bin de 5.000 mídias no NAS | 227 s | ~0,02 s para ler um arquivo de ~4 MB (medido: 3,7 MB) |
| gravar 5.000 mídias no NAS | 14 min (76 ms por arquivo) | ~0,2 s (um arquivo) |
| dois editores editando o mesmo item | vale a última gravação, sem aviso | só quem tem o cadeado edita; os outros leem |
| saber quem está mexendo | não há | o cadeado diz quem, em que máquina e desde quando |
| levar uma bin ou timeline para outro projeto | vários arquivos que se referem entre si | um arquivo que carrega tudo o que usa |
| mover uma mídia entre bins pelo Finder | pode | só pela janela, como no Avid |
| um arquivo estragado | perde uma mídia | perde a bin, mas a versão anterior fica guardada |

Os motivos que levaram ao formato de hoje (plano da Carta, §4.2 e §4.5), e a resposta a cada um:
1. *"Trava em SMB não é confiável e fica órfã."* O cadeado não é a trava do sistema: é um arquivo NOSSO, criado só
   se ainda não existir, renovado de tempos em tempos por quem o tem. Quem olha de fora não compara relógios: vê se a
   renovação PAROU. Parado por 30 minutos, a janela oferece "Assumir".
2. *"Quem leu antes da trava e grava depois apaga o outro."* Só quem tem o cadeado grava, e confere que ainda é o
   dono antes de cada gravação. Perdeu o cadeado: grava uma CÓPIA e avisa, nunca por cima.
3. *"Um arquivo estragado perde pouco."* A gravação continua de uma vez (parcial + troca) e a versão anterior vai
   para `.carta/versoes/`, como o Attic do Avid.

## Medido (NAS `nas` por SMB, Mac mini, 2026-11-28)

- Criar o cadeado só se não existir (`O_CREAT | O_EXCL`): 4 processos ao mesmo tempo, **30 de 30 rodadas com um
  vencedor só**. ⬜ Entre DUAS máquinas (Mac × Windows) não medido.
- Renovar o cadeado (parcial + troca): 80–87 ms; outro processo leu o valor novo na hora. ⬜ Outra máquina, com o
  cache do `smbfs`, não medido.
- Ler um arquivo de 3,7 MB: 0,02 s; gravar: 0,18 s; a data de uma pasta: ~3 ms.

## O desenho

### Pastas, bins e o projeto
- A raiz com `.carta/projeto.json` continua sendo a Carta (o projeto). **As pastas são só organização**, do editor,
  pelo Finder ou pela janela.
- **A bin é um arquivo** `<nome>.cartabin` (JSON por dentro, formato `bin/1`): as mídias (a identidade de cada uma),
  os itens (subclipes, sincronizados, multicâmera), as timelines e as colunas da bin. Duplo clique no Finder pode
  abrir no Ciclo Assist.
- **A bin carrega tudo o que usa**, como a bin do Avid: a timeline leva a identidade de cada mídia que usa. Puxar uma
  bin leva tudo, sem abrir outras. A mesma mídia em duas bins é a mesma `id` nas duas.
- A quarentena reconhece o `.cartabin` e o `.cartalck` como nossos.

### O que fica FORA da bin: o diário
Onde cada mídia está em cada máquina (as formas, o relink) continua no diário de cada máquina, sem cadeado. **Quem
abriu a bin só para ler relinka no seu computador** sem pedir a bin a ninguém. Regra: o que é conteúdo da bin vai na
bin; o que é de uma máquina fica no diário (o ângulo vigente do grupo, que hoje está no diário, passa para a bin).

### O cadeado
- `<nome>.cartalck`, ao lado da bin (decisão 1): a `id` da bin, quem (usuário), máquina, desde, um contador e um sinal
  único (token). Renomear a bin pela janela renomeia os dois.
- **Pegar:** ao abrir a bin, se estiver livre, como no MC. Criado só se não existir; quem não conseguiu abre em
  leitura.
- **Conferir e renovar** (autor, 2026-11-28): UM ciclo de 5 s para tudo o que é conferir — quem lê olha se a bin
  mudou; quem tem o cadeado olha se ele ainda é seu (a data e o tamanho do `.cartalck`, poucos ms; lido só se mudou).
  A RENOVAÇÃO (gravar o contador, ~80 ms no NAS) é a cada 60 s: o prazo de "parado" é de 30 min, e 20 bins abertas
  custam 20 gravações por minuto, não 20 a cada 5 s.
- **Liberar:** ao fechar a bin ou o app; o fato vai ao diário.
- **Parado:** quem está de fora vê o contador sem mudar por 30 minutos do SEU relógio (decisão 2) → "a bin está com Fulano, parada
  desde 15:02 — Assumir". Assumir troca o cadeado, espera 1 s e relê: se o sinal ainda for o seu, ganhou (dois
  assumindo juntos: um fica, o outro volta à leitura). Vai ao diário.
- **A máquina que perdeu o cadeado** (dormiu, saiu da rede) descobre ao renovar ou ao gravar, avisa o editor e grava
  o que estava fazendo como **"<bin> – cópia de <quem> <data>"** na mesma pasta.

### Gravar
- A cada gesto (como hoje), depois de conferir o cadeado (~15 ms no NAS): a versão anterior vai para
  `.carta/versoes/<id da bin>/`, a nova entra de uma vez (parcial + troca).

### Ler e ver as mudanças
- Quem lê confere a data do arquivo da bin a cada ~5 s com ela aberta (um `stat`, poucos ms) e relê quando muda.
- **Em leitura pode:** ver, filtrar, puxar mídias e timelines para o NLE, copiar itens para uma bin sua, relinkar na sua
  máquina. **Não pode:** mexer no conteúdo daquela bin (mandar, mover, renomear, tirar, mudar colunas).
- Mover itens entre bins pede o cadeado das duas; copiar pede só o do destino.
- O que lê o projeto inteiro (anexar, os candidatos do relink, o Conformar) abre todas as bins: um arquivo por bin, e a
  conferência pela data da pasta descobre bins novas.

### Na janela
- Na coluna e na barra da bin: o cadeado (aberta por você · aberta por Fulano na máquina X desde 15:02 · parada).
- Em leitura, as ações de edição ficam apagadas, com a frase do porquê; "Assumir" só quando parada.

## O que se aproveita
A leitura passa por poucas funções (`referencias.todas`, `itens.todos`: 4 e 11 arquivos as usam) e os dicionários de
mídia e item não mudam de forma: quem consome (vista, navegador, entregas, Conformar) segue igual. Mudam as escritas
(`anexar.mandar_*`, `vitrine.mover/renomear`, `referencias.criar`, a quarentena, as colunas) e a janela. Um conversor
leva as Cartas de teste ao formato novo (cada pasta com referências vira uma bin com o nome dela; os `.json` antigos vão
para `.carta/antigo/`, nada se apaga). As Cartas de teste são descartáveis.

## Limites
- Mover uma mídia entre bins pelo Finder deixa de existir (só pela janela).
- Renomear ou mover a bin pelo Finder enquanto alguém a tem aberta: quem a tem procura a bin pela `id` ao gravar; não
  achando, grava a cópia.
- O relógio só aparece na frase ("desde 15:02"); a decisão de "parado" não depende dele.

## Medir antes de construir
1. O cadeado entre duas máquinas (Mac × Windows) no NAS: um vencedor só.
2. Quanto tempo a renovação de uma máquina leva para aparecer na outra (cache do `smbfs` e do Windows).
3. Trocar o arquivo da bin com ele aberto em outra máquina (no Windows a troca pode ser recusada: tentar de novo).
4. Máquina que dorme ou sai da rede com o cadeado: o "parado" aparece no prazo (1–2 min no teste), e a volta dela grava a cópia.
5. Uma bin de 5.000 mídias no SSD, no V-001 e no NAS (abrir, gravar).

Só no Mac, hoje: 1 com dois processos (feito), 4 desligando a rede do Mac mini, 5. Com o Windows: 1, 2 e 3.

## Obra Y
1. O formato `bin/1`, a leitura sobre as bins (as mesmas formas de dicionário) e o conversor.
2. O cadeado: pegar, renovar, liberar, parado, assumir; os fatos no diário.
3. A gravação: conferir o dono, as versões, a cópia de quem perdeu o cadeado.
4. A janela: o cadeado à vista, o modo leitura, mover e copiar entre bins.
5. As medidas e os testes (dois processos disputando; cadeado parado; dono perdido grava cópia; bin trocada por fora;
   conversor; quarentena). O Windows quando estiver aqui.

Depois: a 5.4 (relink), que mexe só no diário e não muda com isto.

## Decisões do autor (2026-11-28)

1. **O cadeado como o `.binlck` do MC e o `.prlck` do Premiere Productions**, que o editor já conhece — inclusive
   apagá-lo à mão quando o programa caiu sem liberar a bin. ⇒ o cadeado fica **ao lado da bin**, visível:
   `CENA 07.cartabin` + `CENA 07.cartalck` (com a `id` da bin dentro). Apagar o `.cartalck` à mão = liberar.
2. **"Parado" só depois de 30 minutos sem renovação** (2 min era pouco). O prazo é configurável: 1–2 min nos testes
   controlados.
3. **Quem trabalha não perde o cadeado sem saber** (o editor uma hora num corte): com o app aberto a renovação segura o
   cadeado, e ele só fica parado se o app caiu, a máquina dormiu ou a rede sumiu por 30 min. Se a renovação falhar ou
   o cadeado não for mais dele (assumido, apagado à mão), a janela avisa NA HORA (na próxima conferência, ≤5 s), a bin
   passa a leitura e o que ele fizer depois vai para a cópia "– cópia de <quem>". Nada do trabalho se perde.
4. **As versões guardadas (o nosso Attic) são o backup**: todas, por enquanto.
5. Valem as outras propostas: `.cartabin`; pegar o cadeado sozinho ao abrir a bin livre; mover entre bins só pela
   janela.
