"""O TEXTO de um aviso que o app não conhece, lido pelo OCR do próprio Windows (autor, 2026-12-24: "me mostre a frase").

Serve para uma coisa só: DIZER ao editor o que está escrito. ⛔ Nada aqui clica, e o texto não decide nada: quem reconhece e
responde aviso é o catálogo, pelo desenho da janela (`avid/avisos.py`). Na sondagem (`docs/plano/2026-12-24-piloto-ao-vivo`) o texto
sozinho trocava "OK" por "0K" e colava botões vizinhos: bom para gente ler, ruim para mandar no mouse.

- Lê a FOTO DA JANELA do aviso (o `.bmp` que a vigia já guardou), nunca a tela: o resto do monitor é do editor.
- Fica nesta máquina: sem modelo, sem rede, sem custo. O texto não vai para o log.
- Sem OCR (Mac por ora, Windows sem idioma instalado, prazo estourado) devolve "" e o aviso é dito como antes, sem a frase.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import subprocess
import sys
from difflib import SequenceMatcher
from pathlib import Path

log = logging.getLogger("cicloassist.piloto.leitura")

PRAZO_S = 12.0
TETO = 400

# ASCII puro. O caminho da foto vai pelo AMBIENTE, nunca colado no script. A 2x: a 1x o Windows perde letra pequena.
_PS = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing, System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics, ContentType = WindowsRuntime]
$astask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Esperar($op, $tipo) { $t = $astask.MakeGenericMethod($tipo).Invoke($null, @($op)); $t.Wait(); $t.Result }
$motor = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $motor) { exit 3 }
$b = New-Object System.Drawing.Bitmap $env:CICLO_FOTO
$e = [Math]::Min(2.0, [Windows.Media.Ocr.OcrEngine]::MaxImageDimension / [Math]::Max($b.Width, $b.Height))
$g = New-Object System.Drawing.Bitmap ([int]($b.Width * $e)), ([int]($b.Height * $e))
$d = [System.Drawing.Graphics]::FromImage($g); $d.InterpolationMode = 'HighQualityBilinear'
$d.DrawImage($b, 0, 0, $g.Width, $g.Height); $d.Dispose()
$m = New-Object System.IO.MemoryStream; $g.Save($m, [System.Drawing.Imaging.ImageFormat]::Bmp); $m.Position = 0
$dec = Esperar ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync([System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($m))) ([Windows.Graphics.Imaging.BitmapDecoder])
$sb = Esperar ($dec.GetSoftwareBitmapAsync([Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, [Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied)) ([Windows.Graphics.Imaging.SoftwareBitmap])
$r = Esperar ($motor.RecognizeAsync($sb)) ([Windows.Media.Ocr.OcrResult])
$l = New-Object System.Collections.ArrayList
foreach ($li in $r.Lines) { foreach ($w in $li.Words) { $p = $w.BoundingRect; break }      # `Words[0]` devolve todas (WinRT)
  [void]$l.Add(@{ t = [string]$li.Text; x = [int]($p.X / $e); y = [int]($p.Y / $e); a = [int]($p.Height / $e) }) }
[Console]::Out.Write([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -Compress -Depth 4 @{ l = $l }))))
"""


def linhas(foto: str | Path) -> list[dict]:
    """As linhas de texto da foto, `{t, x, y, a}`, de cima para baixo e da esquerda para a direita. [] = não deu para ler."""
    if sys.platform != "win32" or not foto or not Path(foto).is_file():
        return []
    ps = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    try:
        r = subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-EncodedCommand",
                            base64.b64encode(_PS.encode("utf-16-le")).decode("ascii")],
                           env={**os.environ, "CICLO_FOTO": str(foto)}, stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=PRAZO_S, creationflags=0x08000000)              # CREATE_NO_WINDOW
        if r.returncode != 0:
            log.info("não li o texto do aviso (o OCR do Windows saiu com %d)", r.returncode)
            return []
        achadas = json.loads(base64.b64decode(r.stdout)).get("l") or []
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        log.info("não li o texto do aviso (%s)", type(e).__name__)
        return []
    achadas = [x for x in achadas if isinstance(x, dict) and str(x.get("t") or "").strip()]
    return sorted(achadas, key=lambda x: (round(x["y"] / max(12, x.get("a") or 0)), x["x"]))


def _limpa(t: str) -> str:
    from ..servico.legivel import texto
    return texto(re.sub(r"\s+", " ", t).strip())


def dizer(programa: str, foto: str | Path, titulo: str, relatar) -> str:
    """Lê a foto e completa o aviso já dito ao editor com a frase. Devolve a frase ("" = fica o que já foi dito)."""
    lida = frase(foto, titulo)
    if lida and relatar:
        relatar(f"o {programa} está mostrando um aviso que o Ciclo Assist não conhece. Li nele: “{lida}” — responda na "
                "tela dele", None, titulo)
    return lida


def frase(foto: str | Path, titulo: str = "") -> str:
    """O que está escrito no aviso, numa linha, sem repetir o título da janela; "" se não deu para ler."""
    partes = [str(x["t"]).strip() for x in linhas(foto)]
    chave = re.sub(r"\W+", "", titulo).casefold()
    if partes and chave and SequenceMatcher(None, re.sub(r"\W+", "", partes[0]).casefold(), chave).ratio() >= 0.85:   # "Comooser"
        partes = partes[1:]
    t = _limpa(" ".join(partes))
    return t if len(t) <= TETO else t[:TETO].rsplit(" ", 1)[0] + "…"
