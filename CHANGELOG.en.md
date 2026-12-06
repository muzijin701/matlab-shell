# Changelog

[简体中文](CHANGELOG.md)

## [Unreleased]

- Align the Chinese and English README installation sections, correct the script uninstall paths for macOS and Linux, and complete the bilingual core documentation.
- Add a bug report template and cross-platform line-ending rules.
- Allow manual CI runs, cancel outdated runs for the same ref, and grant read-only permissions by default.
- Serialize releases by tag and generate version-specific release notes in Chinese followed by English from the bilingual changelog.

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
