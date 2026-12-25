"""Os avisos de abertura do Premiere depois de uma queda (2026-12-13, Premiere 2027 no Mac) — as partes sem a tela.
Banco: plugins/premiere-cep/avisos-de-abertura.md."""

from __future__ import annotations

import json
import plistlib
import subprocess

from cicloassist import premiere_avisos as A

FAIXA_MEDIDA = {"hwnd": 4235, "titulo": "", "pid": 15475, "camada": 101, "ret": (714, 900, 1206, 949)}


def _app(tmp_path, versao="27.0.0"):
    app = tmp_path / "Adobe Premiere Pro 2027" / "Adobe Premiere Pro 2027.app"
    (app / "Contents").mkdir(parents=True)
    with open(app / "Contents" / "Info.plist", "wb") as f:
        plistlib.dump({"CFBundleShortVersionString": versao}, f)
    return app


def test_o_plist_vem_da_versao_do_app_nao_do_ano_da_pasta(tmp_path):
    p = A.plist_de(str(_app(tmp_path, "27.0.0")))
    assert p.name == "com.Adobe.Premiere Pro.27.0.plist"
    assert A.plist_de(str(tmp_path / "nada")) is None


def test_a_lista_cheia_preve_a_faixa_e_a_vazia_nao(tmp_path):
    plist = tmp_path / "p.plist"
    info = [{"mProjectPath": "/V/PRODUCAO-P.prproj", "mProjectRecoveryPath": "/V/Auto-Save/RecoveryProjects/x.prproj",
             "mProjectAutoSaveDirectory": "/V/Auto-Save"}]
    with open(plist, "wb") as f:                       # o Premiere grava em binário; o plistlib lê os dois
        plistlib.dump({"RecoveryOpenProjectInfos": json.dumps(info), "CrashOccurred": 1}, f, fmt=plistlib.FMT_BINARY)
    assert A.projetos_a_recuperar(plist)[0]["mProjectPath"] == "/V/PRODUCAO-P.prproj"
    with open(plist, "wb") as f:
        plistlib.dump({"RecoveryOpenProjectInfos": ""}, f)      # fechou direito (o 25 e o 26 de 13/12)
    assert A.projetos_a_recuperar(plist) == []
    plist.write_bytes(b"quebrado")
    assert A.projetos_a_recuperar(plist) == []
    assert A.projetos_a_recuperar(None) == []


def test_a_faixa_pelo_window_server():
    assert A.e_a_faixa(FAIXA_MEDIDA, 15475)
    assert not A.e_a_faixa(FAIXA_MEDIDA, 999)                                   # de outro processo
    assert not A.e_a_faixa({**FAIXA_MEDIDA, "camada": 0}, 15475)
    assert not A.e_a_faixa({**FAIXA_MEDIDA, "titulo": "PRODUCAO-P"}, 15475)
    assert not A.e_a_faixa({**FAIXA_MEDIDA, "ret": (0, 25, 1920, 1024)}, 15475)  # a principal


def test_o_fechar_no_ponto_medido():
    x, y = A.ponto_do_fechar(FAIXA_MEDIDA["ret"])
    assert abs(x - 1179) <= 1 and abs(y - 924) <= 1                             # (465, 24) dentro da faixa


def test_o_dialogo_do_macos_pelo_nome_do_botao_uma_vez(monkeypatch):
    chamadas = []

    def osa(script):
        chamadas.append(script)
        saida = "Não Reabrir, Reabrir" if "get name" in script else ""
        return subprocess.CompletedProcess([], 0, saida, "")

    monkeypatch.setattr(A, "_osa", osa)
    monkeypatch.setattr(A.sys, "platform", "darwin")
    v = A.Vigia()
    v._dialogo(15475)
    v._dialogo(15475)                                   # já tentou: não pergunta nem clica de novo
    cliques = [c for c in chamadas if "click button" in c]
    assert cliques == ['tell application "System Events" to tell (first process whose unix id is 15475) to click '
                       'button "Não Reabrir" of window 1']
    assert "Não Reabrir" in v.feitos[0]


def test_sem_dialogo_nada_se_clica(monkeypatch):
    chamadas = []
    monkeypatch.setattr(A, "_osa", lambda s: chamadas.append(s) or subprocess.CompletedProcess([], 0, "", ""))
    v = A.Vigia()
    v._dialogo(1)
    assert not [c for c in chamadas if "click" in c] and not v.feitos


def test_fora_do_mac_o_vigia_nao_faz_nada(monkeypatch):
    monkeypatch.setattr(A.sys, "platform", "win32")
    monkeypatch.setattr(A, "_osa", lambda s: (_ for _ in ()).throw(AssertionError("não devia chamar")))
    v = A.Vigia()
    v.passo(123)
    assert v.feitos == []
