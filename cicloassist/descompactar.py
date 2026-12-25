"""Descomprimir um arquivo que veio de fora, com teto (2026-12-24, a frente "arquivos e Carta hostis").

⛔ 60 KB de gzip viram 60 MB (até ~1.000 para 1): um `.prproj` ou `.docx` de alguns MB feito de propósito enchia a memória do
serviço, e com ele a do computador. O teto é a RAZÃO, e não só o tamanho: um projeto de longa é grande dos dois lados."""

from __future__ import annotations

import io
import zlib

#: até aqui nada se pergunta: cabe na memória de qualquer máquina que roda um NLE
LIVRE_BYTES = 256 << 20
#: medido em 24/12/2026 em 2.189 `.prproj` de verdade: o que mais cresce, cresce 21 vezes (o maior abre em 812 MB)
RAZAO_MAXIMA = 200


class GrandeDemais(ValueError):
    """O conteúdo descomprimido passa do teto: não é um projeto, é uma bomba (ou está estragado)."""


def passa(comprimido: int, aberto: int) -> bool:
    return aberto <= LIVRE_BYTES or aberto <= comprimido * RAZAO_MAXIMA


def gunzip(dados: bytes) -> bytes:
    """`gzip.decompress`, parando assim que passa do teto. O estragado levanta `OSError`/`EOFError`, como a stdlib."""
    import gzip
    out, total = [], 0
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(dados)) as g:
            while bloco := g.read(8 << 20):
                total += len(bloco)
                if not passa(len(dados), total):
                    raise GrandeDemais(f"o arquivo tem {len(dados) >> 10} KB e passa de {total >> 20} MB ao abrir: "
                                       "não parece um projeto de verdade")
                out.append(bloco)
    except zlib.error as e:              # a stdlib deixa este escapar, e quem chama só espera `OSError`
        raise gzip.BadGzipFile(str(e)) from e
    return b"".join(out)
