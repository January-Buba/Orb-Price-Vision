param([string]$Executable = "dist/Portable/OrbPriceVision.exe")
$ErrorActionPreference="Stop"
$previous=$env:ORB_PRICE_VISION_HOME
try {
    $env:ORB_PRICE_VISION_HOME=Join-Path $PWD ("build/smoke "+[guid]::NewGuid())
    $started=Get-Date
    $path=(Resolve-Path $Executable).Path
    $process=Start-Process -FilePath $Executable -ArgumentList "--smoke" -WindowStyle Hidden -PassThru
    if (!$process.WaitForExit(60000)) {throw "Timeout"}
    if ($process.ExitCode -ne 0) {throw "Process exited with $($process.ExitCode)"}
    Start-Sleep -Milliseconds 1200
    try {
        $crashes=Get-WinEvent -FilterHashtable @{LogName='Application';Id=1000;StartTime=$started} -ErrorAction Stop |
            Where-Object { $_.Properties.Count -gt 10 -and $_.Properties[10].Value -eq $path }
        if ($crashes) {throw "Application crash during smoke: $path"}
    } catch {
        if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') {throw}
    }
    $report=Get-Content (Join-Path $env:ORB_PRICE_VISION_HOME "smoke.json") -Raw | ConvertFrom-Json
    if (!$report.input_stopped -or ($report.hotkeys -ne 15 -or !$report.strategy) -or ($report.views -ne 12) -or ($report.tools -ne 2) -or !$report.appraisal -or !$report.guest_trade -or !$report.rust_header -or !$report.rust_scan -or ($report.labels -ne 2) -or ($report.orb_icons -ne 3) -or !$report.overlay -or $report.restored -ne "normal") {throw "Smoke failed"}
    if ($report.ocr_error) {throw "Windows OCR unavailable $($report.ocr_error)"}
    if (($report.ocr -match "^ru") -and !$report.recognized_ru) {throw "Russian OCR failed"}
    if (($report.ocr -match "^en") -and !$report.recognized_en) {throw "English OCR failed"}
    $report
} finally {
    $env:ORB_PRICE_VISION_HOME=$previous
}


