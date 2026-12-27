# Build beside an older, running Portable without replacing it.
$ErrorActionPreference="Stop"
Set-Location (Split-Path $PSScriptRoot)
$version = ((Get-Content installer/Vision.iss | Select-String '^AppVersion=(\d+\.\d+\.\d+)$').Matches.Groups[1].Value)
if (!$version) {throw "Missing AppVersion"}
$dest="dist/v$version"
$python=".venv/Scripts/python.exe"
New-Item -ItemType Directory -Force "$dest/Portable","$dest/Installer" | Out-Null
& ./scripts/native.ps1
$previous=$env:EXALT_VISION_HOME
try {
    $env:EXALT_VISION_HOME=Join-Path $PWD ("build/test-"+[guid]::NewGuid())
    & $python -m pytest -q src/tests --tb=short
    if ($LASTEXITCODE) {throw "Tests"}
} finally { $env:EXALT_VISION_HOME=$previous }
& $python scripts/notices.py
if ($LASTEXITCODE) {throw "Notices"}
& $python -m PyInstaller --noconfirm --collect-all py_mini_racer --onefile --windowed --name OrbPriceVision --specpath build --distpath "$dest/Portable" --workpath build/work --icon ../assets/vision.ico --add-data "../assets:assets" --add-data "../build/release/native/orb_scan.dll:native" --add-data "../NOTICES.txt:." --hidden-import winrt.windows.foundation --hidden-import winrt.windows.foundation.collections --exclude-module pytest --exclude-module pytesseract --exclude-module pystray src/main.py
if ($LASTEXITCODE) {throw "PyInstaller"}
Copy-Item LICENSE,LICENSE.ru.md,NOTICES.txt,README.md "$dest/Portable/"
Compress-Archive -Path "$dest/Portable/*" -DestinationPath "$dest/OrbPriceVision-Portable-win-x64.zip" -Force
& ./scripts/smoke.ps1 -Executable "$dest/Portable/OrbPriceVision.exe"
(Get-Content installer/Vision.iss -Raw).Replace('..\dist\',"..\dist\v$version\") | Set-Content build/Vision-versioned.iss -Encoding utf8BOM
& ./build/inno/tools/ISCC.exe /Q build/Vision-versioned.iss
if ($LASTEXITCODE) {throw "ISCC"}
& $python scripts/source.py $dest
if ($LASTEXITCODE) {throw "Source"}
Get-FileHash "$dest/*.zip","$dest/Installer/*.exe","$dest/Portable/*.exe" | ForEach-Object {"$($_.Hash)  $(Split-Path $_.Path -Leaf)"} | Set-Content "$dest/SHA256SUMS.txt" -Encoding ASCII
