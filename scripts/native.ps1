$ErrorActionPreference="Stop"
Set-Location (Split-Path $PSScriptRoot)
New-Item -ItemType Directory -Force build/release/native | Out-Null
if (Test-Path build/cargo/bin/rustc.exe) {
    $env:RUSTUP_HOME=Join-Path $PWD 'build/rustup'
    $env:CARGO_HOME=Join-Path $PWD 'build/cargo'
    $cargo="./build/cargo/bin/cargo.exe"
} else { $cargo="cargo" }
$env:CARGO_TARGET_DIR=Join-Path $PWD 'build/target'
& $cargo build --manifest-path native/Cargo.toml --release --locked
if ($LASTEXITCODE) {throw "Rust"}
Copy-Item build/target/release/orb_scan.dll build/orb_scan.dll -Force
$target="build/release/native/orb_scan.dll"
if (!(Test-Path -LiteralPath $target) -or (Get-FileHash $target).Hash -ne (Get-FileHash build/orb_scan.dll).Hash) {
    Copy-Item build/orb_scan.dll $target -Force
}
