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

### 手动下载

从 [GitHub Releases](https://github.com/muzijin701/matlab-shell/releases/latest) 下载对应平台的压缩包，完整解压到单独目录，在解压目录运行对应程序：

| 平台 | 文件名结尾 | 解压后运行 |
| --- | --- | --- |
| Windows x64 | `windows-x86_64.zip` | `.\msh.exe` |
| macOS Apple 芯片 | `macos-arm64.tar.gz` | `./msh` |
| Linux x64 | `linux-x86_64.tar.gz` | `./msh` |

### 一键脚本（没有包管理器时）

脚本下载同一发布包并校验 SHA-256。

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

- 包管理器和脚本安装版使用 `~/.matlab-shell`，手动解压的便携版使用程序旁的 `data/`。
- 升级时用原来的安装方式。便携版先解压新版到新目录，再复制旧 `data/`，确认数据可用之前保留旧目录。旧版（`0.2.1` 及更早）的数据不会自动搬迁，见[旧版迁移说明](docs/user-guide.md#升级旧版本)。
- 在 `>>` 输入 `.info` 可查看当前数据、配置和日志的位置。
- **卸载**。包管理器版运行 `scoop uninstall muzijin701/matlab-shell` 或 `brew uninstall matlab-shell`。一键脚本版在 Windows 删除 `%LOCALAPPDATA%\Programs\matlab-shell`，在 macOS / Linux 删除 `~/.local/share/matlab-shell`、`~/.local/bin/msh` 和 `~/.local/bin/matlab-shell`。如需清除配置和历史，再删除 `~/.matlab-shell`。便携版直接删除解压目录即可。

## 常见问题

- **找不到 MATLAB？** 用 `msh --matlab-root "MATLAB 安装目录"` 指定根目录。
- **要批量运行脚本？** `msh` 仅用于交互式终端。批处理用 MATLAB 自带的 `matlab -batch`。

[详细使用与排错](docs/user-guide.md) · [源码运行与开发](docs/development.md) · [术语](GLOSSARY.md) · [更新日志](CHANGELOG.md) · [MIT 许可证](LICENSE)
