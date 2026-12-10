# Smaller setup download: design

Date: 2026-12-10. Status: **draft, waiting for approval**.

## Intent

Make Navivi's setup program (`Navivi-Setup-<version>.exe`) a much smaller download. First step toward a lightweight
base app.

Measured on 2026-12-10 from the current staged files: the setup exe is 138 MB. The same files (332 MB unpacked) packed
as one solid xz stream come to 76 MB. That was a test script, not a built setup program.

## Goals and limits

- Goal: a setup exe under 85 MB with the same installed files.
- Not included: a smaller installed size, removing or downloading anything later, the older NSIS installer.
- Must not change: where files go, what update and uninstall remove, signing, the command-line flags, the setup screens.
- Must still start on a clean PC (no Visual C++ runtime).

## Why the zip is large

A zip compresses each file alone. `ffmpeg.exe` and `ffprobe.exe` (105 MB each) are nearly the same program, so they
are stored twice. One solid stream with a large dictionary stores the shared part once.

## Approaches

| Approach | Trade-off | |
|---|---|---|
| One solid `tar.xz` stream | Smallest; the setup program needs a decoder, and files must be read in order | **Picked** |
| Zip with stronger per-file compression | Small change, but cannot join the two FFmpeg programs | Rejected |
| A shared FFmpeg build | No setup change, but measured 197 to 242 MB unpacked against 202 MB now | Rejected |

## Design

**Packing (`scripts/build-setup.mjs` and a small Python script it runs).** The payload becomes a tar compressed with
LZMA2, dictionary 128 MB. Python's standard library does this; the build already needs Python. The first entry is
`.navivi-install.json`, which now also lists every entry and the total size. `tools/` follows, with `ffmpeg.exe` and
`ffprobe.exe` next to each other (they must stay within one dictionary of each other).

**Unpacking (`setup/src/payload.rs`, `install.rs`).** The footer and the signed-exe handling stay. The setup program
reads the first entry for the name, version, file list and size, so it can still save the list before copying and show
progress, without decompressing twice. Then it writes the entries in order. The unsafe-path check applies to the list
and to each entry; an entry that is not in the list, or is a link, stops the install.

**Dependencies.** The setup program gains an xz decoder and a tar reader, both compiled in. `zip` is removed.

**Cost to the user.** Installing needs about 130 MB more memory for a short time. The build takes a few minutes longer.

**Errors.** A damaged or cut-off setup file gives the existing "The setup file is damaged" message. A file in use gives
today's message.

## Checks

- The tests in `payload.rs` move to the new format and keep their cases: signed exe, plain exe, unsafe paths, planned
  list equals written list, progress. Added: a cut-off payload, and an entry missing from the list.
- `npm run build:setup`, then record the exe size.
- In a scratch folder: a fresh install, then an install over a copy made by the current (zip) setup program, which must
  remove files that are gone and keep the user's, then uninstall.
- The installed files are byte-identical to the staged ones.

## Left to the implementer

The decoder crate, the progress granularity, and the packing script's name.
