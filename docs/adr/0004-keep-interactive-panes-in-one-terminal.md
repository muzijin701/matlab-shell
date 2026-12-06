---
status: accepted
---

# 将单终端 TUI 作为唯一交互界面

[English](0004-keep-interactive-panes-in-one-terminal.en.md)

[ADR-0005](0005-use-pane-specific-controls-and-bound-the-command-area.md) 更新了本文描述的面板控件、尺寸与呈现方式。

`msh` 直接在当前终端尺寸内打开交互式面板布局；移除旧的纯行式 REPL 与 `--tui` 参数，使交互体验保持唯一。（[ADR-0006](0006-tui-only-and-standalone-distribution.md) 随后也移除了单次执行模式。）在无 TTY 环境下启动会在初始化**数据目录**或启动 MATLAB 前快速失败，并引导用户改用 MATLAB 内置的 `matlab -batch`。

该布局将**文件面板**、**工作区面板**、**编辑器面板**与**命令区**保持在同一个终端内。在较窄终端下，侧栏通过顶部的可点击标签 `Files | Workspace` 在**文件面板**与**工作区面板**间切换。界面避免使用功能键快捷键（`F2`、`F5`、`F6`）：切换面板依赖鼠标点击与命令（`.open <path>` 将焦点切至**编辑器面板**，`Esc` 返回**命令区**）。

**命令区**采用单一统一焦点与自上而下的流式布局，贴合 MATLAB Command Window 习惯：输出未占满屏幕时，`>> ` 提示符紧跟最新输出下方；占满后，输出在提示符上方滚动。鼠标滚轮与 `PageUp`/`PageDown` 用于浏览输出历史，键入即回到提示符，Tab 补全按需触发（禁用 `complete_while_typing`）。

**编辑器面板**采用无模式设计，仅在**编辑器面板**内部借鉴 Microsoft Edit 与 micro 的现代 CUA 交互习惯（`Ctrl+S` 保存、`Ctrl+W` 或点击 `[×]` / `.close` 关闭、`Ctrl+Z`/`Ctrl+Y` 撤销/重做、`Ctrl+A` 全选、`Ctrl+X`/`Ctrl+V` 剪切/粘贴、`Ctrl+C` 在有选区时复制否则中断 MATLAB、`Ctrl+F` 查找栏、`Shift+方向键` 选择、`Tab`/`Shift+Tab` 缩进、`Esc` 返回**命令区**）。显式保存（`Ctrl+S`、`[Save]` 或 `.save`）保留原文件编码与换行符，显示未保存标记（`●`），并在丢弃未保存修改前给出确认提示。`config.json` 中的 `ui.editing_mode` 仅作用于**命令区**。

**会话**是其工作目录与**工作区**的权威来源。**文件面板**跟随**会话工作目录**，双击或在目录上按 `Enter` 会执行 `cd`。**工作区面板**按对齐列展示变量（名称、维度/类型、预览），支持双击或按 `Enter` 通过 `disp(...)` 查看变量而不覆盖 `ans`。两个面板在每条本地命令执行后（包括执行出错后）都会刷新，并使用 `builtin(...)` 保护查询，避免用户变量遮蔽查询函数。在**共享会话**中，异步轮询（响应正常时约 1 秒一次）会同步 MATLAB 桌面中的变更，忙碌时保持上一次有效状态可见。

## 备选方案

- **单一 TUI 交互模式（已采纳，后由 ADR-0006 更新）**：避免同时维护多套分叉的交互/批处理模式，将无 TTY 自动化交给 MATLAB 自带的 `matlab -batch`。
- **默认保留纯行式 REPL 并以 `--tui` 可选开启**：会将文档、测试与用户心智模型割裂到两套交互界面上。
- **内置无模式 CUA 编辑器面板 vs. 启动外部 `micro` / Microsoft Edit**：`micro` 与 Microsoft Edit 都是全屏独立 TTY 应用；挂起 TUI 启动外部编辑器会在编辑时遮挡**工作区面板**与**命令区**，而在面板内嵌入 PTY 会带来沉重的跨平台复杂度与外部二进制依赖。直接基于 `prompt_toolkit` 实现轻量的无模式 CUA 编辑器即可在不增加任何外部二进制的前提下保持并排工作流。

## 影响

- 交互使用需要 TTY 终端；无 TTY 自动化应使用 `matlab -batch`（参见 [ADR-0006](0006-tui-only-and-standalone-distribution.md)）。
- **编辑器面板**刻意聚焦于轻量的单文件编辑，不提供多标签页、插件、多光标编辑或内置文件创建/删除（用户可通过 `!` Shell 转义或 MATLAB 命令管理文件，并直接按名称或 `run(...)` 运行脚本）。
