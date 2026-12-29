# Build beside an older, running Portable without replacing it.
$ErrorActionPreference="Stop"
Set-Location (Split-Path $PSScriptRoot)
$version = ((Get-Content installer/Vision.iss | Select-String '^AppVersion=(\d+\.\d+\.\d+)$').Matches.Groups[1].Value)
if (!$version) {throw "Missing AppVersion"}
$dest="dist/v$version"
$python=".venv/Scripts/python.exe"
New-Item -ItemType Directory -Force "$dest/Portable","$dest/Installer" | Out-Null
& ./scripts/native.ps1
. ./scripts/desktop.ps1
$previous=$env:ORB_PRICE_VISION_HOME
try {
    $env:ORB_PRICE_VISION_HOME=Join-Path $PWD ("build/test-"+[guid]::NewGuid())
    & $python -m pytest -q src/tests --tb=short
    if ($LASTEXITCODE) {throw "Tests"}
} finally { $env:ORB_PRICE_VISION_HOME=$previous }
& $python scripts/notices.py
if ($LASTEXITCODE) {throw "Notices"}
& $python -m PyInstaller @loader --noconfirm --onefile --windowed --name OrbPriceVision --specpath build --distpath "$dest/Portable" --workpath build/work --icon ../assets/vision.ico --add-data "../assets:assets" --add-data "../build/desktop-target/release/orb-desktop.exe:." --add-data "../build/release/native/orb_scan.dll:native" --add-data "../NOTICES.txt:." --hidden-import winrt.windows.foundation --hidden-import winrt.windows.foundation.collections --exclude-module pytest --exclude-module pytesseract --exclude-module pystray src/main.py
if ($LASTEXITCODE) {throw "PyInstaller"}
Copy-Item LICENSE,LICENSE.ru.md,NOTICES.txt,README.md "$dest/Portable/"
Compress-Archive -Path "$dest/Portable/*" -DestinationPath "$dest/OrbPriceVision-Portable-win-x64.zip" -Force
& ./scripts/smoke.ps1 -Executable "$dest/Portable/OrbPriceVision.exe"
(Get-Content installer/Vision.iss -Raw).Replace('..\dist\',"..\dist\v$version\") | Set-Content build/Vision-versioned.iss -Encoding utf8BOM
& ./build/inno/tools/ISCC.exe /Q build/Vision-versioned.iss
if ($LASTEXITCODE) {throw "ISCC"}
# Separate cleaner matches only the files shipped in this Portable build.
$manifest=@{}
foreach ($name in "OrbPriceVision.exe","LICENSE","LICENSE.ru.md","NOTICES.txt","README.md") {
    $manifest[$name]=(Get-FileHash -LiteralPath "$dest/Portable/$name").Hash.ToLowerInvariant()
}
$manifest | ConvertTo-Json | Set-Content build/portable-files.json -Encoding UTF8
& $python -m PyInstaller --noconfirm --onefile --windowed --name OrbPriceVision-Remove --specpath build --distpath "$dest" --workpath build/work --icon ../assets/vision.ico --add-data "../build/portable-files.json:." src/remove_orb.py
if ($LASTEXITCODE) {throw "Removal EXE build failed"}
$test=Start-Process -FilePath "$dest/OrbPriceVision-Remove.exe" -ArgumentList "--self-test" -WindowStyle Hidden -PassThru
if (!$test.WaitForExit(60000) -or $test.ExitCode -ne 0) {throw "Removal verification failed"}
& $python scripts/source.py $dest
if ($LASTEXITCODE) {throw "Source"}
Get-FileHash "$dest/*.zip","$dest/OrbPriceVision-Remove.exe","$dest/Installer/*.exe","$dest/Portable/*.exe" | ForEach-Object {"$($_.Hash)  $(Split-Path $_.Path -Leaf)"} | Set-Content "$dest/SHA256SUMS.txt" -Encoding ASCII
