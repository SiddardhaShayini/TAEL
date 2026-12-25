# TAEL — Reproducible Windows Installer Build Script
# Builds frontend + Tauri v2 release binary + NSIS (.exe) / MSI installers
# with CARGO_BUILD_JOBS=2 to stay safe on 8 GB RAM / Intel i5 systems.

$ErrorActionPreference = "Stop"
$env:CARGO_BUILD_JOBS = "2"

Write-Host "Building frontend production bundle..."
npm --prefix frontend run build
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Building Tauri v2 Windows installers (NSIS + MSI)..."
& ".\frontend\node_modules\.bin\tauri.cmd" build --config ".\backend\tauri.conf.json"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Build complete. Check backend/target/release/bundle/ for installers."
