$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Write-Step($text) { Write-Host "==> $text" -ForegroundColor Cyan }
function Stop-Start($text) { Write-Host "Error: $text" -ForegroundColor Red; exit 1 }
function Get-Hash($file) { (Get-FileHash $file -Algorithm SHA256).Hash }

if (-not (Get-Command pnpm -ErrorAction SilentlyContinue)) { Stop-Start "pnpm is missing. Install Node.js, then run: corepack enable" }

$venv = "server\.venv"
$py = "$venv\Scripts\python.exe"
if (Test-Path $py) {
    $ok = & $py -c "import sys; print(sys.version_info >= (3, 11))" 2>$null
    if ($ok -ne "True") { Write-Step "The Python environment is broken or too old, rebuilding it"; Remove-Item $venv -Recurse -Force }
}
if (-not (Test-Path $py)) {
    $base = if (Get-Command py -ErrorAction SilentlyContinue) { @("py", "-3.11") } elseif (Get-Command python -ErrorAction SilentlyContinue) { @("python") } else { Stop-Start "Python 3.11 is missing" }
    Write-Step "Creating the Python environment in $venv"
    & $base[0] $base[1..9] -m venv $venv
    if ($LASTEXITCODE) { Stop-Start "could not create the Python environment" }
}

$stamp = "$venv\.requirements"
$want = Get-Hash server\requirements.txt
if (-not (Test-Path $stamp) -or (Get-Content $stamp) -ne $want) {
    Write-Step "Installing the server requirements"
    & $py -m pip install --disable-pip-version-check -q -r server\requirements.txt
    if ($LASTEXITCODE) { Stop-Start "pip install failed" }
    Set-Content $stamp $want
}

$stamp = "web\node_modules\.lock"
$want = Get-Hash web\pnpm-lock.yaml
if (-not (Test-Path $stamp) -or (Get-Content $stamp) -ne $want) {
    Write-Step "Installing the web dependencies"
    pnpm --dir web install --frozen-lockfile
    if ($LASTEXITCODE) { Stop-Start "pnpm install failed" }
    Set-Content $stamp $want
}

Write-Step "Starting the web app (live reload) and the server. Ctrl+C stops both."
Write-Host "    Hub:    http://localhost:5173/"
Write-Host "    Editor: http://localhost:5173/edit.html"
$web = Start-Process pnpm.cmd -ArgumentList "--dir", "web", "dev" -NoNewWindow -PassThru
try {
    Push-Location server
    & "..\$py" -m dashhub
} finally {
    Pop-Location
    taskkill /PID $web.Id /T /F 2>&1 | Out-Null
}
