param([switch]$SkipInstall,[switch]$SkipSetup)
$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force build,dist/Portable,dist/Installer | Out-Null
if (!(Test-Path .venv/Scripts/python.exe)) {
    if (Get-Command py -ErrorAction SilentlyContinue) {py -3.15 -m venv .venv}
    else {python -m venv .venv}
    if ($LASTEXITCODE) {throw "Python 3.15 x64 required"}
}
$python=".venv/Scripts/python.exe"
if (!$SkipInstall) {
    & $python -m pip install --only-binary=:all: -r requirements.txt
    if ($LASTEXITCODE) {throw "Requirements"}
}
& ./scripts/native.ps1
$old=$env:ORB_PRICE_VISION_HOME
try {
    $env:ORB_PRICE_VISION_HOME=Join-Path $PWD ("build/test-"+[guid]::NewGuid())
    & $python -m pytest -q src/tests --tb=short
    if ($LASTEXITCODE) {throw "Tests"}
} finally {
    $env:ORB_PRICE_VISION_HOME=$old
}
& ./scripts/portable.ps1
& ./scripts/smoke.ps1
if (!$SkipSetup) {& ./scripts/installer.ps1}
& $python scripts/source.py
if ($LASTEXITCODE) {throw "Source"}
Get-FileHash dist/*.zip,dist/Installer/*.exe,dist/Portable/*.exe | ForEach-Object {"$($_.Hash)  $(Split-Path $_.Path -Leaf)"} | Set-Content dist/SHA256SUMS.txt -Encoding ASCII
