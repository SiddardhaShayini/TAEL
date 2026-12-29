# TAEL — Reproducible Windows Installer Build Script
# Stages self-contained Python 3.12 runtime + dependencies, builds frontend +
# Tauri v2 release binary + NSIS (.exe) / MSI installers with CARGO_BUILD_JOBS=2
# to stay safe on 8 GB RAM / Intel i5 systems.

param(
    [switch]$SkipPythonBundle = $false,
    [string]$PythonEmbedVersion = "3.12.8"
)

$ErrorActionPreference = "Stop"
$env:CARGO_BUILD_JOBS = "2"

$RuntimeDir = Join-Path $PSScriptRoot "..\python-runtime"
if (-not $SkipPythonBundle) {
    $PyExe = Join-Path $RuntimeDir "python.exe"
    if (-not (Test-Path $PyExe)) {
        Write-Host "Staging self-contained Python $PythonEmbedVersion embeddable runtime..."
        New-Item -ItemType Directory -Force -Path $RuntimeDir | Out-Null
        $ZipUrl = "https://www.python.org/ftp/python/$PythonEmbedVersion/python-$PythonEmbedVersion-embed-amd64.zip"
        $ZipPath = Join-Path $env:TEMP "python-$PythonEmbedVersion-embed-amd64.zip"
        Invoke-WebRequest -Uri $ZipUrl -OutFile $ZipPath -UseBasicParsing
        Expand-Archive -Path $ZipPath -DestinationPath $RuntimeDir -Force
        Remove-Item $ZipPath -Force

        # Enable site-packages and parent app root in embeddable ._pth (embeddable Python ignores PYTHONPATH).
        Get-ChildItem -Path $RuntimeDir -Filter "python*._pth" | ForEach-Object {
            $lines = Get-Content $_.FullName | Where-Object { $_ -notmatch '^\s*\.\.\s*$' -and $_ -notmatch 'tael-core' -and $_ -notmatch 'tael-agent' }
            $lines = $lines -replace '^\s*#\s*import site', 'import site'
            $updated = @("..", "..\tael-core", "..\tael-agent") + $lines
            Set-Content -Path $_.FullName -Value $updated -Encoding ASCII
        }
    }

    $SitePackages = Join-Path $RuntimeDir "Lib\site-packages"
    New-Item -ItemType Directory -Force -Path $SitePackages | Out-Null
    Write-Host "Installing Python dependencies into bundled python-runtime/Lib/site-packages..."
    python -m pip install --upgrade --target $SitePackages -r (Join-Path $PSScriptRoot "..\requirements.txt")
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "Building frontend production bundle..."
npm --prefix frontend run build
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Building Tauri v2 Windows installers (NSIS + MSI)..."
& ".\frontend\node_modules\.bin\tauri.cmd" build --config ".\backend\tauri.conf.json"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Build complete. Check backend/target/release/bundle/ for installers."
