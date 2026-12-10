# Add-on catalog ("Browse" add-ons): design

Date: 2026-12-10. Status: **draft, waiting for approval**. Builds on `docs/ADDON_PLAN.md`.

## Intent

Let a user pick an add-on from a list inside the app and install it, instead of being sent a `.nvaddon` file.
Only the Navivi team publishes for now.

This narrows one line of the add-on plan ("no online store before there are add-ons to put in it"): it is a list and
a download, not a store.

## Goals and limits

- Goals: browse, install and update team add-ons from Settings > Add-ons. A new add-on needs no app release.
- Not included: outside publishers, accounts, ratings, payment, a server, automatic updates, search.
- Must not: run any add-on code before the user confirms and switches it on; touch built-in code; stop a running job;
  change how "Install from file" or any video looks.

## Approaches

| Approach | Trade-off | |
|---|---|---|
| Static `index.json` and release files on GitHub | No server to run; publishing is a pull request | **Picked** |
| Catalog shipped inside the app | Simplest, but a new add-on needs an app release | Rejected |
| Own backend service | Accounts and statistics, but hosting and upkeep | Rejected: nobody needs them yet |

## Design

### Catalog repo

Changed 2026-12-10: the index is now `docs/addons/index.json` and the files are releases of `mzxrq/navivi`. The text below is the first design.

A public repo, `AnpTeam/navivi-addons`, apart from the app (my call: add-on releases stay out of the app's releases).
It holds `index.json` on `main`, and each `.nvaddon` (built with `docs/addons/pack.py`) as a release asset.

```json
{"addons": [{
  "id": "seaside-theme", "name": {"en": "Seaside", "ja": "海辺"}, "description": {"en": "...", "ja": "..."},
  "kind": "theme", "version": "1.0.0", "api": 1,
  "url": "https://github.com/AnpTeam/navivi-addons/releases/download/seaside-theme-1.0.0/seaside-theme.nvaddon",
  "sha256": "..."
}]}
```

A published file is never replaced: a change gets a new version and a new asset.

### Python (`services/addons/catalog.py`, standard library only)

- `addon_catalog {lang}`: fetches the index (fixed https address, 10 s timeout, 1 MB limit) and returns the entries
  with a state: `install`, `installed` or `update` (numeric version comparison). Left out: an unsupported `api`, a
  malformed entry, and a code add-on whose id belongs to a built-in.
- `addon_install_catalog {id, confirmCode}`: fetches the index again and takes the address and hash **from it**, never
  from the frontend. Downloads to a temp file (address must start with the repo's release path; stops at
  `install.MAX_BYTES`), checks the sha256, then installs through `install.py`. The address check is on the index's
  `url` only: GitHub redirects release downloads to its asset host, which is expected; the sha256 guards the file.
  A version that is not plain numbers counts as `update` whenever it differs from the installed one.
- `install()` gets an optional expected id, so an archive cannot install under a different id from its catalog entry.
- Whether it runs code is read from the archive's own manifest, as today. The catalog is not trusted for that.

Both modes join `READ_ONLY_MODES` (`src/services/sidecar.ts`) and `UTILITY_MODES` (`commands/python.rs`), so a download
does not stop a running job.

### Screen (`AddonsTab.tsx`)

A "Browse" section under the installed add-ons: name, description, version, and an Install or Update button, in the
existing Section/Row style. It loads when the tab opens. Offline, that section shows one line saying the list could not
be loaded; the rest of the tab works. The existing "This add-on runs code" dialog is reused. New strings get Japanese
translations.

An updated code add-on is switched off until the user switches it on again (today's rule, kept). The row says so.

### Trust

Downloads use HTTPS from one fixed repo, and the hash catches a broken or swapped file. **There is no signature**: whoever
can write to that repo can offer code to users. So the repo needs two-factor sign-in for the team and a protected `main`.

Signing the index (a key built into the app) becomes required before anyone outside the team can publish, or if the
index moves off GitHub. It needs a crypto library, which is why it is not in this version. Outside publishing also needs
the missing test of add-on plan rule 7.

### What may be listed

Only kinds that work today: theme, card style, component, voice, clip effect, and storyboards that replace walk, map or
course (a new storyboard id cannot be chosen by a project yet). Not scene, script writer or importer. An add-on can use
only libraries the app already has, or run its own local server.

## Tests

`tests/addons/test_catalog.py`, with the fetch faked: wrong hash, address outside the release path, too large, id
mismatch, newer `api`, version states, and a code add-on refused without confirmation. Nothing needs the network.

## Left to the implementer

Exact wording, row layout details, and the temp file handling.
