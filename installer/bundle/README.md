# Windows x64 folder distribution

The alternative Linux build produces a portable ZIP and a per-user NSIS installer from the same directory. It does not publish a release or change the Windows PyInstaller/Inno build. The NSIS uninstaller is included in both downloads. It removes the listed paths, including modified program files, and leaves the shared user profile alone. It never recursively deletes the enclosing directory.

## Build

1. Use Rust with the x86_64-pc-windows-gnu target, MinGW-w64 GCC and windres, Python 3.12 with pip, NSIS 3.11 with amd64-unicode support and Wine64 with a display. Use an isolated Wine prefix. Wine runs the local NSIS helper to generate the standalone remover.
2. Fetch the win-64 conda-forge packages listed in runtime.sha256. Verify with `sha256sum -c runtime.sha256`. Extract each package's payload and info/licenses to its own subfolder named after the package, e.g. deps/python, deps/libffi and deps/tk. Include only redistributable runtime files. Microsoft UCRT is provided by Windows 10/11.
3. From the repository root run `bash installer/bundle/build.sh /path/to/deps /path/to/new-build`. Use a new build path with an existing parent directory. Outputs appear under new-build/dist.
4. In a clean Windows account extract the ZIP, install the EXE into a fresh directory, compare the relative paths and SHA-256 digests, and run scripts/smoke.ps1 for each OrbPriceVision.exe. Verify WebView2, OCR, and the in-game overlay on Windows.
5. Put a separate sample file in each app directory. Run Remove-OrbPriceVision.exe from the portable folder first and verify the installed copy is still registered. Remove the installed copy and check that its menu shortcut and registration disappear. Both sample files and the profile should remain.
