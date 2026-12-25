"""A timeline arrastada da Carta para o Premiere 2026 (Mac) num projeto "Sem título" (2026-12-09): a mídia entrou, a
timeline não, e nada foi dito na frente do editor. Causa: o "í" em duas formas (NFC no disco, NFD no Premiere) — a
ponte não achava a cópia de trabalho pelo caminho, o salvar dela respondia "não salvo" sem ninguém conferir, e o erro
saía adiante ("o projeto não tem a sequência-molde"), só na faixa da Carta, atrás do Premiere."""

import gzip
import json
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path

import pytest

from cicloassist.carta import arrasto_saida as A
from cicloassist.carta import importar_premiere as I
from cicloassist.carta import moldes_prproj as M
from cicloassist.servico import andamento

HOST = Path(__file__).resolve().parents[1] / "cicloassist" / "nle" / "premiere" / "host.jsx"


def _funcao(fonte: str, nome: str) -> str:
    i = fonte.index(f"function {nome}(")
    fim = re.compile(r"^}", re.M).search(fonte, i).end()
    return fonte[i:fim]


@pytest.mark.skipif(shutil.which("node") is None, reason="sem node")
def test_a_ponte_acha_o_projeto_com_o_acento_nas_duas_formas():
    fonte = HOST.read_text(encoding="utf-8")
    codigo = _funcao(fonte, "cicloSemAcento") + "\n" + _funcao(fonte, "cicloMesmo")
    nfc = "/Volumes/X/.carta/premiere/Sem título - C04 TRABALHO v01.prproj"
    nfd = unicodedata.normalize("NFD", nfc)
    assert nfc != nfd
    teste = codigo + "\nconsole.log(JSON.stringify([cicloMesmo(%s, %s), cicloMesmo(%s, %s), cicloMesmo('', '')]));" % (
        json.dumps(nfc), json.dumps(nfd), json.dumps(nfc), json.dumps(nfc.replace("v01", "v02")))
    saida = subprocess.run(["node", "-e", teste], capture_output=True, text=True, check=True).stdout
    assert json.loads(saida) == [True, False, False]


def _prproj(caminho: Path, nomes: list[str]) -> Path:
    corpo = "".join(f"<Sequence><Name>{n}</Name></Sequence>" for n in nomes)
    caminho.write_bytes(gzip.compress(f"<PremiereData>{corpo}</PremiereData>".encode("utf-8")))
    return caminho


def test_a_copia_so_vale_com_a_sequencia_dos_moldes_no_disco(tmp_path):
    assert I._tem_os_moldes(_prproj(tmp_path / "com.prproj", ["C04", M.NOME_DOS_MOLDES]))
    assert not I._tem_os_moldes(_prproj(tmp_path / "sem.prproj", ["C04"]))
    assert not I._tem_os_moldes(tmp_path / "nao_existe.prproj")


def test_o_erro_do_arrasto_aparece_por_cima_do_nle(monkeypatch):
    chamadas = []
    from cicloassist.servico import aplicativo
    monkeypatch.setattr(aplicativo, "chamar", lambda arg: chamadas.append(arg) or {})
    A._relatar(fase="erro", nle="premiere", motivo="o Premiere não salvou a cópia de trabalho")
    t = andamento.em_espera()
    assert chamadas == ["--espera"]
    assert t["estado"] == "erro" and "Premiere" in t["titulo_da_espera"]
    assert t["motivo"] == "o Premiere não salvou a cópia de trabalho"
    # o andamento normal não abre a janela
    andamento._em_espera = None
    A._relatar(fase="completando", nle="premiere", etapa="mídia")
    assert chamadas == ["--espera"] and andamento.em_espera() is None


def test_a_janela_publica_o_mcp_no_papel_externo(monkeypatch, tmp_path):
    from cicloassist.servico import __main__ as principal, config
    monkeypatch.setattr(config, "pasta", lambda: tmp_path)
    principal._publicar_mcp_externo()
    url = json.loads((tmp_path / "mcp_externo.json").read_text(encoding="utf-8"))["url"]
    assert url.endswith("/externo")
