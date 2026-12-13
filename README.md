# matlab-shell (`msh`)

[English](README.en.md)

在终端里交互式运行 MATLAB 代码、查看工作区变量和编辑文件。

## 支持的平台

- 发布包：Windows x64、macOS Apple Silicon（ARM64）、Linux x64。
- 需要本机已安装 **MATLAB R2023b 或更新版本**。已在 Windows + MATLAB R2026a 实测；较早版本及 macOS、Linux 为实验性支持。
- 发布包自带 Python，不用另装。

## 安装

### 包管理器（推荐）

Windows：

```powershell
scoop bucket add muzijin701 https://github.com/muzijin701/scoop-bucket
scoop install muzijin701/matlab-shell
```

macOS / Linux：

```sh
brew tap muzijin701/tap
brew install matlab-shell
```

### 手动下载（免安装版）

从 [GitHub Releases](https://github.com/muzijin701/matlab-shell/releases/latest) 下载对应平台的发布包，完整解压到单独目录，在解压目录运行对应程序：

| 平台 | 文件名结尾 | 解压后运行 |
| --- | --- | --- |
| Windows x64 | `windows-x86_64.zip` | `.\msh.exe` |
| macOS Apple 芯片 | `macos-arm64.tar.gz` | `./msh` |
| Linux x64 | `linux-x86_64.tar.gz` | `./msh` |

### 一键脚本（没有包管理器时）

脚本下载同一发布包并校验 SHA-256。Windows ARM64 如无原生包且系统支持 x64 模拟，将提示并自动改用 `windows-x86_64.zip`。

```powershell
irm https://raw.githubusercontent.com/muzijin701/matlab-shell/main/install.ps1 | iex
```

```sh
curl -fsSL https://raw.githubusercontent.com/muzijin701/matlab-shell/main/install.sh | sh
```

## 第一次使用

1. 安装后打开一个新终端，运行 `msh`（也可用 `matlab-shell`）。
2. 等 `>>` 出现后输入 `1 + 1`，回车。输入 `exit` 退出。
3. 要连接已打开的 MATLAB，先在 MATLAB 中运行 `matlab.engine.shareEngine`，再在终端运行 `msh --attach`。

## 数据与升级

- **统一数据目录**：免安装版、一键脚本、包管理器和源码运行默认都使用 `~/.matlab-shell`（Windows 为 `%USERPROFILE%\.matlab-shell`），可通过 `--data-dir <路径>` 为单次运行指定其他目录。
- **查询位置与版本**：随时可在终端运行 `msh --paths`、`msh -v`（无需交互终端，也不会创建或修改文件），或在界面 `>>` 输入 `.info` 查看当前路径。
- **升级**：沿用原有渠道更新程序即可。已在 `~/.matlab-shell` 中的旧版 `config.json`（`version: 1`）会在首次正常启动时自动原地升级为 `version: 2`。若此前使用旧版程序旁的 `data/`（`0.3.0`–`0.3.1`）或更早版本，见[旧版迁移说明](docs/user-guide.md#升级与旧数据迁移)。
- **卸载与清理数据**：卸载软件默认保留个人数据。包管理器版运行 `scoop uninstall muzijin701/matlab-shell` 或 `brew uninstall matlab-shell`；一键脚本版在 Windows 删除 `%LOCALAPPDATA%\Programs\matlab-shell`，在 macOS / Linux 删除 `~/.local/share/matlab-shell`、`~/.local/bin/msh` 和 `~/.local/bin/matlab-shell`；免安装版直接删除解压目录。如需彻底清除个人配置、历史与日志，再手动删除 `~/.matlab-shell`。

## 常见问题

- **找不到 MATLAB？** 用 `msh --matlab-root "MATLAB 安装目录"` 指定根目录。
- **要批量运行脚本？** `msh` 仅用于交互式终端。批处理用 MATLAB 自带的 `matlab -batch`。

[详细使用与排错](docs/user-guide.md) · [源码运行与开发](docs/development.md) · [术语](GLOSSARY.md) · [更新日志](CHANGELOG.md) · [MIT 许可证](LICENSE)
