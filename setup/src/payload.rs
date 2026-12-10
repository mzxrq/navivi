//! The app and its tools travel inside the setup exe: `[setup exe][payload tar.xz][footer]`, the footer being a magic
//! string and the payload's length. The payload's first entry is the manifest (scripts/pack_payload.py). `scripts/build-setup.mjs` appends them; the uninstaller is the exe part alone.

use liblzma::read::XzDecoder;
use serde::Deserialize;
use std::fs::{self, File};
use std::io::{self, Read, Seek, SeekFrom, Write};
use std::path::{Component, Path, PathBuf};

const MAGIC: &[u8; 8] = b"NAVIVIPL";
pub const FOOTER_LEN: u64 = 16;
/// Entries with this prefix describe the payload and are not installed.
#[cfg(test)]
const META_PREFIX: &str = ".navivi-";
pub const MANIFEST_NAME: &str = ".navivi-install.json";
/// Written next to the app: every file we put there, so the uninstaller removes exactly those.
pub const FILE_LIST: &str = ".navivi-files.txt";

/// Used by scripts/build-setup.mjs (same layout there) and by the tests here.
#[cfg(test)]
pub fn encode_footer(len: u64) -> [u8; 16] {
    let mut out = [0u8; 16];
    out[..8].copy_from_slice(MAGIC);
    out[8..].copy_from_slice(&len.to_le_bytes());
    out
}

pub fn decode_footer(footer: &[u8; 16]) -> Option<u64> {
    if &footer[..8] != MAGIC {
        return None;
    }
    Some(u64::from_le_bytes(footer[8..].try_into().ok()?))
}

/// A byte range of a file as its own seekable reader.
pub struct Section {
    file: File,
    start: u64,
    len: u64,
    pos: u64,
}

impl Section {
    pub fn new(mut file: File, start: u64, len: u64) -> io::Result<Self> {
        file.seek(SeekFrom::Start(start))?;
        Ok(Section { file, start, len, pos: 0 })
    }
}

impl Read for Section {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        let left = self.len.saturating_sub(self.pos) as usize;
        if left == 0 {
            return Ok(0);
        }
        let take = buf.len().min(left);
        let n = self.file.read(&mut buf[..take])?;
        self.pos += n as u64;
        Ok(n)
    }
}

impl Seek for Section {
    fn seek(&mut self, to: SeekFrom) -> io::Result<u64> {
        let target = match to {
            SeekFrom::Start(n) => n as i128,
            SeekFrom::End(n) => self.len as i128 + n as i128,
            SeekFrom::Current(n) => self.pos as i128 + n as i128,
        };
        if target < 0 {
            return Err(io::Error::new(io::ErrorKind::InvalidInput, "seek before the start"));
        }
        self.pos = (target as u64).min(self.len);
        self.file.seek(SeekFrom::Start(self.start + self.pos))?;
        Ok(self.pos)
    }
}

#[derive(Debug, Clone, Deserialize)]
pub struct Manifest {
    pub name: String,
    pub version: String,
    /// The program to start and to point shortcuts at, relative to the install folder.
    pub exe: String,
    /// Bytes of all the files, for the progress bar and the size shown before installing.
    pub size: u64,
    /// Every entry after the manifest, in order; folders end in `/`.
    pub files: Vec<String>,
}

/// Where a PE file keeps its Authenticode signature entry: (position of the entry, file offset of the signature, size). Read from the first bytes.
pub fn security_entry(head: &[u8]) -> Option<(usize, u32, u32)> {
    let word = |at: usize| head.get(at..at + 4).map(|b| u32::from_le_bytes(b.try_into().unwrap()));
    let pe = word(0x3c)? as usize;
    let opt = pe + 24;
    let plus = u16::from_le_bytes(head.get(opt..opt + 2)?.try_into().ok()?) == 0x20b;
    let at = opt + if plus { 144 } else { 128 };
    Some((at, word(at)?, word(at + 4)?))
}

pub struct Payload {
    pub path: PathBuf,
    /// Where the payload starts, which is also how long the plain setup exe is.
    pub start: u64,
    pub len: u64,
}

impl Payload {
    /// The payload appended to `exe`, if it has one (the uninstaller and a bare build do not).
    /// A code-signed setup has the signature after the footer (padded to 8 bytes), so the footer is looked for before it.
    pub fn find(exe: &Path) -> io::Result<Option<Payload>> {
        let mut file = File::open(exe)?;
        let size = file.metadata()?.len();
        if size < FOOTER_LEN {
            return Ok(None);
        }
        let mut head = vec![0u8; size.min(4096) as usize];
        file.read_exact(&mut head)?;
        let end = match security_entry(&head) {
            Some((_, offset, _)) if offset > 0 && u64::from(offset) <= size => u64::from(offset),
            _ => size,
        };
        for pad in 0..8 {
            let Some(at) = end.checked_sub(FOOTER_LEN + pad) else { break };
            file.seek(SeekFrom::Start(at))?;
            let mut footer = [0u8; 16];
            file.read_exact(&mut footer)?;
            let Some(len) = decode_footer(&footer) else { continue };
            if len == 0 || len > at {
                return Ok(None);
            }
            return Ok(Some(Payload { path: exe.to_path_buf(), start: at - len, len }));
        }
        Ok(None)
    }
}

type Reader = tar::Archive<XzDecoder<Section>>;

fn damaged(why: impl std::fmt::Display) -> String {
    format!("The setup file is damaged: {why}")
}

fn open(payload: &Payload) -> Result<Reader, String> {
    let section = File::open(&payload.path).and_then(|f| Section::new(f, payload.start, payload.len)).map_err(|e| e.to_string())?;
    Ok(tar::Archive::new(XzDecoder::new(section)))
}

/// The entry's path with `/` separators; a folder ends in `/`.
fn entry_name<R: Read>(entry: &tar::Entry<R>) -> Result<String, String> {
    let name = String::from_utf8(entry.path_bytes().into_owned()).map_err(damaged)?.replace('\\', "/");
    Ok(if entry.header().entry_type().is_dir() { format!("{}/", name.trim_end_matches('/')) } else { name })
}

/// Reads only the first entry, so nothing else is unpacked.
pub fn read_manifest(payload: &Payload) -> Result<Manifest, String> {
    let mut archive = open(payload)?;
    let mut entries = archive.entries().map_err(damaged)?;
    let mut entry = entries.next().ok_or_else(|| damaged("it is empty"))?.map_err(damaged)?;
    if entry_name(&entry)? != MANIFEST_NAME {
        return Err(damaged("it has no manifest"));
    }
    let mut text = String::new();
    entry.read_to_string(&mut text).map_err(damaged)?;
    serde_json::from_str(&text).map_err(damaged)
}

/// `name` inside `base`, or None when it would land outside (absolute, drive letters, `..`): a zip must not write elsewhere.
pub fn safe_join(base: &Path, name: &str) -> Option<PathBuf> {
    let mut out = base.to_path_buf();
    for part in Path::new(&name.replace('\\', "/")).components() {
        match part {
            Component::Normal(p) => out.push(p),
            Component::CurDir => {}
            _ => return None,
        }
    }
    (out != base).then_some(out)
}

/// The relative paths `extract` is going to write (folders end in `/`), checked, without writing anything.
/// The installer saves this list before copying, so a copy that stops half way can still be uninstalled completely.
pub fn planned_names(manifest: &Manifest) -> Result<Vec<String>, String> {
    for name in &manifest.files {
        if safe_join(Path::new("."), name).is_none() {
            return Err(format!("The setup file contains an unsafe path: {name}"));
        }
    }
    Ok(manifest.files.clone())
}

/// An error for a file that could not be written; a file that is open in a running copy or held by a scanner gets a plain reason.
fn write_error(path: &Path, e: &std::io::Error) -> String {
    // 5 = access denied, 32 = sharing violation, 33 = lock violation
    if matches!(e.raw_os_error(), Some(5 | 32 | 33)) || e.kind() == std::io::ErrorKind::PermissionDenied {
        format!("{} is in use or protected. Close Navivi, wait a moment and try again. ({e})", path.display())
    } else {
        format!("{}: {e}", path.display())
    }
}

/// Unpacks everything after the manifest into `dest`, calling `progress(done_bytes, total_bytes, current_file)`.
/// Each entry must be the next one the manifest lists, and be a plain file or a folder.
/// Returns the relative paths written (folders end in `/`), for the uninstaller's list.
pub fn extract(
    payload: &Payload,
    manifest: &Manifest,
    dest: &Path,
    mut progress: impl FnMut(u64, u64, &str),
) -> Result<Vec<String>, String> {
    let mut archive = open(payload)?;
    let mut listed = manifest.files.iter();
    let mut written = Vec::new();
    let mut done = 0u64;
    let mut buffer = vec![0u8; 256 * 1024];
    for entry in archive.entries().map_err(damaged)?.skip(1) {
        let mut entry = entry.map_err(damaged)?;
        let name = entry_name(&entry)?;
        let kind = entry.header().entry_type();
        if listed.next() != Some(&name) || !(kind.is_dir() || kind.is_file()) {
            return Err(damaged(format!("unexpected entry {name}")));
        }
        let Some(target) = safe_join(dest, &name) else {
            return Err(format!("The setup file contains an unsafe path: {name}"));
        };
        if kind.is_dir() {
            fs::create_dir_all(&target).map_err(|e| format!("{}: {e}", target.display()))?;
            written.push(name);
            continue;
        }
        if let Some(parent) = target.parent() {
            fs::create_dir_all(parent).map_err(|e| format!("{}: {e}", parent.display()))?;
        }
        let mut out = File::create(&target).map_err(|e| write_error(&target, &e))?;
        loop {
            let n = entry.read(&mut buffer).map_err(|e| damaged(format!("{name}: {e}")))?;
            if n == 0 {
                break;
            }
            out.write_all(&buffer[..n]).map_err(|e| write_error(&target, &e))?;
            done += n as u64;
            progress(done, manifest.size, &name);
        }
        written.push(name);
    }
    // The stream's checksum is only checked at its very end, past where the tar stops.
    io::copy(&mut archive.into_inner(), &mut io::sink()).map_err(damaged)?;
    if listed.next().is_some() {
        return Err(damaged("files are missing from it"));
    }
    Ok(written)
}

#[cfg(test)]
mod tests {
    use super::*;
    use liblzma::write::XzEncoder;

    fn temp(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("navivi-setup-test-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    /// The payload: the manifest (naming `listed`), then `files`; a name ending in "/" is a folder, "@x" a symlink x.
    fn payload_bytes(files: &[(&str, &str)], listed: &[&str]) -> Vec<u8> {
        let size: usize = files.iter().map(|(_, data)| data.len()).sum();
        let manifest = serde_json::json!({"name": "Navivi", "version": "1.2.3", "exe": "navivi.exe", "size": size, "files": listed}).to_string();
        let mut tar = tar::Builder::new(XzEncoder::new(Vec::new(), 1));
        for (name, data) in std::iter::once((MANIFEST_NAME, manifest.as_str())).chain(files.iter().copied()) {
            let mut header = tar::Header::new_gnu();
            let (kind, name) = match name.strip_prefix('@') {
                Some(link) => (tar::EntryType::Symlink, link),
                None if name.ends_with('/') => (tar::EntryType::Directory, name),
                None => (tar::EntryType::Regular, name),
            };
            header.set_entry_type(kind);
            // The raw field, as the builder itself refuses to write "..".
            header.as_old_mut().name[..name.len()].copy_from_slice(name.as_bytes());
            header.set_size(data.len() as u64);
            header.set_mode(0o644);
            header.set_cksum();
            tar.append(&header, data.as_bytes()).unwrap();
        }
        tar.into_inner().unwrap().finish().unwrap()
    }

    /// A fake setup exe: some bytes, then the payload, then the footer.
    fn exe_with(dir: &Path, payload: &[u8]) -> PathBuf {
        let exe = dir.join("setup.exe");
        let mut bytes = b"MZ-fake-setup-program".to_vec();
        bytes.extend_from_slice(payload);
        bytes.extend_from_slice(&encode_footer(payload.len() as u64));
        fs::write(&exe, bytes).unwrap();
        exe
    }

    fn fake_setup(dir: &Path, files: &[(&str, &str)]) -> PathBuf {
        let listed: Vec<&str> = files.iter().map(|(name, _)| *name).collect();
        exe_with(dir, &payload_bytes(files, &listed))
    }

    fn unpack(exe: &Path, dest: &Path) -> Result<Vec<String>, String> {
        let payload = Payload::find(exe).unwrap().expect("a payload");
        let manifest = read_manifest(&payload)?;
        extract(&payload, &manifest, dest, |_, _, _| {})
    }

    #[test]
    fn the_footer_round_trips_and_rejects_other_bytes() {
        assert_eq!(decode_footer(&encode_footer(123_456_789)), Some(123_456_789));
        assert_eq!(decode_footer(&[0u8; 16]), None);
    }

    #[test]
    fn a_plain_exe_has_no_payload() {
        let dir = temp("plain");
        let exe = dir.join("plain.exe");
        fs::write(&exe, b"just a program, no footer here at all").unwrap();
        assert!(Payload::find(&exe).unwrap().is_none());
        fs::write(&exe, b"tiny").unwrap();
        assert!(Payload::find(&exe).unwrap().is_none());
    }

    #[test]
    fn a_signed_setup_still_finds_its_payload() {
        let dir = temp("signed");
        let zip = payload_bytes(&[("a.txt", "hello")], &["a.txt"]);
        let mut bytes = vec![0u8; 0x200];
        bytes[0..2].copy_from_slice(b"MZ");
        bytes[0x3c..0x40].copy_from_slice(&0x80u32.to_le_bytes());
        bytes[0x80 + 24..0x80 + 26].copy_from_slice(&0x20bu16.to_le_bytes());
        bytes.extend_from_slice(&zip);
        bytes.extend_from_slice(&encode_footer(zip.len() as u64));
        let pad = (8 - bytes.len() % 8) % 8; // signtool pads to 8 bytes
        bytes.extend_from_slice(&vec![0u8; pad]);
        let cert_at = bytes.len() as u32;
        assert_eq!(cert_at % 8, 0);
        bytes[0x80 + 24 + 144..0x80 + 24 + 148].copy_from_slice(&cert_at.to_le_bytes());
        bytes[0x80 + 24 + 148..0x80 + 24 + 152].copy_from_slice(&16u32.to_le_bytes());
        bytes.extend_from_slice(&[7u8; 16]);
        let exe = dir.join("signed.exe");
        fs::write(&exe, &bytes).unwrap();
        let payload = Payload::find(&exe).unwrap().expect("a payload");
        assert_eq!((payload.start, payload.len), (0x200, zip.len() as u64));
        assert!(read_manifest(&payload).is_ok());
        assert!(security_entry(&bytes).is_some_and(|(_, offset, _)| offset == cert_at));
    }

    #[test]
    fn the_payload_is_found_and_its_manifest_reads_through_the_section() {
        let dir = temp("find");
        let exe = fake_setup(&dir, &[("a.txt", "hello")]);
        let payload = Payload::find(&exe).unwrap().expect("a payload");
        assert_eq!(payload.start, b"MZ-fake-setup-program".len() as u64);
        let m = read_manifest(&payload).unwrap();
        assert_eq!((m.name.as_str(), m.version.as_str(), m.exe.as_str(), m.size), ("Navivi", "1.2.3", "navivi.exe", 5));
    }

    #[test]
    fn the_planned_list_matches_what_extract_writes_and_writes_nothing() {
        let dir = temp("planned");
        let exe = fake_setup(&dir, &[("tools/", ""), ("tools/ffmpeg.exe", "z"), ("navivi.exe", "x"), ("src-python/a.py", "y")]);
        let payload = Payload::find(&exe).unwrap().expect("a payload");
        let manifest = read_manifest(&payload).unwrap();
        let planned = planned_names(&manifest).unwrap();
        let target = dir.join("out");
        assert!(!target.exists(), "planning writes nothing");
        let written = extract(&payload, &manifest, &target, |_, _, _| {}).unwrap();
        assert_eq!(planned, written, "the list saved before copying is the list of what gets copied");
        assert!(!planned.iter().any(|n| n.starts_with(META_PREFIX)));
    }

    #[test]
    fn a_locked_file_gets_a_plain_message() {
        let denied = std::io::Error::from_raw_os_error(32); // sharing violation: the file is open in a running app
        let text = write_error(Path::new(r"C:\Navivi\navivi.exe"), &denied);
        assert!(text.contains("in use") && text.contains("navivi.exe"), "{text}");
        let other = std::io::Error::from_raw_os_error(112); // disk full
        assert!(!write_error(Path::new("x"), &other).contains("in use"));
    }

    #[test]
    fn extract_writes_files_reports_progress_and_skips_the_metadata() {
        let dir = temp("extract");
        let exe = fake_setup(&dir, &[("navivi.exe", "binary"), ("src-python/main.py", "print(1)")]);
        let payload = Payload::find(&exe).unwrap().unwrap();
        let manifest = read_manifest(&payload).unwrap();
        let dest = dir.join("out");
        let mut last = (0, 0);
        let written = extract(&payload, &manifest, &dest, |done, total, _| last = (done, total)).unwrap();
        assert_eq!(written, vec!["navivi.exe", "src-python/main.py"]);
        assert_eq!(fs::read_to_string(dest.join("src-python").join("main.py")).unwrap(), "print(1)");
        assert!(!dest.join(MANIFEST_NAME).exists());
        assert_eq!(last, (14, 14), "all bytes counted, none of the manifest");
    }

    #[test]
    fn a_zip_cannot_write_outside_the_install_folder() {
        let base = Path::new("C:/Apps/Navivi");
        assert!(safe_join(base, "src-python/main.py").is_some());
        assert!(safe_join(base, "../evil.exe").is_none());
        assert!(safe_join(base, "a/../../evil.exe").is_none());
        assert!(safe_join(base, "C:/Windows/evil.exe").is_none());
        assert!(safe_join(base, "/evil.exe").is_none());
        assert!(safe_join(base, "..\\evil.exe").is_none());
        assert!(safe_join(base, "").is_none());

        let dir = temp("slip");
        let exe = fake_setup(&dir, &[("../escaped.txt", "x")]);
        assert!(unpack(&exe, &dir.join("out")).is_err());
        let manifest = read_manifest(&Payload::find(&exe).unwrap().unwrap()).unwrap();
        assert!(planned_names(&manifest).is_err());
        assert!(!dir.join("escaped.txt").exists());
    }

    #[test]
    fn a_cut_off_payload_is_damaged_not_installed() {
        let dir = temp("cut");
        let big = "x".repeat(100_000);
        let exe = fake_setup(&dir, &[("navivi.exe", &big), ("b.txt", "y")]);
        let whole = Payload::find(&exe).unwrap().unwrap();
        for len in [whole.len / 2, whole.len - 4] {
            let cut = Payload { path: whole.path.clone(), start: whole.start, len };
            let result = read_manifest(&cut).and_then(|m| extract(&cut, &m, &dir.join("out"), |_, _, _| {}));
            assert!(result.unwrap_err().contains("damaged"), "{len}");
        }
    }

    #[test]
    fn an_entry_the_list_does_not_name_or_a_link_stops_the_install() {
        let dir = temp("unlisted");
        for (files, listed) in [
            (vec![("a.txt", "1"), ("b.txt", "2")], vec!["a.txt"]),
            (vec![("a.txt", "1")], vec!["a.txt", "b.txt"]),
            (vec![("@link", "")], vec!["link"]),
        ] {
            let exe = exe_with(&dir, &payload_bytes(&files, &listed));
            assert!(unpack(&exe, &dir.join("out")).unwrap_err().contains("damaged"), "{listed:?}");
        }
        assert!(!dir.join("out").join("b.txt").exists() && !dir.join("out").join("link").exists());
    }

    #[test]
    fn a_japanese_name_arrives_unchanged() {
        let dir = temp("japanese");
        let exe = fake_setup(&dir, &[("src-python/\u{58f0}.txt", "v")]);
        let dest = dir.join("out");
        assert_eq!(unpack(&exe, &dest).unwrap(), vec!["src-python/\u{58f0}.txt"]);
        assert!(dest.join("src-python").join("\u{58f0}.txt").is_file());
    }

    /// Unpacks a built setup program without installing it: `NAVIVI_SETUP_EXE=... NAVIVI_EXTRACT_TO=... cargo test -- --ignored`.
    #[test]
    #[ignore]
    fn unpack_a_built_setup() {
        let exe = PathBuf::from(std::env::var("NAVIVI_SETUP_EXE").expect("NAVIVI_SETUP_EXE"));
        let dest = PathBuf::from(std::env::var("NAVIVI_EXTRACT_TO").expect("NAVIVI_EXTRACT_TO"));
        let payload = Payload::find(&exe).unwrap().expect("a payload");
        let manifest = read_manifest(&payload).unwrap();
        assert_eq!(planned_names(&manifest).unwrap(), extract(&payload, &manifest, &dest, |_, _, _| {}).unwrap());
    }
}
