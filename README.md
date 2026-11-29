[English](README.en.md)

# matlab-shell (`msh`)

基于 `uv` + Python 的终端交互式 MATLAB CLI 工具，让你直接在 Windows Terminal、macOS Terminal 或 Linux Shell 中获得 `>>` 交互式体验与脚本单次执行能力，无需打开完整的 MATLAB Desktop 桌面。

详细说明请参阅 **[用户使用指南](docs/user-guide.md)**（[English Guide](docs/user-guide.en.md)）。

## 环境要求

- 本地已安装并激活 **MATLAB R2023b 或更高版本**（目前已在 **Windows + MATLAB R2026a** 完成真机验证；**R2023b–R2025b** 及 Linux / macOS 为基于相同引擎目录布局的实验性支持，尚未真机实测）
- 源码/Python 工具链安装需按目标 MATLAB 版本匹配 Python（`R2023b–R2024a` 最高 **3.11**、`R2024b–R2025b` 最高 **3.12**、`R2026a` 支持 **3.11–3.13**，跨版本统一推荐 **3.11**）与 [`uv`](https://docs.astral.sh/uv/)；独立安装包内置 Python 3.11 运行时，无需单独安装 Python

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

从 [Releases](https://github.com/muzijin701/matlab-shell/releases) 下载对应平台压缩包（当前提供 `windows-x86_64`、`linux-x86_64`、`macos-arm64`；其他架构请用下方 Python 工具链安装）并解压，将解压目录加入 `PATH` 即可直接使用 `msh` / `matlab-shell`。

### 4. Python 工具链安装

```powershell
uv tool install --python 3.11 git+https://github.com/muzijin701/matlab-shell.git
# 或使用 pipx / pip
pipx install --python 3.11 git+https://github.com/muzijin701/matlab-shell.git
```

## 常用用法

```powershell
# 进入交互式终端面板界面（自动启动 Managed Session 并同步当前目录）
msh

# 单次执行（One-Shot Execution），适合脚本或管道重定向
msh demo.m
msh -c "disp(1 + 1)"

# 执行脚本后留在交互界面继续查看 Workspace
msh -i demo.m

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
- **Meta-Command 与本地拦截命令**：`.help`、`.sessions`、`.attach [name]`、`.vars`、`.open <path>`、`.save`、`.close`、`.info`、`.exit`；独立输入的 `clc` 清空本地屏幕（在 Shared Session 中同步清空外部 MATLAB Desktop），`exit` / `quit` 安全退出或断开连接。
- **历史、中断与主题切换**。按 `↑` 或 `Ctrl+R` 查找跨会话历史。计算中可点击底部 `Interrupt`，或在命令区按 `Ctrl+C`。空白命令输入时按 `Ctrl+D` 或输入 `exit` 退出；点击状态栏右侧 `Auto` / `Light` / `Dark` 可即时切换外观。

## 可选配置文件（`config.toml`）

零配置即可开箱使用。如需固化偏好，可在用户配置目录创建 `config.toml`（Windows：`%APPDATA%\matlab-shell\config.toml`；macOS：`~/Library/Application Support/matlab-shell/config.toml`；Linux：`~/.config/matlab-shell/config.toml`）：

```toml
matlab_root = "C:\\Program Files\\MATLAB\\R2026a"
editing_mode = "emacs" # 或 "vi"
no_figure = false
theme = "system" # "system"（跟随系统，默认）、"light" 或 "dark"
```

发现优先级：`--matlab-root` > `MATLAB_SHELL_ROOT` / `MATLAB_ROOT` > `config.toml` > `PATH` > 系统默认安装目录 / Windows 注册表。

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
