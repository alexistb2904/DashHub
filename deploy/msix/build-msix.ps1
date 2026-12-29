# Builds the Microsoft Store package (MSIX, x64) from the current repository.
#
#   powershell -ExecutionPolicy Bypass -File deploy\msix\build-msix.ps1            web, server, app, then the package
#   powershell -ExecutionPolicy Bypass -File deploy\msix\build-msix.ps1 -SkipBuild  packages the last build as it is
#   ... -TestSign                                                                 also writes a copy signed with a local test certificate
#
# The package identity comes from deploy\msix\identity.json (copy identity.example.json and paste the Partner Center values).
# Without that file the package gets a test identity: it installs locally but the Store refuses it.
# Output: deploy\msix\out\. The unsigned .msix is the one to upload, the Store signs it. See docs\development\msix.md.
# Needs Python, Node with pnpm, Rust, and the Windows SDK (makeappx.exe, signtool.exe).

param([switch]$SkipBuild, [switch]$TestSign, [string]$Version)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$tauri = Join-Path $repo "apps\desktop\src-tauri"
$out = Join-Path $repo "deploy\msix\out"
$stage = Join-Path $out "stage"

function Invoke-Step($exe, [string[]]$arguments, $where) {
    Write-Host "+ $exe $arguments"
    Push-Location $where
    try {
        & $exe @arguments
        if ($LASTEXITCODE) { throw "$exe failed with code $LASTEXITCODE." }
    } finally { Pop-Location }
}

function Find-SdkTool($name) {
    $found = Get-Command $name -ErrorAction SilentlyContinue
    if ($found) { return $found.Source }
    $kits = Join-Path ${env:ProgramFiles(x86)} "Windows Kits\10\bin"
    $tool = Get-ChildItem -Path $kits -Filter $name -Recurse -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -like "*\x64\*" } | Sort-Object FullName | Select-Object -Last 1
    if (-not $tool) { throw "$name not found: install the Windows SDK." }
    return $tool.FullName
}

if (-not $SkipBuild) {
    $venv = Join-Path $repo "apps\server\.venv"
    $python = Join-Path $venv "Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) { Invoke-Step "python" @("-m", "venv", $venv) $repo }
    Invoke-Step $python @("-m", "pip", "install", "-r", "apps\server\requirements.txt", "pyinstaller") $repo
    Invoke-Step $python @("tools\bundle\build.py") $repo
    # What "cargo tauri build --no-bundle" runs, without needing the Tauri CLI.
    Invoke-Step "cargo" @("build", "--release", "--locked", "--features", "tauri/custom-protocol") $tauri
}

$conf = Get-Content -Raw -Encoding UTF8 (Join-Path $tauri "tauri.conf.json") | ConvertFrom-Json
if (-not $Version) {
    # The Store refuses a version whose first number is 0 and keeps the fourth for itself, so 0.3.9 ships as 1.3.9.0.
    $parts = [int[]]($conf.version -split "\.")
    $Version = "$($parts[0] + 1).$($parts[1]).$($parts[2]).0"
}
if ($Version -notmatch "^[1-9]\d*\.\d+\.\d+\.0$") { throw "Version must look like 1.2.3.0 (first number above 0, last number 0), got $Version." }

$identityFile = Join-Path $PSScriptRoot "identity.json"
$real = Test-Path -LiteralPath $identityFile
if ($real) {
    $identity = Get-Content -Raw -Encoding UTF8 $identityFile | ConvertFrom-Json
} else {
    $identity = [pscustomobject]@{ name = "DashHub.LocalTest"; publisher = "CN=DashHub Local Test"; publisherDisplayName = "DashHub local test"; displayName = "DashHub" }
}
foreach ($key in "name", "publisher", "publisherDisplayName", "displayName") {
    if (-not $identity.$key) { throw "deploy\msix\identity.json: $key is missing." }
}

$exe = Join-Path $tauri "target\release\dashhub.exe"
$server = Join-Path $tauri "resources\server"
foreach ($needed in $exe, (Join-Path $server "dashhub-server.exe")) {
    if (-not (Test-Path -LiteralPath $needed)) { throw "$needed is missing: run without -SkipBuild." }
}

if (Test-Path -LiteralPath $stage) { Remove-Item -Recurse -Force -LiteralPath $stage }
New-Item -ItemType Directory -Force -Path (Join-Path $stage "Assets") | Out-Null
Copy-Item -LiteralPath $exe -Destination $stage
Copy-Item -Recurse -LiteralPath $server -Destination (Join-Path $stage "server")
foreach ($logo in "StoreLogo.png", "Square44x44Logo.png", "Square150x150Logo.png") {
    Copy-Item -LiteralPath (Join-Path $tauri "icons\$logo") -Destination (Join-Path $stage "Assets")
}

$languages = Get-ChildItem (Join-Path $repo "apps\server\dashhub\locales") -Filter *.json | ForEach-Object { $_.BaseName }
$languages = @("en") + ($languages | Where-Object { $_ -ne "en" })
$resources = ($languages | ForEach-Object { "    <Resource Language=`"$(if ($_ -eq 'zh') { 'zh-Hans' } else { $_ })`" />" }) -join "`r`n"
$manifest = Get-Content -Raw -Encoding UTF8 (Join-Path $PSScriptRoot "AppxManifest.xml")
$values = @{
    name = $identity.name; publisher = $identity.publisher; publisherDisplayName = $identity.publisherDisplayName
    displayName = $identity.displayName; version = $Version; description = $conf.bundle.shortDescription
}
foreach ($key in $values.Keys) { $manifest = $manifest.Replace("{$key}", [Security.SecurityElement]::Escape($values[$key])) }
$manifest = $manifest.Replace("{resources}", $resources)
[IO.File]::WriteAllText((Join-Path $stage "AppxManifest.xml"), $manifest, (New-Object Text.UTF8Encoding $false))

$label = if ($real) { "" } else { "_test-identity" }
$package = Join-Path $out "DashHub_$($Version)_x64$label.msix"
Invoke-Step (Find-SdkTool "makeappx.exe") @("pack", "/o", "/h", "SHA256", "/d", $stage, "/p", $package) $repo

if ($TestSign) {
    $cert = Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.Subject -eq $identity.publisher -and $_.HasPrivateKey -and $_.NotAfter -gt (Get-Date) } | Select-Object -First 1
    if (-not $cert) {
        $cert = New-SelfSignedCertificate -Type Custom -Subject $identity.publisher -FriendlyName "DashHub MSIX local test" -KeyUsage DigitalSignature `
            -CertStoreLocation Cert:\CurrentUser\My -TextExtension @("2.5.29.37={text}1.3.6.1.5.5.7.3.3", "2.5.29.19={text}")
    }
    $signed = $package -replace "\.msix$", "_test-signed.msix"
    Copy-Item -LiteralPath $package -Destination $signed -Force
    $signtool = Find-SdkTool "signtool.exe"
    Invoke-Step $signtool @("sign", "/fd", "SHA256", "/sha1", $cert.Thumbprint, $signed) $repo
    $cer = Join-Path $out "DashHub-local-test.cer"
    Export-Certificate -Cert $cert -FilePath $cer | Out-Null
    Write-Host ""
    Write-Host "Test package: $signed"
    Write-Host "To install it, trust the test certificate once, in a PowerShell run as administrator:"
    Write-Host "  Import-Certificate -FilePath `"$cer`" -CertStoreLocation Cert:\LocalMachine\TrustedPeople"
    Write-Host "then: Add-AppxPackage -Path `"$signed`""
}

Write-Host ""
if ($real) {
    Write-Host "Store package (unsigned, upload it to Partner Center): $package"
} else {
    Write-Host "Package with a test identity (the Store refuses it): $package"
    Write-Host "For a submission, copy deploy\msix\identity.example.json to identity.json and fill it from Partner Center > Product identity."
}
