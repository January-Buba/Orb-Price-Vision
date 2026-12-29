$ErrorActionPreference="Stop"
Set-Location (Split-Path $PSScriptRoot)
$dest="dist/v2.9.0-preview"
$python=".venv/Scripts/python.exe"
New-Item -ItemType Directory -Force "$dest/Portable"|Out-Null
& ./scripts/native.ps1
. ./scripts/desktop.ps1
& $python scripts/notices.py
if ($LASTEXITCODE) {throw "Notices"}
& $python -m PyInstaller @loader --noconfirm --onefile --windowed --name OrbPriceVision --specpath build --distpath "$dest/Portable" --workpath build/work --icon ../assets/vision.ico --add-data "../assets:assets" --add-data "../build/desktop-target/release/orb-desktop.exe:." --add-data "../build/release/native/orb_scan.dll:native" --add-data "../NOTICES.txt:." --hidden-import winrt.windows.foundation --hidden-import winrt.windows.foundation.collections --exclude-module pytest --exclude-module pytesseract --exclude-module pystray src/main.py
if ($LASTEXITCODE) {throw "PyInstaller"}
Copy-Item LICENSE,LICENSE.ru.md,NOTICES.txt,desktop/ui/*-LICENSE.txt,desktop/PREVIEW.md "$dest/Portable/"
& ./scripts/smoke.ps1 -Executable "$dest/Portable/OrbPriceVision.exe"
Compress-Archive -Path "$dest/Portable/*" -DestinationPath "$dest/OrbPriceVision-2.9.0-preview.zip" -Force
