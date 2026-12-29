# Builds DashHub from the current repository (web, bundled server, installer), then installs it
# with install-windows.ps1. To install the last build without rebuilding, run install-windows.ps1 alone.
# Needs Python, Node with pnpm, and Rust (see docs\development\building-desktop.md).

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)

function Invoke-Step($exe, [string[]]$arguments, $where) {
    Write-Host "+ $exe $arguments"
    Push-Location $where
    try {
        & $exe @arguments
        if ($LASTEXITCODE) { throw "$exe failed with code $LASTEXITCODE." }
    } finally { Pop-Location }
}

Write-Host "Preparing the server build environment"
$venv = Join-Path $repo "apps\server\.venv"
$python = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    Invoke-Step "python" @("-m", "venv", $venv) $repo
}
Invoke-Step $python @("-m", "pip", "install", "-r", "apps\server\requirements.txt", "pyinstaller") $repo

Write-Host "Building the web pages and the server"
Invoke-Step $python @("tools\bundle\build.py") $repo

Write-Host "Building the installer"
$tauri = Join-Path $repo "apps\desktop\src-tauri"
cmd /c "cargo tauri --version >nul 2>&1"
if ($LASTEXITCODE -eq 0) {
    Invoke-Step "cargo" @("tauri", "build", "--bundles", "nsis") $tauri
} else {
    # Without the Tauri CLI installed, pnpm fetches it for this run.
    Invoke-Step "pnpm" @("dlx", "@tauri-apps/cli@2", "build", "--bundles", "nsis") $tauri
}

& (Join-Path $PSScriptRoot "install-windows.ps1")
