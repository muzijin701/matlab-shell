---
status: superseded
superseded_by: 0009-single-user-data-dir-and-config-v2.md
---

# 采用两级数据目录、单一 `config.json` 与纯文件轮转日志

[English](0007-two-tier-data-dir-single-config-and-file-logging.en.md)

`matlab-shell` 用单一的两级**数据目录**（**便携模式** `<程序目录>/data` → **安装模式** `~/.matlab-shell`）取代按操作系统拆分的配置/数据目录（`%APPDATA%`、`%LOCALAPPDATA%`、`~/Library/Application Support`、`XDG_*`），将 `config.toml` 与 `appearance.json` 收拢为单一版本化的 `config.json`（`version: 1`），并在 `<数据目录>/logs/app.log` 下新增纯文件轮转诊断日志。

## 备选方案

- **沿用系统标准目录并编写旧数据自动迁移**：拒绝；将 `config.toml` 与 `history.txt` / `appearance.json` 分散在不同系统目录会增加用户备份与便携压缩包/U 盘部署成本，而兄弟工具（`seu-lecture-reserve-http`、`wx-mini-video`）统一采用 `data/` 与 `~/.<app>`，并对旧目录布局采用干净替换而非编写迁移代码。
- **保留 `config.toml` 并引入第三方 TOML 写入库（`tomlkit`）或 `pydantic`**：拒绝；标准库 `tomllib` 只读，为一个小型配置结构引入 `tomlkit` 或 `pydantic`（`pydantic-core`）会增大 PyInstaller 打包体积与冷启动开销，而标准库 `json` + `dataclasses` 即可在零新增依赖下完成严格的重复键/未知键校验与原子主题写回。
- **引入第三方日志库（`loguru`、`structlog`）或向终端 `stderr` 输出日志**：拒绝；终端 `stderr` 输出会破坏 `prompt_toolkit` 全屏渲染，额外日志依赖也会增加打包负担；Python 标准库 `logging` 配合惰性、防符号链接的单备份 `.prev` 处理器（`1 MiB` 上限）即可将体积保持在最低水平。

## 影响

- 若既无可用的可写 `<程序目录>/data` 也无可用的可写 `~/.matlab-shell`，`matlab-shell` 快速失败而不会回退到操作系统标准路径。非冻结源码检出仅在存在 `pyproject.toml` 时进入**便携模式**（且绝不会在 `site-packages` 中启用）。
- 独立**发布压缩包**内置空 `data/` 目录，使解压即默认进入**便携模式**；`install.ps1`、`install.sh`、Scoop 与 Homebrew 在安装时移除 `data/`，使安装版将**程序目录**与 `~/.matlab-shell` 分离。
- `config.json`（含 `matlab`、`ui`、`logging` 分组）在首次运行时自动创建，文件损坏时快速失败而不覆盖，在 TUI 中切换主题时原子写回。旧版 `config.toml` 与 `appearance.json` 将被忽略，不做自动迁移。
- 日志永不写入 `stdout`/`stderr`，也永不记录用户的 MATLAB 代码、求值输出、**工作区**变量值或**编辑器面板**文件内容。
