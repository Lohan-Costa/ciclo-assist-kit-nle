"""O ffmpeg 9 tirou a opção `-vsync` ("Unrecognized option 'vsync'"): a extração de quadros e a identidade visual
paravam inteiras. O substituto é `-fps_mode passthrough`, que existe desde o 5.1 e dá os mesmos bytes do `-vsync 0`
(medido no 8.1.1 e no 9.1, 2026-12-09; relato `2026-12-08-ciclo-assist-no-mac-ffmpeg-9-e-instalacao` do kit)."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PASTAS = ["cicloassist", "spikes", "tools", "modulos/conformar/motor", "modulos/sincronizar/servidor"]


def test_ninguem_chama_o_ffmpeg_com_vsync():
    achados = []
    for pasta in PASTAS:
        for arquivo in (RAIZ / pasta).rglob("*.py"):
            if ".venv" in arquivo.parts:
                continue
            for n, linha in enumerate(arquivo.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if '"-vsync"' in linha or "'-vsync'" in linha:
                    achados.append(f"{arquivo.relative_to(RAIZ)}:{n}")
    assert not achados, "use -fps_mode passthrough (o ffmpeg 9 recusa -vsync): " + ", ".join(achados)
