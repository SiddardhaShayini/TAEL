# TAEL AI v5 — Sequential Full Test Runner (8 GB RAM / CPU-safe)
$ErrorActionPreference = "Stop"
$env:CARGO_BUILD_JOBS = "2"

Write-Host "[1/4] Running architectural boundary & contract linter..."
python tools/lint_boundaries.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[2/4] Running Python unit & integration tests..."
python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[3/4] Running frontend typecheck & Vite production build..."
npm --prefix frontend run build
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[4/4] Running Rust backend tests (CARGO_BUILD_JOBS=2)..."
cargo test --manifest-path backend/Cargo.toml --offline -j 2
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "All TAEL AI v5 checks passed."
