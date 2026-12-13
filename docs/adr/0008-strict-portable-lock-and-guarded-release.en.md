---
status: superseded
superseded_by: 0009-single-user-data-dir-and-config-v2.en.md
---

# Lock Portable Data Resolution and Guard Releases

[简体中文](0008-strict-portable-lock-and-guarded-release.md)

Revise [ADR-0007](0007-two-tier-data-dir-single-config-and-file-logging.en.md): the presence of `<Program Directory>/data` locks resolution to **Portable Mode**. An unsafe or unwritable directory fails closed; only an absent `data/` permits resolution to `~/.matlab-shell`. Release builds and publication use a single guarded GitHub Actions pipeline for tag pushes and manual dispatch.

## Consequences

- Portable Mode never silently falls back to **Installed Mode** when `data/` exists but is unsafe or unwritable.
- The release workflow checks out the selected version tag, verifies its version against `pyproject.toml`, and refuses to overwrite a published GitHub Release. It may remove a stale draft, then directly publishes a public Release with GitHub-generated notes.
- Each platform has one release archive. It is used for portable extraction, package managers, and the one-line scripts; there are no separate installer assets.
- Before publication, each platform must pass an offline install and upgrade against a disposable home. Publication requires the exact platform archive set and rechecks every SHA-256 checksum before attesting the files.
- Release files are the platform archives and merged `SHA256SUMS.txt`. Scoop and Homebrew definitions are updated after publication, not before.

## Local build output

Build and package in a private sibling of the Build Output Directory. Move the completed set into place only after the archive and checksum exist. Updating the previous directory file by file could mix versions or leave a half-written package after a failure.

A successful build replaces the old set instead of accumulating historical packages. A packaging failure leaves the old output intact. During replacement, keep the old directory until the new one is in place; restore it on failure or report the retained backup path if restoration fails. Refuse the replacement if an unpacked copy contains non-empty or linked portable data.
