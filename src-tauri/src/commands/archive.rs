//! Opening a shared `.nvv` (a zip) back into a project folder.
use std::fs;
use std::path::Path;
use zip::ZipArchive;

#[tauri::command]
pub async fn unzip_project(source_file: String, dest_dir: String) -> Result<(), String> {
    let created = !Path::new(&dest_dir).exists();
    unzip_into(&source_file, &dest_dir).inspect_err(|_| {
        if created {
            let _ = fs::remove_dir_all(&dest_dir);
        }
    })
}

/// Far above any real project with its rendered video; stops a crafted file from filling the disk.
const MAX_UNPACKED: u64 = 50 * 1024 * 1024 * 1024;

fn unzip_into(source_file: &str, dest_dir: &str) -> Result<(), String> {
    unzip_within(source_file, dest_dir, MAX_UNPACKED)
}

fn unzip_within(source_file: &str, dest_dir: &str, limit: u64) -> Result<(), String> {
    let mut left = limit;
    let file = fs::File::open(source_file).map_err(|e| e.to_string())?;
    let mut archive = ZipArchive::new(file).map_err(|e| e.to_string())?;

    for i in 0..archive.len() {
        let mut file = archive.by_index(i).map_err(|e| e.to_string())?;
        let outpath = match file.enclosed_name() {
            Some(path) => Path::new(&dest_dir).join(path),
            None => continue,
        };

        if file.is_dir() {
            fs::create_dir_all(&outpath).map_err(|e| e.to_string())?;
        } else {
            if let Some(p) = outpath.parent() {
                if !p.exists() {
                    fs::create_dir_all(p).map_err(|e| e.to_string())?;
                }
            }
            let mut outfile = fs::File::create(&outpath).map_err(|e| e.to_string())?;
            // Counted as written: the sizes a zip declares can lie.
            let written = std::io::copy(&mut std::io::Read::take(&mut file, left + 1), &mut outfile).map_err(|e| e.to_string())?;
            left = left.checked_sub(written).ok_or("The project file is too large to unpack.")?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unzip_makes_folders_and_keeps_japanese_names() {
        let root = std::env::temp_dir().join(format!("navivi-unzip-{}", std::process::id()));
        fs::create_dir_all(&root).unwrap();
        let source = root.join("p.nvv");
        let mut zip = zip::ZipWriter::new(fs::File::create(&source).unwrap());
        let options = zip::write::SimpleFileOptions::default();
        zip.add_directory("assets/empty", options).unwrap();
        zip.start_file("assets/image/加太.txt", options).unwrap();
        std::io::Write::write_all(&mut zip, b"ok").unwrap();
        zip.finish().unwrap();

        let dest = root.join("out");
        unzip_into(source.to_str().unwrap(), dest.to_str().unwrap()).unwrap();
        assert!(dest.join("assets/empty").is_dir());
        assert_eq!(fs::read_to_string(dest.join("assets/image/加太.txt")).unwrap(), "ok");
        assert!(unzip_within(source.to_str().unwrap(), root.join("small").to_str().unwrap(), 1).is_err());
        fs::remove_dir_all(&root).unwrap();
    }
}
