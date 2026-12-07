# Build from any working directory. The shell opens core/duckypad_core.exe
# inside its installed resources and communicates with it over stdio.
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $frozen = 'app/src-tauri/target/frozen'
    uv run --locked pyinstaller src/duckypad_core.py --onedir --collect-all certifi --noconfirm `
        --distpath "$frozen/dist" --workpath "$frozen/build" --specpath $frozen
    if ($LASTEXITCODE -ne 0) { throw 'Could not freeze the Python core' }
    Set-Location $PSScriptRoot
    pnpm tauri build --ci --config src-tauri/windows-test.conf.json
    if ($LASTEXITCODE -ne 0) { throw 'Could not build the Windows installer' }
} finally {
    Pop-Location
}
