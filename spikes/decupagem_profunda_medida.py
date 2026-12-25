"""F0 da decupagem profunda: a CAMADA DE MEDIDA, sem IA generativa, num take (docs/plano/2026-12-06-decupagem-profunda).

Mede, a 5 quadros por segundo e em tempo do CLIPE DE CÂMERA:
  - mudança de imagem  (média |F(t) - F(t-1)| em 64x36, o detector de pixel do banco)
  - movimento da câmera (correlação de fase entre quadros 128x72: o deslocamento do quadro inteiro, em px/s)
  - movimento dentro do quadro (o que sobra da diferença depois de compensar o da câmera)
  - o som: nível a cada 50 ms e os TRANSIENTES (subida brusca e curta: batida, claquete, porta)
  - a fala: segmentos do faster-whisper (o ASR da casa) sobre o som direto

Grava ao lado da saída: medida.csv (uma linha por amostra), eventos.json e linha_do_tempo.md (legível).
Só numpy + ffmpeg + faster-whisper. Nada de torch.

Uso: python spikes/decupagem_profunda_medida.py <clipe> <som.wav> <camera_comeca_s_depois_do_wav> <pasta_saida> [--ate S]
"""
import json, os, subprocess, sys
import numpy as np

FPS = 5
W1, H1 = 64, 36          # mudança (o filtro de grão é o próprio downscale)
W2, H2 = 128, 72         # movimento


def quadros(clipe, w, h, ate=None):
    cmd = ["ffmpeg", "-v", "error", "-i", clipe] + (["-t", str(ate)] if ate else []) + [
        "-vf", f"fps={FPS},scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"]
    b = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(b, np.uint8).reshape(-1, h, w).astype(np.float32) / 255.0


def desloca(a, b):
    """Correlação de fase: (dx, dy) de b em relação a a, e a nitidez do pico (1 = translação pura)."""
    jan = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    A, B = np.fft.fft2(a * jan), np.fft.fft2(b * jan)
    R = A * np.conj(B); R /= np.abs(R) + 1e-9
    r = np.fft.ifft2(R).real
    k = np.unravel_index(np.argmax(r), r.shape)
    dy, dx = [(k[i] if k[i] <= r.shape[i] // 2 else k[i] - r.shape[i]) for i in (0, 1)]
    return dx, dy, float(r.max())


def som(wav, ate=None, sr=8000):
    cmd = ["ffmpeg", "-v", "error", "-i", wav] + (["-t", str(ate)] if ate else []) + [
        "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"]
    x = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.int16).astype(np.float32) / 32768
    n = sr // 20                                  # 50 ms
    x = x[: len(x) // n * n].reshape(-1, n)
    db = 20 * np.log10(np.sqrt((x ** 2).mean(1)) + 1e-6)
    pico = 20 * np.log10(np.abs(x).max(1) + 1e-6)
    return db, pico                               # um valor a cada 50 ms


def transientes(db, pico, passo=0.05):
    """Subida de >= 15 dB sobre a mediana do segundo anterior, e que cai em <= 300 ms: batida, não fala."""
    ev = []
    for i in range(20, len(db) - 6):
        base = np.median(db[i - 20:i])
        if pico[i] - base >= 15 and db[i] - base >= 10 and db[i + 6] - base < 6 and (not ev or i * passo - ev[-1][0] > 0.5):
            ev.append((round(i * passo, 2), round(float(pico[i] - base), 1)))
    return ev


def fala(wav):
    from faster_whisper import WhisperModel
    m = WhisperModel("small", compute_type="int8")
    segs, _ = m.transcribe(wav, language="pt", vad_filter=True, condition_on_previous_text=False, word_timestamps=True)
    out = []
    for s in segs:
        pal = [w for w in (s.words or [])]
        ini = pal[0].start if pal else s.start; fim = pal[-1].end if pal else s.end
        out.append((round(ini, 2), round(fim, 2), s.text.strip()))
    return out


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    clipe, wav, off, saida = a[0], a[1], float(a[2]), a[3]
    ate = float(sys.argv[sys.argv.index("--ate") + 1]) if "--ate" in sys.argv else None
    os.makedirs(saida, exist_ok=True)
    q1 = quadros(clipe, W1, H1, ate); q2 = quadros(clipe, W2, H2, ate)
    n = min(len(q1), len(q2))
    linhas = []
    for i in range(1, n):
        d1 = float(np.abs(q1[i] - q1[i - 1]).mean())
        dx, dy, nit = desloca(q2[i - 1], q2[i])
        m = 4                                                  # borda que o roll embrulha
        # o sinal da correlação de fase depende da convenção: compensa nos dois sentidos e fica com o menor resto
        resto = min(float(np.abs(np.roll(q2[i], (s * dy, s * dx), axis=(0, 1))[m:-m, m:-m] - q2[i - 1][m:-m, m:-m]).mean())
                    for s in (1, -1))
        linhas.append({"t": round(i / FPS, 2), "mudanca": round(d1, 4), "cam_px_s": round(float(np.hypot(dx, dy)) * FPS * (1920 / W2), 1),
                       "cam_dx": dx, "cam_dy": dy, "nitidez": round(nit, 3), "dentro": round(resto, 4)})
    db, pico = som(wav, (ate + off + 5) if ate else None)
    for l in linhas:                                           # o som no tempo do clipe
        k = int((l["t"] + off) / 0.05)
        l["som_db"] = round(float(db[k]), 1) if 0 <= k < len(db) else None
    trans = [(round(t - off, 2), forca) for t, forca in transientes(db, pico) if t - off >= 0]
    falas = [(round(i - off, 2), round(f - off, 2), txt) for i, f, txt in fala(wav) if f - off >= 0 and (ate is None or i - off <= ate)]
    # ⛔ MEDIDO (cena 4, P1 T002): 40 transientes em 2 min — passos, objetos, consoantes. Os que caem DENTRO de fala
    #   saem; os outros ficam como CANDIDATOS, com a força, e o que os separa da batida é o que vem DEPOIS (a reação
    #   no quadro), não o tamanho.
    trans = [(t, fz) for t, fz in trans if not any(i - 0.3 <= t <= f + 0.3 for i, f, _ in falas)]
    for k, (t, fz) in enumerate(trans):
        j = int(t * FPS)
        antes = np.mean([l["dentro"] for l in linhas[max(0, j - 10):j]] or [0])
        depois = max([l["dentro"] for l in linhas[j:j + 15]] or [0])        # nos 3 s seguintes
        trans[k] = (t, fz, round(float(depois / (antes + 1e-4)), 1))

    import csv
    with open(os.path.join(saida, "medida.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]), delimiter=";"); w.writeheader(); w.writerows(linhas)

    # trechos: câmera parada × andando × tremendo; movimento dentro do quadro alto × baixo; com ou sem fala
    def estado(l):
        cam = "câmera andando" if l["cam_px_s"] > 40 else "câmera parada"
        den = "movimento no quadro" if l["dentro"] > 0.012 else "quadro quieto"
        return f"{cam} · {den}"
    trechos = []; atual = None
    for l in linhas:
        e = estado(l)
        if atual and atual["estado"] == e: atual["fim"] = l["t"]
        else:
            atual = {"ini": l["t"], "fim": l["t"], "estado": e}; trechos.append(atual)
    trechos = [t for t in trechos if t["fim"] - t["ini"] >= 0.8]    # some com o piscar de uma amostra
    ev = {"clipe": clipe, "som": wav, "camera_comeca_s_depois_do_wav": off, "fps_da_medida": FPS,
          "transientes": trans, "falas": falas, "trechos": trechos,
          "procedencia": {"confianca": "confirmado", "fonte": "medida", "medida": "pixel 64x36, fase 128x72, RMS 50 ms, faster-whisper small"}}
    json.dump(ev, open(os.path.join(saida, "eventos.json"), "w"), ensure_ascii=False, indent=1)

    hh = lambda s: f"{int(s // 60):02d}:{s % 60:05.2f}"
    md = [f"# Linha do tempo medida (sem IA generativa): {os.path.basename(clipe)}", "",
          f"Tempo no CLIPE de câmera (mm:ss). Câmera começa {off} s depois do WAV (forma de onda).", "",
          "## Transientes do som fora da fala (candidatos a batida, claquete, porta)", "",
          "reação = quanto o movimento DENTRO do quadro cresce nos 3 s seguintes (× o segundo e meio anterior)", ""]
    md += [f"- {hh(t)} · +{f} dB sobre o fundo · reação no quadro ×{r}" for t, f, r in trans[:40]]
    md += ["", "## Falas (faster-whisper)", ""] + [f"- {hh(i)}–{hh(f)} · {txt}" for i, f, txt in falas[:40]]
    md += ["", "## Trechos de imagem (≥ 0,8 s)", ""] + [f"- {hh(t['ini'])}–{hh(t['fim'])} · {t['estado']}" for t in trechos[:120]]
    open(os.path.join(saida, "linha_do_tempo.md"), "w").write("\n".join(md) + "\n")
    print(json.dumps({"amostras": len(linhas), "transientes": len(trans), "falas": len(falas), "trechos": len(trechos)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
