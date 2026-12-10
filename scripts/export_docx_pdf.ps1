param(
    [Parameter(Mandatory=$true)][string]$Docx,
    [Parameter(Mandatory=$true)][string]$Pdf
)
$ErrorActionPreference = 'Stop'
$inputPath = [IO.Path]::GetFullPath($Docx)
$outputPath = [IO.Path]::GetFullPath($Pdf)
if (-not (Test-Path -LiteralPath $inputPath -PathType Leaf)) {
    throw "DOCX input is missing: $inputPath"
}
New-Item -ItemType Directory -Path ([IO.Path]::GetDirectoryName($outputPath)) -Force | Out-Null

$app = $null
$doc = $null
$engine = "word"
try {
    try {
        $app = New-Object -ComObject Word.Application
    } catch {
        $engine = "wps"
        $app = New-Object -ComObject KWPS.Application
    }
    $app.Visible = $false
    try { $app.DisplayAlerts = 0 } catch {}
    $doc = $app.Documents.Open($inputPath, $false, $true)
    try { $doc.Repaginate() } catch {}
    $pages = 0
    try { $pages = $doc.ComputeStatistics(2) } catch {}
    $doc.ExportAsFixedFormat($outputPath, 17)
    if (-not (Test-Path -LiteralPath $outputPath -PathType Leaf)) {
        throw "PDF export failed: $outputPath"
    }
    Write-Output ("ENGINE=" + $engine + ";PAGES=" + $pages)
} finally {
    if ($null -ne $doc) {
        try { $doc.Close($false) } catch {}
        [Runtime.InteropServices.Marshal]::FinalReleaseComObject($doc) | Out-Null
    }
    if ($null -ne $app) {
        try { $app.Quit() } catch {}
        [Runtime.InteropServices.Marshal]::FinalReleaseComObject($app) | Out-Null
    }
}
