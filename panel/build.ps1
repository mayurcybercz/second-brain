# Builds "Second brain.exe" with the compiler that comes with Windows. Nothing is downloaded or installed.
#   powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$net = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319"
$out = Join-Path $here 'out'
New-Item -ItemType Directory -Force $out | Out-Null

# the brain's own icon, in the sizes Windows shows
Copy-Item (Join-Path $here '..\system\engine\brain\page\icon-192.png') "$out\icon.png" -Force
Add-Type -AssemblyName System.Drawing
$whole = [System.Drawing.Image]::FromFile("$out\icon.png")
$parts = foreach ($n in 16, 20, 24, 32, 40, 48, 64, 128, 256) {
    $b = New-Object System.Drawing.Bitmap $n, $n
    $g = [System.Drawing.Graphics]::FromImage($b)
    $g.InterpolationMode = 'HighQualityBicubic'; $g.PixelOffsetMode = 'HighQuality'
    $g.DrawImage($whole, 0, 0, $n, $n); $g.Dispose()
    $m = New-Object System.IO.MemoryStream
    $b.Save($m, [System.Drawing.Imaging.ImageFormat]::Png); $b.Dispose()
    [pscustomobject]@{ Size = $n; Bytes = $m.ToArray() }
}
$whole.Dispose()
$w = New-Object System.IO.BinaryWriter ([System.IO.File]::Create("$out\icon.ico"))
$w.Write([uint16]0); $w.Write([uint16]1); $w.Write([uint16]$parts.Count)
$at = 6 + 16 * $parts.Count
foreach ($p in $parts) {
    $w.Write([byte]($p.Size % 256)); $w.Write([byte]($p.Size % 256)); $w.Write([byte]0); $w.Write([byte]0)
    $w.Write([uint16]1); $w.Write([uint16]32); $w.Write([uint32]$p.Bytes.Length); $w.Write([uint32]$at)
    $at += $p.Bytes.Length
}
foreach ($p in $parts) { $w.Write([byte[]]$p.Bytes) }
$w.Close()

# which Python the brain uses here
$python = (& { if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -c 'import sys; print(sys.executable)' } else { python -c 'import sys; print(sys.executable)' } })
[System.IO.File]::WriteAllText((Join-Path $here 'client.json'), (@{ python = "$python".Trim() } | ConvertTo-Json))

$use = 'PresentationCore', 'PresentationFramework', 'WindowsBase', 'UIAutomationTypes' | ForEach-Object { "/reference:$net\WPF\$_.dll" }
$use += 'System.Xaml', 'System.Drawing', 'System.Windows.Forms', 'System.Web.Extensions', 'System.Core' | ForEach-Object { "/reference:$net\$_.dll" }
& "$net\csc.exe" /nologo /target:winexe /platform:x64 /optimize+ /warn:4 /codepage:65001 "/out:$out\Second brain.exe" "/win32icon:$out\icon.ico" "/win32manifest:$here\app\app.manifest" `
    "/resource:$here\app\Panel.xaml,Panel.xaml" "/resource:$out\icon.png,icon.png" $use "$here\app\Panel.cs"
if ($LASTEXITCODE) { throw 'The panel could not be built' }
$exe = Join-Path $here 'Second brain.exe'
if (Test-Path $exe) { $null = (Start-Process $exe '--quit' -PassThru).WaitForExit(5000); Start-Sleep 1 }      # Windows does not replace a program that runs
Move-Item "$out\Second brain.exe" $exe -Force
"Built: $exe"
