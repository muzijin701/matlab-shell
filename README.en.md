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

### Manual download

Download your platform's archive from [GitHub Releases](https://github.com/muzijin701/matlab-shell/releases/latest), extract it completely into a dedicated folder, and run the program from there:

| Platform | Filename ending | Run after extraction |
| --- | --- | --- |
| Windows x64 | `windows-x86_64.zip` | `.\msh.exe` |
| macOS Apple Silicon | `macos-arm64.tar.gz` | `./msh` |
| Linux x64 | `linux-x86_64.tar.gz` | `./msh` |

### One-line scripts (if you don't use a package manager)

These download the same release archive and verify its SHA-256 checksum.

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

- Package-manager and script installs use `~/.matlab-shell`. Portable archives use the `data/` folder beside the program.
- Upgrade through the same channel you installed from. For a portable copy, extract the new version into a new folder, copy your old `data/`, and keep the old folder until you've verified the new copy. Data from `0.2.1` and earlier is not moved automatically. See [upgrading older versions](docs/user-guide.en.md#upgrading-older-versions).
- Enter `.info` at the `>>` prompt to find your active data, configuration, and log paths.
- **Uninstall.** For package-manager installs, run `scoop uninstall muzijin701/matlab-shell` or `brew uninstall matlab-shell`. For one-line script installs, remove `%LOCALAPPDATA%\Programs\matlab-shell` on Windows. On macOS and Linux, remove `~/.local/share/matlab-shell`, `~/.local/bin/msh`, and `~/.local/bin/matlab-shell`. Delete `~/.matlab-shell` as well if you want to remove settings and history. For portable copies, delete the extracted folder.

## FAQ

- **MATLAB not found?** Run `msh --matlab-root "your MATLAB install directory"`.
- **Running a batch job?** `msh` is interactive only. Use MATLAB's own `matlab -batch` for batch jobs.

[User guide and troubleshooting](docs/user-guide.en.md) · [Source setup and development](docs/development.en.md) · [Glossary](GLOSSARY.en.md) · [Changelog](CHANGELOG.en.md) · [MIT License](LICENSE)
