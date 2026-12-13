# Refresh the web cutout from the same assembly render used in the project README.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$source = Join-Path $PSScriptRoot '..\..\models\renders\assembly.png'
$bitmap = [Drawing.Bitmap]::new((Resolve-Path -LiteralPath $source).Path)
try {
    $bitmap.MakeTransparent($bitmap.GetPixel(0, 0))
    $left = $bitmap.Width; $top = $bitmap.Height; $right = -1; $bottom = -1
    for ($y = 0; $y -lt $bitmap.Height; $y++) {
        for ($x = 0; $x -lt $bitmap.Width; $x++) {
            if ($bitmap.GetPixel($x, $y).A -eq 0) { continue }
            if ($x -lt $left) { $left = $x }
            if ($x -gt $right) { $right = $x }
            if ($y -lt $top) { $top = $y }
            if ($y -gt $bottom) { $bottom = $y }
        }
    }
    if ($right -lt $left) { throw 'The render is empty.' }
    $bounds = [Drawing.Rectangle]::new($left, $top, ($right - $left + 1), ($bottom - $top + 1))
    $cutout = $bitmap.Clone($bounds, [Drawing.Imaging.PixelFormat]::Format32bppArgb)
    try { $cutout.Save((Join-Path $PSScriptRoot 'assembly.png'), [Drawing.Imaging.ImageFormat]::Png) }
    finally { $cutout.Dispose() }
} finally { $bitmap.Dispose() }
