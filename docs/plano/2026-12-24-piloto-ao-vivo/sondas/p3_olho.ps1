# P3: o olho continuo, so LENDO. Fotografa, espera assentar, le (OCR a 2x) e grava JSONL. Nao clica, nao foca.
# (ASCII puro: o PowerShell 5.1 le .ps1 sem BOM na codepage do sistema.) O JSONL tem o texto da tela: fora do Git.
param([string]$Saida, [string]$Parar, [int]$PrazoS = 180)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing, System.Windows.Forms, System.Runtime.WindowsRuntime
Add-Type -ReferencedAssemblies System.Drawing @'
using System; using System.Drawing; using System.Drawing.Imaging; using System.Runtime.InteropServices;
public class Olho {
  // pixels reais em CADA monitor (o 2o pode ter outra escala): a consciencia de DPI e da thread
  [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr c);
  [StructLayout(LayoutKind.Sequential)] public struct R { public int L, T, Ri, B; }
  delegate bool Cada(IntPtr m, IntPtr dc, ref R r, IntPtr p);
  [DllImport("user32.dll")] static extern bool EnumDisplayMonitors(IntPtr dc, IntPtr clip, Cada f, IntPtr p);
  public static Rectangle[] Monitores() { var l = new System.Collections.Generic.List<Rectangle>();
    EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, delegate(IntPtr m, IntPtr dc, ref R r, IntPtr p) { l.Add(Rectangle.FromLTRB(r.L, r.T, r.Ri, r.B)); return true; }, IntPtr.Zero);
    return l.ToArray(); }
  public static int[] Amostra(Bitmap b) {
    var d = b.LockBits(new Rectangle(0, 0, b.Width, b.Height), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
    var s = new int[(b.Width / 4) * (b.Height / 4)]; int n = 0;
    for (int y = 0; y < b.Height / 4; y++) for (int x = 0; x < b.Width / 4; x++) s[n++] = Marshal.ReadInt32(d.Scan0, y * 4 * d.Stride + x * 16) & 0xF8F8F8;
    b.UnlockBits(d); return s; }
  public static double Mudou(int[] a, int[] b) { if (a == null || b == null) return 1; int n = 0; for (int i = 0; i < a.Length; i++) if (a[i] != b[i]) n++; return (double)n / a.Length; }
}
'@
[void][Olho]::SetThreadDpiAwarenessContext([IntPtr](-4))
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics, ContentType = WindowsRuntime]
$astask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Esperar($op, $tipo) { $t = $astask.MakeGenericMethod($tipo).Invoke($null, @($op)); $t.Wait(); $t.Result }
$motor = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
$esc = 2
function Ler([System.Drawing.Bitmap]$bmp, $ox, $oy) {
  $g = New-Object System.Drawing.Bitmap ($bmp.Width * $esc), ($bmp.Height * $esc)
  $d = [System.Drawing.Graphics]::FromImage($g); $d.InterpolationMode = 'HighQualityBilinear'
  $d.DrawImage($bmp, 0, 0, $g.Width, $g.Height); $d.Dispose()
  $m = New-Object System.IO.MemoryStream; $g.Save($m, [System.Drawing.Imaging.ImageFormat]::Bmp); $g.Dispose(); $m.Position = 0
  $dec = Esperar ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync([System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($m))) ([Windows.Graphics.Imaging.BitmapDecoder])
  $sb = Esperar ($dec.GetSoftwareBitmapAsync([Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, [Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied)) ([Windows.Graphics.Imaging.SoftwareBitmap])
  $r = Esperar ($motor.RecognizeAsync($sb)) ([Windows.Media.Ocr.OcrResult]); $sb.Dispose(); $m.Dispose(); $dec = $null; [GC]::Collect()   # senao a RAM vai a 1 GB
  $linhas = New-Object System.Collections.ArrayList
  foreach ($l in $r.Lines) { $ps = New-Object System.Collections.ArrayList
    foreach ($w in $l.Words) { $b = $w.BoundingRect
      [void]$ps.Add(@([string]$w.Text, [int]($ox + $b.X / $esc), [int]($oy + $b.Y / $esc), [int]($ox + ($b.X + $b.Width) / $esc), [int]($oy + ($b.Y + $b.Height) / $esc))) }
    [void]$linhas.Add(@([string]$l.Text, 1, 0, 0, 0, 0, $ps)) }
  , $linhas
}
function Agora { [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0 }
$mons = @([Olho]::Monitores() | ForEach-Object { @{ r = $_; antes = $null; lida = $null; mudou = 0 } })
$arq = New-Object System.IO.StreamWriter $Saida, $false, (New-Object System.Text.UTF8Encoding $false); $arq.AutoFlush = $true
$n = 0; $eu = Get-Process -Id $PID; $rel = [Diagnostics.Stopwatch]::StartNew()
while (-not (Test-Path $Parar) -and $rel.Elapsed.TotalSeconds -lt $PrazoS) {
  for ($i = 0; $i -lt $mons.Count; $i++) { $k = $mons[$i]; $a = $k.r
    $t = Agora; $b = New-Object System.Drawing.Bitmap $a.Width, $a.Height, ([System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    try {
      $g = [System.Drawing.Graphics]::FromImage($b); $g.CopyFromScreen($a.Location, [System.Drawing.Point]::Empty, $a.Size); $g.Dispose(); $n++
      $s = [Olho]::Amostra($b)
      if ([Olho]::Mudou($s, $k.lida) -gt 0.0003) {
        if (-not $k.mudou) { $k.mudou = $t }
        if ([Olho]::Mudou($s, $k.antes) -le 0.0003 -or $t - $k.mudou -ge 0.8) {     # assentou, ou nao para de mudar
          $l = Ler $b $a.X $a.Y; $k.lida = $s; $fim = Agora
          $arq.WriteLine((ConvertTo-Json -Compress -Depth 8 @{ monitor = $i; mudou = $k.mudou; foto = $t; pronto = $fim; l = $l })); $k.mudou = 0 } }
      else { $k.mudou = 0 }
      $k.antes = $s
    } catch { $arq.WriteLine((ConvertTo-Json -Compress @{ erro = [string]$_; foto = $t })) } finally { $b.Dispose() } }
  Start-Sleep -Milliseconds 100 }
$eu.Refresh()
$arq.WriteLine((ConvertTo-Json -Compress @{ fim = $true; quadros = $n; monitores = @($mons | ForEach-Object { "$($_.r)" }); segundos = $rel.Elapsed.TotalSeconds; cpu_s = $eu.TotalProcessorTime.TotalSeconds; ram_mb = [int]($eu.PeakWorkingSet64 / 1MB) }))
$arq.Close()
