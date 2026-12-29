$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Write-Step($text) { Write-Host "==> $text" -ForegroundColor Cyan }
function Stop-Start($text) { Write-Host "Error: $text" -ForegroundColor Red; exit 1 }
function Get-Hash($file) { (Get-FileHash $file -Algorithm SHA256).Hash }

if (-not (Get-Command pnpm -ErrorAction SilentlyContinue)) { Stop-Start "pnpm is missing. Install Node.js, then run: corepack enable" }

$venv = "apps\server\.venv"
$py = "$venv\Scripts\python.exe"
if (Test-Path $py) {
    $ok = & $py -c "import sys; print(sys.version_info >= (3, 11))" 2>$null
    if ($ok -ne "True") { Write-Step "The Python environment is broken or too old, rebuilding it"; Remove-Item $venv -Recurse -Force }
}
if (-not (Test-Path $py)) {
    $base = @(if (Get-Command py -ErrorAction SilentlyContinue) { "py", "-3.11" } elseif (Get-Command python -ErrorAction SilentlyContinue) { "python" } else { Stop-Start "Python 3.11 is missing" })
    if (Test-Path server\.venv) {
        if ([Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
            Write-Step "This checkout comes from DashHub 0.5.6 or older. What moves to the new folders:"
            & $base[0] $base[1..9] tools\migrate.py
            if ($LASTEXITCODE) { Stop-Start "the migration cannot run, nothing was changed" }
            if ((Read-Host "Do it now? [Y/n]") -match "^\s*(y|yes)?\s*$") {
                & $base[0] $base[1..9] tools\migrate.py --apply
                if ($LASTEXITCODE) { Stop-Start "the migration stopped, see above" }
                # not now: the hooks of AI agents run from server\.venv until DashHub starts and updates them
                Write-Host "Once DashHub has started, you can delete the old folders with: $base tools\migrate.py --apply --clean"
                Write-Host "If you use AI agents in WSL, install their hooks again in the editor before that."
            } else {
                Write-Host "Not done. To do it later: $base tools\migrate.py --apply"
            }
        } else {
            Write-Host "This checkout comes from DashHub 0.5.6 or older. To move your files to the new folders: $base tools\migrate.py --apply"
        }
    }
    Write-Step "Creating the Python environment in $venv"
    & $base[0] $base[1..9] -m venv $venv
    if ($LASTEXITCODE) { Stop-Start "could not create the Python environment" }
}

$stamp = "$venv\.requirements"
$want = Get-Hash apps\server\requirements.txt
if (-not (Test-Path $stamp) -or (Get-Content $stamp) -ne $want) {
    Write-Step "Installing the server requirements"
    & $py -m pip install --disable-pip-version-check -q -r apps\server\requirements.txt
    if ($LASTEXITCODE) { Stop-Start "pip install failed" }
    Set-Content $stamp $want
}

$stamp = "apps\ui\node_modules\.lock"
$want = Get-Hash apps\ui\pnpm-lock.yaml
if (-not (Test-Path $stamp) -or (Get-Content $stamp) -ne $want) {
    Write-Step "Installing the web dependencies"
    pnpm --dir apps/ui install --frozen-lockfile
    if ($LASTEXITCODE) { Stop-Start "pnpm install failed" }
    Set-Content $stamp $want
}

Write-Step "Starting the web app (live reload) and the server (restarts when its code changes). Ctrl+C stops both."
Write-Host "    Hub:    http://localhost:5173/"
Write-Host "    Editor: http://localhost:5173/edit.html"
& $py apps\server\dev.py
exit $LASTEXITCODE
