---
status: accepted
---

# 使用官方 MATLAB Engine API for Python 作为后端

[English](0001-use-matlab-engine-api.en.md)

在 Windows 上，`matlab -nodesktop` 会打开独立的 Command Window GUI，而不会以交互方式附着到 Windows Terminal，因此 `matlab-shell` 通过官方 `matlabengine` Python API（`start_matlab` / `connect_matlab`）驱动 MATLAB。

## 备选方案

- **官方 `matlabengine` Python API（已采纳）**：由 MathWorks 提供跨平台支持，可将 `stdout`/`stderr` 直接流式输出到终端，并原生支持**托管会话**与**共享会话**。
- **通过 PTY 封装 `matlab -nodesktop`**：在 Linux/macOS 上可行，但无法以交互方式嵌入 Windows Terminal。
- **复用 VS Code MATLAB 扩展的内部连接器**：依赖与 MATLAB 内部实现绑定的未公开私有接口，在 MATLAB 版本升级时脆弱易碎。

## 影响

- 不支持 MATLAB 交互式标准输入调用（`input()`、`keyboard`），因为后端运行时不提供控制台标准输入流。
- 运行时 Python 版本必须保持在目标 MATLAB 发行版的支持范围内（例如 MATLAB R2026a 对应 Python 3.9–3.13）。
