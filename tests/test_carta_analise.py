"""O diário de análise da Carta (C1, plano 2026-12-07-carta-transcricao-e-analise-visual): lido do que já existe."""
import json
from pathlib import Path

from cicloassist.carta import analise, dos_brutos
from test_carta_dos_brutos import _brutos, sonda_falsa  # noqa: F401 — a fixture


def _carta(tmp_path):
    b, cam, fx3, mix, iso, px, px3 = _brutos(tmp_path)
    carta = tmp_path / "CARTA_ABERTA"
    dos_brutos.montar(carta, b, {"trabalho": [{"original": cam, "trabalho": px}]}, "X", confirmado=True)
    return carta, b, cam, mix, iso


def _json(p: Path, d: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def test_traz_transcricao_para_a_mistura_e_nota_para_a_camera_sem_duplicar(tmp_path, sonda_falsa):
    carta, b, cam, mix, iso, = _carta(tmp_path)
    A = tmp_path / "ANALISE"
    rel = lambda p: str(Path(p).relative_to(tmp_path))  # noqa: E731
    _json(A / "TRANSCRICAO/T001.json", {
        "origem": [rel(iso), rel(mix)], "take": "x/T001_TrL_R.WAV",
        "ouvido": [{"arquivo": rel(mix), "canal": 1, "nome": "TrL", "papel": "mistura"}],
        "asr": {"motor": "faster-whisper", "modelo": "small", "computacao": "int8", "idioma": "pt", "por_palavra": True},
        "procedencia": {"confianca": "inferido", "fonte": "transcricao", "medida": "certeza por fala"},
        "duracao_s": 60.0, "segundos_asr": 3.0,
        "falas": [{"inicio": 1.0, "fim": 2.0, "texto": "boa tarde", "certeza": 0.9,
                   "palavras": [{"t": 1.0, "fim": 1.4, "palavra": "boa"}, {"t": 1.4, "fim": 2.0, "palavra": "tarde"}]}]})
    _json(A / "NOTAS/A001C001.json", {"clipe": "A001C001", "original": cam, "modelo": "claude-sonnet-5-5",
                                     "quadros": 6, "procedencia": {"confianca": "inferido", "fonte": "visual",
                                                                   "medida": "6 quadros"},
                                     "nota": {"descricao": "entrevista na sala", "etiquetas": ["entrevista"]}})
    _json(A / "NOTAS/outro.json", {"qualquer": 1})
    _json(A / "NOTAS/perdida.json", {"clipe": "Z", "original": "/nao/existe.MXF", "modelo": "m", "nota": {"a": 1}})

    r = analise.trazer(carta, [A], [tmp_path])
    assert not r["escrito"] and not analise.pasta(analise.projeto.abrir(carta)).exists()   # sem confirmar: nada
    r = analise.trazer(carta, [A], [tmp_path], confirmado=True)
    assert r["novas"] == {"transcricao": 1, "decupagem": 1} and r["peso_bytes"] > 0
    assert len(r["sem_midia"]) == 1 and len(r["ignorados"]) == 1 and r["empates"] == []
    proj = analise.projeto.abrir(carta)
    por = dos_brutos._midia_por_arquivo(proj)
    t = analise.da_midia(proj, por[dos_brutos._n(mix)], "transcricao")       # a fala mora na MISTURA, não na iso
    assert len(t) == 1 and t[0]["gerador"]["modelo"] == "small"
    assert t[0]["dados"]["segmentos"][0]["palavras"][1] == {"ini": 1.4, "fim": 2.0, "p": "tarde"}
    assert analise.da_midia(proj, por[dos_brutos._n(iso)]) == []
    n = analise.da_midia(proj, por[dos_brutos._n(cam)], "decupagem")
    assert n[0]["dados"]["descricao"] == "entrevista na sala" and n[0]["procedencia"]["medida"] == "6 quadros"
    # de novo: nada duplica
    r2 = analise.trazer(carta, [A], [tmp_path], confirmado=True)
    assert r2["novas"] == {"transcricao": 0, "decupagem": 0} and r2["ja_estavam"] == 2
    assert len(analise.todas(proj)) == 2
