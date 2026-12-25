"""A frase → vetor do SigLIP NESTA máquina, sem o servidor (C4.1 do plano 2026-12-07, decisão do autor).

As imagens já estão processadas na Carta; para procurar, falta só transformar a FRASE em vetor. Este módulo roda a parte
de TEXTO do SigLIP 2 (o mesmo `text_model_fp16.onnx` e o mesmo tokenizador do servidor, conferidos pelo SHA-256) num
PROCESSO SEPARADO, carregado na primeira busca e encerrado depois de `OCIOSO_S` parado: a memória (1,0 GB medido no Mac
mini) só fica ocupada enquanto se procura, e um problema no modelo não derruba o serviço.

⛔ Por máquina (autor, 2026-12-07): só no macOS. No Windows vale a regra "modelo local nunca neste notebook" (o SigLIP
deixou 169 MB livres ao lado do Media Composer em 2026-09-14): lá, a frase vai ao servidor, ou à busca sem modelo.

Medido (Mac mini M4, 20 frases): vetor idêntico ao do servidor (cos 1,000000), 1,3 s para carregar, ~20 ms por frase.

    python -m cicloassist.carta.texto_siglip <pasta dos modelos>     # o trabalhador: uma linha JSON por pedido
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

REPOSITORIO = "onnx-community/siglip2-base-patch16-256-ONNX"
#: os mesmos hashes do servidor (`servidor_mac/siglip_servidor.py`): outro arquivo seria outro modelo com o mesmo nome
ARQUIVOS = {"text_model_fp16.onnx": "80954edffdc689599e5d5bc6a1738380bc9e8139a18e5c8892485f248b6b4890",
            "tokenizer.json": "cb9140fae3ac5122c972d37adf83e1248471a38147ad76f8215c8872c6fd8322"}
#: a receita que a busca compara com a das imagens (as imagens vieram do `vision_model.onnx` com este hash)
RECEITA = {"modelo": REPOSITORIO, "visao_sha256": "f5cb16728a704703", "texto_sha256": ARQUIVOS["text_model_fp16.onnx"][:16]}
TOKENS = 64
OCIOSO_S = 600


def permitido() -> bool:
    """⛔ Só no macOS (decisão do autor, 2026-12-07)."""
    return sys.platform == "darwin"


def pasta_dos_modelos() -> Path | None:
    """`CICLOASSIST_SIGLIP_MODELOS` → `config.json` (`siglip_modelos`). Sem os dois arquivos lá, None."""
    from ..servico import config as _config
    bruto = os.environ.get("CICLOASSIST_SIGLIP_MODELOS") or _config.ler().get("siglip_modelos") or ""
    if not bruto:
        return None
    p = Path(bruto)
    return p if all((p / n).is_file() for n in ARQUIVOS) else None


_CONFERIDOS: dict[tuple, bool] = {}


def _conferir(pasta: Path) -> bool:
    """O SHA-256 dos dois arquivos (565 MB: ~1 s), uma vez por tamanho e data."""
    chave = tuple((n, (pasta / n).stat().st_size, (pasta / n).stat().st_mtime_ns) for n in ARQUIVOS)
    if chave not in _CONFERIDOS:
        ok = True
        for nome, sha in ARQUIVOS.items():
            h = hashlib.sha256()
            with open(pasta / nome, "rb") as f:
                for bloco in iter(lambda: f.read(1 << 22), b""):
                    h.update(bloco)
            ok = ok and h.hexdigest() == sha
        _CONFERIDOS[chave] = ok
    return _CONFERIDOS[chave]


# ── o trabalhador (o processo separado) ──────────────────────────────────────────────────────────────────────────

def _trabalhar(pasta: Path) -> None:
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer
    opcoes = ort.SessionOptions()
    opcoes.intra_op_num_threads = 2               # a busca é curta; o resto da máquina é do editor
    opcoes.inter_op_num_threads = 1
    sessao = ort.InferenceSession(str(pasta / "text_model_fp16.onnx"), opcoes, providers=["CPUExecutionProvider"])
    tok = Tokenizer.from_file(str(pasta / "tokenizer.json"))
    tok.enable_padding(length=TOKENS, pad_id=0, pad_token="<pad>")
    tok.enable_truncation(max_length=TOKENS)
    entrada = sessao.get_inputs()[0]
    tipo = np.int64 if "int64" in entrada.type else np.int32
    nomes = [o.name for o in sessao.get_outputs()]
    saida = "pooler_output" if "pooler_output" in nomes else nomes[-1]
    sys.stdout.write(json.dumps({"pronto": True}) + "\n")
    sys.stdout.flush()
    for linha in sys.stdin:
        try:
            frases = json.loads(linha)["frases"]
            ids = np.array([tok.encode(f.lower()).ids for f in frases], dtype=tipo)
            v = sessao.run([saida], {entrada.name: ids})[0].astype(np.float32)
            v /= np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9
            r = {"vetores": base64.b64encode(np.ascontiguousarray(v, dtype="<f4").tobytes()).decode("ascii"),
                 "dim": int(v.shape[1])}
        except Exception as e:  # noqa: BLE001 — o pedido falha; o trabalhador continua
            r = {"erro": str(e)}
        sys.stdout.write(json.dumps(r) + "\n")
        sys.stdout.flush()


# ── quem usa o trabalhador (o serviço) ───────────────────────────────────────────────────────────────────────────

class _Trabalhador:
    def __init__(self) -> None:
        self._p: subprocess.Popen | None = None
        self._trava = threading.Lock()
        self._usado = 0.0
        self._vigia: threading.Thread | None = None

    def _subir(self, pasta: Path) -> None:
        self._p = subprocess.Popen([sys.executable, "-m", "cicloassist.carta.texto_siglip", str(pasta)],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   cwd=str(Path(__file__).resolve().parents[2]), text=True, encoding="utf-8")
        pronto = self._p.stdout.readline()
        if not pronto or not json.loads(pronto).get("pronto"):
            self.parar()
            raise RuntimeError("a parte de texto do SigLIP não carregou nesta máquina")
        if self._vigia is None or not self._vigia.is_alive():
            self._vigia = threading.Thread(target=self._soltar_quando_parado, daemon=True)
            self._vigia.start()

    def _soltar_quando_parado(self) -> None:
        while True:
            time.sleep(30)
            with self._trava:
                if self._p is None:
                    return
                if time.monotonic() - self._usado > OCIOSO_S:
                    self.parar()
                    return

    def parar(self) -> None:
        p, self._p = self._p, None
        if p is not None:
            try:
                p.stdin.close()
                p.wait(timeout=5)
            except Exception:  # noqa: BLE001
                p.kill()

    def vetor(self, frase: str, pasta: Path):
        import numpy as np
        with self._trava:
            if self._p is None or self._p.poll() is not None:
                self._subir(pasta)
            self._usado = time.monotonic()
            self._p.stdin.write(json.dumps({"frases": [frase]}) + "\n")
            self._p.stdin.flush()
            r = json.loads(self._p.stdout.readline() or "{}")
            self._usado = time.monotonic()
        if "vetores" not in r:
            raise RuntimeError(r.get("erro") or "a parte de texto do SigLIP não respondeu")
        return np.frombuffer(base64.b64decode(r["vetores"]), dtype="<f4").reshape(-1, r["dim"])[0].copy()

    @property
    def vivo(self) -> bool:
        return self._p is not None and self._p.poll() is None


TRABALHADOR = _Trabalhador()


def disponivel() -> Path | None:
    """A pasta dos modelos, se esta máquina pode e tem o modelo certo; senão None."""
    if not permitido():
        return None
    pasta = pasta_dos_modelos()
    return pasta if pasta and _conferir(pasta) else None


def vetor(frase: str):
    pasta = disponivel()
    if pasta is None:
        raise RuntimeError("sem a parte de texto do SigLIP nesta máquina")
    return TRABALHADOR.vetor(frase, pasta), dict(RECEITA)


if __name__ == "__main__":
    _trabalhar(Path(sys.argv[1]))
