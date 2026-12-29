# Installs DashHub for this Windows account from the installer built in this repository,
# and carries over the development configuration (data/) if the app has none yet.
# Run it in a normal Windows session (right click, Run with PowerShell), not from a Microsoft Store
# app: Windows redirects AppData there and the install would be invisible everywhere else.

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$setup = Get-ChildItem (Join-Path $repo "apps\desktop\src-tauri\target\release\bundle\nsis") -Filter "DashHub_*_x64-setup.exe" |
    Sort-Object LastWriteTime | Select-Object -Last 1
if (-not $setup) { throw "Installer not found. Build the app first (see docs\development\building-desktop.md)." }
$data = Join-Path $env:APPDATA "com.dashhub.desktop"
$dev = Join-Path $repo "data"

Write-Host "1. Stopping the old launch from the repository"
if (Get-ScheduledTask -TaskName "DashHub" -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName "DashHub"
    Disable-ScheduledTask -TaskName "DashHub" | Out-Null
}
Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
    Where-Object { $_.CommandLine -match "-m dashhub" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

Write-Host "2. Settings"
if (Test-Path (Join-Path $data "settings.json")) {
    Write-Host "   The app already has its settings, they are kept as they are."
} elseif (Test-Path (Join-Path $dev "settings.json")) {
    New-Item -ItemType Directory -Force $data | Out-Null
    Copy-Item (Join-Path $dev "settings.json"), (Join-Path $dev "deck.json") $data -ErrorAction SilentlyContinue
    foreach ($folder in "plugins", "icons") {
        if (Test-Path (Join-Path $dev $folder)) { Copy-Item (Join-Path $dev $folder) $data -Recurse -Force }
    }
    Write-Host "   Copying $dev"
} else {
    Write-Host "   No settings to carry over: the setup assistant will open on first launch."
}

Write-Host "3. Installing $($setup.Name)"
# Close a running copy first: the installer can't replace its files while it runs.
Get-Process -Name "dashhub", "dashhub-server" -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 1
Start-Process $setup.FullName -ArgumentList "/S" -Wait

Write-Host "4. Waiting for the installer to finish"
# The installer returns while its copy of the old uninstaller still removes and replaces files.
# Starting DashHub before that locks dashhub.exe, and the install ends up without its server folder.
$server = Join-Path $env:LOCALAPPDATA "DashHub\server\dashhub-server.exe"
$bundled = Join-Path $repo "apps\desktop\src-tauri\resources\server\dashhub-server.exe"
$built = if (Test-Path $bundled) { (Get-Item $bundled).LastWriteTime } else { $null }
foreach ($wait in 1..90) {
    $running = Get-Process | Where-Object { $_.ProcessName -match "^(Un_?A|Au_)$" -or $_.ProcessName -eq $setup.BaseName }
    $placed = (Test-Path $server) -and (-not $built -or [math]::Abs(((Get-Item $server).LastWriteTime - $built).TotalSeconds) -lt 2)
    if (-not $running -and $placed) { break }
    Start-Sleep -Seconds 2
}
if (-not (Test-Path $server)) { throw "The installer did not finish: $server is missing. Run this script again." }

Write-Host "5. Starting"
$exe = Join-Path $env:LOCALAPPDATA "DashHub\dashhub.exe"
foreach ($try in 1..3) {
    if (-not (Get-Process -Name "dashhub" -ErrorAction SilentlyContinue)) { Start-Process $exe }
    Start-Sleep -Seconds 5
}
if (Get-Process -Name "dashhub" -ErrorAction SilentlyContinue) {
    Write-Host "DashHub is installed and running. It will also start when you sign in."
} else {
    Write-Host "DashHub is installed but did not start. Start it from the Start menu."
}
Start-Sleep -Seconds 4
