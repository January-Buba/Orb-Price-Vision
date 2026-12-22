$ErrorActionPreference="Stop"
$archive="build/inno.zip"
if (!(Test-Path $archive)) {
    Invoke-WebRequest "https://www.nuget.org/api/v2/package/Tools.InnoSetup/6.2.2" -OutFile $archive
}
if ((Get-FileHash $archive).Hash -ne "15F31F2524D9B62F7BB228FF60ED1437CDA566CADB7A9EB760E83D4CC24FBC9F") {throw "Unexpected Inno Setup hash"}
Expand-Archive $archive build/inno -Force
& ./build/inno/tools/ISCC.exe /Qp installer/Vision.iss
if ($LASTEXITCODE) {throw "ISCC"}
