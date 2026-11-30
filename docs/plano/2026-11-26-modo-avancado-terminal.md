# O modo avançado: um terminal de verdade dentro do Assistir (2026-11-26)

Conversa de planejamento com o autor (2026-11-26). Página: https://claude.ai/artifact/VS1e2wBV4AkXbxvbdtbV2w. Nada de
código além do spike da fase 0 até o ok da ordem. As cinco decisões estão tomadas (ver o fim).

## A ideia (do autor)

O chat da aba Assistir é uma interface de conversa por cima do `claude -p`: bom e simples, mas limitado. O autor quer, no
app, a mesma liberdade e conforto do Claude Code no terminal. Proposta aceita como direção: **dois modos**. O **chat** continua
o padrão, para quem quer simplicidade; o **terminal** é um modo avançado, um terminal LEGÍTIMO (pseudo-terminal) rodando o
`claude` interativo, com o tema do app e as ferramentas do app.

## Como fica (o desenho proposto)

```
Ajustes › Geral ── "Modo avançado (terminal)" — só o ADMINISTRADOR do computador liga (política do sistema)
aba Assistir
   ├─ Chat (como hoje, o padrão): painel do serviço (7824) → claude -p … --restricted --tools "" (ADR 0005)
   └─ Terminal, NO LUGAR do chat quando o modo está ligado: webview LOCAL `app/ui/terminal.html` (xterm.js empacotado)
         ⇅ IPC do Tauri (só página local fala com o Rust: capabilities/default.json)
      Rust: pseudo-terminal (crate portable-pty — ConPTY no Windows, openpty no Mac)
         └─ claude (interativo) --mcp-config {ciclo: http://127.0.0.1:7824/mcp/<segredo>} --strict-mcp-config
                                --append-system-prompt <persona> --allowedTools <as de leitura> --tools <nível>
               └─ as MESMAS ferramentas do app (ponte gRPC do MC, Premiere, Resolve, Carta, cache…)
```

1. **O chat não muda.** Com o modo avançado ligado (Ajustes › Geral), o terminal TOMA O LUGAR do chat na aba Assistir
   (decisão do autor) — não há chave na aba; só um dos dois existe por vez (duas conversas mexendo no MC ao mesmo
   tempo quebram a regra "um turno por vez").
2. **Página local, não remota.** Os painéis servidos por HTTP não ganham IPC de propósito (mostram texto que um modelo
   escreveu); o terminal é uma página empacotada no app, com o xterm.js vendorizado (sem CDN).
3. **O pseudo-terminal mora no Rust**, não no serviço Python: ConPTY no Windows sem dependência nova no serviço, e o
   processo morre junto com a janela (grupo de processos no Mac, Job Object no Windows) — a regra do supervisor.
4. **Roda o `claude` direto, não um shell.** Quando o Claude sai (`/exit`, ou cai), a tela mostra só o botão
   **"Nova sessão"** (decisão do autor): nenhum shell solto.
5. **As ferramentas do app pelo mesmo MCP**, a persona do Assist pelo `--append-system-prompt`, o ofício pelo
   `consultar_o_metodo` (como hoje). As de leitura passam sem perguntar (`--allowedTools`), igual ao chat.
6. **Ferramentas nativas: o COMPLETO** (decisão do autor): todas as do Claude Code (Bash, Edit, Write, Read, busca…)
   além das do app. Quem liga é o administrador, sabendo disso (ver a política abaixo).
7. **O tema do app:** cores do design system, IBM Plex Mono, o mesmo fundo do painel.
8. **A pasta de trabalho é a de dados do app** (decisão do autor): `~/Library/Application Support/CicloAssist/terminal`
   no Mac, `%LOCALAPPDATA%\CicloAssist\terminal` no Windows.

## A política: só o administrador do computador liga (decisão do autor)

A opção vai em TODAS as cópias do app (decisão do autor), travada pelo ADMINISTRADOR do computador: contas locais
comuns e convidados não ligam sem a senha dele. Nas máquinas do autor, o administrador é ele. A escolha NÃO mora no `app.json` do usuário (que ele mesmo edita), e sim num
arquivo de POLÍTICA do sistema, lido pelo app ao abrir e de novo a cada vez que o terminal sobe:

| | Windows | macOS |
|---|---|---|
| onde | `%ProgramData%\CicloAssist\politica.json` | `/Library/Application Support/CicloAssist/politica.json` |
| quem escreve | Administradores e SYSTEM (ACL explícita); Usuários só leem | dono `root`, `644`; a pasta `root` `755` |
| como o app pede | UAC: o próprio executável elevado (`--politica …`) | o diálogo do sistema "digite a senha de um administrador" (`with administrator privileges`) |
| o que diz | a conta do administrador que ligou para si; e as liberações TEMPORÁRIAS: `{conta, sessão de logon, hora do boot}` | igual (sessão = o *audit session id* do login) |

- ⛔ A pasta de sistema SOZINHA não protege: o banco mediu subpastas do `ProgramData` criadas sem elevação e graváveis
  pelo usuário, e `/Library/Application Support/<fabricante>` com `drwxrwxrwx`. Daí a ACL/o dono explícitos — e o app
  RECUSA a política se o arquivo for gravável por quem não é administrador (alguém afrouxou a permissão).
- **A liberação é POR CONTA e, para conta comum ou convidado, POR SESSÃO** (decisão do autor): vale só para a conta
  que o administrador liberou, naquela sessão de login. Sair da conta ou reiniciar o computador = volta o chat normal, e
  é preciso liberar de novo. Como: a liberação grava a identidade da sessão — Windows, o identificador do logon (LUID do
  token) e a hora do boot; Mac, o *audit session id* do login e a hora do boot (`kern.boottime`); se um dos dois mudar,
  ela não vale. ⬜ Interpretação a confirmar: a conta do PRÓPRIO administrador que liga para si fica ligada (pede a
  senha ao ligar e ao desligar), sem expirar.
- Para quem não é administrador, a opção aparece cinza com "só o administrador deste computador liga este modo".
- Limite honesto: é a trava de um recurso do app, não um cofre — quem tem a senha de administrador ou já roda o
  `claude` no Terminal do sistema não é impedido por ela.
- Linha nova na matriz de plataforma ("configuração que só o administrador muda"), os dois lados medidos na fase 2.

## O que se ganha e o que se perde

| | Chat (hoje) | Terminal (modo avançado) |
|---|---|---|
| Comandos `/`, plano, Esc, retomar, skills, subagentes | não | sim |
| Ver cada passo, contexto, custo | parcial | sim |
| Ferramentas nativas | nenhuma (ADR 0005) | por nível |
| Cartão de aprovação sem prazo, com o plano legível (ADR 0008) | sim | a pergunta do Claude Code, em texto |
| Miniaturas, andamento, arrastar clipe do MC | sim | arrastar vira referência colada (fase 3) |
| A conversa zera por visita | sim | não: `/clear` é do usuário |

## A medir no spike (antes de qualquer decisão de produto)

- **A aprovação de escrita espera sem prazo no modo interativo?** No `-p` eram 60 s (ADR 0008). Se esperar, a ferramenta
  de escrita roda direto depois do "sim" no terminal — e a CONFERÊNCIA (`registro.ferramenta(conferir=…)`) tem de rodar na
  execução, não só antes do cartão.
- O que sobra com `--tools ""` e com `--restricted` no modo interativo (o `system/init`, como o spike
  `o_que_o_restricted_deixa.py` mediu no `-p`).
- O `pedir_confirmacao` não é usado no terminal: confirmar que nenhuma ferramenta depende do cartão para executar.
- Teclas: Esc, Ctrl+C, Cmd+K, colar, arrastar arquivo; o foco entre a barra do app e o terminal.
- Windows: ConPTY com UTF-8, o caminho do `claude` (`binarios.achar`, o PATH do launcher), sem PowerShell no meio.

## Medido no spike da fase 0 (2026-11-26, Claude Code 2.1.332, Mac) — `spikes/terminal_espera_aprovacao.py`

- ⛔⛔ **Sem `--permission-mode`, o interativo aprova SOZINHO**: o modo padrão é o automático (um classificador), e ele
  chamou sem perguntar até uma ferramenta descrita como "apaga uma bin, sem volta". ⇒ O terminal sobe com
  `--permission-mode manual` + `--allowedTools` (as de leitura), o mesmo desenho do chat.
- **No modo manual a pergunta é da TELA, antes da chamada** — não é chamada MCP, então o prazo de 60 s do ADR 0008 não
  vale para ela; a ferramenta só rodou depois do Enter (330 s sem resposta medidos: nada desistiu, e a ferramenta rodou depois do Enter).
- ⚠️ **A confiança na pasta**: na 1ª abertura numa pasta nova o padrão selecionado é "No, exit" — um Enter direto fecha o
  Claude. ⇒ O app marca a pasta `CicloAssist/terminal` como confiável ao criá-la.
- ⚠️ **A conferência não roda na chamada direta** (código, `mcp/servidor.py`): o servidor executa a ferramenta de escrita
  chamada direto (o caminho do automático do chat), mas a `conferir=` só roda no caminho do cartão. ⇒ Fase 2: a
  conferência na execução, e um papel próprio no MCP (`…/terminal`, como os Fluxos), para o servidor saber quem chama.
- ⚠️ O interativo herda a configuração do usuário (`~/.claude/settings.json`: hooks, plugins, linha de status) — a
  contenção por `--settings` fica a medir.
- Registrado no banco: `transversal/cli-do-modelo-como-motor.md` (§ 2026-11-26).

## As fases

| # | fase | sai pronto quando |
|---|---|---|
| 0 | Spike (Mac): pseudo-terminal + xterm.js numa janela local, `claude` com o MCP do app | as ferramentas do app aparecem; uma leitura e uma escrita no MC passam; a aprovação espera mais de 5 min |
| 1 | O modo na aba Assistir: a opção em Ajustes › Geral, o terminal no lugar do chat, o tema, abrir/fechar, morrer com o app | pilotado no Mac, com o MC aberto |
| 2 | A política do administrador (Mac e Windows: o arquivo protegido, a elevação, a recusa do arquivo frouxo, a opção cinza para os outros, a liberação temporária que expira ao sair ou reiniciar) e a conferência na execução | testes + uma conta COMUM de teste que não consegue ligar sozinha e perde a liberação ao sair |
| 3 | O conforto: arrastar do MC/Finder vira referência, retomar a última sessão, o NLE de trabalho no prompt, atalhos | pilotado |
| 4 | Windows e o banco: ConPTY provado no notebook, linha nova na matriz de plataforma, spike de regressão | a suíte e o spike na outra plataforma |

## Decidido (autor, 2026-11-26)

1. Ferramentas nativas: o **completo**.
2. A opção fica em **Ajustes › Geral**; ligada, **o terminal toma o lugar do chat**.
3. Quando o Claude sai: só o botão **"Nova sessão"**.
4. A opção vai em **todas as cópias do app**, e só o **administrador** do computador liga. Para conta comum ou
   convidado, a liberação vale **só para aquela conta, naquela sessão**: sair ou reiniciar = volta o chat normal.
   (A pergunta original era "quem vê o modo"; o autor respondeu "quem pode ligar" — as duas respostas se encaixam.)
5. A pasta de trabalho: a **de dados do app**.
