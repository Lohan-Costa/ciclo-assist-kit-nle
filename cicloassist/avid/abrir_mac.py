"""Abrir e fechar o Media Composer no MAC, e abrir ou CRIAR um projeto nele — o par do `abrir.py` (Windows).

Pedido do autor (2026-12-08, aula de IA agêntica): "abra o Resolve, converta as mídias e sincronize no Media Composer"
pelo app do Claude, no Mac, com o MC em TRIAL — as janelas do trial são do zelador, não do editor.

MEDIDO em 2026-12-08 (MC 25.12 Ultimate em trial, macOS 15.6.1, monitor 1920×1080 escala 1), do lançamento ao projeto:

| tela | como se reconhece | resposta |
|---|---|---|
| "Avid Media Composer Activation" (538×423, ~2 s depois de abrir) | o TÍTULO | Continue (o "Trial Mode" já vem marcado) |
| "In order to continue, you must connect to the internet…" | "Avid Media Composer", com dono, ~463×115 | OK |
| "Select Project" (1352×914, ~25 s depois) | o TÍTULO | lista: digitar o nome + Enter · criar: aba New Project |
| barra de carregar (sem título, ~408×128) | título vazio | esperar |
| projeto aberto | principal `Avid Media Composer Ultimate  - <projeto>` e nada mais | — |

- Nenhum aviso de teclado nem de volume nesta máquina (no Windows os dois aparecem). Janela pequena DESCONHECIDA =
  o caminho LENTO (abaixo): foto em `<dados>/piloto/avisos_novos/`, o agente olha, o código decide; nada às cegas.
- ⛔ O Qt do MC não mostra botões à acessibilidade (`entire contents` vazio): o clique é por POSIÇÃO, sempre relativa ao
  retângulo DESTA abertura (a Select Project nasceu em x = 264 e, depois do Close Project, em x = 274). Tamanho da
  janela diferente do medido = os pontos são achados pela tela e guardados para aquele tamanho.
- ⭐ Abrir projeto que existe: o foco já está na lista; DIGITAR o nome move a seleção (busca do Qt) e Enter abre: 5,4 s.
- ⭐ Criar: aba New Project → nome (Cmd+A + digitar) → Format (lista ▸ HD 1080 ▸ 1080p/25, por clique, abrir e escolher no
  MESMO gesto: o menu fecha quando o foco sai) → Create: ~5 s. O formato se CONFERE pela API depois (`tipo`).
- ⭐ Fechar o projeto: File › Close Project pelo NOME do menu (System Events), sem foco: ~1 s.
- ⭐ Fechar o MC: Quit pelo menu → "Leave the application?" (SEMPRE vem) → Leave pela posição dentro dele
  (`piloto/apps.fechar_mc` da família, 6,1 s medidos em 27/11).
- ⛔ Abrir SEM o `LANG` da sessão: o MC herda `pt_BR.UTF-8` do terminal e aborta na abertura (matriz de plataforma, B).
- ⛔ Antes de cada clique/tecla, o app da frente é conferido por `lsappinfo` (a tecla com o Terminal na frente vai para a
  sessão do Claude Code). O freio do piloto: F12, o arquivo PARAR, e mexer no mouse.

⭐⭐ **SEM RECUSA (autor, 2026-12-08):** "um pedido não visto antes, o Claude deve acompanhar mais de perto o processo para
encontrar o caminho e ir guardando no piloto a forma da operação ser mais automática depois". Então, onde o caminho
medido não vale (formato fora da tabela, Select Project de outro tamanho, janela que ninguém viu), o caminho LENTO entra:
a foto da tela, o localizador (acha e CONFERE o ponto com a cruz) e o agente do piloto (o modelo sugere, o código decide
— `piloto/auxilio.julgar`). O que deu certo fica em `<dados>/piloto/aprendido_mc_mac.json` e na próxima vez é direto.
Janela que pede uma DECISÃO (apagar, substituir, escolher entre dois caminhos): a operação devolve a PERGUNTA com os
botões, o Claude pergunta ao editor e chama de novo com `resposta_ao_aviso` — o botão escolhido é clicado e aprendido.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger("cicloassist.avid.abrir_mac")

PROCESSO = "AvidMediaComposer"
APLICATIVO = "/Applications/Avid Media Composer/AvidMediaComposer.app"
SELECT_PROJECT = "Select Project"
ATIVACAO = "Avid Media Composer Activation"

Relatar = Callable[[str, float | None, str], None]

#: A Select Project medida (pontos) e os pontos dela, relativos ao canto de cima/esquerda. Outro tamanho: o localizador
#: acha e o achado fica aprendido para aquele tamanho.
TAMANHO_SELECT = (1352, 914)
_PONTO = {"aba_novo": (830, 132), "nome": (751, 253), "formato": (751, 333), "create": (1263, 845)}
_ALVOS = {"aba_novo": "a aba 'New Project' no alto da janela Select Project",
          "nome": "o campo de texto 'Project name' (a caixa onde se digita o nome do projeto)",
          "formato": "a lista suspensa 'Format' (a caixa com o formato atual, ex. 1080p/25)",
          "create": "o botão 'Create' no rodapé, à direita do 'Quit'"}
#: O menu Format: cada GRUPO a uma distância em y do campo Format, todos a 155 pt à esquerda dele; o submenu abre 68 pt à
#: esquerda do campo, na altura do grupo (medido 2026-12-08).
_GRUPO_DY = {"Ultra HD": 26, "2K": 46, "4K": 66, "8K": 86, "16K": 106, "HD 1080": 126, "HD 720": 146, "NTSC": 166,
             "PAL": 186, "Custom": 215}
_GRUPO_DX, _SUBMENU_DX = -155, -68
#: HD 1080 ▸ <item>: a distância em y da linha do grupo (o separador antes do 1080p dá 29).
_ITENS = {"HD 1080": {"1080i/50": 0, "1080i/59.94": 20, "1080p/23.976": 49, "1080p/24": 69, "1080p/25": 89,
                      "1080p/29.97": 109, "1080p/30": 129, "1080p/50": 149, "1080p/59.94": 169, "1080p/60": 189,
                      "1080p/100": 209, "1080p/119.88": 229, "1080p/120": 249}}
#: Continue da Activation e OK do aviso de licença/internet, relativos ao canto da janela deles.
_CONTINUE = (469, 397)
_OK_LICENCA = (162, 87)
_TAMANHO_LICENCA = (463, 115)

PRAZO_DE_ABRIR_S = 300.0
PRAZO_DE_SAIR_S = 300.0
MAX_CONSULTAS = 6


class McNaoAbreMac(RuntimeError):
    pass


class PerguntaAoEditor(McNaoAbreMac):
    """A tela pede uma decisão do editor: a frase traz a pergunta e os botões; com a resposta, chamar de novo."""


def _sem_relato(*_):
    return None


def _mods():
    from ..piloto import maos_mac, olhos_mac  # noqa: PLC0415 — só no Mac (ctypes de CoreGraphics)
    return maos_mac, olhos_mac


# ── o que foi aprendido ──────────────────────────────────────────────────────

def _arquivo_aprendido() -> Path:
    from ..servico import config as _config  # noqa: PLC0415
    return _config.pasta() / "piloto" / "aprendido_mc_mac.json"


def aprendido() -> dict[str, Any]:
    try:
        return json.loads(_arquivo_aprendido().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _aprender(secao: str, chave: str, valor: Any) -> None:
    """Guarda o que o caminho lento achou. ⚠️ Um defeito ao guardar não derruba a operação."""
    try:
        a = aprendido()
        a.setdefault(secao, {})[chave] = {**(valor if isinstance(valor, dict) else {"valor": valor}),
                                          "quando": time.strftime("%Y-%m-%d %H:%M")}
        arq = _arquivo_aprendido()
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")
        log.info("aprendi %s/%s = %s", secao, chave, valor)
    except OSError as e:
        log.warning("não guardei o aprendido (%s/%s): %s", secao, chave, e)


# ── o estado, pelas janelas ──────────────────────────────────────────────────

def _janelas() -> list[dict]:
    _m, o = _mods()
    return o.janelas(PROCESSO)


def _pid() -> int | None:
    r = subprocess.run(["pgrep", "-x", PROCESSO], capture_output=True, text=True)
    return int(r.stdout.split()[0]) if r.returncode == 0 and r.stdout.split() else None


def aberto() -> bool:
    return _pid() is not None


def _tam(j: dict) -> tuple[int, int]:
    x0, y0, x1, y1 = j["ret"]
    return x1 - x0, y1 - y0


def projeto_do_titulo(titulo: str) -> str:
    m = re.match(r"^Avid Media Composer(?:\s+[^-\s][^-]*?)?\s+-\s+(.+?)\s*$", titulo or "")
    return m.group(1) if m else ""


def grupo_do_formato(formato: str) -> str:
    """O grupo do menu Format onde o formato mora (os nomes do MC 25.12)."""
    f = (formato or "").upper().replace(" ", "")
    if f.startswith("1080"):
        return "HD 1080"
    if f.startswith("720"):
        return "HD 720"
    for nome in ("NTSC", "PAL", "16K", "8K", "4K", "2K"):
        if nome in f:
            return nome
    if "UHD" in f or f.startswith("2160") or "ULTRA" in f:
        return "Ultra HD"
    return "Custom"


def _location_do_mcstate() -> Path | None:
    """A Location da Select Project: a pasta de cima do último projeto aberto, gravada no `MCState` do perfil
    (`/Users/Shared/AvidMediaComposer/Avid Users/<perfil>/MCState`; medido 2026-12-08: `/Volumes/…/PROJETO/PRODUCAO-A/`)."""
    raiz = Path("/Users/Shared/AvidMediaComposer/Avid Users")
    try:
        estados = sorted(raiz.glob("*/MCState"), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None
    for arq in estados:
        try:
            dados = arq.read_bytes()
        except OSError:
            continue
        for m in reversed(re.findall(rb"(/(?:Volumes|Users)/[^\x00-\x1f]{3,400}?)/(?=[\x00-\x1f]|$)", dados)):
            p = Path(m.decode("utf-8", "replace"))
            if "Avid Users" in p.parts:
                continue
            if p.parent.is_dir():
                return p.parent
    return None


def pasta_de_projetos() -> Path:
    return _location_do_mcstate() or Path.home() / "Documents" / "Avid Projects"


def _projeto_pela_api() -> dict[str, Any]:
    from .mcapi import MediaComposer, McApiErro  # noqa: PLC0415
    try:
        with MediaComposer() as m:
            return m.projeto()
    except (McApiErro, OSError, Exception):  # noqa: BLE001 — sem MC/sem projeto = vazio
        return {}


def _nome_pela_api() -> str:
    return Path(str(_projeto_pela_api().get("caminho") or "").rstrip("/")).name


# ── as mãos, sempre com o MC na frente conferido ─────────────────────────────

def _app_da_frente() -> str:
    r = subprocess.run("lsappinfo info -only name `lsappinfo front`", shell=True, capture_output=True, text=True,
                       timeout=10)
    return (r.stdout or "").strip()


def _bundle_da_frente() -> str:
    r = subprocess.run("lsappinfo info -only bundleid `lsappinfo front`", shell=True, capture_output=True, text=True,
                       timeout=10)
    partes = (r.stdout or "").split('"')
    return partes[-2] if len(partes) >= 3 else ""


def _devolver(bundle: str) -> None:
    """A frente volta a quem a tinha (na aula, o app do Claude). ⛔ Nunca o `devolver_ao_terminal` da família aqui: o
    serviço não é a sessão do terminal, e trazer o Terminal na frente do editor é o oposto do que ele vê."""
    if bundle and "avid" not in bundle.lower():
        subprocess.run(["osascript", "-e", f'tell application id "{bundle}" to activate'], capture_output=True,
                       timeout=15)


def _mc_na_frente() -> None:
    pid = _pid()
    if not pid:
        raise McNaoAbreMac("o Media Composer não está rodando")
    for _ in range(4):
        subprocess.run(["osascript", "-e", 'tell application "System Events" to set frontmost of '
                        f'(first process whose unix id is {pid}) to true'], capture_output=True, timeout=15)
        time.sleep(0.8)
        if "Avid" in _app_da_frente():
            return
    raise McNaoAbreMac(f"não consegui pôr o Media Composer na frente (está: {_app_da_frente()!r})")


def fechar_relatorio_da_avid() -> list[str]:
    """Fecha o "Relatório de Problemas" do macOS quando é de um processo da AVID (o `AvidIdentityHandler`, morto pelo
    próprio MC a cada abertura — banco `arrastar.md`), pelo botão OK da acessibilidade, sem foco. A QUEDA continua sendo
    dita ao editor (`falhas` em `abrir_programa`); só a janela, que esperaria um OK na frente dele, sai."""
    r = subprocess.run(["osascript", "-e", 'tell application "System Events" to if exists process "Problem Reporter" '
                        'then get name of every window of process "Problem Reporter"'],
                       capture_output=True, text=True, timeout=15)
    fechadas = []
    for nome in [n.strip() for n in (r.stdout or "").split(",") if n.strip()]:
        if "Avid" not in nome:
            continue
        c = subprocess.run(["osascript", "-e", 'tell application "System Events" to tell process "Problem Reporter" '
                            f'to click button "OK" of window "{nome}"'], capture_output=True, text=True, timeout=15)
        if c.returncode == 0:
            fechadas.append(nome)
            log.info("fechei a janela do macOS: %s", nome)
    return fechadas


def _clicar(x: float, y: float, espera: float = 0.6) -> None:
    maos, _o = _mods()
    if "Avid" not in _app_da_frente():
        raise McNaoAbreMac("o Media Composer saiu da frente antes do clique — não cliquei")
    maos.clicar(x, y)
    time.sleep(espera)


# ── o caminho LENTO: olhar a tela, achar, conferir, aprender ────────────────

class _Olhar:
    """As consultas ao modelo de UMA operação (custo, teto, o mesmo clique não se repete)."""

    def __init__(self, objetivo: str, relatar: Relatar, resposta: str = ""):
        self.objetivo, self.relatar, self.resposta = objetivo, relatar, (resposta or "").strip()
        self.custo, self.consultas = 0.0, 0
        self.clicados: set[str] = set()
        self.decisoes: list[dict[str, Any]] = []

    def _conta(self) -> None:
        self.consultas += 1
        if self.consultas > MAX_CONSULTAS:
            raise McNaoAbreMac(f"olhei a tela {MAX_CONSULTAS} vezes nesta operação e não achei o caminho "
                               f"(o que foi tentado: {'; '.join(d.get('o_que', '') for d in self.decisoes)})")

    def achar(self, alvo: str, regiao: tuple[int, int, int, int]) -> tuple[int, int]:
        """O ponto de `alvo` dentro de `regiao` (retângulo de TELA), achado e CONFERIDO pela cruz."""
        from ..piloto import localizador, tela  # noqa: PLC0415
        self._conta()
        self.relatar("olhando a tela do Media Composer para achar o caminho", None, alvo[:60])
        try:
            a = localizador.localizar(tela.fotografar(), alvo, regiao=regiao)
        except (localizador.NaoAchei, tela.SemTela) as e:
            raise McNaoAbreMac(f"não achei na tela {alvo}: {e}") from e
        self.custo += a.custo_usd
        self.decisoes.append({"o_que": f"achei {alvo[:50]}", "ponto": [a.x, a.y], "custo_usd": round(a.custo_usd, 4)})
        return a.x, a.y

    def janela_desconhecida(self, j: dict) -> str:
        """O agente do piloto olha a janela; o CÓDIGO decide (`auxilio.julgar`). Devolve "esperar" ou "clicou";
        levanta `PerguntaAoEditor` quando a decisão é do editor (com a resposta dele, clica e aprende)."""
        from ..motor import agentes as _agentes  # noqa: PLC0415
        from ..piloto import auxilio, localizador, tela  # noqa: PLC0415
        self._conta()
        x0, y0, x1, y1 = j["ret"]
        foto = tela.fotografar()
        regiao = (max(x0 - 200, 0), max(y0 - 150, 0), x1 + 200, y1 + 150)
        jpg = tela.jpeg(foto.recorte(regiao).img)
        agente = _agentes.buscar(auxilio.AGENTE)
        pedido = _agentes.montar_pedido(agente, {"programa": "Media Composer", "objetivo": self.objetivo,
                                                 "o_que_falhou": f"apareceu a janela '{j['titulo']}' ({_tam(j)[0]}×{_tam(j)[1]}) que o script não conhece",
                                                 "ja_tentado": [d["o_que"] for d in self.decisoes]})
        try:
            r, _s, custo = localizador.perguntar(jpg, pedido, sistema=agente.instrucao)
        except localizador.NaoAchei as e:
            raise McNaoAbreMac(f"há uma janela do Media Composer que eu não conheço ('{j['titulo']}') e não consegui "
                               f"lê-la: {e}") from e
        self.custo += custo
        r = auxilio.preferir_nao_avisar(r)
        acao, recusa = auxilio.julgar(r)
        guardada = _guardar_foto(jpg, j, r, acao)
        botoes = [str(b) for b in r.get("botoes") or []]
        escolhido = next((b for b in botoes if auxilio._norma(b) == auxilio._norma(self.resposta)), "") if self.resposta else ""
        self.decisoes.append({"o_que": f"janela '{j['titulo']}': {r.get('tela', '')[:80]}", "sugeriu": r.get("acao"),
                              "vale": acao, "botao": r.get("botao"), "foto": guardada, "custo_usd": round(custo, 4)})
        if escolhido:
            acao, r = "clicar", dict(r, botao=escolhido)
        if acao == "esperar":
            time.sleep(3.0)
            return "esperar"
        if acao == "clicar":
            botao = str(r["botao"])
            chave = f"{botao}|{r.get('texto_da_janela', '')[:80]}"
            if chave in self.clicados:
                raise PerguntaAoEditor(f"Já cliquei em '{botao}' nesta janela do Media Composer e ela continuou na tela: "
                                       f"{r.get('tela', '')} Peça ao editor para olhar o Media Composer.")
            self.clicados.add(chave)
            px, py = self.achar(f"o botão '{botao}' da janela de aviso do Media Composer. O ponto é sobre esse botão, "
                                "NUNCA sobre outro", (x0, y0, x1, y1))
            _mc_na_frente()
            _clicar(px, py, 1.2)
            w, h = _tam(j)
            _aprender("avisos", f"{j['titulo'].strip()}|{w}x{h}",
                      {"titulo": j["titulo"].strip(), "w": w, "h": h, "botao": botao, "rel": [px - x0, py - y0],
                       "texto": r.get("texto_da_janela", "")[:300], "decidido_por": "editor" if escolhido else "agente"})
            self.relatar(f"respondi à janela do Media Composer: {botao}", None, "")
            return "clicou"
        pergunta = r.get("pergunta") or recusa or r.get("motivo") or "o que fazer?"
        raise PerguntaAoEditor(
            f"O Media Composer mostra uma janela que eu ainda não conheço: {r.get('tela', '')} "
            f"Texto: \"{r.get('texto_da_janela', '')}\". Botões: {', '.join(botoes) or '?'}. {pergunta} "
            "PERGUNTE ao editor qual botão apertar e chame abrir_programa de novo, com o mesmo projeto e "
            "resposta_ao_aviso = o texto exato do botão que ele escolher (eu aperto e guardo para a próxima vez)."
            + (f" (foto: {guardada})" if guardada else ""))


def _guardar_foto(jpg: bytes, j: dict, r: dict, acao: str) -> str:
    try:
        from ..servico import config as _config  # noqa: PLC0415
        pasta = _config.pasta() / "piloto" / "avisos_novos"
        pasta.mkdir(parents=True, exist_ok=True)
        carimbo = time.strftime("%Y%m%d-%H%M%S")
        foto = pasta / f"{carimbo}_mac.jpg"
        foto.write_bytes(jpg)
        with (pasta / "decisoes.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"quando": carimbo, "titulo": j["titulo"], "tam": _tam(j), "resposta": r, "vale": acao,
                                "foto": foto.name}, ensure_ascii=False) + "\n")
        return str(foto)
    except OSError as e:
        log.warning("não guardei a foto da janela nova: %s", e)
        return ""


def _aviso_aprendido(j: dict) -> dict | None:
    w, h = _tam(j)
    for v in (aprendido().get("avisos") or {}).values():
        if v.get("titulo") == j["titulo"].strip() and abs(v.get("w", 0) - w) <= 12 and abs(v.get("h", 0) - h) <= 12:
            return v
    return None


# ── abrir ────────────────────────────────────────────────────────────────────

def _lancar() -> None:
    env = {k: v for k, v in os.environ.items() if k != "LANG" and not k.startswith("LC_")}
    subprocess.run(["open", "-a", APLICATIVO], env=env, check=True)


def _responder_aviso(j: dict, passos: list[str], relatar: Relatar) -> bool:
    """Os avisos de abertura medidos e os APRENDIDOS. True se respondeu."""
    x0, y0, *_ = j["ret"]
    if j["titulo"].strip() == ATIVACAO:
        relatar("Media Composer em trial: continuando o trial", None, "")
        _mc_na_frente()
        _clicar(x0 + _CONTINUE[0], y0 + _CONTINUE[1], 1.5)
        passos.append("trial: Continue")
        return True
    w, h = _tam(j)
    if (j["titulo"].strip() == "Avid Media Composer" and abs(w - _TAMANHO_LICENCA[0]) <= 12
            and abs(h - _TAMANHO_LICENCA[1]) <= 12):
        relatar("Media Composer: aviso da licença (internet) — OK", None, "")
        _mc_na_frente()
        _clicar(x0 + _OK_LICENCA[0], y0 + _OK_LICENCA[1], 1.5)
        passos.append("licença/internet: OK")
        return True
    a = _aviso_aprendido(j)
    if a and a.get("decidido_por") == "agente":
        # ⚠️ só o que o AGENTE resolveu sozinho (um aviso que só informa) se repete sem olhar; o que o EDITOR decidiu
        #    uma vez é pergunta de novo (a mesma janela pode estar pedindo outra coisa).
        relatar(f"Media Composer: aviso já conhecido — {a['botao']}", None, "")
        _mc_na_frente()
        _clicar(x0 + a["rel"][0], y0 + a["rel"][1], 1.5)
        passos.append(f"aviso aprendido: {a['botao']}")
        return True
    return False


def _pontos_da_select(sel: dict, olhar: _Olhar, passos: list[str]) -> dict[str, tuple[int, int]]:
    """Os pontos da New Project, relativos à Select Project: os medidos, os aprendidos para este tamanho, ou achados
    agora pelo localizador (e aprendidos)."""
    w, h = _tam(sel)
    x0, y0, x1, y1 = sel["ret"]
    if abs(w - TAMANHO_SELECT[0]) <= 4 and abs(h - TAMANHO_SELECT[1]) <= 4:
        return dict(_PONTO)
    guardado = (aprendido().get("select") or {}).get(f"{w}x{h}")
    if guardado:
        return {k: tuple(v) for k, v in guardado["pontos"].items()}
    passos.append(f"Select Project de {w}×{h} (nova): achando os pontos pela tela")
    pontos: dict[str, tuple[int, int]] = {}
    ax, ay = olhar.achar(_ALVOS["aba_novo"], sel["ret"])
    pontos["aba_novo"] = (ax - x0, ay - y0)
    _mc_na_frente()
    _clicar(ax, ay, 1.2)
    for chave in ("nome", "formato", "create"):
        px, py = olhar.achar(_ALVOS[chave], sel["ret"])
        pontos[chave] = (px - x0, py - y0)
    _aprender("select", f"{w}x{h}", {"pontos": {k: list(v) for k, v in pontos.items()}})
    return pontos


def _escolher_formato(fx: int, fy: int, formato: str, olhar: _Olhar, passos: list[str]) -> None:
    """Format ▸ grupo ▸ item: o medido, o aprendido, ou achado agora no submenu aberto (e aprendido)."""
    maos, _o = _mods()
    grupo = grupo_do_formato(formato)
    gx, gy = fx + _GRUPO_DX, fy + _GRUPO_DY[grupo]
    sx = fx + _SUBMENU_DX
    _clicar(fx, fy, 0.8)
    _clicar(gx, gy, 0.9)
    dy = _ITENS.get(grupo, {}).get(formato)
    if dy is None:
        dy = ((aprendido().get("formatos") or {}).get(f"{grupo}|{formato}") or {}).get("valor")
    if dy is None:
        # ⭐ o submenu está ABERTO na tela (o menu não fecha enquanto o MC estiver na frente): o localizador acha o item
        _px, py = olhar.achar(f"o item de menu '{formato}' no submenu de formatos aberto (o texto exato '{formato}'; "
                              "não confunda 1080p com 1080i nem 50 com 59.94)", (sx - 150, gy - 80, sx + 250, gy + 640))
        dy = py - gy
        _aprender("formatos", f"{grupo}|{formato}", int(dy))
        passos.append(f"Format {grupo} ▸ {formato}: achado pela tela (dy {int(dy)}) e guardado")
    maos.mover(sx, gy)                           # na horizontal até o submenu, depois desce (não troca de grupo)
    time.sleep(0.3)
    maos.mover(sx, gy + dy)
    time.sleep(0.3)
    _clicar(sx, gy + dy, 0.8)


def _criar(sel: dict, projeto: str, formato: str, olhar: _Olhar, passos: list[str], relatar: Relatar) -> None:
    maos, _o = _mods()
    x0, y0, *_ = sel["ret"]
    relatar(f"criando o projeto '{projeto}' no Media Composer", None, formato or "")
    _mc_na_frente()
    pontos = _pontos_da_select(sel, olhar, passos)
    rel = lambda nome: (x0 + pontos[nome][0], y0 + pontos[nome][1])  # noqa: E731
    _mc_na_frente()
    _clicar(*rel("aba_novo"), 1.0)
    _clicar(*rel("nome"), 0.4)
    maos.tecla("a", maos.CMD)
    time.sleep(0.3)
    maos.digitar(projeto)
    time.sleep(0.4)
    if formato:
        _escolher_formato(*rel("formato"), formato, olhar, passos)
    _clicar(*rel("create"), 1.0)
    passos.append(f"New Project: '{projeto}'" + (f" {formato}" if formato else ""))


def _abrir_da_lista(projeto: str, passos: list[str], relatar: Relatar) -> None:
    maos, _o = _mods()
    relatar(f"abrindo o projeto '{projeto}' no Media Composer", None, "")
    _mc_na_frente()
    time.sleep(1.2)                               # o foco na lista nasce com a janela na frente
    if "Avid" not in _app_da_frente():
        raise McNaoAbreMac("o Media Composer saiu da frente antes de digitar — não digitei")
    maos.digitar(projeto)
    time.sleep(0.4)
    maos.tecla(maos.ENTER)
    passos.append(f"lista: '{projeto}' + Enter")


def abrir(projeto: str, formato: str = "", relatar: Relatar | None = None,
          prazo: float = PRAZO_DE_ABRIR_S, resposta_ao_aviso: str = "") -> dict[str, Any]:
    relatar = relatar or _sem_relato
    maos, _o = _mods()
    maos.soltar_freio()
    comeco = time.monotonic()
    if aberto() and _nome_pela_api() == projeto:
        return {"como": "ja_aberto", "segundos": 0.0, "custo_usd": 0.0, "passos": []}
    passos: list[str] = []
    fechou = ""
    antes = _bundle_da_frente()
    olhar = _Olhar(f"abrir (ou criar, {formato or 'sem formato'}) o projeto '{projeto}' no Media Composer", relatar,
                   resposta_ao_aviso)
    if aberto():
        atual = _nome_pela_api()
        if atual:
            relatar(f"fechando o projeto '{atual}' no Media Composer", None, "")
            subprocess.run(["osascript", "-e", f'tell application "System Events" to tell process "{PROCESSO}" to click '
                            'menu item "Close Project" of menu 1 of menu bar item "File" of menu bar 1'],
                           capture_output=True, timeout=20)
            passos.append(f"File › Close Project ('{atual}')")
            fechou = atual
    else:
        relatar("abrindo o Media Composer", None, "")
        _lancar()
        passos.append("lançado")
    existe = (pasta_de_projetos() / projeto).is_dir()
    agiu = 0
    criou = False
    estranho_desde = 0.0
    try:
        while time.monotonic() - comeco < prazo:
            maos.checar_freio()
            js = _janelas()
            titulos = [j["titulo"].strip() for j in js]
            principal = next((j for j in js if j["titulo"].startswith("Avid Media Composer") and _tam(j)[0] > 1000), None)
            # aviso = janela PEQUENA com o título "Avid Media Composer" (painel solto tem o nome do painel; a barra de
            # carregar não tem título) — ou a Activation
            pequenas = [j for j in js if j is not principal and _tam(j)[0] < 800 and _tam(j)[1] < 500
                        and j["titulo"].strip() == "Avid Media Composer"]
            carregando = any(not j["titulo"].strip() and _tam(j)[0] < 800 for j in js)
            if SELECT_PROJECT not in titulos and principal and not pequenas and not carregando \
                    and projeto_do_titulo(principal["titulo"]) == projeto and agiu:
                break
            if any(t == ATIVACAO for t in titulos) or pequenas:
                alvo = next((j for j in js if j["titulo"].strip() == ATIVACAO), None) or pequenas[0]
                if _responder_aviso(alvo, passos, relatar):
                    estranho_desde = 0.0
                    continue
                # ⭐ desconhecida e PARADA por 3 s (não um aviso que pisca): o caminho lento olha e resolve
                estranho_desde = estranho_desde or time.monotonic()
                if time.monotonic() - estranho_desde > 3.0:
                    relatar("o Media Composer mostrou uma janela nova: olhando de perto", None, alvo["titulo"])
                    _mc_na_frente()
                    feito = olhar.janela_desconhecida(alvo)
                    passos.append(f"janela nova '{alvo['titulo']}': {feito}")
                    estranho_desde = 0.0
                time.sleep(0.5)
                continue
            sel = next((j for j in js if j["titulo"].strip() == SELECT_PROJECT), None)
            if sel and agiu < 3:
                time.sleep(1.0)                   # a lista termina de carregar
                if existe:
                    _abrir_da_lista(projeto, passos, relatar)
                else:
                    if not formato:
                        raise PerguntaAoEditor(
                            f"O projeto '{projeto}' ainda não existe em {pasta_de_projetos()}: para CRIAR, chame de novo "
                            "com o formato (ex. '1080p/25'), tirado da resolução e da taxa da mídia que vai entrar — ou "
                            "pergunte ao editor se o nome está certo.")
                    _criar(sel, projeto, formato, olhar, passos, relatar)
                    criou = True
                agiu += 1
                fim = time.monotonic() + 8
                while time.monotonic() < fim and any(j["titulo"].strip() == SELECT_PROJECT for j in _janelas()):
                    time.sleep(0.3)
                continue
            if sel:
                # ⭐ o caminho conhecido não tirou a Select Project da tela: olhar de perto em vez de desistir
                relatar("a Select Project não saiu: olhando de perto", None, "")
                _mc_na_frente()
                if olhar.janela_desconhecida(sel) != "esperar":
                    agiu = 1
                continue
            if principal and projeto_do_titulo(principal["titulo"]) == projeto and not agiu and fechou == "":
                agiu = 1                           # já estava neste projeto (a API ainda não respondia)
            relatar("o Media Composer está carregando", None, f"{int(time.monotonic() - comeco)} s")
            time.sleep(0.5)
        else:
            raise McNaoAbreMac(f"o projeto '{projeto}' não abriu em {int(prazo)} s (passos: {', '.join(passos)})")
    except maos.Parado as e:
        raise McNaoAbreMac(f"parado pelo editor (mexeu no mouse ou F12): {e} — diga 'pode continuar' para seguir") from e
    finally:
        _devolver(antes)
    if "lançado" in passos:
        time.sleep(1.0)
        passos += [f"fechei a janela do macOS '{n}'" for n in fechar_relatorio_da_avid()]
    r: dict[str, Any] = {"como": "criado" if criou else "aberto", "segundos": round(time.monotonic() - comeco, 1),
                         "custo_usd": round(olhar.custo, 4), "passos": passos, "fechou_antes": fechou}
    if olhar.consultas:
        r["agente_do_piloto"] = {"consultas": olhar.consultas, "custo_usd": round(olhar.custo, 4),
                                 "decisoes": olhar.decisoes,
                                 "aprendido": "guardado para a próxima vez ir direto (aprendido_mc_mac.json)"}
    if criou and formato:
        tipo = ""
        for _ in range(20):
            tipo = str(_projeto_pela_api().get("tipo") or "")
            if tipo:
                break
            time.sleep(1)
        r["formato"] = tipo
        if tipo and tipo != formato:
            # o caminho lento pode ter errado o item: o aprendido sai, e a verdade vai ao editor
            a = aprendido()
            if (a.get("formatos") or {}).pop(f"{grupo_do_formato(formato)}|{formato}", None) is not None:
                _arquivo_aprendido().write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")
            r["aviso"] = (f"o projeto '{projeto}' foi criado, mas com o formato {tipo}, não {formato}: o clique no menu "
                          "Format errou. Diga ao editor (ele pode trocar em Project Settings ou criar outro projeto).")
    return r


# ── fechar ───────────────────────────────────────────────────────────────────

LEAVE_NO_DIALOGO = (55, 86)      # o "Leave" DENTRO do "Leave the application?" (198×115), MC 25.12, 2026-11-27


def fechar(relatar: Relatar | None = None, prazo: float = PRAZO_DE_SAIR_S) -> dict[str, Any]:
    """Quit pelo menu → "Leave the application?" (SEMPRE vem) → Leave → espera o PROCESSO sair. As bins o MC salva."""
    relatar = relatar or _sem_relato
    maos, _o = _mods()
    maos.soltar_freio()
    if not aberto():
        return {"ja_estava_fechado": True, "segundos": 0.0, "projeto": "", "custo_usd": 0.0}
    comeco = time.monotonic()
    projeto = str(_projeto_pela_api().get("caminho") or "")
    relatar("fechando o Media Composer", None, "")
    antes = _bundle_da_frente()
    try:
        _mc_na_frente()
        subprocess.run(["osascript", "-e", f'tell application "System Events" to tell process "{PROCESSO}" to click '
                        'menu item "Quit Avid Media Composer" of menu 1 of menu bar item 2 of menu bar 1'],
                       capture_output=True, timeout=20)
        dialogo = None
        fim = time.monotonic() + 15
        while time.monotonic() < fim and not dialogo:
            time.sleep(0.5)
            dialogo = next((j for j in _janelas() if j["titulo"].strip() == "Avid Media Composer"
                            and _tam(j)[0] < 400 and _tam(j)[1] < 200), None)
        if not dialogo:
            raise McNaoAbreMac("pedi para sair e o 'Leave the application?' não apareceu em 15 s")
        time.sleep(1.0)
        _mc_na_frente()
        x0, y0, *_ = dialogo["ret"]
        _clicar(x0 + LEAVE_NO_DIALOGO[0], y0 + LEAVE_NO_DIALOGO[1], 0.5)
        while aberto() and time.monotonic() - comeco < prazo:
            relatar("o Media Composer está saindo", None, f"{int(time.monotonic() - comeco)} s")
            time.sleep(1.0)
        if aberto():
            raise McNaoAbreMac(f"dei o Leave e o Media Composer não saiu em {int(prazo)} s")
        time.sleep(2.0)                           # o relatório do auxiliar que cai AO SAIR chega depois do processo
        fechar_relatorio_da_avid()
    except maos.Parado as e:
        raise McNaoAbreMac(f"parado pelo editor: {e}") from e
    finally:
        _devolver(antes)
    return {"ja_estava_fechado": False, "segundos": round(time.monotonic() - comeco, 1), "projeto": projeto,
            "custo_usd": 0.0, "passos": ["Quit", "Leave"], "como": "quit"}
