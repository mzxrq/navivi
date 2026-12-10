# Navivi — In-App Update Plan

This plan describes how to add a one-click **Update** button inside Navivi by reusing your existing custom setup program (`Navivi-Setup-<version>.exe`) and GitHub Releases, rather than replacing your installer with Tauri's default NSIS updater.

## 1. Architecture Overview

1. **Manifest (`latest.json`):** A small JSON file hosted on `main` (e.g., `docs/updates/latest.json`), mirroring your existing `docs/addons/index.json` pattern.

2. **Release Hosting:** App installers are published on GitHub Releases under `vX.Y.Z` tags (`mzxrq/navivi`). Using `latest.json` instead of GitHub's `/releases/latest` prevents add-on releases from breaking app update checks.

3. **Verification:** Before running anything downloaded, Rust verifies:

   * Download URL starts with the allowlisted GitHub Releases prefix.

   * File matches the expected **SHA-256** hash.

   * Manifest (or installer hash) matches an **Ed25519 signature** verified against a public key embedded in the app.

4. **Silent Handoff:** Rust shuts down active Python/FFmpeg child processes, launches the downloaded installer with `--silent --dir <current_install_dir> --relaunch`, and exits Navivi so files can be overwritten cleanly.

5. **Post-Update Sync:** On first launch of the new version, Navivi checks if `requirements-runtime.txt` changed and syncs `%LOCALAPPDATA%\navivi\runtime\venv` via `uv pip install`.

## 2. Manifest Format (`docs/updates/latest.json`)

```json
{
  "version": "1.2.0",
  "pub_date": "2026-12-10T00:00:00Z",
  "notes": "Short summary of what changed in this version.",
  "min_os": "windows-10",
  "platforms": {
    "windows-x86_64": {
      "url": "https://github.com/mzxrq/navivi/releases/download/v1.2.0/Navivi-Setup-1.2.0.exe",
      "sha256": "<64-char-hex>",
      "size": 89128960,
      "signature": "<base64-ed25519-signature>"
    }
  }
}
```

> **Note on Release Organization:** Keep app releases tagged `vX.Y.Z`. For add-ons, either move them to a separate `mzxrq/navivi-addons` repo (recommended) or uncheck **"Set as the latest release"** when publishing add-ons on `mzxrq/navivi`.

## 3. Implementation Phases

### Phase 1: Custom Setup Program Support (`setup/`)

Ensure `Navivi-Setup-<version>.exe` supports unattended in-place updates:

* [ ] Verify `--silent` runs without wizard UI and writes errors to a log file in `%LOCALAPPDATA%\navivi\logs\update.log`.

* [ ] Verify `--dir <path>` installs into the exact directory where Navivi is currently running.

* [ ] Add `--wait-pid <pid>` (or retry loop) so the installer waits for the old `navivi.exe` to fully exit before replacing files.

* [ ] Add `--relaunch` so the installer starts the updated `navivi.exe` once file replacement and `.navivi-files.txt` cleanup finish.

### Phase 2: Signing & Release Workflow

* [ ] Generate an **Ed25519** signing keypair for update verification.

  * Store the **private key** securely (GitHub Actions secret + offline backup; **never lose it**, or installed users will be unable to auto-update).

  * Embed the **public key** in `src-tauri/`.

* [ ] Update your release script / GitHub Action to:

  1. Build `Navivi-Setup-<version>.exe` (and sign with a Windows Code Signing certificate if available to avoid SmartScreen/Smart App Control blocks).

  2. Compute SHA-256 and Ed25519 signature.

  3. Upload the `.exe` to GitHub Release `v<version>`.

  4. Update `docs/updates/latest.json` with the new version, URL, SHA-256, size, and signature.

### Phase 3: Rust Backend Updater Commands (`src-tauri/`)

Add a dedicated `src-tauri/src/commands/updater.rs` module with three commands:

1. **`check_for_update()`**

   * Fetches `latest.json` with a short timeout (e.g., 10s).

   * Compares `manifest.version` against `env!("CARGO_PKG_VERSION")` using SemVer.

   * Returns `{ available, current_version, latest_version, notes, size }`.

2. **`download_update()`**

   * Validates `url` starts with `https://github.com/mzxrq/navivi/releases/download/`.

   * Streams the installer to `%LOCALAPPDATA%\navivi\updates\Navivi-Setup-<version>.exe`, emitting Tauri progress events (`update-download-progress`).

   * Verifies **SHA-256** and **Ed25519 signature**. Deletes the file and returns an error if verification fails.

3. **`install_update()`**

   * Rejects or warns if a render/export job is currently running.

   * Gracefully stops any running Python sidecar / TTS server / FFmpeg child processes.

   * Detects the current install directory (`std::env::current_exe()`).

   * Spawns the verified installer detached with `--silent --dir <install_dir> --wait-pid <pid> --relaunch`.

   * Exits the Tauri app (`app.exit(0)`).

### Phase 4: Frontend Update Detection & UI (`src/`)

#### 4.1 Background Check & Persistence (`db.appSettings`)

* [ ] **Startup check (non-blocking):** A few seconds after the splash screen closes, call `check_for_update()` in the background. Never block startup or show an error when offline.

* [ ] **24-hour rate limit:** Store `update_last_checked_at` in `db.appSettings` so automatic checks run at most once every 24 hours (manual clicks bypass this).

* [ ] **Skip-version state:** Store `update_skipped_version` in `db.appSettings`. If `latest_version === update_skipped_version`, suppress the title bar dot and toast until a newer version is released.

#### 4.2 User-Facing Touchpoints

* [ ] **Title bar (`TitleBar.tsx`):** Show a small colored dot on the Settings button (or a subtle **"Update"** button next to it) whenever a non-skipped update is available. Clicking it opens the Update dialog.

* [ ] **Settings > About (`AboutPanel.tsx`):** Show the current version (via Tauri `getVersion`) and a **"Check for updates"** button. When an update is available, switch to **"Update to vX.Y.Z"** with the release notes.

* [ ] **Update dialog (`Dialog.tsx`):** Displays the new version, changelog (`notes`), download size, and three actions: **"Update now"**, **"Later"**, and **"Skip this version"**. While downloading, show a progress bar driven by `update-download-progress`, then a **"Restart & Update"** button.

* [ ] **Toast (`Toast.tsx`) *(optional)*:** Show a brief, non-blocking bottom-right toast (`"Navivi vX.Y.Z is ready"`) at most once per new version (tracked via `update_notified_version` in `db.appSettings`).

#### 4.3 Safety Guards Before Restart

* [ ] **Active jobs:** If a render, export, or background add-on/model install is running, disable **"Restart & Update"** with a tooltip explaining why.

* [ ] **Unsaved changes:** If the open project has unsaved changes, prompt the user to save or cancel before closing Navivi to run the installer.

### Phase 5: Post-Update Environment Sync & Safety

* [ ] **Python `venv` sync:** Store a hash of `requirements-runtime.txt` inside `%LOCALAPPDATA%\navivi\runtime\`. On startup, if the bundled `requirements-runtime.txt` hash differs, run `uv pip install -r requirements-runtime.txt` before enabling generation features.

* [ ] **Cleanup:** On successful launch after an update, delete old `.exe` files in `%LOCALAPPDATA%\navivi\updates\`.

* [ ] **Add-on API check:** If a future app version bumps the add-on `api` version, notify the user to update incompatible add-ons in `Settings > Add-ons`.

## 4. Known Limits & Future Optimizations

* **Full installer download (~85 MB):** Each update downloads the full setup `.exe`. Later, you can reduce updates to ~10–15 MB by publishing an app-only delta archive that skips `tools/` (FFmpeg/uv) when unchanged.

* **Windows SmartScreen:** Without a Windows Code Signing Certificate (e.g., Microsoft Artifact Signing), Windows 11 Smart App Control or SmartScreen may still prompt when launching the downloaded installer.

* **Protected folders:** Per-user installs (`%LOCALAPPDATA%\Programs\Navivi`) update silently; installs in `Program Files` will trigger a Windows UAC prompt.

## 5. Verification Checklist

* [ ] Offline launch fails silently without blocking the app.

* [ ] Automatic check respects the 24-hour `db.appSettings` throttle; manual check in About runs immediately.

* [ ] Clicking **"Skip this version"** hides the title bar dot and toast until a newer version appears.

* [ ] Tampered `.exe` or mismatched signature is rejected and deleted.

* [ ] Active render/install or unsaved project changes prevent accidental mid-work restart.

* [ ] Updating from `vX.Y.0` to `vX.Y.1` preserves `Documents\Navivi`, `navivi.db`, downloaded models, and installed add-ons.

* [ ] Python `venv` automatically installs newly added packages on first launch after updating.