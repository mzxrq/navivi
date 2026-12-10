# Smaller Setup Download Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cut `Navivi-Setup-<version>.exe` from 138 MB to under 85 MB with the same installed files.

**Architecture:** The payload appended to the setup exe changes from a zip to one solid `tar.xz`. Its first entry is a
manifest with the file list and total size, so the setup program never has to decompress twice. A Python script packs
it; `setup/src/payload.rs` unpacks it.

**Tech Stack:** Python `tarfile` + `lzma` (standard library), Rust `liblzma` (static, built from source) and `tar`.

**Spec:** `docs/superpowers/specs/2026-12-10-smaller-setup-design.md`

## Global Constraints

- LZMA2 dictionary `128 * 1024 * 1024`, preset 6. Setup exe under 85 MB.
- First tar entry is `.navivi-install.json`; `tools/` follows, then `navivi.exe` and `src-python/`.
- Footer (`NAVIVIPL` + length), signed-exe handling, `.navivi-files.txt` format, command-line flags and setup screens do not change.
- `zip` is removed from `setup/Cargo.toml`. The setup exe must not import the VC++ runtime (`needsVcRuntime`).
- A damaged or cut-off payload says `The setup file is damaged: ...`. A locked file keeps today's `write_error` text.
- Do not run the built setup program on this PC without asking: it writes an uninstall registry entry and can replace the user's own.
- Commit only if the user has asked; stage only the files a task names. No attribution lines.

## Review Focus

- A cut-off setup download: "damaged" message, never an install reported as successful. (Task 2)
- Updating a copy installed by today's zip setup: files that are gone are removed, the user's files stay. (Task 2)
- An entry that is not in the list, is a link, or points outside the folder stops the install. (Task 2)
- A Japanese file name arrives unchanged. (Tasks 1 and 2)
- The two FFmpeg programs drift more than 128 MB apart in the stream and the saving silently disappears. (Task 3, size check)

---

### Task 1: Pack the payload

**Files:**
- Create: `scripts/pack_payload.py`
- Test: `scripts/test_pack_payload.py`

**Interfaces:**
- Produces: `pack(stage: Path, out: Path) -> None`, also run as `python scripts/pack_payload.py <stage> <out>`.
  `stage/.navivi-install.json` already holds `{"name","version","exe"}`; the packed manifest adds `"size"` (bytes of all
  files) and `"files"` (every later entry in order, `/` separators, folders ending in `/`).

- [ ] **Step 1: Write the failing test**

```python
import json
import lzma
import tarfile

from pack_payload import pack


def test_the_manifest_comes_first_and_lists_what_follows(tmp_path):
    stage = tmp_path / "stage"
    for name, text in {"navivi.exe": "app", "tools/ffmpeg/bin/ffmpeg.exe": "ff", "tools/ffmpeg/bin/ffprobe.exe": "fp",
                       "src-python/声.txt": "voice"}.items():
        (stage / name).parent.mkdir(parents=True, exist_ok=True)
        (stage / name).write_bytes(text.encode())
    (stage / ".navivi-install.json").write_text(json.dumps({"name": "Navivi", "version": "1.0.0", "exe": "navivi.exe"}))

    pack(stage, tmp_path / "payload.txz")

    with tarfile.open(tmp_path / "payload.txz", "r:xz") as tar:
        members = tar.getmembers()
        manifest = json.load(tar.extractfile(members[0]))
    names = [m.name + ("/" if m.isdir() else "") for m in members[1:]]
    assert members[0].name == ".navivi-install.json"
    assert manifest["files"] == names and manifest["size"] == 3 + 2 + 2 + 5
    assert (manifest["version"], names[0]) == ("1.0.0", "tools/")
    assert names.index("tools/ffmpeg/bin/ffprobe.exe") == names.index("tools/ffmpeg/bin/ffmpeg.exe") + 1
    assert "src-python/声.txt" in names
```

- [ ] **Step 2: Run** `python -m pytest scripts/test_pack_payload.py -q`. Expected: FAIL, no module `pack_payload`.
- [ ] **Step 3: Implement** `pack`: `tarfile.PAX_FORMAT` written through `lzma.open(out, "wb", format=lzma.FORMAT_XZ,
  filters=[{"id": lzma.FILTER_LZMA2, "preset": 6, "dict_size": 128 * 1024 * 1024}])`; order `tools`, `navivi.exe`,
  `src-python`, each sorted; a symlink raises `SystemExit`.
- [ ] **Step 4: Run** the test. Expected: PASS.
- [ ] **Step 5: Commit** `feat: pack the setup payload as one tar.xz stream`

### Task 2: Unpack it in the setup program

**Files:**
- Modify: `setup/Cargo.toml`, `setup/src/payload.rs`, `setup/src/install.rs:130-165`, `setup/src/main.rs` (`:2` comment, `:77-81`, `:241-245`)
- Test: `setup/src/payload.rs` (the existing `mod tests`)

**Interfaces:**
- Consumes: the payload layout of Task 1.
- Produces:
  - `pub struct Manifest { name: String, version: String, exe: String, size: u64, files: Vec<String> }`
  - `pub fn read_manifest(payload: &Payload) -> Result<Manifest, String>` (reads only the first entry)
  - `pub fn planned_names(manifest: &Manifest) -> Result<Vec<String>, String>` (every name passes `safe_join`)
  - `pub fn extract(payload: &Payload, manifest: &Manifest, dest: &Path, progress: impl FnMut(u64, u64, &str)) -> Result<Vec<String>, String>`
  - `Payload::archive()` is removed; `uncompressed_mb` becomes `manifest.size / 1_048_576 + 1`.

- [ ] **Step 1: Change the test helper and write the failing tests.** `fake_setup(dir, files)` builds a tar.xz with the
  manifest first (`size` and `files` computed from `files`), then the footer. Keep every existing test's assertions,
  ported to the signatures above, and add:

```rust
#[test]
fn a_cut_off_payload_is_damaged_not_installed() {
    let dir = temp("cut");
    let exe = fake_setup(&dir, &[("navivi.exe", &"x".repeat(100_000)), ("b.txt", "y")]);
    let mut payload = Payload::find(&exe).unwrap().unwrap();
    payload.len /= 2;
    let result = read_manifest(&payload).and_then(|m| extract(&payload, &m, &dir.join("out"), |_, _, _| {}));
    assert!(result.unwrap_err().contains("damaged"));
}

#[test]
fn an_entry_the_list_does_not_name_or_a_link_stops_the_install() { /* a payload whose list omits "b.txt";
    another with a symlink entry listed: both `extract` calls return Err, and nothing exists outside `dest` */ }

#[test]
fn a_japanese_name_arrives_unchanged() { /* "src-python/声.txt" is written under that name and returned as such */ }
```

  `fake_setup` therefore needs an optional override of the listed names. The existing zip-slip test keeps its seven
  `safe_join` cases; its payload part uses `"../escaped.txt"` as a listed entry.

- [ ] **Step 2: Run** `cargo test` in `setup/`. Expected: FAIL to compile.
- [ ] **Step 3: Implement.** `Cargo.toml`: remove `zip`; `cargo add liblzma --features static` and `cargo add tar
  --no-default-features`. Reader: `tar::Archive::new(liblzma::read::XzDecoder::new(section))`, entries in order. Only
  regular files and folders; each name must be the next one in `manifest.files`; at the end the written list must equal
  it, else `The setup file is damaged: ...`. Decoder and tar errors get the same prefix; file write errors keep
  `write_error`. In `install`, the order stays: manifest, close the running app, save the merged list, extract.
- [ ] **Step 4: Run** `cargo test` in `setup/`. Expected: PASS, including `install.rs`'s update and uninstall tests unchanged.
- [ ] **Step 5: Commit** `feat: the setup program unpacks a tar.xz payload`

### Task 3: Wire the build, measure, document

**Files:**
- Modify: `scripts/build-setup.mjs` (header comment, `[3/4] The payload`), `.agents/CODEMAP.md` ("Custom setup program")

**Interfaces:**
- Consumes: `python scripts/pack_payload.py <stage> <out>`; the footer length is the size of `setup/payload.txz`.

- [ ] **Step 1:** Replace the `tar -a -cf` zip call with the Python script writing `setup/payload.txz`; remove the `tar`
  lookup. Keep signing `navivi.exe` before packing. Add `setup/payload.txz` wherever `payload.zip` is git-ignored.
- [ ] **Step 2:** `npm run build:setup`. Expected: finishes, prints the exe size **under 85 MB**. Over that: check that
  the two FFmpeg programs are adjacent and the dictionary is 128 MB before anything else.
- [ ] **Step 3: Installed files match, without installing.** Add an `#[ignore]` test in `payload.rs` that takes
  `NAVIVI_SETUP_EXE` and `NAVIVI_EXTRACT_TO`, calls `Payload::find`, `read_manifest`, `extract`. Run it with
  `cargo test -- --ignored` into a new scratch folder, then compare every file's SHA-256 with `setup/stage` rebuilt the
  same way, or with `src-tauri/installer-staging/{src-python,tools}` and `src-tauri/target/release/navivi.exe`. Expected: no difference.
- [ ] **Step 4:** Write in the CODEMAP section: the payload is a solid tar.xz, the manifest is first, and big
  near-identical files must stay within 128 MB of each other.
- [ ] **Step 5: Commit** `feat: build the setup program with the smaller payload`

---

## After the tasks (needs the user)

A real fresh install, an update over a copy installed by today's setup program, and an uninstall. They write registry
entries and shortcuts, so ask first, and check whether Navivi is already installed on this PC.
