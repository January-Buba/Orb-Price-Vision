$ErrorActionPreference="Stop"
$python=".venv\Scripts\python.exe"
& ./scripts/native.ps1
. ./scripts/desktop.ps1
& $python scripts/notices.py
if ($LASTEXITCODE) {throw "Notices"}
& $python -m PyInstaller @loader --noconfirm --onefile --windowed --name OrbPriceVision --specpath build --distpath dist/Portable --workpath build/work --icon ../assets/vision.ico --add-data "../assets:assets" --add-data "../build/desktop-target/release/orb-desktop.exe:." --add-data "../build/release/native/orb_scan.dll:native" --add-data "../NOTICES.txt:." --hidden-import winrt.windows.foundation --hidden-import winrt.windows.foundation.collections --exclude-module pytest --exclude-module pytesseract --exclude-module pystray src/main.py
if ($LASTEXITCODE) {throw "PyInstaller"}
Copy-Item LICENSE,LICENSE.ru.md,NOTICES.txt,README.md dist/Portable/
Compress-Archive -Path dist/Portable/* -DestinationPath dist/OrbPriceVision-Portable-win-x64.zip -Force

