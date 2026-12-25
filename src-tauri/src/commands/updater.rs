//! In-app update: reads docs/updates/latest.json, downloads the setup program it names, and hands over to it. Nothing the
//! window sends picks a URL or a file, and nothing runs unless it is signed with the key behind `update-key.pub`.
use std::collections::HashMap;
use std::io::Write;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::time::Duration;

use base64::Engine;
use minisign_verify::{PublicKey, Signature};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_http::reqwest;

use super::python::{lock_slot, BlueprintState};
use super::{kill_tracked_children, render};
use crate::runtime;

const MANIFEST_URL: &str = "https://raw.githubusercontent.com/mzxrq/navivi/main/docs/updates/latest.json";
const DOWNLOAD_PREFIX: &str = "https://github.com/mzxrq/navivi/releases/download/";
const PLATFORM: &str = "windows-x86_64";
/// What `tauri signer generate` writes to `<key>.pub`. Empty = this build never updates itself.
const PUBLIC_KEY: &str = include_str!("../../update-key.pub");

#[derive(Deserialize)]
struct Manifest {
    version: String,
    #[serde(default)]
    notes: String,
    platforms: HashMap<String, Asset>,
}

#[derive(Deserialize, Clone)]
struct Asset {
    url: String,
    sha256: String,
    size: u64,
    signature: String,
}

#[derive(Clone)]
struct Release {
    version: String,
    asset: Asset,
}

#[derive(Default)]
pub struct UpdaterState {
    found: Mutex<Option<Release>>,
    downloading: AtomicBool,
}

#[derive(Serialize, Default)]
#[serde(rename_all = "camelCase")]
pub struct UpdateInfo {
    /// False for builds that cannot update themselves (dev, NSIS install, no key).
    supported: bool,
    available: bool,
    current_version: String,
    latest_version: String,
    notes: String,
    size: u64,
}

#[derive(Serialize, Clone)]
struct Progress {
    downloaded: u64,
    total: u64,
}

fn install_dir() -> Option<PathBuf> {
    std::env::current_exe().ok()?.parent().map(PathBuf::from)
}

/// Only an install made by our own setup program can be updated by it: that one lists its files in the folder.
fn supported() -> bool {
    cfg!(windows)
        && runtime::get().installed
        && !PUBLIC_KEY.trim().is_empty()
        && install_dir().is_some_and(|d| d.join(".navivi-files.txt").exists())
}

fn updates_dir(app: &AppHandle) -> Result<PathBuf, String> {
    Ok(app.path().app_local_data_dir().map_err(|e| e.to_string())?.join("updates"))
}

fn installer_path(app: &AppHandle, version: &str) -> Result<PathBuf, String> {
    Ok(updates_dir(app)?.join(format!("Navivi-Setup-{version}.exe")))
}

/// Old installers are dead weight once the app has started again. One still held by a closing setup waits for next time.
pub fn clean_downloads(app: &AppHandle) {
    let Ok(entries) = updates_dir(app).and_then(|d| std::fs::read_dir(d).map_err(|e| e.to_string())) else { return };
    for entry in entries.flatten() {
        let _ = std::fs::remove_file(entry.path());
    }
}

fn is_newer(latest: &str, current: &str) -> bool {
    matches!((semver::Version::parse(latest), semver::Version::parse(current)), (Ok(l), Ok(c)) if l > c)
}

fn decode(text: &str) -> Result<String, String> {
    let bytes = base64::engine::general_purpose::STANDARD.decode(text.trim()).map_err(|e| e.to_string())?;
    String::from_utf8(bytes).map_err(|e| e.to_string())
}

/// The file must hash to what the manifest says and carry our signature, and the signature must be for this version:
/// otherwise a tampered manifest could present an old, validly signed installer as a new one.
fn verify(bytes: &[u8], sha256: &str, signature: &str, version: &str, public_key: &str) -> Result<(), String> {
    let hash: String = Sha256::digest(bytes).iter().map(|b| format!("{b:02x}")).collect();
    if !hash.eq_ignore_ascii_case(sha256) {
        return Err("The download does not match its checksum.".into());
    }
    let key = PublicKey::decode(&decode(public_key)?).map_err(|e| format!("Update key: {e}"))?;
    let signature = Signature::decode(&decode(signature)?).map_err(|e| format!("Update signature: {e}"))?;
    key.verify(bytes, &signature, true).map_err(|_| "The download is not signed by Navivi.".to_string())?;
    let wanted = format!("version:{version}");
    if !signature.trusted_comment().split('\t').any(|field| field == wanted) {
        return Err("The signature is for another version.".into());
    }
    Ok(())
}

fn client() -> Result<reqwest::Client, String> {
    reqwest::Client::builder()
        .user_agent("Navivi")
        .connect_timeout(Duration::from_secs(10))
        .read_timeout(Duration::from_secs(30))
        .build()
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn check_for_update(app: AppHandle, state: State<'_, UpdaterState>) -> Result<UpdateInfo, String> {
    let current = app.package_info().version.to_string();
    let mut info = UpdateInfo { current_version: current.clone(), latest_version: current.clone(), ..Default::default() };
    if !supported() {
        return Ok(info);
    }
    info.supported = true;
    let response = client()?.get(MANIFEST_URL).timeout(Duration::from_secs(10)).send().await.map_err(|e| e.to_string())?;
    if response.status() == reqwest::StatusCode::NOT_FOUND {
        return Ok(info); // nothing published yet
    }
    let body = response.error_for_status().map_err(|e| e.to_string())?.bytes().await.map_err(|e| e.to_string())?;
    let manifest: Manifest = serde_json::from_slice(&body).map_err(|e| format!("latest.json: {e}"))?;
    let Some(asset) = manifest.platforms.get(PLATFORM).cloned() else { return Ok(info) };
    // semver also keeps the version safe to put in a file name.
    if !is_newer(&manifest.version, &current) {
        return Ok(info);
    }
    info.available = true;
    info.latest_version = manifest.version.clone();
    info.notes = manifest.notes;
    info.size = asset.size;
    *state.found.lock().unwrap() = Some(Release { version: manifest.version, asset });
    Ok(info)
}

fn found(state: &UpdaterState) -> Result<Release, String> {
    state.found.lock().unwrap().clone().ok_or_else(|| "Check for updates first.".into())
}

async fn fetch(app: &AppHandle, release: &Release) -> Result<(), String> {
    let asset = &release.asset;
    if !asset.url.starts_with(DOWNLOAD_PREFIX) {
        return Err("The update does not come from Navivi's releases.".into());
    }
    std::fs::create_dir_all(updates_dir(app)?).map_err(|e| e.to_string())?;
    let path = installer_path(app, &release.version)?;
    let part = path.with_extension("part");
    let mut response = client()?.get(&asset.url).send().await.and_then(|r| r.error_for_status()).map_err(|e| e.to_string())?;
    let mut file = std::fs::File::create(&part).map_err(|e| e.to_string())?;
    let (mut downloaded, mut shown) = (0u64, u64::MAX);
    while let Some(chunk) = response.chunk().await.map_err(|e| e.to_string())? {
        downloaded += chunk.len() as u64;
        if downloaded > asset.size {
            return Err("The download is larger than announced.".into());
        }
        file.write_all(&chunk).map_err(|e| e.to_string())?;
        let percent = downloaded * 100 / asset.size.max(1);
        if percent != shown {
            shown = percent;
            let _ = app.emit("update-download-progress", Progress { downloaded, total: asset.size });
        }
    }
    drop(file);
    let bytes = std::fs::read(&part).map_err(|e| e.to_string())?;
    verify(&bytes, &asset.sha256, &asset.signature, &release.version, PUBLIC_KEY)?;
    std::fs::rename(&part, &path).map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn download_update(app: AppHandle, state: State<'_, UpdaterState>) -> Result<(), String> {
    let release = found(&state)?;
    if state.downloading.swap(true, Ordering::SeqCst) {
        return Err("The update is already downloading.".into());
    }
    let result = fetch(&app, &release).await;
    state.downloading.store(false, Ordering::SeqCst);
    if result.is_err() {
        if let Ok(path) = installer_path(&app, &release.version) {
            let _ = std::fs::remove_file(path.with_extension("part"));
        }
    }
    result
}

fn busy(state: &BlueprintState) -> bool {
    let running = |slot| lock_slot(slot).as_mut().is_some_and(|c: &mut std::process::Child| matches!(c.try_wait(), Ok(None)));
    running(&state.process) || running(&state.install_process) || running(&state.background_process) || running(&state.picture_process) || running(&state.render_process) || render::export_running() || runtime::installing()
}

/// Closes the app and lets the downloaded setup replace it. "BUSY" while anything is still working.
#[tauri::command]
pub fn install_update(app: AppHandle, state: State<'_, UpdaterState>, blueprint: State<'_, BlueprintState>) -> Result<(), String> {
    if !supported() {
        return Err("This copy cannot update itself.".into());
    }
    if busy(&blueprint) {
        return Err("BUSY".into());
    }
    let release = found(&state)?;
    let setup = installer_path(&app, &release.version)?;
    let bytes = std::fs::read(&setup).map_err(|e| e.to_string())?;
    if let Err(e) = verify(&bytes, &release.asset.sha256, &release.asset.signature, &release.version, PUBLIC_KEY) {
        let _ = std::fs::remove_file(&setup);
        return Err(e);
    }
    let dir = install_dir().ok_or("The install folder is unknown.")?;
    let logs = app.path().app_local_data_dir().map_err(|e| e.to_string())?.join("logs");
    let _ = std::fs::create_dir_all(&logs);
    kill_tracked_children(&blueprint);

    let mut cmd = std::process::Command::new(&setup);
    // --no-shortcuts: an update must not bring back a shortcut the user deleted.
    cmd.args(["--silent", "--no-shortcuts", "--wait-pid", &std::process::id().to_string(), "--dir"]).arg(&dir);
    cmd.arg("--log").arg(logs.join("update.log"));
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0000_0008 | 0x0800_0000); // DETACHED_PROCESS | CREATE_NO_WINDOW
    }
    cmd.spawn().map_err(|e| format!("The setup program did not start: {e}"))?;
    app.exit(0);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    // A throwaway key made for this test with `tauri signer generate`; its signature of "hello navivi" as version 9.9.9.
    const KEY: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IG1pbmlzaWduIHB1YmxpYyBrZXk6IDYzQjgwRjUwQTZCMDYzN0UKUldSK1k3Q21VQSs0WTJ5Nk53VFRkaVh3cUdhSGNPdjNGSnh6Y2tHajNzVHdCbnRnYVppUzdDRjEK";
    const SIGNATURE: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IHNpZ25hdHVyZSBmcm9tIHRhdXJpIHNlY3JldCBrZXkKUlVSK1k3Q21VQSs0WTdCQlFvV1Q3VHJNa2U2QWZmV1FJWkU1MHdxYVdpS1dHTGJSelBycUpiRE43d2RBRzdlWmlNcW9qMlRFV0JTRlZDd1NUMmtyR1BXQnM4OEhydWVhdFFZPQp0cnVzdGVkIGNvbW1lbnQ6IHRpbWVzdGFtcDoxNzk2ODgwNjkxCWZpbGU6TmF2aXZpLVNldHVwLTkuOS45LmV4ZQl2ZXJzaW9uOjkuOS45CmtUZldFbXNRY29uNG1WUTd0ZndodzEwQ0xkQ3RNMkVqMVBKYzY1cXB3L0ZiQ2hWNVhmU2F3UUpQdlpaMjRYY2Z6TEMxU0kzdmdtUy9QUTUwQ3NUcURRPT0K";
    const SHA: &str = "eef2e6eae6b585d0a142d6eeb39d88d56a6f41b19630bb1eb561c8bf42ea5975";

    #[test]
    fn only_the_signed_file_of_the_signed_version_passes() {
        verify(b"hello navivi", SHA, SIGNATURE, "9.9.9", KEY).unwrap();
        assert!(verify(b"hello navivi!", SHA, SIGNATURE, "9.9.9", KEY).is_err(), "checksum");
        let other: String = Sha256::digest(b"evil").iter().map(|b| format!("{b:02x}")).collect();
        assert!(verify(b"evil", &other, SIGNATURE, "9.9.9", KEY).is_err(), "right checksum, wrong signature");
        assert!(verify(b"hello navivi", SHA, SIGNATURE, "10.0.0", KEY).is_err(), "an old installer named as new");
        assert!(verify(b"hello navivi", SHA, SIGNATURE, "9.9.9", "").is_err(), "no key, no update");
    }

    #[test]
    fn versions_compare_as_semver() {
        assert!(is_newer("1.10.0", "1.9.0"));
        assert!(!is_newer("1.0.0", "1.0.0"));
        assert!(!is_newer("0.9.0", "1.0.0"));
        assert!(!is_newer("../1.0.0", "1.0.0"));
    }
}
