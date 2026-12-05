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

fn unzip_into(source_file: &str, dest_dir: &str) -> Result<(), String> {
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
            std::io::copy(&mut file, &mut outfile).map_err(|e| e.to_string())?;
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
        fs::remove_dir_all(&root).unwrap();
    }
}
