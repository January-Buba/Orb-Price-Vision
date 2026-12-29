$ErrorActionPreference="Stop"
if (Test-Path build/cargo/bin/cargo.exe) {
    $env:RUSTUP_HOME=Join-Path $PWD 'build/rustup'
    $env:CARGO_HOME=Join-Path $PWD 'build/cargo'
    $env:PATH="$env:CARGO_HOME/bin;$env:PATH"
}
if (Test-Path build/gnu-bin) { $env:PATH="$PWD/build/gnu-bin;$env:PATH" }
$env:CARGO_TARGET_DIR=Join-Path $PWD 'build/desktop-target'
cargo build --manifest-path desktop/Cargo.toml --release --locked -j 4
if ($LASTEXITCODE) {throw "Tauri"}
$loader=@()
if (Test-Path build/desktop-target/release/WebView2Loader.dll) {
    $loader=@("--add-data","../build/desktop-target/release/WebView2Loader.dll:.")
}
