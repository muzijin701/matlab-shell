# matlab-shell (`msh`)

[中文](README.md)

Run MATLAB commands, inspect variables, and edit files in your terminal without opening MATLAB Desktop.

## Supported platforms

- Release packages: Windows x64, macOS Apple Silicon (ARM64), and Linux x64.
- Requires a local licensed **MATLAB R2023b or later** installation and an interactive terminal. Verified on Windows with MATLAB R2026a; earlier MATLAB releases, macOS, and Linux are experimental.
- Release packages include Python. No separate Python installation is needed.

## Install

**Package managers (recommended)**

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

**Manual download:** Download your platform's archive from [GitHub Releases](https://github.com/muzijin701/matlab-shell/releases/latest), extract it completely, and run `.\msh.exe` (Windows) or `./msh` (macOS / Linux) from the extracted folder.

**One-line scripts (if you don't use a package manager):** These download the same release archive and verify its SHA-256 checksum.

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

## FAQ

- **MATLAB not found?** Run `msh --matlab-root "your MATLAB install directory"`.
- **Running a batch job?** `msh` is interactive only. Use MATLAB's own `matlab -batch` for batch jobs.

[User guide and troubleshooting](docs/user-guide.en.md) · [Source setup and development (Chinese)](docs/development.md) · [Glossary](GLOSSARY.md)
