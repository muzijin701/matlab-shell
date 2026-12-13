---
status: accepted
---

# Single User Data Directory, Configuration Schema v2, and Read-Only Queries

[简体中文](0009-single-user-data-dir-and-config-v2.md)

Supersedes [ADR-0007](0007-two-tier-data-dir-single-config-and-file-logging.en.md)'s two-tier portable/installed Data Directory and `version: 1` schema, as well as [ADR-0008](0008-strict-portable-lock-and-guarded-release.en.md)'s portable-mode lock and `dist/` portable-data check. Retains ADR-0008's guarded release pipeline and sibling-staged atomic `dist/` replacement.

## Decision

1. **Single User Data Directory**: Abolish `<Program Directory>/data/` portable mode. For a given OS user, the **No-Install Version**, one-line scripts, Scoop, Homebrew, and source checkouts all default to `~/.matlab-shell/`, overridden only by `--data-dir <path>` (with no parallel environment variable). Relative paths resolve from the launch working directory; symlinks and Windows reparse points are rejected; invalid or unwritable targets fail closed without falling back to `~/.matlab-shell/`.
2. **Read-Only CLI Queries**: Handle `--help`/`-h`, `--version`/`-v`, and `--paths` (optionally combined with `--data-dir`) before the TTY check, printing to stdout and exiting `0` without creating directories, configs, logs, or write probes, and without upgrading configs or modifying permissions.
3. **Configuration Schema v2 and Automatic In-Place Upgrade**: Keep `config.json`'s `version` as an independent integer bumped to `2`, standardizing appearance under `ui.appearance` (`system` / `light` / `dark`). On normal startup, valid `version: 1` files (with `ui.theme`) are validated, converted in memory to `version: 2`, re-validated, and atomically written in place with no backup file; `version: 2` files are read without rewriting; higher unknown versions fail closed to prevent downgrade overwrites; any read/validation/conversion error leaves the file untouched with recovery guidance.
4. **OS Account Isolation and Multi-Instance Tolerance**: On macOS/Linux, create and tighten app-owned sensitive directories and files to `0700`/`0600` without following symlinks. On Windows, rely on home-directory isolation and emit a non-blocking startup permission warning when `--data-dir` points outside the user's home directory. Because `matlab-shell` allows multiple concurrent instances, config atomic writes, **Command History** appends, and 1 MiB **Application Log** rotation (single `.prev`) tolerate multi-process contention.
5. **Shared Release Packages and Hardened Release Pipeline**: **Release Packages** no longer bundle `data/`, and local builds no longer guard against `data/` in `dist/`. Installers remove `data/` deletion; `install.ps1` prefers native `windows-arm64.zip` on Windows ARM64 and falls back with a notice to `windows-x86_64.zip` when x64 emulation is supported; `install.sh` uses `cp -RP`. Workflows pin all third-party Actions to 40-char commit SHAs and validate versions plus bilingual `CHANGELOG` extraction in the pre-build guard job.

## Consequences

- Moving binaries or switching installation channels preserves settings and history in `~/.matlab-shell/`; users migrating from older portable `data/` folders manually back up and copy needed files into `~/.matlab-shell/`.
- Local builds cleanly replace `dist/`; users should keep personal data outside `dist/`.
