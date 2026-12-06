---
status: accepted
---

# 按面板分工控件并约束命令区高度

[English](0005-use-pane-specific-controls-and-bound-the-command-area.en.md)

[ADR-0004](0004-keep-interactive-panes-in-one-terminal.md) 确立的单终端布局服务于三类工作流。**命令区**保留熟悉的命令行快捷键；**文件面板**与**工作区面板**使用鼠标操作，并在适用处提供等效的 MATLAB 语句或**点号命令**。这样既保留了命令行肌肉记忆，又让导航与查看操作在屏幕上直观可见。

在**命令区**中，`Enter` 执行完整语句或对未完成语句自动续行，`Alt+Enter` 插入换行，`Tab` 触发补全。上下方向键从**命令历史**回溯命令，`Ctrl+R` 搜索历史。`PageUp` 与 `PageDown` 滚动**命令输出**。`Ctrl+C` 在空闲时清空输入，或在 MATLAB 运行期间请求中断。输入为空时 `Ctrl+D` 退出。

内置**编辑器面板**保持无模式单文件编辑定位。顶部边框下方专设 1 行工具栏，以无框扁平色块按钮提供 `Save`、`Find`、`Edit ▾`、`Close`，并排显示文件名及编码/换行符摘要；点击 `Edit ▾` 会在工具栏正下方展开不遮挡正文的自动换行操作栏（按渲染行数预留高度），而不是浮在第一行之上。单文件编辑手势借鉴 [micro](https://github.com/micro-editor/micro#usage)（`Ctrl+S` 保存、`Ctrl+Q`/`Ctrl+W` 关闭、`Ctrl+Z`/`Ctrl+Y` 撤销/重做、`Ctrl+X`/`Ctrl+C`/`Ctrl+V`/`Ctrl+A`、`Ctrl+K` 剪切整行、`Ctrl+D` 复制当前行或选区、`Ctrl+F`/`Ctrl+N`/`Ctrl+P` 查找及保留查询词的下一个/上一个匹配、`Ctrl+L` 行内跳转行号栏、`Alt+Up`/`Alt+Down` 上下移动行、`Ctrl+Home`/`Ctrl+End`、`Ctrl+Shift+Left/Right` 按词选择、`Alt+/` 按扩展名切换注释、`Tab`/`Shift+Tab` 缩进/反缩进），菜单与快捷键映射参考 [Microsoft Edit](https://learn.microsoft.com/en-us/windows/edit/#features)；刻意排除 `micro` 的多标签、分屏与内置命令栏绑定（`Ctrl+T`、`Ctrl+E`、`Ctrl+B`、`Ctrl+\`），因为**编辑器面板**仅面向单文件，而命令执行已由**命令区**承担。[Helix 的选择器](https://docs.helix-editor.com/pickers.html)保留为后续导航功能（如从 MATLAB 输出跳转到文件与行号）的参考。

当焦点位于**编辑器面板**时，`Ctrl+C` 专用于复制选区。分层状态栏中的 `Interrupt` 按钮在 MATLAB 运行期间始终可点击，包括正在编辑文件时。

打开**编辑器面板**时，**命令区**占用约三分之一的可用高度，在空间允许时约束在 8–16 终端行（保持**命令输入**的 `>> ` / `... ` 续行前缀和清晰的**命令输出**回显）。在较矮的终端中，命令区可收缩至 8 行以下，以同时保持输入与正在编辑的文本可见。若两者无法同屏容纳，则改为一次显示一个并提供可点击切换。关闭**编辑器面板**后，**命令区**占满右侧整列高度。

界面采用自定义圆角边框面板，焦点高亮（等效 `ansicyan` 的主强调色对比柔和的非焦点边框）严格作用于边框与标题，绝不渗入面板正文；配合明/暗双主题紫色现代扁平 TrueColor 配色（`system` 自动检测 Windows 个性化注册表 / macOS `defaults` / Linux `gsettings`，以及 `light`、`dark`），遵循 `COLORTERM=truecolor`/`24bit`，并在未声明 TrueColor 的终端（如未设置 `COLORTERM` 的 `xterm-256color`）自动降级为 256/16 色（同时遵循 `NO_COLOR` 与 `PROMPT_TOOLKIT_COLOR_DEPTH`）；配备专用高对比度深浅色 MATLAB 语法高亮（关闭 `prompt_toolkit` 的浅底 Pygments 默认样式，128 KB 以内全文档词法同步，超过 128 KB 自动回退纯文本以保证输入流畅）；分层状态栏提供彩色**会话**徽章与可点击外观切换（按 [ADR-0007](0007-two-tier-data-dir-single-config-and-file-logging.md) 持久化至 `config.json` 的 `ui.theme`），同时保持基于 `prompt_toolkit`，不添加桌面风格品牌横幅或像素图标。80 列终端下仍需保持**工作区**变量值预览可见。

工作区状态轮询采用由真实与模拟**会话**共同实现的统一 `MatlabSession.snapshot_async()` 契约，**工作区**双击查看使用 `MatlabSession.inspect_variable_async()`。在真实 MATLAB **会话**中，两者均在 Engine 作用域内通过闭包捕获（`functions(evalin('base', ...))`）、`whos('v')` 与 `cellfun(..., 'ErrorHandler', ...)` 执行，确保基础工作区中的变量遮蔽（如 `builtin = 1`、`disp = 2`）与用户重载的 `size`/`class` 方法永远不会被调用，同时保留 `ans`、跳过已消失但与函数同名的变量（如 `rand`）而不误调函数，且单个变量预览失败时降级为空预览。在**编辑器面板**中，缓冲区按精确编辑跨度跟踪每个换行符的归属，覆盖键入、删除、移动行、剪切、粘贴与撤销/重做，并消除 `CR` + 空行 + `LF` 的序列化冲突，确保重新打开已保存文件时内容与编辑器文本完全一致。

## 发布验收

- Windows **编辑器面板**中的复制与剪切会将目标文本写入系统剪贴板。
- 打开已在**编辑器面板**中的文件时仅聚焦该面板，保留当前缓冲区与撤销历史；存在未保存更改时切换其他文件须弹出决策提示；取消或保存失败时保留当前编辑内容。
- 保存在键入、移动行、剪切、粘贴、撤销/重做与重复行编辑后均保留原始编码、BOM 与既有换行符（UTF-16 文件需要 BOM 才能保证编码识别，因为不含空字节的无 BOM UTF-16 可能与合法 UTF-8/ASCII 无法区分），并确保重新打开的文本与编辑器缓冲区一致；新插入的行采用最近的既有换行符。
- 不兼容操作不能顶替待处理的保存确认提示，导致某条命令一直悬空等待。
- 查看**工作区**变量不会覆盖 MATLAB 的 `ans`，即使存在名为 `disp` 的变量。
