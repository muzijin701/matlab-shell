---
status: accepted
---

# Lock Portable Data Resolution and Guard Releases

Revise [ADR-0007](0007-two-tier-data-dir-single-config-and-file-logging.md): the presence of `<Program Directory>/data` locks resolution to **Portable Mode**. An unsafe or unwritable directory fails closed; only an absent `data/` permits resolution to `~/.matlab-shell`. Release builds and publication use a single guarded GitHub Actions pipeline for tag pushes and manual dispatch.

## Consequences

- Portable Mode never silently falls back to **Installed Mode** when `data/` exists but is unsafe or unwritable.
- The release workflow checks out the selected version tag, verifies its version against `pyproject.toml`, and refuses to overwrite a published GitHub Release. It may remove a stale draft, then directly publishes a public Release with GitHub-generated notes.
- Releases contain only platform archives and merged `SHA256SUMS.txt`; install scripts are not attached as Release assets. Build provenance remains attested.
