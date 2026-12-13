# Changelog

[简体中文](CHANGELOG.md)

## [v0.4.0] (2026-12-13)

### Breaking changes

- Remove portable `data/` mode and stop bundling an empty `data/` directory in release packages. For a given OS user, No-Install copies, installer scripts, Scoop, Homebrew, and source runs now all default to `~/.matlab-shell/`, overridable per run with `--data-dir <path>` (rejecting symlinks and Windows reparse points, and failing closed without falling back).
  - **Migrating legacy portable data**: Users already using `~/.matlab-shell/` need no folder move. Users who previously stored data in `data/` beside the program should exit `matlab-shell`, back up the old `data/` folder (and `~/.matlab-shell/` separately if both exist), manually copy the `config.json` and `history.txt` files they want to keep into `~/.matlab-shell/`, and verify the new version before deleting the old program directory.
- Upgrade `config.json` to schema `version: 2` and rename `ui.theme` to `ui.appearance` (`system` / `light` / `dark`). On normal startup, valid `version: 1` files are automatically validated, converted in memory to `version: 2`, and atomically replaced in place (with no backup file). Malformed configs or unknown higher schema versions (`> 2`) fail closed without modifying the file.

### Additions and improvements

- Add `--data-dir <path>`, `--paths`, and `-v` CLI options. `--help`/`-h`, `--version`/`-v`, and `--paths` run before the TTY check in strictly read-only mode, creating no directories, configs, logs, or probe files and never upgrading configs or changing permissions.
- Harden OS permissions and multi-instance safety: create and tighten app-owned directories and sensitive files to `0700`/`0600` on macOS/Linux (never following symlinks); warn on Windows normal startup when `--data-dir` lies outside the user home directory; tolerate concurrent multi-process contention across config atomic writes, command history appends, and 1 MiB rotating logs.
- Update packaging, installers, and CI/Release workflows: drop legacy `dist/` portable-data checks; remove `data/` deletion and unify LF line endings in `install.ps1` and `install.sh`; add Windows ARM64 x64-emulation fallback notice in `install.ps1` and `cp -RP` in `install.sh`; pin all third-party GitHub Actions to 40-char commit SHAs and validate versions plus bilingual changelog extraction in the pre-build release guard.
- Align Chinese and English README, glossary, ADRs, and core documentation, and add a bug report template, cross-platform line-ending rules, and hardened CI/Release permissions and concurrency settings.

## [v0.3.1] (2026-12-03)

### Breaking changes

- A `data/` directory beside the program locks it into portable mode. Startup fails if the directory is unwritable or a link. Before upgrading, quit the program, back up the data, and copy it into a real, writable `data/` directory beside the new program. To switch to installed mode, first move the portable data out of the program directory, then migrate any data you want to keep to `~/.matlab-shell`.

### Fixes and improvements

- Stage and verify local build output beside `dist/` before replacing it, and protect existing portable data.
- Verify release tags, platform assets, and SHA-256 checksums, and test installation and upgrades in isolation.
- Update the installation, upgrade, and troubleshooting docs to clarify data locations and which MATLAB environments were tested.

## [v0.3.0] (2026-12-03)

### Breaking changes

- `msh` now requires an interactive terminal. The positional script argument, `-c`, and `-i` are removed. Use `matlab -batch` for batch jobs. In an interactive session, enter the script name or call `run` at the `>>` prompt.
- Settings now use `config.json`. Installed copies store data in `~/.matlab-shell`, and portable copies use `data/` beside the program. Keep the old folders before upgrading and re-enter the settings you need in the newly generated configuration. If a Windows terminal still launches the old version, remove the old `%LOCALAPPDATA%\matlab-shell\bin` entry from the user `PATH`, then open a new terminal and check `msh --version`.

### Improvements

- Add rotating diagnostic logs and show data, configuration, and log paths in `.info`.
- Use one standalone archive per platform for manual downloads, installer scripts, and package managers.

## [v0.2.1] (2026-11-29)

- Fix intermittent scrolling, toolbar, and editor selection test failures by waiting for the rendered frame or editor state.

## [v0.2.0] (2026-11-29)

- Add a single-terminal layout for files, workspace variables, and commands, with a built-in text editor and light and dark themes.
- Add editor meta-commands, MATLAB syntax highlighting, and editing shortcuts. Saving preserves the source encoding and line endings.
- Extend the minimum supported MATLAB version to R2023b and bundle Python 3.11 in standalone archives.

## [v0.1.1] (2026-11-27)

- Clear the terminal when `clc` is entered directly and keep path completion in sync with the MATLAB session's current folder.
- Harden installer verification and replacement, and add Chinese and English user guides.

## [v0.1.0] (2026-11-27)

- Introduce `msh` with an interactive prompt and one-shot execution. It can start MATLAB or attach to a shared session.
- Add multiline input, completion, command history, and `config.toml`, plus standalone build and distribution support.
