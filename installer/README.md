# TAEL — Installer & Packaging

Windows installers (`.exe` NSIS and `.msi`) are built via Tauri Bundler (`backend/tauri.conf.json`).

## Build Command
Run from repository root:
```powershell
.\installer\build_windows.ps1
```

## Notes
- NSIS is configured with `installMode: "currentUser"` (no elevated privileges or background Windows services).
- Generated installers appear in `backend/target/release/bundle/nsis/` and `backend/target/release/bundle/msi/` (gitignored).
