# P2: o OCR do proprio Windows, so LENDO. Nao clica, nao foca, nao grava foto da tela. Saida: p2_resultado\
# (ASCII puro de proposito: o PowerShell 5.1 le .ps1 sem BOM na codepage do sistema)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing, System.Windows.Forms, System.Runtime.WindowsRuntime
Add-Type 'using System.Runtime.InteropServices; public class Dpi { [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); }'
[void][Dpi]::SetProcessDPIAware()
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics, ContentType = WindowsRuntime]
$astask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Esperar($op, $tipo) { $t = $astask.MakeGenericMethod($tipo).Invoke($null, @($op)); $t.Wait(); $t.Result }
$motor = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $motor) { throw 'O Windows nao tem nenhum idioma com OCR instalado.' }
function Ler([System.Drawing.Bitmap]$bmp, [int]$esc) {
  if ([Math]::Max($bmp.Width, $bmp.Height) * $esc -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension) { $esc = 1 }
  $g = New-Object System.Drawing.Bitmap ($bmp.Width * $esc), ($bmp.Height * $esc)
  $d = [System.Drawing.Graphics]::FromImage($g); $d.InterpolationMode = 'HighQualityBicubic'
  $d.DrawImage($bmp, 0, 0, $g.Width, $g.Height); $d.Dispose()
  $m = New-Object System.IO.MemoryStream; $g.Save($m, [System.Drawing.Imaging.ImageFormat]::Bmp); $g.Dispose(); $m.Position = 0
  $dec = Esperar ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync([System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($m))) ([Windows.Graphics.Imaging.BitmapDecoder])
  $sb = Esperar ($dec.GetSoftwareBitmapAsync([Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, [Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied)) ([Windows.Graphics.Imaging.SoftwareBitmap])
  $t = [Diagnostics.Stopwatch]::StartNew()
  $r = Esperar ($motor.RecognizeAsync($sb)) ([Windows.Media.Ocr.OcrResult])
  $ms = $t.ElapsedMilliseconds; $sb.Dispose(); $m.Dispose()
  $linhas = New-Object System.Collections.ArrayList
  foreach ($l in $r.Lines) {
    $ps = New-Object System.Collections.ArrayList; $x0 = 1e9; $y0 = 1e9; $x1 = 0; $y1 = 0
    foreach ($w in $l.Words) { $b = $w.BoundingRect
      $c = @([int]($b.X / $esc), [int]($b.Y / $esc), [int](($b.X + $b.Width) / $esc), [int](($b.Y + $b.Height) / $esc))
      $x0 = [Math]::Min($x0, $c[0]); $y0 = [Math]::Min($y0, $c[1]); $x1 = [Math]::Max($x1, $c[2]); $y1 = [Math]::Max($y1, $c[3])
      [void]$ps.Add(@([string]$w.Text, $c[0], $c[1], $c[2], $c[3])) }
    [void]$linhas.Add(@([string]$l.Text, 1, $x0, $y0, $x1, $y1, $ps)) }
  @{ ms = $ms; l = $linhas }
}
$familia = $PSScriptRoot
while (-not (Test-Path (Join-Path $familia 'piloto\catalogos'))) { $familia = Split-Path $familia; if (-not $familia) { throw 'Nao achei a pasta do piloto.' } }
$saida = Join-Path $PSScriptRoot 'p2_resultado'; [void](New-Item -ItemType Directory -Force $saida)
$utf8 = New-Object System.Text.UTF8Encoding $false
$cpu0 = (Get-Process -Id $PID).TotalProcessorTime.TotalMilliseconds; $rel = [Diagnostics.Stopwatch]::StartNew()
$tempos = @{ dialogos = @(); captura = @(); tela = @() }
$fotos = @(Get-ChildItem (Join-Path $familia 'piloto\catalogos') -Recurse -Filter *.png | Where-Object { $_.Name -notlike '._*' })
$arq = New-Object System.IO.StreamWriter (Join-Path $saida 'catalogo.jsonl'), $false, $utf8
try { foreach ($f in $fotos) {
  $b = New-Object System.Drawing.Bitmap $f.FullName
  try { $r = Ler $b 2; $tempos.dialogos += $r.ms
    $arq.WriteLine((ConvertTo-Json -Compress -Depth 8 @{ f = $f.FullName.Replace('\', '/'); w = $b.Width; h = $b.Height; ms = $r.ms; l = $r.l })) } finally { $b.Dispose() } } } finally { $arq.Close() }
Write-Host "Catalogo: $($fotos.Count) fotos lidas. Agora a tela, 15 vezes..."
$a = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
for ($i = 0; $i -lt 15; $i++) {
  $b = New-Object System.Drawing.Bitmap $a.Width, $a.Height; $g = [System.Drawing.Graphics]::FromImage($b)
  $t = [Diagnostics.Stopwatch]::StartNew(); $g.CopyFromScreen($a.Location, [System.Drawing.Point]::Empty, $a.Size); $tempos.captura += $t.ElapsedMilliseconds
  $g.Dispose(); $r = Ler $b 1; $tempos.tela += $r.ms; $b.Dispose(); Start-Sleep -Milliseconds 300 }
$eu = Get-Process -Id $PID; $mc = Get-Process AvidMediaComposer -ErrorAction SilentlyContinue | Select-Object -First 1; $so = Get-CimInstance Win32_OperatingSystem
$resumo = [ordered]@{ windows = $so.Version; idioma_do_ocr = $motor.RecognizerLanguage.LanguageTag; tela = "$($a.Width)x$($a.Height)"
  mc_aberto = [bool]$mc; mc_ram_mb = $(if ($mc) { [int]($mc.WorkingSet64 / 1MB) }); ram_livre_mb = [int]($so.FreePhysicalMemory / 1024)
  sonda_ram_mb = [int]($eu.PeakWorkingSet64 / 1MB); sonda_cpu_pct_de_um_nucleo = [int](100 * ($eu.TotalProcessorTime.TotalMilliseconds - $cpu0) / $rel.ElapsedMilliseconds)
  dialogos_ms = $tempos.dialogos; captura_ms = $tempos.captura; tela_ms = $tempos.tela }
[System.IO.File]::WriteAllText((Join-Path $saida 'resumo.json'), (ConvertTo-Json $resumo), $utf8)
Write-Host 'Pronto. Pode fechar esta janela.'
