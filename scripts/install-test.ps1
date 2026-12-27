param([string]$Distribution="dist")
$ErrorActionPreference="Stop"
$target=Join-Path $PWD ("build/Установка тест "+[guid]::NewGuid())
if ((Test-Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\OrbPriceVision_is1") -or (Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Orb Price Vision.lnk")) {throw "Existing installation detected"}
function Invoke-VisionInstaller([string]$Path,[string]$Options) {
    $job=Start-Process -FilePath $Path -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART $Options" -WindowStyle Hidden -Wait -PassThru
    if ($job.ExitCode) {throw "Installer result $($job.ExitCode)"}
}
Invoke-VisionInstaller "$Distribution/Installer/OrbPriceVision-Setup-win-x64.exe" ('/DIR="'+$target+'" /LANG=ru')
try {
    if ((Get-FileHash "$target/OrbPriceVision.exe").Hash -ne (Get-FileHash "$Distribution/Portable/OrbPriceVision.exe").Hash) {throw "Hash mismatch"}
    & ./scripts/smoke.ps1 "$target/OrbPriceVision.exe"
} finally {
    Invoke-VisionInstaller "$target/unins000.exe" ""
}
if (Test-Path "$target/OrbPriceVision.exe") {throw "Uninstall failed"}
Write-Host "Install, launch and uninstall passed."
