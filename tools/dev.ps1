# TAEL AI v5 — Hardware-Safe Dev Launcher
$ErrorActionPreference = "Stop"
$env:CARGO_BUILD_JOBS = "2"

Write-Host "Starting TAEL AI v5 Tauri dev mode (CARGO_BUILD_JOBS=2)..."
npm --prefix frontend run tauri dev -- --config backend/tauri.conf.json
