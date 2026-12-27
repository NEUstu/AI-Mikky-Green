param([switch]$RebuildIcon)
$ErrorActionPreference = 'Stop'
$output = Join-Path $PSScriptRoot 'AI Mikky Green.exe'
$icon = Join-Path $PSScriptRoot 'app.ico'
$source = Join-Path $PSScriptRoot 'Launcher.cs'

# An original, hand-drawn blossom. Each shell size has its own PNG entry.
function New-BloomIcon([string]$Destination) {
    Add-Type -AssemblyName System.Drawing
    $brushes = foreach ($hex in '#464127','#697637','#F9F4D9','#F29272','#FBD18E') {
        [Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml($hex))
    }
    $sizes = @(16,20,24,32,40,48,64,96,128,256)
    $entries = [Collections.Generic.List[byte[]]]::new()
    try {
        foreach ($n in $sizes) {
            $image = [Drawing.Bitmap]::new($n,$n,[Drawing.Imaging.PixelFormat]::Format32bppArgb)
            $g = [Drawing.Graphics]::FromImage($image)
            $png = [IO.MemoryStream]::new()
            try {
                $g.SmoothingMode = [Drawing.Drawing2D.SmoothingMode]::AntiAlias
                $g.ScaleTransform(($n/256.0),($n/256.0))
                $g.FillEllipse($brushes[0], 2,2,252,252)
                $g.FillEllipse($brushes[1], 9,9,238,238)
                $g.TranslateTransform(128,128)
                for ($petal = 0; $petal -lt 8; $petal++) {
                    $g.FillEllipse($brushes[2], -25,-99,50,91)
                    $g.RotateTransform(45)
                }
                $g.FillEllipse($brushes[3], -38,-38,76,76)
                $g.FillEllipse($brushes[4], -25,-25,50,50)
                $g.FillEllipse($brushes[2], -15,-15,14,14)
                $image.Save($png,[Drawing.Imaging.ImageFormat]::Png)
                $entries.Add($png.ToArray())
            } finally {
                $png.Dispose()
                $g.Dispose()
                $image.Dispose()
            }
        }
    } finally {
        foreach ($brush in $brushes) { $brush.Dispose() }
    }
    $writer = [IO.BinaryWriter]::new([IO.File]::Create($Destination))
    try {
        $writer.Write([uint16]0)
        $writer.Write([uint16]1)
        $writer.Write([uint16]$sizes.Count)
        $offset = 6 + 16 * $sizes.Count
        for ($i = 0; $i -lt $sizes.Count; $i++) {
            $writer.Write([byte]($sizes[$i] % 256))
            $writer.Write([byte]($sizes[$i] % 256))
            $writer.Write([uint16]0)
            $writer.Write([uint16]1)
            $writer.Write([uint16]32)
            $writer.Write([int]$entries[$i].Length)
            $writer.Write([int]$offset)
            $offset += $entries[$i].Length
        }
        foreach ($bytes in $entries) { $writer.Write([byte[]]$bytes) }
    } finally {
        $writer.Dispose()
    }
}

$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $csc)) {
    $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
}
if (-not (Test-Path -LiteralPath $csc)) { throw 'Missing .NET Framework C# compiler.' }
if ($RebuildIcon -or -not (Test-Path -LiteralPath $icon)) { New-BloomIcon $icon }
& $csc /nologo /codepage:65001 /target:winexe /platform:anycpu /optimize+ /reference:System.Windows.Forms.dll "/win32icon:$icon" "/out:$output" $source
if ($LASTEXITCODE -ne 0) { throw "Launcher compilation failed ($LASTEXITCODE)." }
& $csc /nologo /codepage:65001 /target:exe /platform:x64 /optimize+ /reference:System.Drawing.dll /reference:System.Web.Extensions.dll "/out:$PSScriptRoot\Stage.exe" "$PSScriptRoot\Stage.cs"
if ($LASTEXITCODE -ne 0) { throw "Renderer compilation failed ($LASTEXITCODE)." }
Write-Output $output
