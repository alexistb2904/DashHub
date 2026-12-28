<#
.SYNOPSIS
  DashHub uninstaller for Windows: asks before removing DashHub, then whether to delete your data too.

.DESCRIPTION
  Run it from a normal PowerShell window (not "Run as administrator"):

    irm https://raw.githubusercontent.com/alexistb2904/DashHub/main/uninstall.ps1 | iex

  It runs install.ps1 -Uninstall, from the same folder or from GitHub.

.PARAMETER Yes
  Ask nothing: remove DashHub and keep your data.
.PARAMETER Purge
  Delete your data (settings, pages, uploads) without the second question.
.PARAMETER DryRun
  Show what would be removed, change nothing.
.PARAMETER AllowAdministrator
  Run even as administrator (see install.ps1).
#>
param(
    [switch]$Yes,
    [switch]$Purge,
    [switch]$DryRun,
    [switch]$AllowAdministrator
)

& {
    $ErrorActionPreference = 'Stop'
    $file = if ($PSCommandPath -and (Split-Path -Leaf $PSCommandPath) -eq 'uninstall.ps1') { Join-Path (Split-Path -Parent $PSCommandPath) 'install.ps1' }
    if ($file -and (Test-Path -LiteralPath $file)) {
        $script = Get-Content -Raw -LiteralPath $file
    } else {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        $repo = if ($env:DASHHUB_REPO) { $env:DASHHUB_REPO } else { 'alexistb2904/DashHub' }
        $script = Invoke-RestMethod -UseBasicParsing -Uri "https://raw.githubusercontent.com/$repo/main/install.ps1"
    }
    & ([scriptblock]::Create($script)) -Uninstall -Yes:$Yes -Purge:$Purge -DryRun:$DryRun -AllowAdministrator:$AllowAdministrator
}
