---
status: accepted
---

# 专注纯 TUI 交互与独立发行版分发

[English](0006-tui-only-and-standalone-distribution.en.md)

`matlab-shell` 移除单次执行模式（`msh <script.m>`、`-c`、`-i`）、旧纯行式 REPL 测试分支，以及 Python 全局包安装渠道（`uv tool`、`pipx`、`pip`）。应用现在仅打开单终端 TUI（要求 TTY），同时保留 `--version`、`--help` 与临时会话启动覆盖参数（`--attach`、`--cd`、`--matlab-root`、`--figure` / `--no-figure`），并仅通过独立**发布压缩包**、包管理器（Scoop、Homebrew）、一键安装脚本和本地源码开发（`uv run`）分发。

## 备选方案

- **保留单次执行模式（`msh <script.m>`、`msh -c`、`msh -i`）**：此前在 [ADR-0004](0004-keep-interactive-panes-in-one-terminal.md) 中保留，但在非交互脚本与 CI 流水线场景下与 MATLAB 自带的 `matlab -batch` 重叠，且迫使项目维护双轨 CLI/TUI 入口、执行器代码与文档。明确取舍：`matlab -batch` 无法接入已打开的**共享会话**，因此移除 `-c` 也一并放弃外部脚本通过 `msh --attach -c "..."` 单次注入命令的能力。
- **将所有 CLI 参数裁剪到仅剩 `--version` / `--help`**：拒绝；`msh --attach [NAME] [--cd]` 在直接接入已打开的 MATLAB 桌面**共享会话**时可省去约 3–5 秒的**托管会话**冷启动，而 `--matlab-root` / `--figure` 提供了无需修改配置即可按次覆盖启动参数的低摩擦手段。
- **继续支持 `uv tool` / `pipx` / `pip` 全局分发**：放弃；为了与同系独立分发项目（`seu-lecture-reserve-http`、`wx-mini-video`）保持一致，避免用户本机 Python 版本与 MATLAB Engine 兼容性冲突，并防止 `site-packages` 安装干扰**便携模式**判定。

## 影响

- 无 TTY 调用会在初始化**数据目录**或启动 MATLAB 之前快速失败，引导用户使用 MATLAB 内置的 `matlab -batch`。
- 移除 `runner.py` 以及内部的 `PromptDriver` / `panels is None` REPL 分支；测试直接驱动 `run_repl` 或 `TerminalPanels`。
- 缺少预构建**发布压缩包**的架构用户通过 `uv sync` / `uv run msh` 从源码运行。
