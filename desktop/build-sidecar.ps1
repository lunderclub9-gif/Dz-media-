$ErrorActionPreference = "Stop"

$DesktopRoot = $PSScriptRoot
$ServiceRoot = Join-Path $DesktopRoot "..\services\news-radar"
$BinaryDir = Join-Path $DesktopRoot "src-tauri\binaries"
$TargetTriple = "x86_64-pc-windows-msvc"
$OutputName = "dz-news-radar-server"

Push-Location $ServiceRoot
try {
    uv sync --extra dev
    $PyInstallerArgs = @(
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name", $OutputName,
        "--paths", "src",
        "--add-data", "src/dz_news_radar/static;dz_news_radar/static",
        "--add-data", "src/dz_news_radar/public;dz_news_radar/public",
        "--collect-all", "uvicorn",
        "--collect-all", "fastapi",
        "--collect-all", "starlette",
        "--collect-all", "feedparser",
        "--collect-all", "httpx",
        "--collect-all", "pydantic",
        "--collect-all", "pydantic_core",
        "--collect-all", "dotenv",
        "--hidden-import", "uvicorn.logging",
        "--hidden-import", "uvicorn.loops.auto",
        "--hidden-import", "uvicorn.protocols.http.auto",
        "--hidden-import", "uvicorn.lifespan.on",
        "src/dz_news_radar/server.py"
    )
    uv run pyinstaller @PyInstallerArgs

    New-Item -ItemType Directory -Force -Path $BinaryDir | Out-Null
    $Sidecar = Join-Path $BinaryDir "$OutputName-$TargetTriple.exe"
    Copy-Item (Join-Path "dist" "$OutputName.exe") $Sidecar -Force
    Write-Host "Built sidecar: $Sidecar"
}
finally {
    Pop-Location
}
