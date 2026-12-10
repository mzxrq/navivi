# Releasing a Navivi update

Installed copies of Navivi read [`docs/updates/latest.json`](updates/) on `main`. When it names a higher version than the one
running, they offer it, download the setup program from GitHub Releases, check it, and run it.

## Before the first release (once)

1. Make the signing key, outside the repository: `npx tauri signer generate -w C:\Users\<you>\navivi-update.key`
2. Copy the contents of `navivi-update.key.pub` into `src-tauri/update-key.pub` and commit it. *(Already done.)*
3. Back up `navivi-update.key` and its password somewhere off the PC.

**Never lose or share the private key.** Without it, installed copies cannot be updated and everyone has to reinstall by hand.
A new key does not help them: they only trust the old one.

## Each release

Use PowerShell in the repository folder. Replace `1.0.1` with the new version.

1. **Raise the version** in `src-tauri/tauri.conf.json`. It must be higher than the last release.
2. **Commit and merge** everything that belongs in the release into `main`.
3. **Build and sign:**
   ```powershell
   $env:NAVIVI_UPDATE_KEY = "C:\Users\<you>\navivi-update.key"
   $env:TAURI_SIGNING_PRIVATE_KEY_PASSWORD = "<password>"
   $env:NAVIVI_UPDATE_NOTES = "What changed, as users will read it."
   npm run build:setup
   ```
   This makes `setup/dist/Navivi-Setup-1.0.1.exe` and rewrites `docs/updates/latest.json`.
   Check the build output for `!` warnings (for example, a bundled voice that is missing).
4. **Try the setup program** on your PC before publishing it.
5. **Upload it** to a release tagged `v1.0.1`:
   ```powershell
   gh release create v1.0.1 setup/dist/Navivi-Setup-1.0.1.exe -R mzxrq/navivi --title "Navivi 1.0.1" --notes "What changed."
   ```
6. **Only then publish the manifest:** commit `docs/updates/latest.json` and get it onto `main`.

The order matters: if `latest.json` arrives first, users are offered a download that does not exist yet.

Do not rebuild after uploading. A new build has a different checksum, so the uploaded file would no longer match
`latest.json`. If you must rebuild, upload the new exe again.

## What users see

- Navivi checks a few seconds after starting, at most once a day. **Settings > About > Check for updates** checks at once.
- An **Update** button appears in the title bar. The dialog offers **Update now**, **Later** or **Skip this version**.
- After the download, **Restart & Update** closes Navivi, installs, and opens it again. Unsaved changes are asked about
  first, and it waits while a render or installation is running.
- If the release changed `requirements-runtime.txt`, the first start shows **Finish the update** and needs internet.
- Projects, settings, downloaded models and add-ons are kept.

Only copies installed with `Navivi-Setup` that already contain the updater can update themselves. Older copies need the new
setup program run by hand once.

## If something goes wrong

| Problem | What to do |
|---|---|
| No update is offered | Check that `latest.json` on `main` has the higher version (GitHub can take a few minutes to serve it). |
| "The download is not signed by Navivi" or "does not match its checksum" | The uploaded exe is not the one `latest.json` was made from. Upload that exe again. |
| The app closed but did not update | Read `%LOCALAPPDATA%\navivi\logs\update.log`. |
| A bad version was published | Restore the previous `latest.json` to stop new downloads. Copies that already updated cannot go back, so release a higher version with the fix. |
