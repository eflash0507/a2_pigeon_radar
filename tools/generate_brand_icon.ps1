#requires -Version 5.1
<#
.SYNOPSIS
Build the Windows ICO from the unchanged, checked-in branding PNG.
.DESCRIPTION
Windows-only development tool; no production dependency or network access.
Nine fixed sizes are resampled with System.Drawing, retaining the source
colours and alpha. Each ICO entry is a 32-bit RGBA PNG (Windows Vista+).
The 256 px entry is a small upscale when the source is the 250 px user logo.
The same input and Windows/System.Drawing implementation produce identical
bytes; compression bytes are not promised across different implementations.
#>
[CmdletBinding()]
param(
    [string]$SourcePath,
    [string]$OutputPath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path $PSScriptRoot -Parent
if ([string]::IsNullOrWhiteSpace($SourcePath)) {
    $SourcePath = Join-Path $projectRoot 'assets/branding/logo.png'
}
if ([string]::IsNullOrWhiteSpace($OutputPath)) {
    $OutputPath = Join-Path $projectRoot 'windows/runner/resources/app_icon.ico'
}

$sourceFile = Get-Item -LiteralPath $SourcePath
if ($sourceFile.PSIsContainer -or $sourceFile.Length -lt 33 -or $sourceFile.Length -gt 16MB) {
    throw 'The source must be a PNG file between 33 bytes and 16 MiB.'
}
$sourceFullPath = $sourceFile.FullName
$outputFullPath = [System.IO.Path]::GetFullPath($OutputPath)
if ([string]::Equals($sourceFullPath, $outputFullPath, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'The ICO output must not overwrite the source PNG.'
}
if ([System.IO.Path]::GetExtension($outputFullPath) -ine '.ico') {
    throw 'The output file must have the .ico extension.'
}

$sourceBytes = [System.IO.File]::ReadAllBytes($sourceFullPath)
$signature = [byte[]](137, 80, 78, 71, 13, 10, 26, 10)
for ($index = 0; $index -lt $signature.Length; $index++) {
    if ($sourceBytes[$index] -ne $signature[$index]) {
        throw 'The source does not have a PNG signature.'
    }
}
if ([System.Text.Encoding]::ASCII.GetString($sourceBytes, 12, 4) -ne 'IHDR') {
    throw 'The PNG must begin with an IHDR chunk.'
}
$width = [BitConverter]::ToUInt32([byte[]]@($sourceBytes[19], $sourceBytes[18], $sourceBytes[17], $sourceBytes[16]), 0)
$height = [BitConverter]::ToUInt32([byte[]]@($sourceBytes[23], $sourceBytes[22], $sourceBytes[21], $sourceBytes[20]), 0)
if ($width -lt 1 -or $height -lt 1 -or $width -gt 4096 -or $height -gt 4096) {
    throw 'PNG dimensions must be between 1 and 4096 pixels per side.'
}

Add-Type -AssemblyName System.Drawing
$sizes = [int[]](16, 20, 24, 32, 40, 48, 64, 128, 256)
$frames = [System.Collections.Generic.List[object]]::new()
$inputStream = [System.IO.MemoryStream]::new($sourceBytes, $false)
$sourceImage = $null
try {
    # Do not apply an embedded colour profile or draw an opaque background.
    $sourceImage = [System.Drawing.Image]::FromStream($inputStream, $false, $true)
    if ($sourceImage.Width -ne $width -or $sourceImage.Height -ne $height) {
        throw 'Decoded image dimensions differ from the PNG header.'
    }
    foreach ($size in $sizes) {
        $bitmap = [System.Drawing.Bitmap]::new($size, $size, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
        $graphics = $null
        $attributes = $null
        $pngStream = [System.IO.MemoryStream]::new()
        try {
            $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
            $graphics.Clear([System.Drawing.Color]::Transparent)
            $graphics.CompositingMode = [System.Drawing.Drawing2D.CompositingMode]::SourceCopy
            $graphics.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
            $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $graphics.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
            $attributes = [System.Drawing.Imaging.ImageAttributes]::new()
            $attributes.SetWrapMode([System.Drawing.Drawing2D.WrapMode]::TileFlipXY)

            $scale = [Math]::Min($size / [double]$width, $size / [double]$height)
            $drawWidth = [Math]::Max(1, [int][Math]::Round($width * $scale, [MidpointRounding]::AwayFromZero))
            $drawHeight = [Math]::Max(1, [int][Math]::Round($height * $scale, [MidpointRounding]::AwayFromZero))
            $left = [int][Math]::Floor(($size - $drawWidth) / 2.0)
            $top = [int][Math]::Floor(($size - $drawHeight) / 2.0)
            $destination = [System.Drawing.Rectangle]::new($left, $top, $drawWidth, $drawHeight)
            $graphics.DrawImage($sourceImage, $destination, 0, 0, $width, $height, [System.Drawing.GraphicsUnit]::Pixel, $attributes)
            $bitmap.Save($pngStream, [System.Drawing.Imaging.ImageFormat]::Png)
            $frames.Add([pscustomobject]@{ Size = $size; Bytes = $pngStream.ToArray() })
        }
        finally {
            if ($null -ne $attributes) { $attributes.Dispose() }
            if ($null -ne $graphics) { $graphics.Dispose() }
            $bitmap.Dispose()
            $pngStream.Dispose()
        }
    }
}
finally {
    if ($null -ne $sourceImage) { $sourceImage.Dispose() }
    $inputStream.Dispose()
}

$icoStream = [System.IO.MemoryStream]::new()
$writer = [System.IO.BinaryWriter]::new($icoStream)
try {
    $writer.Write([uint16]0) # Reserved.
    $writer.Write([uint16]1) # Icon, not cursor.
    $writer.Write([uint16]$frames.Count)
    $offset = [uint32](6 + 16 * $frames.Count)
    foreach ($frame in $frames) {
        $dimensionByte = [byte]0 # Zero represents 256 in an ICO directory.
        if ($frame.Size -lt 256) { $dimensionByte = [byte]$frame.Size }
        $writer.Write($dimensionByte)
        $writer.Write($dimensionByte)
        $writer.Write([byte]0) # No palette.
        $writer.Write([byte]0) # Reserved.
        $writer.Write([uint16]1) # Colour planes.
        $writer.Write([uint16]32) # Bits per pixel.
        $writer.Write([uint32]$frame.Bytes.Length)
        $writer.Write($offset)
        $offset += [uint32]$frame.Bytes.Length
    }
    foreach ($frame in $frames) {
        $writer.Write([byte[]]$frame.Bytes)
    }
    $writer.Flush()
    $outputDirectory = [System.IO.Path]::GetDirectoryName($outputFullPath)
    [void][System.IO.Directory]::CreateDirectory($outputDirectory)
    [System.IO.File]::WriteAllBytes($outputFullPath, $icoStream.ToArray())
}
finally {
    $writer.Dispose()
    $icoStream.Dispose()
}

[pscustomobject]@{
    Source = $sourceFullPath
    SourceSha256 = (Get-FileHash -LiteralPath $sourceFullPath -Algorithm SHA256).Hash.ToLowerInvariant()
    SourceWidth = $width
    SourceHeight = $height
    Output = $outputFullPath
    OutputSha256 = (Get-FileHash -LiteralPath $outputFullPath -Algorithm SHA256).Hash.ToLowerInvariant()
    OutputBytes = (Get-Item -LiteralPath $outputFullPath).Length
    Sizes = $sizes
    FrameFormat = 'PNG, RGBA 32-bit, aspect-preserving high-quality bicubic'
} | ConvertTo-Json -Depth 3
