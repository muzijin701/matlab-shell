[English](README.en.md)

# matlab-shell (`msh`)

基于 `uv` + Python 的终端交互式 MATLAB 工作台（TUI），让你直接在 Windows Terminal、macOS Terminal 或 Linux Shell 中获得 `>>` 交互式体验，无需打开完整的 MATLAB Desktop 桌面。

详细说明请参阅 **[用户使用指南](docs/user-guide.md)**（[English Guide](docs/user-guide.en.md)）。

## 环境要求

- 本地已安装并激活 **MATLAB R2023b 或更高版本**（目前已在 **Windows + MATLAB R2026a** 完成真机验证；**R2023b–R2025b** 及 Linux / macOS 为基于相同引擎目录布局的实验性支持，尚未真机实测）
- 源码开发需按目标 MATLAB 版本匹配 Python（`R2023b–R2024a` 最高 **3.11**、`R2024b–R2025b` 最高 **3.12**、`R2026a` 支持 **3.11–3.13**，跨版本统一推荐 **3.11**）与 [`uv`](https://docs.astral.sh/uv/)；独立安装包内置 Python 3.11 运行时，无需单独安装 Python

## 安装方式

### 1. 包管理器（推荐）

- **Windows (Scoop)**：
  ```powershell
  scoop bucket add muzijin701 https://github.com/muzijin701/scoop-bucket
  scoop install muzijin701/matlab-shell
  ```
- **macOS / Linux (Homebrew)**：
  ```sh
  brew tap muzijin701/tap
  brew install matlab-shell
  ```

### 2. 一键安装脚本

- **Windows (PowerShell)**：
  ```powershell
  irm https://raw.githubusercontent.com/muzijin701/matlab-shell/main/install.ps1 | iex
  ```
- **macOS / Linux**：
  ```sh
  curl -fsSL https://raw.githubusercontent.com/muzijin701/matlab-shell/main/install.sh | sh
  ```

### 3. GitHub Releases 独立压缩包

从 [Releases](https://github.com/muzijin701/matlab-shell/releases) 下载对应平台压缩包（当前提供 `windows-x86_64`、`linux-x86_64`、`macos-arm64`；其他架构可从源码运行）并解压，将解压目录加入 `PATH` 即可直接使用 `msh` / `matlab-shell`。

### 4. 从源码运行

```powershell
git clone https://github.com/muzijin701/matlab-shell.git
cd matlab-shell
uv sync
uv run msh
```

`msh` 仅提供交互式终端界面，必须在真实终端中运行。无交互脚本请使用 MATLAB 自带的 `matlab -batch`。

## 常用用法

```powershell
# 进入交互式终端面板界面（自动启动 Managed Session 并同步当前目录）
msh

# 接入已打开的 Shared Session（需先在 MATLAB 执行 matlab.engine.shareEngine）
msh --attach
msh --attach MySession --cd

# 指定 MATLAB 根目录 / 控制原生 Figure 窗口
msh --matlab-root "C:\Program Files\MATLAB\R2026a" --no-figure
msh --figure
```

### 交互模式功能

- **同屏多面板布局**。左侧用鼠标浏览目录和 Workspace，双击变量查看完整值。右侧为流式命令区，可用滚轮或 `PageUp` / `PageDown` 翻看输出。窄屏点击 `Files | Workspace` 切换侧栏。
- **内置编辑器**。双击现有纯文本文件（≤ 2 MB）或输入 `.open` 打开（支持相对路径无引号补全）。工具栏提供扁平化 `Save`、`Find`、`Edit ▾`、`Close` 按钮，支持 `micro` 风格单文件快捷键（`Ctrl+S`/`Q`/`W`/`Z`/`Y`/`X`/`C`/`V`/`A`/`F`/`N`/`P`/`K`/`D`/`L`、`Alt+↑`/`↓`、`Alt+/` 注释、`Ctrl+Home`/`End`）。`.m` 文件及命令输入和回显按高对比度深/浅双主题 MATLAB 语法高亮，保存保留原编码和换行符。
- **多行自动续行**：括号未闭合、行尾 `...`、未配对代码块（`if`/`for`/`while`/`switch`/`try`/`function`/`classdef` 缺 `end`）自动续行（输入区显示 `... `），支持 `Alt+Enter` 手动换行。
- **分层 Tab 补全**：`.` 开头补全 Meta-Command；引号内、`.open` 后或 `!` 后补全本地路径；代码区补全当前 Workspace 变量、本地 `.m` 文件名与常用关键字，并实时跟随 `cd` 目录变化。
- **Meta-Command 与本地拦截命令**：`.help`、`.sessions`、`.attach [name]`、`.vars`、`.open <path>`、`.save`、`.close`、`.info`（含当前数据目录、配置与日志路径）、`.exit`；独立输入的 `clc` 清空本地屏幕（在 Shared Session 中同步清空外部 MATLAB Desktop），`exit` / `quit` 安全退出或断开连接。
- **历史、中断与主题切换**。按 `↑` 或 `Ctrl+R` 查找跨会话历史。计算中可点击底部 `Interrupt`，或在命令区按 `Ctrl+C`。空白命令输入时按 `Ctrl+D` 或输入 `exit` 退出；点击状态栏右侧 `Auto` / `Light` / `Dark` 可即时切换外观。

## 数据目录、配置与日志

`matlab-shell` 将只读的**程序目录**与用户的**数据目录**分离，首次启动会在数据目录自动生成 `config.json` 与命令历史（不再使用旧版 `config.toml` / `appearance.json`）：

- **便携模式（优先）**：GitHub Releases 独立压缩包内置空 `data/` 目录，解压即可整包随拷随走。只要程序目录旁存在 `data/`，就会锁定便携模式；若该目录不安全或不可写，程序会启动失败而不会回退至用户目录。源码运行时在仓库根目录手动创建 `data/` 也可进入便携模式。
- **安装模式**：Scoop、Homebrew 与一键安装脚本会移除内置 `data/`（Windows 默认装在 `%LOCALAPPDATA%\Programs\matlab-shell`，macOS / Linux 默认装在 `~/.local/share/matlab-shell` 并软链到 `~/.local/bin`），数据统一存放于 `~/.matlab-shell`（Windows：`%USERPROFILE%\.matlab-shell`）。

> [!NOTE]
> 从 `0.2.1` 及更早版本升级时：**不兼容且不自动迁移**旧版 `config.toml`、`appearance.json` 与旧系统标准目录（`%APPDATA%\matlab-shell`、`%LOCALAPPDATA%\matlab-shell`、`~/Library/Application Support/matlab-shell`、`~/.config/matlab-shell`、`~/.local/share/matlab-shell`）中的历史数据。若曾在 Windows 上通过旧版 `install.ps1` 安装过，请手动从用户 `PATH` 移除旧的 `%LOCALAPPDATA%\matlab-shell\bin` 并清理旧目录，以确保 `msh` 命中新版程序目录。

配置示例（所有字段均可省略；在界面切换主题会自动原子写回 `ui.theme`）：

```json
{
  "version": 1,
  "matlab": {
    "root": "C:\\Program Files\\MATLAB\\R2026a",
    "no_figure": false
  },
  "ui": {
    "theme": "system",
    "editing_mode": "emacs"
  },
  "logging": {
    "level": "info"
  }
}
```

查找 MATLAB 的优先级：`--matlab-root` > `MATLAB_SHELL_ROOT` / `MATLAB_ROOT` > `config.json`（`matlab.root`） > `PATH` > 系统默认安装目录 / Windows 注册表。诊断日志仅写入数据目录的 `logs/app.log`（超过 1 MiB 轮换为单份 `app.log.prev`，支持通过 `logging.level` 或环境变量 `MATLAB_SHELL_LOG_LEVEL` 设为 `debug` / `info` / `warning` / `error`），不会输出到终端，也绝不记录 MATLAB 代码、执行输出、工作区变量值或编辑器文件内容。

## 本地开发与构建

```powershell
uv sync
uv run pytest -m "not matlab" -v
uv run pytest -m matlab -v           # 需要本机安装 MATLAB R2023b+
uv run python scripts/build_release.py
```

## 协作约定

- 术语与架构决策见 [`GLOSSARY.md`](GLOSSARY.md) 与 `docs/adr/`。
- Issue 与规格跟踪约定见 [`AGENTS.md`](AGENTS.md) 与 `docs/agents/`。
