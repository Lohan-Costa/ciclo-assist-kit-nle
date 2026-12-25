"""O pen test de 2026-12-24, cadeia de suprimentos: CAD-2 (pacotes sem hash) e CAD-5 (o modelo de imagem).

Sem rede: o que se baixa é de mentira, e o PyPI também.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import re
import sys
from pathlib import Path

import pytest

from cicloassist.midia import vetores as V

RAIZ = Path(__file__).resolve().parents[1]


def _script(nome):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / "tools" / f"{nome}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


P = _script("preparar_modulos")
L = _script("lock")


def _pacotes(lock: Path) -> dict[str, list[str]]:
    """`nome==versao` → os hashes dele."""
    achados: dict[str, list[str]] = {}
    for linha in lock.read_bytes().decode("ascii").splitlines():
        crua = linha.rstrip("\\").strip()
        if not crua or crua.startswith("#"):
            continue
        if crua.startswith("--hash="):
            achados[list(achados)[-1]].append(crua[len("--hash="):])
        else:
            achados[crua] = []
    return achados


# ── CAD-2: os pacotes ───────────────────────────────────────────────────────

@pytest.mark.parametrize("modulo,lista", P.MODULOS.items())
def test_o_que_o_modulo_instala_tem_versao_exata_e_hash(modulo, lista):
    pacotes = _pacotes(RAIZ / "modulos" / modulo / lista)
    assert pacotes
    for pacote, hashes in pacotes.items():
        assert re.fullmatch(r"[\w.-]+==[\w.]+", pacote), pacote
        assert hashes and all(re.fullmatch(r"sha256:[0-9a-f]{64}", h) for h in hashes), pacote


def test_o_lock_do_sincronizar_tem_as_versoes_da_lista_legivel():
    """São dois arquivos: subir a versão só no `.txt` deixaria o instalado para trás, calado."""
    pasta = RAIZ / "modulos" / "sincronizar" / "motor"
    pedidos = {l.strip().lower() for l in (pasta / "requirements.txt").read_text(encoding="utf-8").splitlines()
               if "==" in l and not l.startswith("#")}
    assert pedidos and pedidos <= {p.lower() for p in _pacotes(pasta / "requirements.lock")}


def test_o_pytest_do_sincronizar_instala_no_windows():
    """O `colorama` só entra no Windows; fora do lock, o `--require-hashes` recusa a instalação inteira lá."""
    assert any(p.startswith("colorama==") for p in _pacotes(RAIZ / "modulos/sincronizar/motor/requirements.lock"))


def test_preparar_modulos_exige_o_hash(tmp_path, monkeypatch):
    chamadas = []

    def rodar(cmd):
        chamadas.append(cmd)
        if "venv" in cmd:
            py = P.python_da(Path(cmd[-1]))
            py.parent.mkdir(parents=True)
            py.write_bytes(b"")
        return 0

    monkeypatch.setattr(P, "_rodar", rodar)
    (tmp_path / "requirements.lock").write_text("x==1\n", encoding="ascii")
    P.preparar(tmp_path, "requirements.lock")
    (pip,) = [c for c in chamadas if "pip" in c]
    assert "--require-hashes" in pip and "--only-binary=:all:" in pip


@pytest.mark.parametrize("script", ["instalar.ps1", "dev.ps1"])
def test_o_instalador_exige_o_hash_e_para_sem_o_lock(script):
    linhas = [l.strip() for l in (RAIZ / script).read_text(encoding="utf-8-sig").splitlines()]
    codigo = [l for l in linhas if not l.startswith("#")]
    instalam = [l for l in codigo if "pip install" in l]
    assert instalam and all("--require-hashes" in l for l in instalam), instalam
    assert not any("requirements.txt" in l for l in codigo)
    para = [i for i, l in enumerate(codigo) if re.match(r"if \(-not \(Test-Path \$lock\)\) \{ Morre ", l, re.I)]
    assert para and para[0] < codigo.index(instalam[0])


def test_regerar_o_modulo_nao_muda_versao_e_nao_grava_pela_metade(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "RAIZ", tmp_path)
    lock = tmp_path / "requirements.lock"
    lock.write_text("a==1.0\nb==2.0 \\\n    --hash=sha256:" + "0" * 64 + "\n", encoding="ascii")
    monkeypatch.setattr(L, "hashes_do_pypi", lambda n, v: ["1" * 64, "2" * 64])
    assert L.regerar_modulo(lock) is True
    assert _pacotes(lock) == {p: ["sha256:" + "1" * 64, "sha256:" + "2" * 64] for p in ("a==1.0", "b==2.0")}

    antes = lock.read_bytes()
    monkeypatch.setattr(L, "hashes_do_pypi", lambda n, v: ["3" * 64] if n == "a" else [])
    assert L.regerar_modulo(lock) is False
    assert lock.read_bytes() == antes


# ── CAD-5: o modelo de imagem ───────────────────────────────────────────────

BOM = b"modelo oficial" * 100_000        # 1,4 MB: passa na conferência antiga, só de tamanho
RUIM = b"modelo trocado" * 100_000


@pytest.fixture
def modelo(tmp_path, monkeypatch):
    alvo = tmp_path / "modelos" / V.NOME_DO_MODELO
    alvo.parent.mkdir()
    monkeypatch.setattr(V, "caminho_do_modelo", lambda: alvo)
    monkeypatch.setattr(V, "SHA256_DO_MODELO", hashlib.sha256(BOM).hexdigest(), raising=False)
    monkeypatch.setattr(V, "_sessao", None)
    return alvo


@pytest.fixture
def rede(monkeypatch):
    """O que o site devolve, e quantas vezes foi chamado."""
    estado = type("R", (), {"dados": BOM, "vezes": 0})()

    def abrir(*a, **k):
        estado.vezes += 1
        if estado.dados is None:
            raise OSError("sem rede")
        return io.BytesIO(estado.dados)

    monkeypatch.setattr("urllib.request.urlopen", abrir)
    return estado


def test_a_url_e_de_um_commit_e_o_hash_esta_no_codigo():
    assert re.search(r"/raw/[0-9a-f]{40}/", V.URL_DO_MODELO)
    assert re.fullmatch(r"[0-9a-f]{64}", V.SHA256_DO_MODELO)


def test_quem_ja_tem_o_modelo_bom_nao_baixa(modelo, rede):
    modelo.write_bytes(BOM)
    assert V.temos_o_modelo() is True
    assert V.baixar_o_modelo() == modelo and rede.vezes == 0


def test_o_guardado_que_nao_bate_e_recusado_e_trocado(modelo, rede):
    modelo.write_bytes(RUIM)
    assert V.temos_o_modelo() is False
    V.baixar_o_modelo()
    assert modelo.read_bytes() == BOM and rede.vezes == 1
    assert modelo.with_name(modelo.name + ".recusado").read_bytes() == RUIM


def test_o_guardado_que_nao_bate_sem_rede_diz_o_motivo(modelo, rede):
    modelo.write_bytes(RUIM)
    rede.dados = None
    with pytest.raises(V.ModeloIndisponivel, match="não é o oficial"):
        V.baixar_o_modelo()
    assert not modelo.exists()


def test_o_baixado_que_nao_bate_nao_e_guardado(modelo, rede):
    rede.dados = RUIM
    with pytest.raises(V.ModeloIndisponivel, match="não confere"):
        V.baixar_o_modelo()
    assert not modelo.exists()


def test_a_troca_depois_da_conferencia_da_tela_nao_abre(modelo, rede, monkeypatch):
    """`temos_o_modelo` lembra do que conferiu; quem abre confere os bytes que vai abrir."""
    abertos = []
    falso = type(sys)("onnxruntime")
    falso.InferenceSession = lambda dados, **k: abertos.append(dados)
    monkeypatch.setitem(sys.modules, "onnxruntime", falso)
    modelo.write_bytes(RUIM)
    monkeypatch.setattr(V, "temos_o_modelo", lambda: True)
    with pytest.raises(V.ModeloIndisponivel):
        V.sessao()
    assert abertos == []
