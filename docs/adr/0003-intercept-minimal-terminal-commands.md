---
status: accepted
---

# 仅拦截最小集合的独立终端命令（exit、quit、clc）

[English](0003-intercept-minimal-terminal-commands.en.md)

在官方 MATLAB Engine API for Python（[ADR-0001](0001-use-matlab-engine-api.md)）下，无界面的**托管会话**没有桌面 Command Window，将 `clc` 转发给它只是静默空操作；而在**共享会话**中直接转发 `exit` 或 `quit` 会关闭外部 MATLAB 桌面，而不是断开终端客户端。因此，`matlab-shell` 仅在交互提示符下拦截独立顶层的 `exit`、`quit` 和 `clc`（允许可选末尾分号），并移除冗余的 `.clear` **点号命令**，使清屏统一使用 `clc`。

## 备选方案

- **最小独立白名单 + 共享会话 `clc` 转发（已采纳）**：仅将独立输入的 `exit`、`quit`、`clc` 作为**拦截命令**，移除 `.clear`。`exit` / `quit` 用于退出**托管会话**或安全断开**共享会话**而不关闭 MATLAB 桌面。`clc` 始终清空本地**命令区**；接入**共享会话**时同时向**会话**转发 `clc`，使外部 MATLAB 桌面 Command Window 同步清屏。
- **仅本地生效的 `clc` 搭配独立的 `.clear` 点号命令**：可避免 `clc` 清空 MATLAB 桌面，但违背用户对共享命令窗口的直觉，且用两条命令重复表达清屏。
- **改写复合语句或挂钩私有 MVM 事件**：解析任意 MATLAB 代码过于脆弱，或依赖 [ADR-0001](0001-use-matlab-engine-api.md) 已拒绝的未公开 MATLAB 内部接口。

## 影响

- **共享会话**中的 `clc` 同步是单向的（`matlab-shell` → MATLAB 桌面）：官方 MATLAB Engine API 不暴露桌面 Command Window 的清屏事件，因此在 MATLAB 桌面内执行 `clc` 不会自动清空 `matlab-shell` 的**命令区**。
- 若向**共享会话**转发 `clc` 失败（例如会话不可达），本地清屏仍会成功，并给出简短错误提示。
- 其他所有 MATLAB 命令（`clear`、`whos`、`cd` 等）、复合行（如 `x = 1; clc`）与 `.m` 脚本均原样转发给**会话**；无界面**托管会话**中 `.m` 脚本内的 `clc` 仍为空操作。
