$root=(Resolve-Path "$PSScriptRoot/..").Path
foreach ($relative in "build",".pytest_cache","src/__pycache__","src/tests/__pycache__") {
    $path=Join-Path $root $relative
    if (Test-Path -LiteralPath $path) {
        $item=Get-Item -LiteralPath $path -Force
        if (!$item.FullName.StartsWith($root+"\") -or $item.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint)) {throw "Unsafe path"}
        Remove-Item -LiteralPath $item.FullName -Recurse -Force
    }
}
