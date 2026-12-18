//! Single files: importing a photo or clip, where it came from, showing it, converting a GPS track.
use std::fs;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::Command;

use super::python::vc_runtime_guard;
use crate::runtime;

#[tauri::command]
pub async fn copy_asset_file(source_path: String, target_dir: String, target_name: Option<String>) -> Result<String, String> {
    let source = Path::new(&source_path);
    if source.file_name().is_none() {
        return Err("Invalid file name".into());
    }
    // A chosen name (e.g. "place-1-2.jpg") must be a bare file name, never a path out of target_dir.
    let name = match target_name.as_deref() {
        Some(n) if !n.is_empty() && Path::new(n).file_name().map(|f| f == n).unwrap_or(false) => std::ffi::OsString::from(n),
        Some(_) => return Err("Invalid target name".into()),
        None => source.file_name().unwrap_or_default().to_os_string(),
    };
    if let Err(e) = fs::create_dir_all(&target_dir) {
        return Err(format!("Failed to create directory: {}", e));
    }
    let (target, already_there) = asset_target(source, Path::new(&target_dir), &name);
    if !already_there {
        fs::copy(source, &target).map_err(|e| format!("Failed to copy file: {}", e))?;
    }
    Ok(target.to_string_lossy().to_string())
}

/// Where an imported file goes: the file itself when it is already there (the same file, or one with the same
/// bytes under that name), else its name, or "name (2).ext", "name (3).ext"... when another file has it. Two
/// different DSC_0001.JPG imports used to overwrite each other, swapping one stop's photo for another's.
fn asset_target(source: &Path, dir: &Path, name: &std::ffi::OsStr) -> (PathBuf, bool) {
    let stem = Path::new(name).file_stem().unwrap_or_default().to_string_lossy().to_string();
    let ext = Path::new(name).extension().map(|e| format!(".{}", e.to_string_lossy())).unwrap_or_default();
    let same_file = |candidate: &Path| {
        fs::canonicalize(candidate).ok() == fs::canonicalize(source).ok() || same_bytes(candidate, source).unwrap_or(false)
    };
    for n in 1.. {
        let candidate = if n == 1 { dir.join(name) } else { dir.join(format!("{stem} ({n}){ext}")) };
        if !candidate.exists() {
            return (candidate, false);
        }
        if same_file(&candidate) {
            return (candidate, true);
        }
    }
    unreachable!()
}

/// Compared in chunks, sizes first: two multi-GB clips must not be read into memory whole.
fn same_bytes(a: &Path, b: &Path) -> std::io::Result<bool> {
    if fs::metadata(a)?.len() != fs::metadata(b)?.len() {
        return Ok(false);
    }
    let (mut a, mut b) = (BufReader::new(fs::File::open(a)?), BufReader::new(fs::File::open(b)?));
    loop {
        let chunk = a.fill_buf()?;
        if chunk.is_empty() {
            return Ok(b.fill_buf()?.is_empty());
        }
        let other = b.fill_buf()?;
        let n = chunk.len().min(other.len());
        if n == 0 || chunk[..n] != other[..n] {
            return Ok(false);
        }
        a.consume(n);
        b.consume(n);
    }
}

/// Where a downloaded file came from, as Windows noted it when the browser saved it (the file's Zone.Identifier
/// stream, which copies keep): the page (ReferrerUrl) and the file's own address (HostUrl). Empty when unknown.
#[tauri::command(async)]
pub fn photo_origin(path: String) -> (Option<String>, Option<String>) {
    let note = fs::read_to_string(format!("{path}:Zone.Identifier")).unwrap_or_default();
    let field = |key: &str| {
        note.lines()
            .find_map(|l| l.trim().strip_prefix(key))
            .map(|v| v.trim().to_string())
            .filter(|v| v.starts_with("http"))
    };
    (field("ReferrerUrl="), field("HostUrl="))
}

#[tauri::command(async)]
pub fn open_in_explorer(path: String) -> Result<(), String> {
    #[cfg(any(target_os = "windows", target_os = "macos"))]
    let p = std::path::Path::new(&path);
    #[cfg(target_os = "windows")]
    {
        let mut cmd = std::process::Command::new("explorer");
        if p.is_file() {
            cmd.arg("/select,").arg(&path);
        } else {
            cmd.arg(&path);
        }
        cmd.spawn().map_err(|e| e.to_string())?;
    }
    #[cfg(target_os = "macos")]
    {
        let mut cmd = std::process::Command::new("open");
        if p.is_file() {
            cmd.arg("-R").arg(&path);
        } else {
            cmd.arg(&path);
        }
        cmd.spawn().map_err(|e| e.to_string())?;
    }
    #[cfg(not(any(target_os = "windows", target_os = "macos")))]
    {
        std::process::Command::new("xdg-open")
            .arg(&path)
            .spawn()
            .map_err(|e| e.to_string())?;
    }

    Ok(())
}

#[tauri::command]
pub async fn convert_gps_to_gpx(input_path: String, input_format: String) -> Result<String, String> {
    vc_runtime_guard()?;
    let mut gpsbabel = Command::new(runtime::get().gpsbabel());
    runtime::hide_window(&mut gpsbabel);
    let output = gpsbabel
        .arg("-i")
        .arg(&input_format)
        .arg("-f")
        .arg(&input_path)
        .arg("-o")
        .arg("gpx")
        .arg("-F")
        .arg("-")
        .output()
        .map_err(|e| match e.kind() {
            std::io::ErrorKind::NotFound => "GPSBabel was not found. Install it, or copy it into src-python/bin/GPSBabel.".to_string(),
            _ => e.to_string(),
        })?;

    if output.status.success() {
        Ok(String::from_utf8_lossy(&output.stdout).into_owned())
    } else {
        let err = String::from_utf8_lossy(&output.stderr).into_owned();
        if err.is_empty() {
            Err("gpsbabel failed without error output. Is it installed?".to_string())
        } else {
            Err(err)
        }
    }
}

/// Bytes in a project folder, for the start screen's cards. Links are not followed.
#[tauri::command]
pub async fn folder_size(path: String) -> Result<u64, String> {
    dir_size(Path::new(&path)).map_err(|e| e.to_string())
}

fn dir_size(dir: &Path) -> std::io::Result<u64> {
    let mut total = 0;
    for entry in fs::read_dir(dir)? {
        let entry = entry?;
        let kind = entry.file_type()?;
        if kind.is_dir() {
            total += dir_size(&entry.path())?;
        } else if kind.is_file() {
            total += entry.metadata()?.len();
        }
    }
    Ok(total)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_same_named_file_is_reused_only_when_its_bytes_match() {
        let root = std::env::temp_dir().join(format!("navivi_asset_{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let (dir, card_a, card_b) = (root.join("assets"), root.join("a"), root.join("b"));
        for d in [&dir, &card_a, &card_b] {
            fs::create_dir_all(d).unwrap();
        }
        fs::write(dir.join("GX01.MP4"), b"old clip, no stop uses it now").unwrap();
        fs::write(card_a.join("GX01.MP4"), b"old clip, no stop uses it now").unwrap();
        fs::write(card_b.join("GX01.MP4"), b"new clip, same length as old!").unwrap();

        let name = std::ffi::OsStr::new("GX01.MP4");
        assert_eq!(asset_target(&card_a.join("GX01.MP4"), &dir, name), (dir.join("GX01.MP4"), true));
        // Same name and size, other bytes: never mistaken for the old clip.
        assert_eq!(asset_target(&card_b.join("GX01.MP4"), &dir, name), (dir.join("GX01 (2).MP4"), false));
        assert_eq!(asset_target(&dir.join("GX01.MP4"), &dir, name), (dir.join("GX01.MP4"), true));
        // A chosen name: the copy takes it, and the same photo imported again reuses it.
        // Windows' download note rides along with the file (NTFS stream) and says where it came from.
        let photo = dir.join("Shrine-0-1.jpg");
        fs::write(&photo, b"jpg").unwrap();
        if fs::write(format!("{}:Zone.Identifier", photo.display()), "[ZoneTransfer]\r\nZoneId=3\r\nReferrerUrl=https://example.org/page\r\nHostUrl=https://example.org/a.jpg\r\n").is_ok() {
            let origin = photo_origin(photo.display().to_string());
            assert_eq!(origin, (Some("https://example.org/page".into()), Some("https://example.org/a.jpg".into())));
        }
        assert_eq!(photo_origin(card_b.join("GX01.MP4").display().to_string()), (None, None));
        let named = std::ffi::OsStr::new("Shrine-1-1.MP4");
        assert_eq!(asset_target(&card_a.join("GX01.MP4"), &dir, named), (dir.join("Shrine-1-1.MP4"), false));
        let _ = fs::remove_dir_all(&root);
    }

    #[test]
    fn folder_size_adds_up_every_file_below() {
        let root = std::env::temp_dir().join(format!("navivi_size_{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        fs::create_dir_all(root.join("sub")).unwrap();
        fs::write(root.join("a"), b"abc").unwrap();
        fs::write(root.join("sub").join("b"), b"12345").unwrap();
        assert_eq!(dir_size(&root).unwrap(), 8);
        let _ = fs::remove_dir_all(&root);
        assert!(dir_size(&root).is_err());
    }
}
