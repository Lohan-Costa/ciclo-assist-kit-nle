"""O canal ARO com o Media Composer (`avid/aro.py`) — contra um servidor falso, sem MC.

Os MobIDs são os MEDIDOS em 2026-11-30 no MC 21.12.10 Windows (sequência de lab `Untitled Sequence.01`, V1 MP4 + MOV),
com a URN conferida contra o `.avb` lido pelo pyavb.
"""

from __future__ import annotations

import socket
import threading

import pytest

from cicloassist.avid import aro

SEQ_CRU = "060a2b340101010501010f10130000005e0eb30775130683b21a04bf1b65d319"
SEQ_URN = "urn:smpte:umid:060a2b34.01010105.01010f10.13000000.07b30e5e.13758306.b21a04bf.1b65d319"
MP4_CRU = "060a2b340101010001010f0013000000e112f582e831f84b3486b45b583aaba5"
MP4_URN = "urn:smpte:umid:060a2b34.01010100.01010f00.13000000.82f512e1.31e84bf8.3486b45b.583aaba5"
MOV_CRU = "060a2b340101010001010f0013000000e8adb4f239bbc392087b555a6ae5b280"
MOV_URN = "urn:smpte:umid:060a2b34.01010100.01010f00.13000000.f2b4ade8.bb3992c3.087b555a.6ae5b280"


@pytest.fixture
def servidor(monkeypatch):
    """Um ouvinte em porta livre que responde por um dicionário {primeira palavra: resposta}."""
    respostas: dict[str, str] = {}
    recebidas: list[str] = []
    esc = socket.socket()
    esc.bind(("127.0.0.1", 0))
    esc.listen(8)
    monkeypatch.setattr(aro, "PORTA", esc.getsockname()[1])

    def laco():
        while True:
            try:
                c, _ = esc.accept()
            except OSError:
                return
            with c:
                linha = c.makefile().readline().strip()
                recebidas.append(linha)
                chave = linha.split(" ")[0] if not linha.startswith("CALL") else " ".join(linha.split(" ")[:3])
                c.sendall(respostas.get(chave, "ERR desconhecido\nEND\n").encode())

    threading.Thread(target=laco, daemon=True).start()
    yield respostas, recebidas
    esc.close()


def test_sem_canal_e_none(monkeypatch):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    livre = s.getsockname()[1]
    s.close()
    monkeypatch.setattr(aro, "PORTA", livre)
    assert aro.disponivel() is False
    assert aro.ler_selecao() is None


def test_ping(servidor):
    respostas, _ = servidor
    respostas["PING"] = "PONG OK main=1 classes=70\nEND\n"
    assert aro.disponivel() is True


def test_selmob_converte_e_tira_repetidos(servidor):
    respostas, _ = servidor
    respostas["SELMOB"] = f"SEQ {SEQ_CRU}\nMOB {MP4_CRU}\nMOB {MOV_CRU}\nMOB {MP4_CRU}\nCOUNT 3\nEND\n"
    sel = aro.ler_selecao()
    assert sel == {"mob_id": SEQ_URN, "masters": [MP4_URN, MOV_URN], "clipes": 2, "erro": None}


def test_selmob_erro_do_aro(servidor):
    respostas, _ = servidor
    respostas["SELMOB"] = "ERR build nao medido\nEND\n"
    sel = aro.ler_selecao()
    assert sel["erro"] == "build nao medido" and sel["masters"] == []


def test_mobid_invalido_nao_vira_identidade():
    assert aro.para_urn("zz" * 32) is None
    assert aro.para_urn(MP4_CRU[:-2]) is None


def test_comando_pelo_broadcast(servidor):
    respostas, recebidas = servidor
    respostas["CALL global GetApplication"] = 'OUT[12] obj "application" = 7\nOUT[16] FIM\nEND\n'
    respostas["CALL AApplication BroadcastNickNum"] = 'IN[18] "nickNum" -> 1030\nOUT[16] FIM\nEND\n'
    assert aro.comando(1030) is True
    assert recebidas[-1] == "CALL AApplication BroadcastNickNum 7 nickNum=1030"


def test_item_de_menu_com_espaco(servidor):
    respostas, recebidas = servidor
    respostas["CALL global GetBartender"] = 'OUT[12] obj "ABartender" = 2\nOUT[16] FIM\nEND\n'
    respostas["CALL ABartender SelectMenuItem"] = ('OUT[1] bool "found" = 1\nOUT[1] bool "enabled" = 1\n'
                                                   'OUT[16] FIM\nEND\n')
    assert aro.item_de_menu("File", "Save All Bins") is True
    assert recebidas[-1] == "CALL ABartender SelectMenuItem 2 menuName=s:File itemName=s:Save%20All%20Bins"


def test_ferramenta_sem_api_devolve_os_mobids(servidor, monkeypatch):
    """No MC 2021 não há gRPC: a ferramenta segue com os MobIDs, sem nome."""
    from cicloassist.mcp.ferramentas import avid as ferr

    respostas, _ = servidor
    respostas["SELMOB"] = f"SEQ {SEQ_CRU}\nMOB {MP4_CRU}\nCOUNT 1\nEND\n"

    class SemApi:
        def __enter__(self):
            raise ferr.McApiFechado("fechado")

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(ferr, "MediaComposer", SemApi)
    r = ferr.selecao_da_timeline()
    assert r["quantidade"] == 1
    assert r["sequencia"]["mob_id"] == SEQ_URN
    assert r["masters"] == [{"mob_id": MP4_URN, "nome": ""}]


def test_mc_2021_nem_tenta_a_api(servidor, monkeypatch):
    """O ARO diz 21.12: a ferramenta não abre o gRPC (que no 2021 não existe e custava ~2 s de prazo)."""
    from cicloassist.mcp.ferramentas import avid as ferr

    respostas, _ = servidor
    respostas["SELMOB"] = f"SEQ {SEQ_CRU}\nMOB {MP4_CRU}\nCOUNT 1\nEND\n"
    respostas["CALL MediaComposerApp GetVersionInfo"] = 'OUT[2] int "major" = 21\nOUT[2] int "minor" = 12\nEND\n'
    abriu = []

    class Espia:
        def __enter__(self):
            abriu.append(1)
            raise AssertionError("não devia abrir a API")

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(ferr, "MediaComposer", Espia)
    monkeypatch.setattr(aro, "caminho_do_projeto", lambda: None)
    assert aro.versao_do_mc() == (21, 12)
    r = ferr.selecao_da_timeline()
    assert r["quantidade"] == 1 and abriu == []


def test_importar_2021_confere_antes_do_cartao(tmp_path, monkeypatch):
    """A conferência barra o pedido sem arquivo, com arquivo que não existe e com bin inválida — antes do portão."""
    import sys as _sys

    from cicloassist.mcp.ferramentas import mc2021

    monkeypatch.setattr(_sys, "platform", "win32")
    monkeypatch.setattr(aro, "garantir", lambda: True)
    assert "Diga os arquivos" in mc2021._conferir(arquivos=[], bin="X")
    assert "não existem" in mc2021._conferir(arquivos=[str(tmp_path / "nao.aaf")], bin="X")
    a = tmp_path / "a.aaf"
    a.write_bytes(b"x")
    assert "nome da bin" in mc2021._conferir(arquivos=[str(a)], bin="a/b")
    assert mc2021._conferir(arquivos=[str(a)], bin="BIN") == ""


def test_mover_recusa_o_que_ja_esta_no_destino(monkeypatch):
    """MoveMob num clipe que o destino já guarda escondido duplicaria a entrada (medido em 2026-12-01): recusa."""
    monkeypatch.setattr(aro, "_SO_WINDOWS", True)
    monkeypatch.setattr(aro, "garantir", lambda: True)
    monkeypatch.setattr(aro, "_bin_existe", lambda n: True)
    monkeypatch.setattr(aro, "item_de_menu", lambda *a: True)
    janelas = iter(["8", "16"])

    visiveis = {"8": [11, 13], "16": [13]}
    nomes = {11: "B001.new.01", 13: "A001.new.01"}

    def objs(ids: list[int]) -> str:
        return "".join(f"OUT[12] obj 0 = {i}\n" for i in ids) + "END\n"

    def responder(linha: str) -> str:
        p = linha.split(" ")
        if p[1:3] == ["MediaComposerApp", "ProjectWindow"]:
            return 'OUT[12] obj "objectID" = 5\nEND\n'
        if p[1:3] == ["ProjectWindow", "OpenOrCreateBinUsingName"]:
            return f'OUT[12] obj "window" = {next(janelas)}\nEND\n'
        if p[1:3] == ["BinWindow", "GetDisplayedMobs"]:
            return objs(visiveis[p[3]])
        if p[1:3] == ["BinWindow", "GetAllMobs"]:
            return objs(visiveis[p[3]] + [13])
        if p[1:3] == ["AComponent", "GetName"]:
            return f'OUT[10] "name" = "{nomes[int(p[3])]}"\nEND\n'
        if p[1:3] == ["BinWindow", "MoveMob"]:
            i = int(p[4].split("=")[1])
            visiveis["8"].remove(i)
            visiveis["16"].append(i)
            return "OUT[16] FIM\nEND\n"
        return "ERR\nEND\n"

    monkeypatch.setattr(aro, "_comando", lambda linha, *a, **k: responder(linha))
    r = aro.mover_clipes(["B001.new.01", "A001.new.01", "Z"], "PROVA", "IMPORT")
    assert r["movidos"] == ["B001.new.01"]
    assert r["nao_achados"] == ["Z"]
    assert [f["nome"] for f in r["falhas"]] == ["A001.new.01"] and "duplicaria" in r["falhas"][0]["erro"]
    assert r["ok"] is False


def test_mover_confere_antes_do_cartao(monkeypatch):
    import sys as _sys

    from cicloassist.mcp.ferramentas import mc2021

    monkeypatch.setattr(_sys, "platform", "win32")
    monkeypatch.setattr(aro, "garantir", lambda: True)
    assert "nomes" in mc2021._conferir_mover(nomes=[], de="A", para="B")
    assert "mesma" in mc2021._conferir_mover(nomes=["x"], de="A", para="A")
    assert "origem" in mc2021._conferir_mover(nomes=["x"], de="a/b", para="B")
    assert mc2021._conferir_mover(nomes=["x"], de="A", para="B") == ""


def test_selecao_conferida_pelas_bins(tmp_path, monkeypatch):
    """MC 2021 (sem gRPC): a sequência tem de ser CompositionMob nas .avb e cada master tem de estar lá; o que falta
    no disco faz salvar as bins UMA vez e ler de novo, e continua faltando = recusa."""
    sel = {"mob_id": SEQ_URN, "masters": [MP4_URN, MOV_URN], "clipes": 2, "erro": None}
    monkeypatch.setattr(aro, "ler_selecao", lambda: dict(sel))
    monkeypatch.setattr(aro, "caminho_do_projeto", lambda: tmp_path / "LAB.avp")
    salvou = []
    monkeypatch.setattr(aro, "item_de_menu", lambda *a: salvou.append(a) or True)
    monkeypatch.setattr("time.sleep", lambda s: None)
    disco = {SEQ_URN: {"nome": "Untitled Sequence.01", "tipo": "CompositionMob", "bin": "LAB Bin", "visivel": True},
             MP4_URN: {"nome": "B01_MP4-H264", "tipo": "MasterMob", "bin": "LAB Bin", "visivel": True},
             MOV_URN: {"nome": "B01_MOV-PRORES", "tipo": "MasterMob", "bin": "LAB Bin", "visivel": True}}
    vistos = dict(disco)
    monkeypatch.setattr(aro, "mobs_nas_bins", lambda pasta, urns, teto=400: {u: vistos[u] for u in urns if u in vistos})

    r = aro.selecao_conferida()
    assert r["ok"] and r["validado"] and r["nome"] == "Untitled Sequence.01" and r["bin"] == "LAB Bin"
    assert r["nomes"] == ["B01_MOV-PRORES", "B01_MP4-H264"] and salvou == []

    del vistos[MOV_URN]
    r = aro.selecao_conferida()
    assert not r["ok"] and r["validado"] is False and "1 master" in r["erro"]
    assert salvou == [("File", "Save All Bins")]

    vistos[SEQ_URN] = {**disco[SEQ_URN], "tipo": "MasterMob"}  # o MobID não é de sequência: o canal mentiu
    vistos[MOV_URN] = disco[MOV_URN]
    r = aro.selecao_conferida()
    assert not r["ok"] and "sequência" in r["erro"]


# ------------------------------------------------------------------ o relink do Conformar no 2021 (2026-12-01)

def _pedido_fazer(corpo, token=True):
    import json as _json

    from cicloassist.servico import nucleo
    from cicloassist.servico.http import Pedido

    cab = {"content-type": "application/json"}
    if token:
        cab[nucleo.HEADER.lower()] = nucleo.token()
    return Pedido("POST", "/nucleo/avid/aro/fazer", cab, _json.dumps(corpo).encode(), {})


def test_rota_fazer_porteiro_e_respostas(monkeypatch, tmp_path):
    import json as _json

    from cicloassist.servico import nucleo, rotas

    monkeypatch.setenv("CICLOASSIST_DADOS", str(tmp_path))
    nucleo.publicar(tmp_path)
    assert rotas.rota_nucleo_aro_fazer(_pedido_fazer({"op": "salvar"}, token=False)).status == 401
    feitos = []

    def fazer(op, args):
        feitos.append((op, args))
        if op == "linkar":
            raise RuntimeError("o link trouxe X, não Y")
        if op not in aro._OPERACOES:
            raise ValueError(f"operação desconhecida: {op!r}")
        return {"path": "P"}

    monkeypatch.setattr(aro, "fazer", fazer)
    r = rotas.rota_nucleo_aro_fazer(_pedido_fazer({"op": "projeto", "args": {}}))
    assert r.status == 200 and _json.loads(r.corpo) == {"ok": True, "r": {"path": "P"}}
    r = rotas.rota_nucleo_aro_fazer(_pedido_fazer({"op": "linkar", "args": {"caminho": "a"}}))
    assert _json.loads(r.corpo) == {"ok": False, "erro": "o link trouxe X, não Y"}
    assert rotas.rota_nucleo_aro_fazer(_pedido_fazer({"op": "apagar_tudo"})).status == 400
    assert rotas.rota_nucleo_aro_fazer(_pedido_fazer({"op": "x", "args": [1]})).status == 400


def test_fazer_so_a_lista_fechada(monkeypatch):
    monkeypatch.setattr(aro, "_SO_WINDOWS", True)
    monkeypatch.setattr(aro, "garantir", lambda: True)
    with pytest.raises(ValueError):
        aro.fazer("CloseActiveWindow")
    monkeypatch.setattr(aro, "salvar", lambda: True)
    monkeypatch.setitem(aro._OPERACOES, "salvar", aro.salvar)
    assert aro.fazer("salvar") is True
    with pytest.raises(ValueError):
        aro.fazer("salvar", {"demais": 1})
    monkeypatch.setattr(aro, "_SO_WINDOWS", False)
    with pytest.raises(RuntimeError):
        aro.fazer("salvar")


def test_titulo_com_marca_de_nao_salva():
    assert aro._sem_marca("* ARO VAZIA") == "ARO VAZIA"
    assert aro._sem_marca("ARO VAZIA") == "ARO VAZIA"


def _linkar_falso(monkeypatch, tmp_path, leituras):
    """O `linkar` com o MC trocado: `leituras` é a sequência do que a bin mostra a cada consulta."""
    from cicloassist import janela

    arq = tmp_path / "A001C001.mov"
    arq.write_bytes(b"x")
    monkeypatch.setattr(aro, "_janela_da_bin", lambda nome: 9)
    monkeypatch.setattr(aro, "_source_browser", lambda: 5)
    monkeypatch.setattr(janela, "da_frente", lambda: None)
    monkeypatch.setattr(janela, "focar", lambda h: True)
    monkeypatch.setattr(aro, "_titulo_ativo", lambda: "Source Browser")
    monkeypatch.setattr(aro, "_clicar", lambda x, y: None)
    monkeypatch.setattr(aro, "_sob_o_ponto_e_do_mc", lambda x, y: True)
    import contextlib
    from cicloassist.piloto import espaco
    monkeypatch.setattr(espaco, "tela_livre", lambda *a: contextlib.nullcontext([]))
    monkeypatch.setattr(aro, "_mobid_do_objeto", lambda i: MP4_URN)
    monkeypatch.setattr("time.sleep", lambda s: None)
    rets = {"TextViewHeader_m_header": {"top": 270, "bottom": 295, "left": 880, "right": 1310},
            "TextView_m_textView": {"top": 268, "bottom": 444, "left": 878, "right": 1326},
            "QPushButton_m_addToBinBtn": {"top": 728, "bottom": 755, "left": 1240, "right": 1332}}
    monkeypatch.setattr(aro, "_retangulo", lambda w: rets[w])

    def g(metodo, **k):
        return {"GetQtWidgetText": 'OUT[10] str "text" = "BIN_MIDIAS"',
                "GetSourceBrowserWindowColumnText": 'OUT[10] str "columnText" = "A001C001.mov"',
                "GetSelectedQTreeViewItemCoords": 'OUT[2] int "xPoint" = 953\nOUT[2] int "yPoint" = 304'}.get(metodo, "")

    monkeypatch.setattr(aro, "_g", g)
    fila = iter(leituras)
    ultimo = {}

    def visiveis(jan):
        nonlocal ultimo
        ultimo = next(fila, ultimo)
        return dict(ultimo)

    monkeypatch.setattr(aro, "_visiveis", visiveis)
    return str(arq)


def test_linkar_espera_o_nome_que_chega_atrasado(monkeypatch, tmp_path):
    """Medido em 2026-12-01: o item novo aparece SEM nome; julgar cedo contava um link certo como falha."""
    caminho = _linkar_falso(monkeypatch, tmp_path, [{}, {}, {7: ""}, {7: ""}, {7: "A001C001"}])
    assert aro.linkar(caminho, "BIN_MIDIAS") == {"mob_id": MP4_URN, "nome": "A001C001"}


def test_linkar_acusa_o_arquivo_errado(monkeypatch, tmp_path):
    caminho = _linkar_falso(monkeypatch, tmp_path, [{}, {}, {7: "B02_24_MOV-PRORES"}])
    with pytest.raises(RuntimeError, match="não A001C001"):
        aro.linkar(caminho, "BIN_MIDIAS")


def test_linkar_recusa_com_outra_janela_por_cima(monkeypatch, tmp_path):
    """Medido em 2026-12-01 (Importar da C04 no MC 2021): a Carta FIXADA no topo cobria o Source Browser e o clique
    sintético na 1ª linha caía nela. Coberto o ponto, recusa com o motivo — e sem clicar."""
    caminho = _linkar_falso(monkeypatch, tmp_path, [{}, {}, {7: "A001C001"}])
    cliques = []
    monkeypatch.setattr(aro, "_clicar", lambda x, y: cliques.append((x, y)))
    monkeypatch.setattr(aro, "_sob_o_ponto_e_do_mc", lambda x, y: False)
    with pytest.raises(RuntimeError, match="outra janela cobre o Source Browser"):
        aro.linkar(caminho, "BIN_MIDIAS")
    assert cliques == []


def _respondedor_do_record(mob: int | None, nome: str = "BL01 CORTE"):
    """O ARO do MC 2021 respondendo o caminho Composer → Record → mob (medido em 2026-12-02, 21.12.10)."""
    def responder(linha: str) -> str:
        p = linha.split(" ")
        if p[1:3] == ["MediaComposerApp", "ComposerWindow"]:
            return 'OUT[12] obj "objectID" = 7\nEND\n'
        if p[1:3] == ["ComposerWindow", "GetRecMon"]:
            return 'OUT[12] obj "objectID" = 9\nEND\n'
        if p[1:3] == ["MonPane", "GetMob"]:
            return f'OUT[12] obj "mob" = {mob}\nEND\n' if mob else "OUT[16] FIM\nEND\n"
        if p[0] == "MOBID":
            return "MOB " + "060a2b340101010501010f1013000000384091ab13768306987a04bf1b65d319" + "\nEND\n"
        if p[1:3] == ["AComponent", "GetName"]:
            return f'OUT[10] str "name" = "{nome}"\nEND\n'
        return "ERR\nEND\n"
    return responder


def test_sequencia_no_record(monkeypatch):
    """O `GetViewerMobs` que o 2021 não tem: o "Carregar a sequência aberta" do Conformar."""
    monkeypatch.setattr(aro, "_comando", lambda linha, *a, **k: _respondedor_do_record(650)(linha))
    r = aro.sequencia_no_record()
    assert r["nome"] == "BL01 CORTE" and r["urn"].startswith("urn:smpte:umid:060a2b34")
    monkeypatch.setattr(aro, "_comando", lambda linha, *a, **k: _respondedor_do_record(None)(linha))
    assert aro.sequencia_no_record() is None


def test_nome_do_mob_sem_bin_salva_vem_do_record(monkeypatch, tmp_path):
    """Sequência recém-importada, carregada no Record e ainda não salva: o nome vem do monitor (antes: "o Media Composer
    não conhece esse mob" no Conformar, 2026-12-02). Outro mob continua sem nome — nada inventado."""
    monkeypatch.setattr(aro, "caminho_do_projeto", lambda: tmp_path / "P.avp")
    monkeypatch.setattr(aro, "mobs_nas_bins", lambda pasta, urns, teto=400: {})
    monkeypatch.setattr(aro, "_comando", lambda linha, *a, **k: _respondedor_do_record(650)(linha))
    urn = aro.sequencia_no_record()["urn"]
    assert aro.nome_do_mob(urn) == "BL01 CORTE"
    assert aro.nome_do_mob(urn.replace("1b65d319", "00000000")) is None
