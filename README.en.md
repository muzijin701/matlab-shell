# matlab-shell (`msh`)

[中文](README.md)

Interactive terminal workspace for MATLAB: run commands, inspect variables, and edit files.

## Supported platforms

- Release packages: Windows x64, macOS Apple Silicon (ARM64), and Linux x64.
- Requires a local **MATLAB R2023b or later** installation. Verified on Windows with MATLAB R2026a; earlier MATLAB releases, macOS, and Linux are experimental.
- Release packages include Python. No separate Python installation is needed.

## Install

### Package managers (recommended)

Windows:

```powershell
scoop bucket add muzijin701 https://github.com/muzijin701/scoop-bucket
scoop install muzijin701/matlab-shell
```

macOS / Linux:

```sh
brew tap muzijin701/tap
brew install matlab-shell
```

### Manual download (No-Install Version)

Download your platform's release package from [GitHub Releases](https://github.com/muzijin701/matlab-shell/releases/latest), extract it completely into a dedicated folder, and run the program from there:

| Platform | Filename ending | Run after extraction |
| --- | --- | --- |
| Windows x64 | `windows-x86_64.zip` | `.\msh.exe` |
| macOS Apple Silicon | `macos-arm64.tar.gz` | `./msh` |
| Linux x64 | `linux-x86_64.tar.gz` | `./msh` |

### One-line scripts (if you don't use a package manager)

These download the same release package and verify its SHA-256 checksum. On Windows ARM64, when no native package is published and the OS supports x64 emulation, `install.ps1` prints a notice and falls back to `windows-x86_64.zip`.

```powershell
irm https://raw.githubusercontent.com/muzijin701/matlab-shell/main/install.ps1 | iex
```

```sh
curl -fsSL https://raw.githubusercontent.com/muzijin701/matlab-shell/main/install.sh | sh
```

## First use

1. Open a new terminal after installing and run `msh` (or `matlab-shell`).
2. At the `>>` prompt, enter `1 + 1`. Enter `exit` to quit.
3. To attach to an open MATLAB session, run `matlab.engine.shareEngine` in MATLAB, then `msh --attach` in your terminal.

## Data and upgrades

- **Single Data Directory**: No-Install copies, one-line scripts, package managers, and source runs all share `~/.matlab-shell` (`%USERPROFILE%\.matlab-shell` on Windows) by default. Pass `--data-dir <path>` to override it for a single run.
- **Inspect paths and version**: Run `msh --paths` or `msh -v` from any shell (no interactive TTY required; creates and modifies nothing), or enter `.info` at the `>>` prompt.
- **Upgrades**: Upgrade through your usual channel. Existing `config.json` (`version: 1`) files in `~/.matlab-shell` upgrade automatically in place to `version: 2` on first normal launch. If you previously stored data in a legacy `data/` folder beside the program (`0.3.0`–`0.3.1`) or an earlier release, see [upgrading and migrating older data](docs/user-guide.en.md#upgrading-and-migrating-older-data).
- **Uninstall and data cleanup**: Uninstalling preserves your personal data by default. For package-manager installs, run `scoop uninstall muzijin701/matlab-shell` or `brew uninstall matlab-shell`. For one-line script installs, remove `%LOCALAPPDATA%\Programs\matlab-shell` on Windows, or `~/.local/share/matlab-shell`, `~/.local/bin/msh`, and `~/.local/bin/matlab-shell` on macOS and Linux. For a No-Install copy, delete the extracted folder. To remove personal settings, history, and logs as well, manually delete `~/.matlab-shell`.

## FAQ

- **MATLAB not found?** Run `msh --matlab-root "your MATLAB install directory"`.
- **Running a batch job?** `msh` is interactive only. Use MATLAB's own `matlab -batch` for batch jobs.

[User guide and troubleshooting](docs/user-guide.en.md) · [Source setup and development](docs/development.en.md) · [Glossary](GLOSSARY.en.md) · [Changelog](CHANGELOG.en.md) · [MIT License](LICENSE)
