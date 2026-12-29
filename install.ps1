<#
.SYNOPSIS
  DashHub installer for Windows: installs or updates DashHub from its latest GitHub release.

.DESCRIPTION
  Run it from a normal PowerShell window (not "Run as administrator"):

    irm https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.ps1 | iex

  With options:

    & ([scriptblock]::Create((irm https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.ps1))) -Version 0.3.6

  It downloads DashHub_<version>_x64-setup.exe, checks its SHA-256 checksum against the release, closes a running
  DashHub and runs the installer silently. DashHub installs for your account only, in %LOCALAPPDATA%\DashHub.
  Running it again updates DashHub or repairs it. Your settings and pages in %APPDATA%\com.dashhub.desktop are kept.
  From DashHub 0.5.6 or older, it shows what the update will do and asks before doing it.

  Set DASHHUB_REPO=owner/name to install from another repository's releases (a fork).

.PARAMETER Yes
  Answer every question with its default (unattended).
.PARAMETER Version
  Install this release (for example 0.3.6) instead of the latest.
.PARAMETER DryRun
  Download and check everything, show what would happen, change nothing.
.PARAMETER NoStart
  Install only; do not start DashHub.
.PARAMETER Uninstall
  Remove DashHub.
.PARAMETER Purge
  With -Uninstall: also delete your settings and pages, without asking.
.PARAMETER AllowAdministrator
  Run even as administrator: only for PCs where every window runs elevated (UAC turned off) and for CI.
  DASHHUB_ALLOW_ADMINISTRATOR=1 does the same.
#>
param(
    [switch]$Yes,
    [string]$Version,
    [switch]$DryRun,
    [switch]$NoStart,
    [switch]$Uninstall,
    [switch]$Purge,
    [switch]$AllowAdministrator
)

function Invoke-DashHubInstaller {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'   # the progress bar makes downloads in Windows PowerShell 5.1 many times slower
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

    $Repo = if ($env:DASHHUB_REPO) { $env:DASHHUB_REPO } else { 'alexistb2904/DashHub' }
    $AppId = 'com.dashhub.desktop'
    $Agent = 'dashhub-install'
    $LastOldVersion = '0.5.6'   # the source folders moved after it: updating from there shows a preview first
    $DataDir = Join-Path $env:APPDATA $AppId
    $state = @{ WasRunning = $false }

    function Write-Step([string]$Text) { Write-Host ''; Write-Host "==> $Text" -ForegroundColor Cyan }
    function Write-Info([string]$Text) { Write-Host "    $Text" }
    function Write-Ok([string]$Text) { Write-Host "    OK  $Text" -ForegroundColor Green }
    function Write-Caution([string]$Text) { Write-Host "    !   $Text" -ForegroundColor Yellow }

    function Test-Interactive {
        if ($Yes) { return $false }
        try { return [Environment]::UserInteractive -and -not [Console]::IsInputRedirected } catch { return $false }
    }

    function Read-YesNo([string]$Question, [bool]$Default = $true) {
        $hint = if ($Default) { '[Y/n]' } else { '[y/N]' }
        if (-not (Test-Interactive)) {
            Write-Info "$Question $hint -> $(if ($Default) { 'yes' } else { 'no' }) (default)"
            return $Default
        }
        while ($true) {
            $answer = "$(Read-Host "    $Question $hint")".Trim().ToLowerInvariant()
            if ($answer -eq '') { return $Default }
            if ($answer -eq 'y' -or $answer -eq 'yes') { return $true }
            if ($answer -eq 'n' -or $answer -eq 'no') { return $false }
        }
    }

    # Runs a native program without letting Windows PowerShell 5.1 turn its stderr lines into errors.
    function Invoke-Native([string]$File, [string[]]$Arguments) {
        $old = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $output = & $File @Arguments 2>&1 | ForEach-Object { "$_" }
            $code = $LASTEXITCODE
        } finally { $ErrorActionPreference = $old }
        [pscustomobject]@{ Code = $code; Output = @($output) }
    }

    function Get-Download([string]$Url, [string]$Path) {
        for ($attempt = 1; ; $attempt++) {
            try {
                Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $Path -Headers @{ 'User-Agent' = $Agent } -TimeoutSec 600
                return
            } catch {
                $status = $null
                try { $status = [int]$_.Exception.Response.StatusCode } catch { }
                if ($attempt -ge 3 -or $status -eq 404) { throw }
                Start-Sleep -Seconds (2 * $attempt)
            }
        }
    }

    function Get-Text([string]$Url, [string]$Temp) {
        $file = Join-Path $Temp ('text-' + [guid]::NewGuid().ToString('N') + '.txt')
        Get-Download $Url $file
        try { [IO.File]::ReadAllText($file, [Text.Encoding]::UTF8) } finally { Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue }
    }

    function Get-Api([string]$Path) {
        Invoke-RestMethod -UseBasicParsing -Uri "https://api.github.com/repos/$Repo/$Path" -TimeoutSec 30 `
            -Headers @{ 'User-Agent' = $Agent; 'Accept' = 'application/vnd.github+json' }
    }

    function Get-LatestVersion {
        # The site's latest.json is what installed copies read to update themselves, so it names the release they would get.
        # The same file on GitHub would count as a download. The site only knows the official repository.
        if ($Repo -eq 'alexistb2904/DashHub') {
            try {
                $latest = Invoke-RestMethod -UseBasicParsing -Uri 'https://dashhub.alexistb.com/api/v1/latest.json' -TimeoutSec 15 `
                    -Headers @{ 'User-Agent' = $Agent }
                if ($latest.version) { return [string]$latest.version }
            } catch { }
        }
        try {
            $release = Get-Api 'releases/latest'
            if ($release.tag_name) { return [string]$release.tag_name }
        } catch { }
        # The API allows 60 requests an hour per address; the release page redirects to the newest tag as well.
        try {
            $request = [System.Net.HttpWebRequest]::Create("https://github.com/$Repo/releases/latest")
            $request.AllowAutoRedirect = $false
            $request.Method = 'HEAD'
            $request.UserAgent = $Agent
            $response = $request.GetResponse()
            try { $location = [string]$response.Headers['Location'] } finally { $response.Close() }
            if ($location -match '/tag/([^/?#]+)$') { return $Matches[1] }
        } catch { }
        throw 'Could not find the latest release on GitHub. Check the internet connection, or pass -Version (for example -Version 0.3.6).'
    }

    # The release's checksums: SHA256SUMS.txt, or for releases published before it existed, the SHA-256 digests
    # GitHub computes for each uploaded file.
    function Get-ReleaseSums([string]$Base, [string]$Ver, [string]$Temp) {
        $sums = @{}
        try {
            foreach ($line in ((Get-Text "$Base/SHA256SUMS.txt" $Temp) -split "`r?`n")) {
                if ($line -match '^([0-9a-fA-F]{64})\s+\*?(.+?)\s*$') { $sums[$Matches[2]] = $Matches[1].ToLowerInvariant() }
            }
        } catch { }
        if ($sums.Count) { return @{ Sums = $sums; From = 'SHA256SUMS.txt' } }
        try { $release = Get-Api "releases/tags/v$Ver" }
        catch { throw "Release v$Ver was not found in $Repo (or GitHub could not be reached). Check the version and the connection." }
        foreach ($asset in $release.assets) {
            if ("$($asset.digest)" -match '^sha256:([0-9a-f]{64})$') { $sums[[string]$asset.name] = $Matches[1] }
        }
        if (-not $sums.Count) {
            throw "Release v$Ver has no checksums (no SHA256SUMS.txt and no GitHub digests), so its files cannot be verified. Download it from https://github.com/$Repo/releases instead."
        }
        @{ Sums = $sums; From = "GitHub's file digests" }
    }

    function Get-InstallEntry {
        $keys = @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\DashHub') +
            @(Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall' -ErrorAction SilentlyContinue | ForEach-Object { $_.PSPath })
        foreach ($key in $keys) {
            $entry = Get-ItemProperty -LiteralPath $key -ErrorAction SilentlyContinue
            if (-not $entry -or $entry.DisplayName -ne 'DashHub' -or -not $entry.UninstallString) { continue }
            $uninstaller = "$($entry.UninstallString)".Trim().Trim('"')
            return [pscustomobject]@{
                Version = [string]$entry.DisplayVersion
                Uninstaller = $uninstaller
                Folder = Split-Path -Parent $uninstaller
            }
        }
        $null
    }

    function Get-MachineInstall {
        foreach ($root in 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*') {
            $found = Get-ItemProperty $root -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -eq 'DashHub' } | Select-Object -First 1
            if ($found) { return $found }
        }
        $null
    }

    function Test-OldVersion([string]$Text) {
        $number = ($Text -replace '-.*') -as [version]
        $number -and $number -le [version]$LastOldVersion
    }

    function Show-Preview([string]$SetupFile) {
        Write-Info 'Would close DashHub if it is running.'
        Write-Info "Would run $SetupFile /S (installs for this account in $env:LOCALAPPDATA\DashHub; settings stay)."
        if (-not $NoStart) { Write-Info 'Would start DashHub.' }
    }

    function Wait-SetupProcesses([string]$SetupName, [scriptblock]$Done, [int]$Seconds) {
        # The setup returns while its copy of the old uninstaller (Un_A.exe, Au_.exe) still removes and replaces files.
        # Starting DashHub before that locks dashhub.exe, and the install ends up without its server folder.
        $deadline = (Get-Date).AddSeconds($Seconds)
        while ((Get-Date) -lt $deadline) {
            $busy = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match '^(Un_?A|Au_)$' -or ($SetupName -and $_.ProcessName -eq $SetupName) })
            if (-not $busy.Count -and (& $Done)) { return $true }
            Start-Sleep -Seconds 2
        }
        $false
    }

    function Stop-DashHub {
        $app = @(Get-Process -Name 'dashhub' -ErrorAction SilentlyContinue)
        if ($app.Count) {
            $state.WasRunning = $true
            Write-Info 'Closing the running DashHub ...'
            foreach ($process in $app) { try { $process.Kill(); [void]$process.WaitForExit(10000) } catch { } }
        }
        Start-Sleep -Milliseconds 500
        # the server it started, and copies that agent hooks run outside the app
        foreach ($process in @(Get-Process -Name 'dashhub-server' -ErrorAction SilentlyContinue)) {
            try { $process.Kill(); [void]$process.WaitForExit(10000) } catch { }
        }
    }

    function Get-ServerPort {
        try {
            $settings = [IO.File]::ReadAllText((Join-Path $DataDir 'settings.json'), [Text.Encoding]::UTF8) | ConvertFrom-Json
            return [int]$settings.port
        } catch { return 0 }
    }

    function Start-DashHub([string]$Exe) {
        Write-Step 'Starting DashHub'
        $arguments = @()
        if ($state.WasRunning) { $arguments = @('--hidden') }   # it was in the notification area: back there
        for ($try = 1; $try -le 3; $try++) {
            if (-not (Get-Process -Name 'dashhub' -ErrorAction SilentlyContinue)) {
                if ($arguments.Count) { Start-Process -FilePath $Exe -ArgumentList $arguments -WorkingDirectory (Split-Path -Parent $Exe) }
                else { Start-Process -FilePath $Exe -WorkingDirectory (Split-Path -Parent $Exe) }
            }
            Start-Sleep -Seconds 5
        }
        $deadline = (Get-Date).AddSeconds(60)
        while ((Get-Date) -lt $deadline) {
            $port = Get-ServerPort
            if ($port) {
                try {
                    Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$port/api/ping" -TimeoutSec 2 | Out-Null
                    Write-Ok 'DashHub is running. Its window and tray icon are on your desktop.'
                    return
                } catch { }
            }
            Start-Sleep -Seconds 1
        }
        if (Get-Process -Name 'dashhub' -ErrorAction SilentlyContinue) {
            Write-Caution "DashHub was started but its server did not answer yet. Its log: $DataDir\dashhub.log"
        } else {
            Write-Caution 'DashHub did not start. Start it from the Start menu; if Windows blocked it, see Windows Security > App & browser control.'
        }
    }

    function Get-HookFiles {
        $profileDir = $env:USERPROFILE
        $claude = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $profileDir '.claude' }
        $codex = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $profileDir '.codex' }
        $files = @(
            (Join-Path $claude 'settings.json'), (Join-Path $codex 'hooks.json'),
            (Join-Path $profileDir '.copilot\hooks\dashhub.json'), (Join-Path $profileDir '.gemini\settings.json'),
            (Join-Path $profileDir '.cursor\hooks.json'), (Join-Path $profileDir '.config\muse\settings.json'),
            (Join-Path $profileDir '.gemini\config\hooks.json'), (Join-Path $profileDir '.config\opencode\plugins\dashhub.js'),
            (Join-Path $profileDir '.config\amp\plugins\dashhub.ts'), (Join-Path $profileDir '.hermes\plugins\dashhub\__init__.py')
        )
        foreach ($file in $files) {
            if ((Test-Path -LiteralPath $file -PathType Leaf) -and (Select-String -LiteralPath $file -Pattern 'dashhub' -Quiet -ErrorAction SilentlyContinue)) { $file }
        }
    }

    function Show-HooksNote {
        $files = @(Get-HookFiles)
        if (-not $files.Count) { return }
        Write-Caution 'AI agent hooks that DashHub installed are still in:'
        foreach ($file in $files) { Write-Caution "  $file" }
        Write-Caution 'The uninstaller leaves these files alone. To remove the hooks, open DashHub first:'
        Write-Caution "Editor > Extensions > AI agents, then Remove on each agent's card. Without DashHub, those agents"
        Write-Caution 'report a failing hook until the DashHub entries are removed from the files above.'
        Write-Caution 'Deleting your data also deletes the hook scripts these files point to.'
    }

    function Invoke-Uninstall {
        Write-Step 'Uninstalling DashHub'
        $entry = Get-InstallEntry
        $runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
        $runValue = (Get-ItemProperty -LiteralPath $runKey -ErrorAction SilentlyContinue).DashHub
        $task = (Invoke-Native 'schtasks.exe' @('/Query', '/TN', 'DashHub')).Code -eq 0
        $dataFolders = @($DataDir, (Join-Path $env:LOCALAPPDATA $AppId))
        if ($entry) { Write-Info "Installed: DashHub $($entry.Version) in $($entry.Folder)" }
        if (-not $entry -and -not $runValue -and -not $task -and -not $Purge) {
            Write-Ok 'DashHub is not installed for this account. Nothing to do.'
            return
        }
        Show-HooksNote
        if ($DryRun) {
            Write-Info 'Dry run: would close DashHub, run its uninstaller and remove its start-at-sign-in entry.'
            if ($Purge) { foreach ($folder in $dataFolders) { if (Test-Path -LiteralPath $folder) { Write-Info "Would delete $folder" } } }
            else { Write-Info 'Would ask whether to delete your data too.' }
            Write-Info 'Nothing was changed.'
            return
        }
        if (-not (Read-YesNo 'Uninstall DashHub?')) { Write-Info 'Nothing was changed.'; return }
        $deleteData = $Purge -or (Read-YesNo 'Delete your data too (settings, pages, uploads)? This cannot be undone.' $false)
        Stop-DashHub
        if ($entry -and (Test-Path -LiteralPath $entry.Uninstaller)) {
            $process = Start-Process -FilePath $entry.Uninstaller -ArgumentList '/S' -PassThru -Wait
            $uninstaller = $entry.Uninstaller
            $gone = Wait-SetupProcesses '' { -not (Test-Path -LiteralPath $uninstaller) } 120
            if (-not $gone) { throw "The DashHub uninstaller did not finish (exit code $($process.ExitCode)). Uninstall it in Settings > Apps > Installed apps." }
            if ((Split-Path -Leaf $entry.Folder) -eq 'DashHub') { Remove-Item -LiteralPath $entry.Folder -Recurse -Force -ErrorAction SilentlyContinue }
            Write-Ok "Removed DashHub from $($entry.Folder)"
        }
        if ($runValue) { Remove-ItemProperty -LiteralPath $runKey -Name 'DashHub' -ErrorAction SilentlyContinue }
        Remove-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run' -Name 'DashHub' -ErrorAction SilentlyContinue
        if ($task) { [void](Invoke-Native 'schtasks.exe' @('/Delete', '/TN', 'DashHub', '/F')) }
        if ($runValue -or $task) { Write-Ok 'Removed the start-at-sign-in entry' }
        if ($deleteData) {
            foreach ($folder in $dataFolders) {
                if (Test-Path -LiteralPath $folder) { Remove-Item -LiteralPath $folder -Recurse -Force; Write-Ok "Deleted $folder" }
            }
        } else {
            Write-Info "Your settings and pages stay in $DataDir (delete that folder if you no longer need them)."
        }
        Write-Step 'DashHub is uninstalled'
        Write-Info "Reinstall any time: irm https://raw.githubusercontent.com/$Repo/main/install.ps1 | iex"
    }

    function Invoke-Install([string]$Temp) {
        Write-Step 'Checking this PC'
        $architecture = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
        $build = [Environment]::OSVersion.Version.Build
        if ($architecture -eq 'ARM64') {
            if ($build -lt 22000) { throw 'DashHub is built for x64 Windows. On ARM, it needs Windows 11, which runs x64 programs.' }
            Write-Caution 'This PC has an ARM processor: DashHub is an x64 program and runs under Windows 11 emulation.'
        } elseif ($architecture -ne 'AMD64') {
            throw "DashHub needs 64-bit Windows (this PC reports $architecture)."
        }
        if ($build -lt 17763) { Write-Caution "DashHub is built for Windows 10 version 1809 or later; this PC has build $build, so some parts may not work." }
        $machine = Get-MachineInstall
        if ($machine) {
            throw 'DashHub is installed for all users with the .msi package. Uninstall it in Settings > Apps > Installed apps first (your settings stay), then run this again: two copies would fight over the same settings.'
        }
        $entry = Get-InstallEntry
        Write-Ok "Windows build $build, $architecture$(if ($entry) { ", DashHub $($entry.Version) installed" })"
        # Smart App Control (Windows 11) blocks programs that are neither signed nor known to Microsoft: 1 on, 2 evaluation
        $smartAppControl = 0
        try { $smartAppControl = [int](Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' -ErrorAction Stop).VerifiedAndReputablePolicyState } catch { }
        if ($smartAppControl -eq 1) {
            Write-Caution 'Smart App Control is on. It blocks programs that are not code-signed, and DashHub is not signed yet,'
            Write-Caution 'so Windows will probably refuse to start it. Please keep Smart App Control on: older Windows builds'
            Write-Caution 'cannot turn it back on without a reset.'
        }

        Write-Step 'Finding the release'
        $tag = if ($Version) { $Version } else { Get-LatestVersion }
        $ver = "$tag".Trim().TrimStart('v')
        if ($ver -notmatch '^\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?$') { throw "Unexpected version '$tag'." }
        $base = "https://github.com/$Repo/releases/download/v$ver"
        $release = Get-ReleaseSums $base $ver $Temp
        if ($entry -and $entry.Version -eq $ver) { Write-Ok "DashHub $ver (already installed: it is reinstalled to repair it, settings stay)" }
        elseif ($entry) { Write-Ok "DashHub $ver (updating from $($entry.Version), settings stay)" }
        else { Write-Ok "DashHub $ver" }

        Write-Step "Downloading DashHub $ver"
        $asset = "DashHub_${ver}_x64-setup.exe"
        if (-not $release.Sums.ContainsKey($asset)) {
            $asset = @($release.Sums.Keys | Where-Object { $_ -like 'DashHub_*_x64-setup.exe' } | Sort-Object) | Select-Object -First 1
            if (-not $asset) { throw "Release $ver has no Windows installer (DashHub_${ver}_x64-setup.exe)." }
        }
        $expected = $release.Sums[$asset]
        $setup = Join-Path $Temp $asset
        Write-Info "$asset ..."
        try { Get-Download "$base/$asset" $setup } catch { throw "The download failed: $base/$asset. $($_.Exception.Message)" }
        $actual = (Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actual -ne $expected) {
            Remove-Item -LiteralPath $setup -Force -ErrorAction SilentlyContinue
            throw "$asset does not match its checksum (expected $expected, got $actual). The download was damaged or changed on the way; nothing was installed. If the release was just updated, try again in a few minutes."
        }
        Unblock-File -LiteralPath $setup
        Write-Ok "$asset matches its SHA-256 checksum ($($release.From))"
        Write-Info 'The installer is not code-signed yet, so an antivirus may look at it more closely; the checksum shows'
        Write-Info 'it is the file GitHub built from the public source.'

        if ($DryRun) {
            Write-Step 'Dry run finished'
            Show-Preview $asset
            Write-Info 'Nothing was changed.'
            return
        }
        if ($entry -and (Test-OldVersion $entry.Version) -and -not (Test-OldVersion $ver)) {
            Write-Step "Preview of the update from DashHub $($entry.Version) to $ver"
            Show-Preview $asset
            if (-not (Read-YesNo 'Do it now?')) { Write-Info 'Nothing was changed.'; return }
        }

        Write-Step "Installing DashHub $ver"
        # The setup can't replace its files while DashHub runs.
        Stop-DashHub
        $process = Start-Process -FilePath $setup -ArgumentList '/S' -PassThru -Wait
        if ($process.ExitCode -ne 0) { throw "The DashHub setup stopped with exit code $($process.ExitCode). Nothing else was changed; run this again." }
        $setupName = [IO.Path]::GetFileNameWithoutExtension($asset)
        $done = {
            $now = Get-InstallEntry
            $now -and $now.Version -eq $ver -and (Test-Path -LiteralPath (Join-Path $now.Folder 'server\dashhub-server.exe'))
        }
        $finished = Wait-SetupProcesses $setupName $done 180
        $entry = Get-InstallEntry
        if (-not $entry -or -not (Test-Path -LiteralPath (Join-Path $entry.Folder 'server\dashhub-server.exe'))) {
            throw 'The setup did not finish: the DashHub server folder is missing. Close DashHub (tray icon > Quit) and run this again.'
        }
        if (-not $finished) { Write-Caution "The setup still reports DashHub $($entry.Version); Settings > Apps may take a moment to show $ver." }
        $exe = Join-Path $entry.Folder 'dashhub.exe'
        Write-Ok "DashHub $ver installed in $($entry.Folder)"

        if ($NoStart) {
            Write-Step 'Done (not started)'
            Write-Info 'Start DashHub from the Start menu.'
        } else {
            Start-DashHub $exe
        }

        Write-Step 'Good to know'
        Write-Info 'On first launch, the setup assistant finds your screen and builds your first pages.'
        Write-Info 'DashHub updates itself (Settings > Restart to update). Run this installer again any time to repair it.'
        Write-Info "Settings and pages: $DataDir"
        Write-Info "Uninstall: irm https://raw.githubusercontent.com/$Repo/main/uninstall.ps1 | iex"
        Write-Info '(or Settings > Apps > Installed apps > DashHub)'
    }

    Write-Host ''
    Write-Host "DashHub $(if ($Uninstall) { 'uninstaller' } else { 'installer' })" -ForegroundColor Cyan
    if ($Repo -notmatch '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$') { throw 'DASHHUB_REPO must look like owner/name.' }
    if ($Repo -ne 'alexistb2904/DashHub') { Write-Caution "Using the releases of $Repo (DASHHUB_REPO)." }
    if ($Purge -and -not $Uninstall) { throw '-Purge goes with -Uninstall.' }
    if ($Version -and "$Version".Trim().TrimStart('v') -notmatch '^\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?$') {
        throw "-Version needs a release number such as 0.3.6 (got '$Version')."
    }
    if ($DryRun -and $Uninstall) { Write-Host 'Dry run: shows what would be removed, changes nothing.' -ForegroundColor Yellow }
    elseif ($DryRun) { Write-Host 'Dry run: downloads and checks everything, changes nothing.' -ForegroundColor Yellow }
    $identity = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    if ($identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator) -and -not $AllowAdministrator -and $env:DASHHUB_ALLOW_ADMINISTRATOR -ne '1') {
        throw 'Run the installer from a normal PowerShell window, not "Run as administrator". DashHub installs for your own account and needs no administrator rights; as administrator it would install for the administrator account instead of yours.'
    }

    $temp = Join-Path ([IO.Path]::GetTempPath()) ('dashhub-install-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
    New-Item -ItemType Directory -Force $temp | Out-Null
    try {
        if ($Uninstall) { Invoke-Uninstall } else { Invoke-Install $temp }
    } finally {
        Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
    }
}

# Everything runs from here, so a download cut off half way cannot run half a script.
try {
    Invoke-DashHubInstaller
    $global:LASTEXITCODE = 0   # schtasks may have left a non-zero code; the installer succeeded
} catch {
    Write-Host ''
    Write-Host "$(if ($Uninstall) { 'Uninstall' } else { 'Install' }) stopped: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Help: https://github.com/$(if ($env:DASHHUB_REPO) { $env:DASHHUB_REPO } else { 'alexistb2904/DashHub' })/blob/main/docs/getting-started/install.md" -ForegroundColor Red
    # unattended runs must fail visibly; in a console window, an error must not close it
    $unattended = $Yes
    try { if (-not [Environment]::UserInteractive -or [Console]::IsInputRedirected) { $unattended = $true } } catch { $unattended = $true }
    if ($unattended) { throw }
}
