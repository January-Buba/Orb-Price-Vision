$ErrorActionPreference="Stop"
Set-Location (Split-Path $PSScriptRoot)
New-Item -ItemType Directory -Force build/release/native | Out-Null
if (Test-Path build/cargo/bin/rustc.exe) {
    $env:RUSTUP_HOME=Join-Path $PWD 'build/rustup'
    $env:CARGO_HOME=Join-Path $PWD 'build/cargo'
    $rustc="./build/cargo/bin/rustc.exe"
} else { $rustc="rustc" }
& $rustc --edition=2021 --crate-type cdylib -C opt-level=3 -C panic=abort -C strip=symbols native/scan.rs -o build/orb_scan.dll
if ($LASTEXITCODE) {throw "Rust"}
Copy-Item build/orb_scan.dll build/release/native/orb_scan.dll -Force
